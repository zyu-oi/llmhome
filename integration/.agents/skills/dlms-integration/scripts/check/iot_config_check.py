#!/usr/bin/env python3
"""
Standalone IoT DLMS configuration checker.

Validates capture objects, data types, and unit/scalar configuration against
the IoT schema described by _skill/dlms-integration/references/DBKnowledgeBase.md.
The tool does not import anything from the skill or the test project.
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import importlib
import json
import os
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError as exc:  # pragma: no cover - validated by CLI runtime
    psycopg2 = None
    RealDictCursor = None
    PSYCOPG2_IMPORT_ERROR = exc
else:
    PSYCOPG2_IMPORT_ERROR = None


ISSUE_ORDER = {"error": 0, "warning": 1, "info": 2}
DEFAULT_DEVICE_TYPE_METER = 1
DEVICE_TYPE_ALIASES = {
    "METER": DEFAULT_DEVICE_TYPE_METER,
    "DCU": 2,
    "MODULE": 3,
    "REPEATER": 4,
}


@dataclass
class DbConfig:
    host: str
    port: int
    name: str
    user: str
    password: str
    schema: str | None = None


@dataclass
class Target:
    device_no: str | None
    device_type: int | None
    model_code: str | None
    product_code: str
    ptl_type: str


class EnhancedJSONEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, (dt.datetime, dt.date)):
            return obj.isoformat()
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        return super().default(obj)


def parse_key_value_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        db = data.get("db", data)
        return {str(k).upper(): str(v) for k, v in db.items() if v is not None}

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip().upper()] = value.strip().strip('"').strip("'")
    return values


def parse_api_config_file(path: Path) -> dict[str, str]:
    """Read API config from KEY=VALUE .env or JSON with optional {"api": {...}}."""
    if not path.exists():
        raise FileNotFoundError(f"API config file not found: {path}")
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        api = data.get("api", data)
        return {str(k).upper(): str(v) for k, v in api.items() if v is not None}
    return parse_key_value_file(path)


def apply_api_config(args: argparse.Namespace, provided_flags: set[str]) -> None:
    """Fill live API CLI args from --api-config, while letting explicit CLI flags win."""
    if not args.api_config:
        return

    values = parse_api_config_file(Path(args.api_config))
    mapping = {
        "API_MODE": ("api_mode", "--api-mode", str),
        "REQUEST_URL": ("request_url", "--request-url", str),
        "API_REQUEST_URL": ("request_url", "--request-url", str),
        "GET_COMMON_TEMPLATE": ("get_common_template", "--get-common-template", str),
        "API_GET_COMMON_TEMPLATE": ("get_common_template", "--get-common-template", str),
        "API_SOURCE": ("api_source", "--api-source", str),
        "BUSINESS_TYPE": ("business_type", "--business-type", str),
        "API_BUSINESS_TYPE": ("business_type", "--business-type", str),
        "CLIENT_ID": ("client_id", "--client-id", int),
        "API_CLIENT_ID": ("client_id", "--client-id", int),
        "ACCESS_SELECTOR": ("access_selector", "--access-selector", int),
        "API_DEVICE_TYPE": ("api_device_type", "--api-device-type", str),
        "TIMEOUT": ("timeout", "--timeout", int),
        "API_TIMEOUT": ("timeout", "--timeout", int),
    }
    for key, (attr, flag, caster) in mapping.items():
        if key not in values or flag in provided_flags:
            continue
        value = values[key]
        if value == "":
            continue
        setattr(args, attr, caster(value))


def load_db_config(args: argparse.Namespace) -> DbConfig:
    values: dict[str, str] = {}
    if args.config:
        values.update(parse_key_value_file(Path(args.config)))

    env_map = {
        "DB_HOST": "host",
        "DB_PORT": "port",
        "DB_NAME": "name",
        "DB_DATABASE": "name",
        "DB_USER": "user",
        "DB_PASSWORD": "password",
        "DB_PWD": "password",
        "DB_SCHEMA": "schema",
    }
    for env_key in env_map:
        if os.getenv(env_key):
            values[env_key] = os.getenv(env_key, "")

    cli_values = {
        "DB_HOST": args.db_host,
        "DB_PORT": args.db_port,
        "DB_NAME": args.db_name,
        "DB_USER": args.db_user,
        "DB_PASSWORD": args.db_password,
        "DB_SCHEMA": args.db_schema,
    }
    for key, value in cli_values.items():
        if value not in (None, ""):
            values[key] = str(value)

    def first(*keys: str) -> str | None:
        for key in keys:
            if values.get(key):
                return values[key]
        return None

    missing = [
        name
        for name, value in {
            "DB_HOST": first("DB_HOST", "HOST"),
            "DB_PORT": first("DB_PORT", "PORT"),
            "DB_NAME": first("DB_NAME", "DB_DATABASE", "DATABASE", "NAME"),
            "DB_USER": first("DB_USER", "USER"),
            "DB_PASSWORD": first("DB_PASSWORD", "DB_PWD", "PASSWORD"),
        }.items()
        if not value
    ]
    if missing:
        raise ValueError(f"Missing database config: {', '.join(missing)}")

    return DbConfig(
        host=first("DB_HOST", "HOST") or "",
        port=int(first("DB_PORT", "PORT") or "5432"),
        name=first("DB_NAME", "DB_DATABASE", "DATABASE", "NAME") or "",
        user=first("DB_USER", "USER") or "",
        password=first("DB_PASSWORD", "DB_PWD", "PASSWORD") or "",
        schema=first("DB_SCHEMA", "SCHEMA"),
    )


def validate_identifier(identifier: str) -> str:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", identifier):
        raise ValueError(f"Unsafe SQL identifier: {identifier}")
    return identifier


class Db:
    def __init__(self, config: DbConfig):
        if psycopg2 is None:
            raise RuntimeError(f"psycopg2 is required: {PSYCOPG2_IMPORT_ERROR}")
        self.config = config
        self.conn = psycopg2.connect(
            host=config.host,
            port=config.port,
            dbname=config.name,
            user=config.user,
            password=config.password,
            connect_timeout=20,
        )
        self.schema_prefix = ""
        if config.schema:
            self.schema_prefix = f"{validate_identifier(config.schema)}."

    def table(self, table_name: str) -> str:
        return f"{self.schema_prefix}{validate_identifier(table_name)}"

    def fetch_all(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, tuple(params))
            return [dict(row) for row in cur.fetchall()]

    def fetch_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        self.conn.close()


def split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def resolve_api_device_type(api_device_type: Any, target_device_type: int | None) -> int:
    """Resolve RequestMessage payload deviceType as int (HesDefine.DEVICE_TYPE_METER=1)."""
    if api_device_type is not None:
        text = str(api_device_type).strip()
        if not text:
            raise ValueError("api_device_type is empty")
        if text.isdigit() or (text.startswith("-") and text[1:].isdigit()):
            return int(text)
        alias = DEVICE_TYPE_ALIASES.get(text.upper())
        if alias is not None:
            return alias
        raise ValueError(f"Unsupported api_device_type: {api_device_type}")
    if target_device_type is not None:
        return int(target_device_type)
    return DEFAULT_DEVICE_TYPE_METER


def normalize_obis(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if "." in text:
        return ".".join(str(int(part)) if part.isdigit() else part for part in text.split(".")).lower()
    compact = re.sub(r"[^0-9A-Fa-f]", "", text)
    if len(compact) % 2 == 0 and len(compact) >= 12:
        return ".".join(str(int(compact[i : i + 2], 16)) for i in range(0, 12, 2)).lower()
    return text.lower()


def signed_byte(value: Any) -> int | None:
    if value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return (number + 128 & 255) - 128


def issue(
    issues: list[dict[str, Any]],
    severity: str,
    check: str,
    message: str,
    entity: dict[str, Any] | None = None,
    expected: Any = None,
    actual: Any = None,
) -> None:
    issues.append(
        {
            "severity": severity,
            "check": check,
            "message": message,
            "entity": entity or {},
            "expected": expected,
            "actual": actual,
        }
    )


def resolve_target(db: Db, args: argparse.Namespace) -> Target:
    if args.device_no:
        row = db.fetch_one(
            f"""
            select d.device_no, d.device_type, d.model_code, d.product_code, m.ptl_type
            from {db.table('iot_ar_device')} d
            left join {db.table('iot_sys_model')} m on d.model_code = m.model_code
            where d.device_no = %s
            """,
            [args.device_no],
        )
        if not row:
            raise ValueError(f"Device not found in iot_ar_device: {args.device_no}")
        product_code = args.product_code or row.get("product_code")
        ptl_type = args.ptl_type or row.get("ptl_type")
        model_code = args.model_code or row.get("model_code")
        device_type = args.device_type if args.device_type is not None else row.get("device_type")
    elif args.model_code:
        row = db.fetch_one(
            f"""
            select model_code, product_code, ptl_type, device_type
            from {db.table('iot_sys_model')}
            where model_code = %s
            """,
            [args.model_code],
        )
        if not row:
            raise ValueError(f"Model not found in iot_sys_model: {args.model_code}")
        product_code = args.product_code or row.get("product_code")
        ptl_type = args.ptl_type or row.get("ptl_type")
        model_code = row.get("model_code")
        device_type = args.device_type if args.device_type is not None else row.get("device_type")
    else:
        product_code = args.product_code
        ptl_type = args.ptl_type
        model_code = args.model_code
        device_type = args.device_type

    if not product_code:
        raise ValueError("product_code is required when it cannot be resolved from device/model")
    if not ptl_type:
        raise ValueError("ptl_type is required when it cannot be resolved from device/model")

    return Target(
        device_no=args.device_no,
        device_type=int(device_type) if device_type is not None else None,
        model_code=model_code,
        product_code=product_code,
        ptl_type=ptl_type,
    )


def load_actual_file(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


class LiveClient:
    def __init__(self, args: argparse.Namespace):
        self.mode = args.api_mode
        self.request_url = args.request_url
        self.template = args.get_common_template
        self.timeout = args.timeout
        self.source = args.api_source
        self.business_type = args.business_type
        self.client_id = args.client_id
        self.access_selector = args.access_selector
        self.api_device_type = args.api_device_type
        self.enabled = bool(self.request_url or self.template)
        if self.mode == "request-message" and not self.request_url and self.template:
            self.mode = "get-template"
        if self.mode == "get-template" and not self.template and self.request_url:
            self.mode = "request-message"
        if self.mode == "request-message" and not self.request_url and self.enabled:
            raise ValueError("--request-url is required for --api-mode request-message")
        if self.mode == "get-template" and not self.template and self.enabled:
            raise ValueError("--get-common-template is required for --api-mode get-template")
        self.requests = None
        if self.enabled:
            try:
                self.requests = importlib.import_module("requests")
            except ImportError as exc:
                raise RuntimeError("requests is required when live API mode is used") from exc

    def get_common(
        self,
        target: Target,
        obis: str | None = None,
        class_id: int | None = None,
        index_id: int | None = None,
        register_id: str | None = None,
    ) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        if self.mode == "request-message":
            if not register_id:
                raise ValueError("request-message API mode requires register_id")
            return self._post_request_message(target, register_id)
        return self._get_template(target, str(obis), int(class_id), int(index_id))

    def _get_template(self, target: Target, obis: str, class_id: int, index_id: int) -> dict[str, Any]:
        values = {
            "device_no": quote(str(target.device_no or "")),
            "device_type": quote(str(target.device_type or "")),
            "product_code": quote(target.product_code),
            "ptl_type": quote(target.ptl_type),
            "obis": quote(str(obis)),
            "class_id": quote(str(class_id)),
            "index_id": quote(str(index_id)),
        }
        url = self.template.format(**values)
        response = self.requests.get(url, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        code = data.get("code")
        if code is not None and int(code) != 200:
            raise RuntimeError(f"getCommon returned code={code}: {data}")
        return data

    def _post_request_message(self, target: Target, register_id: str) -> dict[str, Any]:
        correlation_id = str(uuid.uuid4())
        message_id = str(uuid.uuid4())
        transaction_id = str(uuid.uuid4())
        device_type = resolve_api_device_type(self.api_device_type, target.device_type)

        data_item: dict[str, Any] = {
            "registerId": register_id,
            "featurePoint": "",
            "accessSelector": self.access_selector,
            "parameter": None,
        }
        if self.client_id is not None:
            data_item["clientId"] = self.client_id

        body = {
            "header": {
                "correlationId": correlation_id,
                "messageId": message_id,
                "createTime": dt.datetime.now().strftime("%y%m%d%H%M%S"),
                "serviceType": "GET_COMMON",
                "businessType": self.business_type,
                "source": self.source,
                "messageType": "REQUEST",
                "securityLevel": "0",
                "asyncReplyFlag": False,
            },
            "payload": [
                {
                    "deviceNo": target.device_no,
                    "deviceType": device_type,
                    "transactionId": transaction_id,
                    "data": [data_item],
                }
            ],
        }
        response = self.requests.post(self.request_url, json=body, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        reply = data.get("reply") or {}
        if reply.get("replyCode") is not None and int(reply["replyCode"]) != 200:
            raise RuntimeError(f"RequestMessage replyCode={reply.get('replyCode')}: {data}")
        payload = data.get("payload") or []
        if payload:
            code = payload[0].get("code")
            if code is not None and int(code) != 200:
                raise RuntimeError(f"RequestMessage payload code={code}: {data}")
        return data


def api_payload(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    if isinstance(data.get("data"), dict):
        return data["data"]
    payload = data.get("payload")
    if isinstance(payload, list) and payload:
        first = payload[0]
        if isinstance(first, dict) and first.get("data"):
            item = first["data"][0]
            return item.get("resultValue", item)
    return data


def parse_capture_objects(api_response: dict[str, Any] | None) -> list[dict[str, Any]]:
    payload = api_payload(api_response)
    items = payload.get("dataItemValue", [])
    parsed: list[dict[str, Any]] = []
    for item in items:
        values = item.get("dataItemValue") if isinstance(item, dict) else None
        if not isinstance(values, list) or len(values) < 3:
            continue
        try:
            parsed.append(
                {
                    "obis": normalize_obis(values[1].get("dataItemValue")),
                    "class_id": int(values[0].get("dataItemValue")),
                    "index_id": int(values[2].get("dataItemValue")),
                }
            )
        except (AttributeError, TypeError, ValueError):
            continue
    return parsed


def parse_attribute(api_response: dict[str, Any] | None) -> dict[str, Any]:
    payload = api_payload(api_response)
    result: dict[str, Any] = {}
    if "dataItemType" in payload:
        result["data_type_int"] = payload.get("dataItemType")
    if payload.get("scalar") not in (None, ""):
        try:
            result["scalar"] = int(payload["scalar"])
        except (TypeError, ValueError):
            result["scalar_display"] = payload.get("scalar")
    if payload.get("unit") not in (None, ""):
        try:
            result["unit"] = int(payload["unit"])
        except (TypeError, ValueError):
            result["unit_display"] = payload.get("unit")
    values = payload.get("dataItemValue")
    if isinstance(values, list) and len(values) >= 2:
        try:
            result["scalar"] = signed_byte(values[0].get("dataItemValue"))
            result["unit"] = int(values[1].get("dataItemValue"))
        except (AttributeError, TypeError, ValueError):
            pass
    return result


def attr_key(row: dict[str, Any]) -> str:
    return f"{normalize_obis(row.get('obis'))}|{int(row.get('class_id'))}|{int(row.get('index_id'))}"


def actual_attribute(actual_data: dict[str, Any], row: dict[str, Any]) -> dict[str, Any] | None:
    attrs = actual_data.get("attributes", {})
    register_id = str(row.get("register_id") or "")
    if register_id and isinstance(attrs.get(register_id), dict):
        return attrs[register_id]
    key = attr_key(row)
    if isinstance(attrs.get(key), dict):
        return attrs[key]
    return None


def comparison_key(row: dict[str, Any]) -> str:
    register_id = str(row.get("register_id") or "")
    return register_id or attr_key(row)


def is_register_code_format(value: Any) -> bool:
    text = str(value or "").strip()
    parts = text.split("_")
    if len(parts) != 4:
        return False
    class_id, obis, register_type, index_id = parts
    obis_parts = obis.split(".")
    return (
        class_id.isdigit()
        and register_type.isdigit()
        and index_id.isdigit()
        and len(obis_parts) == 6
        and all(part.isdigit() for part in obis_parts)
    )


def unique_comparison_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    unique_rows: list[dict[str, Any]] = []
    for row in rows:
        key = comparison_key(row)
        if key in seen:
            continue
        seen.add(key)
        unique_rows.append(row)
    return unique_rows


def ensure_comparison_row(
    rows: list[dict[str, Any]],
    index: dict[str, dict[str, Any]],
    row: dict[str, Any],
) -> dict[str, Any]:
    key = comparison_key(row)
    if key not in index:
        item = {
            "register_id": row.get("register_id"),
            "obis": row.get("obis"),
            "class_id": row.get("class_id"),
            "index_id": row.get("index_id"),
            "db_data_type": row.get("data_type_int"),
            "db_unit": row.get("unit"),
            "db_scalar": row.get("scalar"),
            "api_data_type": None,
            "api_unit": None,
            "api_scalar": None,
            "get_common": None,
            "rw": row.get("rw"),
            "scalar_attr_index": None,
            "scalar_register_id": None,
            "differences": [],
            "result": "NOT_READ",
        }
        index[key] = item
        rows.append(item)
    return index[key]


def add_difference(row: dict[str, Any], name: str) -> None:
    if name not in row["differences"]:
        row["differences"].append(name)


def finalize_comparison_rows(rows: list[dict[str, Any]]) -> None:
    for row in rows:
        if row["differences"]:
            row["result"] = "FAIL"
        elif row["api_data_type"] is not None or row["api_unit"] is not None or row["api_scalar"] is not None:
            row["result"] = "PASS"
        elif row["get_common"] in ("NA", "ERROR"):
            row["result"] = "READ_FAILED"
        else:
            row["result"] = "NOT_READ"


def get_profiles(db: Db, target: Target, profile_types: list[int]) -> list[dict[str, Any]]:
    placeholders = ",".join(["%s"] * len(profile_types))
    return db.fetch_all(
        f"""
        select product_code, profile_id, obis, profile_type, class_id, index_id, profile_sub_type, profile_name
        from {db.table('iot_sys_ptl_profile')}
        where product_code = %s
          and profile_type in ({placeholders})
        order by profile_type, profile_sub_type, profile_id
        """,
        [target.product_code, *profile_types],
    )


def get_profile_details(db: Db, profile_ids: list[str]) -> list[dict[str, Any]]:
    if not profile_ids:
        return []
    placeholders = ",".join(["%s"] * len(profile_ids))
    return db.fetch_all(
        f"""
        select profile_id, obis, class_id, index_id, sn
        from {db.table('iot_sys_ptl_profile_detail')}
        where profile_id in ({placeholders})
        order by profile_id, sn
        """,
        profile_ids,
    )


def get_obis_for_details(
    db: Db,
    target: Target,
    details: list[dict[str, Any]],
    issues: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    if not details:
        return {}
    conditions: list[str] = []
    params: list[Any] = [target.ptl_type]
    for row in details:
        conditions.append("(obis = %s and class_id = %s and index_id = %s)")
        params.extend([row["obis"], row["class_id"], row["index_id"]])
    rows = db.fetch_all(
        f"""
        select ptl_type, obis, class_id, index_id, register_id, register_code,
               data_type_int, unit, scalar, rw
        from {db.table('iot_sys_ptl_obis')}
        where ptl_type = %s
          and register_type = 0
          and ({' or '.join(conditions)})
        order by register_id, obis, class_id, index_id
        """,
        params,
    )
    obis_map: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = attr_key(row)
        if key in obis_map:
            issue(
                issues,
                "warning",
                "obis",
                "Multiple register_id rows share same obis/class/index; using first by register_id order",
                {
                    "obis": row.get("obis"),
                    "class_id": row.get("class_id"),
                    "index_id": row.get("index_id"),
                    "register_id": row.get("register_id"),
                    "existing_register_id": obis_map[key].get("register_id"),
                },
            )
            continue
        obis_map[key] = row
    return obis_map


def check_obis_register_conflicts(
    db: Db,
    target: Target,
    issues: list[dict[str, Any]],
) -> dict[str, int]:
    rows = db.fetch_all(
        f"""
        select ptl_type, obis, class_id, index_id, register_id, register_code
        from {db.table('iot_sys_ptl_obis')}
        where ptl_type = %s
          and register_type = 0
        order by register_id, obis, class_id, index_id
        """,
        [target.ptl_type],
    )
    by_register_id: dict[str, list[dict[str, Any]]] = {}
    by_attr: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        register_id = str(row.get("register_id") or "")
        by_register_id.setdefault(register_id, []).append(row)
        by_attr.setdefault(attr_key(row), []).append(row)

    duplicate_register_ids = 0
    duplicate_attrs = 0
    for register_id, group in by_register_id.items():
        if len(group) <= 1:
            continue
        duplicate_register_ids += 1
        issue(
            issues,
            "error",
            "obis",
            "Duplicate register_id under same ptl_type; GET_COMMON will reject this configuration",
            {
                "register_id": register_id,
                "ptl_type": target.ptl_type,
                "rows": [
                    {
                        "obis": item.get("obis"),
                        "class_id": item.get("class_id"),
                        "index_id": item.get("index_id"),
                        "register_code": item.get("register_code"),
                    }
                    for item in group
                ],
            },
            expected="unique (ptl_type, register_id)",
            actual=len(group),
        )

    for key, group in by_attr.items():
        if len(group) <= 1:
            continue
        duplicate_attrs += 1
        issue(
            issues,
            "warning",
            "obis",
            "Multiple register_id rows share same obis/class/index",
            {
                "attr_key": key,
                "register_ids": [item.get("register_id") for item in group],
            },
        )

    return {
        "obis_rows": len(rows),
        "duplicate_register_ids": duplicate_register_ids,
        "duplicate_attr_keys": duplicate_attrs,
    }


def get_scalar_attr_index(class_id: int, index_id: int) -> int | None:
    if class_id in (3, 4) and index_id == 2:
        return 3
    if class_id == 5 and index_id in (2, 3):
        return 4
    return None


def check_capture_objects(
    db: Db,
    target: Target,
    profiles: list[dict[str, Any]],
    details: list[dict[str, Any]],
    obis_map: dict[str, dict[str, Any]],
    actual_data: dict[str, Any],
    live: LiveClient,
    issues: list[dict[str, Any]],
) -> dict[str, Any]:
    profile_to_details: dict[str, list[dict[str, Any]]] = {}
    long_capture_register_ids = 0
    for row in details:
        profile_to_details.setdefault(row["profile_id"], []).append(row)
        matched_obis = obis_map.get(attr_key(row))
        if not matched_obis:
            issue(
                issues,
                "error",
                "capture",
                "Profile detail has no matching iot_sys_ptl_obis register",
                {
                    "profile_id": row["profile_id"],
                    "obis": row["obis"],
                    "class_id": row["class_id"],
                    "index_id": row["index_id"],
                },
                expected="matching iot_sys_ptl_obis row",
                actual=None,
            )
            continue

        matched_register_id = matched_obis.get("register_id")
        if is_register_code_format(matched_register_id):
            long_capture_register_ids += 1
            issue(
                issues,
                "error",
                "capture",
                "Capture object matches an iot_sys_ptl_obis.register_id in long register_code format; replace it with a short register_id",
                {
                    "profile_id": row["profile_id"],
                    "obis": row["obis"],
                    "class_id": row["class_id"],
                    "index_id": row["index_id"],
                    "sn": row.get("sn"),
                    "matched_register_id": matched_register_id,
                    "matched_register_code": matched_obis.get("register_code"),
                },
                expected="short iot_sys_ptl_obis.register_id, e.g. 0300 or TCAP",
                actual=matched_register_id,
            )

    for profile_id, rows in profile_to_details.items():
        seen_sn: set[int] = set()
        for row in rows:
            sn = row.get("sn")
            if sn in seen_sn:
                issue(
                    issues,
                    "warning",
                    "capture",
                    "Duplicate profile detail sn may cause capture order mismatch",
                    {"profile_id": profile_id, "sn": sn},
                )
            seen_sn.add(sn)

    actual_profiles = actual_data.get("capture_objects", {})
    live_compared = 0
    for profile in profiles:
        profile_id = profile["profile_id"]
        expected = [
            {
                "obis": normalize_obis(row["obis"]),
                "class_id": int(row["class_id"]),
                "index_id": int(row["index_id"]),
            }
            for row in profile_to_details.get(profile_id, [])
        ]
        actual = actual_profiles.get(profile_id)
        if actual is None and live.enabled:
            try:
                profile_registers = db.fetch_all(
                    f"""
                    select register_id
                    from {db.table('iot_sys_ptl_obis')}
                    where ptl_type = %s
                      and register_type = 0
                      and obis = %s
                      and class_id = %s
                      and index_id = 3
                    order by register_id
                    """,
                    [target.ptl_type, profile["obis"], int(profile.get("class_id") or 7)],
                )
                if len(profile_registers) > 1:
                    issue(
                        issues,
                        "warning",
                        "capture",
                        "Multiple register_id rows for profile capture attribute; using first by register_id order",
                        {
                            "profile_id": profile_id,
                            "obis": profile.get("obis"),
                            "class_id": int(profile.get("class_id") or 7),
                            "register_ids": [row.get("register_id") for row in profile_registers],
                        },
                    )
                profile_register = profile_registers[0] if profile_registers else None
                if live.mode == "request-message" and not profile_register:
                    raise ValueError("Cannot resolve profile capture-object register_id")
                response = live.get_common(
                    target,
                    obis=str(profile["obis"]),
                    class_id=int(profile.get("class_id") or 7),
                    index_id=3,
                    register_id=profile_register.get("register_id") if profile_register else None,
                )
                actual = parse_capture_objects(response)
                live_compared += 1
            except Exception as exc:
                issue(
                    issues,
                    "warning",
                    "capture",
                    f"Live capture read failed: {exc}",
                    {"profile_id": profile_id, "obis": profile.get("obis")},
                )
        if actual is None:
            continue
        normalized_actual = [
            {
                "obis": normalize_obis(item.get("obis")),
                "class_id": int(item.get("class_id")),
                "index_id": int(item.get("index_id")),
            }
            for item in actual
        ]
        if expected != normalized_actual:
            issue(
                issues,
                "error",
                "capture",
                "Capture object list differs from actual device/API result",
                {"profile_id": profile_id},
                expected=expected,
                actual=normalized_actual,
            )

    return {
        "profiles": len(profiles),
        "profile_details": len(details),
        "long_capture_register_ids": long_capture_register_ids,
        "live_compared_profiles": live_compared,
    }


def get_attribute_rows(
    db: Db,
    target: Target,
    scope: str,
    details: list[dict[str, Any]],
    obis_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    if scope == "all":
        return db.fetch_all(
            f"""
            select ptl_type, obis, class_id, index_id, register_id, register_code,
                   data_type_int, unit, scalar, rw
            from {db.table('iot_sys_ptl_obis')}
            where ptl_type = %s and register_type = 0
            order by class_id, obis, index_id, register_id
            """,
            [target.ptl_type],
        )
    rows: list[dict[str, Any]] = []
    for detail in details:
        matched = obis_map.get(attr_key(detail))
        if matched:
            rows.append(matched)
    return rows


def check_datatype(
    target: Target,
    attr_rows: list[dict[str, Any]],
    actual_data: dict[str, Any],
    live: LiveClient,
    allow_placeholder: bool,
    issues: list[dict[str, Any]],
    comparison_rows: list[dict[str, Any]],
    comparison_index: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    def read_live_attribute(row: dict[str, Any]) -> dict[str, Any]:
        response = live.get_common(
            target,
            obis=str(row["obis"]),
            class_id=int(row["class_id"]),
            index_id=int(row["index_id"]),
            register_id=row.get("register_id"),
        )
        return parse_attribute(response)

    live_compared = 0
    retry_rows: list[tuple[dict[str, Any], dict[str, Any], Exception]] = []
    unique_rows = unique_comparison_rows(attr_rows)

    for row in unique_rows:
        table_row = ensure_comparison_row(comparison_rows, comparison_index, row)
        data_type = row.get("data_type_int")
        if data_type is None:
            issue(issues, "error", "datatype", "data_type_int is null", row)
            add_difference(table_row, "db_data_type_null")
        elif int(data_type) == -1 and not allow_placeholder:
            issue(issues, "warning", "datatype", "data_type_int is placeholder -1", row)
            add_difference(table_row, "db_data_type_placeholder")

        actual = actual_attribute(actual_data, row)
        if actual is None and live.enabled:
            try:
                actual = read_live_attribute(row)
                live_compared += 1
                table_row["get_common"] = 1
            except Exception as exc:
                table_row["get_common"] = "RETRY"
                retry_rows.append((row, table_row, exc))
        if actual and actual.get("data_type_int") is not None:
            if table_row["get_common"] is None:
                table_row["get_common"] = 1
            table_row["api_data_type"] = actual.get("data_type_int")
            try:
                expected = int(data_type)
                observed = int(actual["data_type_int"])
            except (TypeError, ValueError):
                continue
            if expected != observed:
                add_difference(table_row, "data_type")
                issue(
                    issues,
                    "error",
                    "datatype",
                    "data_type_int differs from actual device/API result",
                    row,
                    expected=expected,
                    actual=observed,
                )

    retry_success = 0
    retry_failed = 0
    for row, table_row, first_exc in retry_rows:
        try:
            actual = read_live_attribute(row)
            live_compared += 1
            retry_success += 1
            table_row["get_common"] = 1
        except Exception as exc:
            retry_failed += 1
            table_row["get_common"] = "NA"
            add_difference(table_row, "read_attribute_value_failed")
            issue(
                issues,
                "warning",
                "datatype",
                f"Live attribute value read failed after retry: first={first_exc}; retry={exc}",
                row,
            )
            continue

        if actual and actual.get("data_type_int") is not None:
            table_row["api_data_type"] = actual.get("data_type_int")
            data_type = row.get("data_type_int")
            try:
                expected = int(data_type)
                observed = int(actual["data_type_int"])
            except (TypeError, ValueError):
                continue
            if expected != observed:
                add_difference(table_row, "data_type")
                issue(
                    issues,
                    "error",
                    "datatype",
                    "data_type_int differs from actual device/API result",
                    row,
                    expected=expected,
                    actual=observed,
                )

    return {
        "checked_rows": len(attr_rows),
        "unique_rows": len(unique_rows),
        "live_compared_rows": live_compared,
        "live_retry_rows": len(retry_rows),
        "live_retry_success": retry_success,
        "live_retry_failed": retry_failed,
    }


def check_uom(
    db: Db,
    target: Target,
    attr_rows: list[dict[str, Any]],
    actual_data: dict[str, Any],
    live: LiveClient,
    issues: list[dict[str, Any]],
    comparison_rows: list[dict[str, Any]],
    comparison_index: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    targets = [row for row in attr_rows if get_scalar_attr_index(int(row["class_id"]), int(row["index_id"]))]
    live_compared = 0

    for row in targets:
        table_row = ensure_comparison_row(comparison_rows, comparison_index, row)
        class_id = int(row["class_id"])
        index_id = int(row["index_id"])
        scalar_index = get_scalar_attr_index(class_id, index_id)
        table_row["scalar_attr_index"] = scalar_index
        entity = {
            "register_id": row.get("register_id"),
            "obis": row.get("obis"),
            "class_id": class_id,
            "index_id": index_id,
            "scalar_attr_index": scalar_index,
        }

        scalar_attr = db.fetch_one(
            f"""
            select ptl_type, obis, class_id, index_id, register_id, register_code,
                   data_type_int, unit, scalar, rw
            from {db.table('iot_sys_ptl_obis')}
            where ptl_type = %s
              and register_type = 0
              and obis = %s
              and class_id = %s
              and index_id = %s
            """,
            [target.ptl_type, row["obis"], class_id, scalar_index],
        )
        if not scalar_attr:
            issue(
                issues,
                "error",
                "uom",
                "Missing scaler/unit attribute row for class 3/4/5 value attribute",
                entity,
                expected=f"same obis/class with index_id={scalar_index}",
                actual=None,
            )
            add_difference(table_row, "missing_scalar_attr")
            continue
        table_row["scalar_register_id"] = scalar_attr.get("register_id")

        unit = row.get("unit")
        scalar = row.get("scalar")
        if unit is None:
            issue(issues, "error", "uom", "unit is null on value attribute", entity)
            add_difference(table_row, "db_unit_null")
        if scalar is None:
            issue(issues, "error", "uom", "scalar is null on value attribute", entity)
            add_difference(table_row, "db_scalar_null")

        if unit is not None and int(unit) != 255:
            uom_row = db.fetch_one(
                f"select 1 from {db.table('iot_sys_ptl_uom')} where dlms_unit = %s limit 1",
                [unit],
            )
            if not uom_row:
                issue(
                    issues,
                    "warning",
                    "uom",
                    "unit has no matching iot_sys_ptl_uom.dlms_unit display configuration",
                    entity,
                    expected=f"iot_sys_ptl_uom.dlms_unit={unit}",
                    actual=None,
                )
                add_difference(table_row, "missing_uom_display")

        actual = actual_attribute(actual_data, row)
        if actual is None and live.enabled:
            try:
                response = live.get_common(
                    target,
                    obis=str(scalar_attr["obis"]),
                    class_id=int(scalar_attr["class_id"]),
                    index_id=int(scalar_attr["index_id"]),
                    register_id=scalar_attr.get("register_id"),
                )
                actual = parse_attribute(response)
                live_compared += 1
                table_row["get_common"] = 1
            except Exception as exc:
                table_row["get_common"] = "NA"
                add_difference(table_row, "read_unit_scalar_failed")
                issue(issues, "warning", "uom", f"Live unit/scalar read failed: {exc}", entity)

        if actual:
            if table_row["get_common"] is None:
                table_row["get_common"] = 1
            table_row["api_unit"] = actual.get("unit", actual.get("unit_display"))
            table_row["api_scalar"] = actual.get("scalar", actual.get("scalar_display"))
            if actual.get("unit") is not None and unit is not None and int(unit) != int(actual["unit"]):
                add_difference(table_row, "unit")
                issue(
                    issues,
                    "error",
                    "uom",
                    "unit differs from actual device/API result",
                    entity,
                    expected=int(unit),
                    actual=int(actual["unit"]),
                )
            if actual.get("scalar") is not None and scalar is not None and int(scalar) != int(actual["scalar"]):
                add_difference(table_row, "scalar")
                issue(
                    issues,
                    "error",
                    "uom",
                    "scalar differs from actual device/API result",
                    entity,
                    expected=int(scalar),
                    actual=int(actual["scalar"]),
                )

    return {"checked_rows": len(targets), "live_compared_rows": live_compared}


def summarize(issues: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "errors": sum(1 for item in issues if item["severity"] == "error"),
        "warnings": sum(1 for item in issues if item["severity"] == "warning"),
        "info": sum(1 for item in issues if item["severity"] == "info"),
    }


def md_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        value = ",".join(str(item) for item in value)
    return str(value).replace("|", "\\|")


def write_report(path: Path, result: dict[str, Any]) -> None:
    summary = result["summary"]
    target = result["target"]
    lines = [
        "# IoT DLMS 配置校验报告",
        "",
        f"- 生成时间: `{result['generated_at']}`",
        f"- 目标 device_no: `{target.get('device_no') or '-'}`",
        f"- 目标 model_code: `{target.get('model_code') or '-'}`",
        f"- 目标 product_code: `{target.get('product_code')}`",
        f"- 目标 ptl_type: `{target.get('ptl_type')}`",
        f"- 结论: **{result['status']}**",
        f"- 错误: `{summary['errors']}`，警告: `{summary['warnings']}`，信息: `{summary['info']}`",
        "",
        "## 检查统计",
        "",
    ]
    for name, stats in result["checks"].items():
        lines.append(f"- `{name}`: " + ", ".join(f"{key}={value}" for key, value in stats.items()))

    lines.extend(["", "## Register 对比表", ""])
    comparison_rows = result.get("comparison_rows", [])
    if not comparison_rows:
        lines.append("未生成 register 维度对比数据。")
    else:
        lines.append(
            "| registerId | obis | class | index | DB data_type | DB unit | DB scalar | "
            "API data_type | API unit | API scalar | get_common | rw | result | differences |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for row in comparison_rows:
            lines.append(
                "| {register_id} | {obis} | {class_id} | {index_id} | {db_data_type} | {db_unit} | "
                "{db_scalar} | {api_data_type} | {api_unit} | {api_scalar} | {get_common} | {rw} | "
                "{result} | {differences} |".format(
                    register_id=md_cell(row.get("register_id")),
                    obis=md_cell(row.get("obis")),
                    class_id=md_cell(row.get("class_id")),
                    index_id=md_cell(row.get("index_id")),
                    db_data_type=md_cell(row.get("db_data_type")),
                    db_unit=md_cell(row.get("db_unit")),
                    db_scalar=md_cell(row.get("db_scalar")),
                    api_data_type=md_cell(row.get("api_data_type")),
                    api_unit=md_cell(row.get("api_unit")),
                    api_scalar=md_cell(row.get("api_scalar")),
                    get_common=md_cell(row.get("get_common")),
                    rw=md_cell(row.get("rw")),
                    result=md_cell(row.get("result")),
                    differences=md_cell(row.get("differences")),
                )
            )

    lines.extend(["", "## 问题列表", ""])
    if not result["issues"]:
        lines.append("未发现问题。")
    else:
        lines.append("| 级别 | 检查项 | 对象 | 说明 | 期望 | 实际 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for item in sorted(result["issues"], key=lambda row: ISSUE_ORDER.get(row["severity"], 99)):
            entity = json.dumps(item.get("entity", {}), ensure_ascii=False, cls=EnhancedJSONEncoder)
            expected = json.dumps(item.get("expected"), ensure_ascii=False, cls=EnhancedJSONEncoder)
            actual = json.dumps(item.get("actual"), ensure_ascii=False, cls=EnhancedJSONEncoder)
            lines.append(
                "| {severity} | `{check}` | `{entity}` | {message} | `{expected}` | `{actual}` |".format(
                    severity=item["severity"],
                    check=item["check"],
                    entity=entity.replace("|", "\\|"),
                    message=str(item["message"]).replace("|", "\\|"),
                    expected=expected.replace("|", "\\|"),
                    actual=actual.replace("|", "\\|"),
                )
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args: argparse.Namespace) -> int:
    db_config = load_db_config(args)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    db = Db(db_config)
    try:
        target = resolve_target(db, args)
        checks = set(split_csv(args.checks))
        profile_types = [int(item) for item in split_csv(args.profile_types)]
        actual_data = load_actual_file(args.actual_json)
        live = LiveClient(args)
        issues: list[dict[str, Any]] = []
        comparison_rows: list[dict[str, Any]] = []
        comparison_index: dict[str, dict[str, Any]] = {}

        profiles = get_profiles(db, target, profile_types)
        if not profiles:
            issue(
                issues,
                "error",
                "capture",
                "No iot_sys_ptl_profile rows found for product_code/profile_types",
                {"product_code": target.product_code, "profile_types": profile_types},
            )
        profile_ids = [row["profile_id"] for row in profiles]
        details = get_profile_details(db, profile_ids)
        check_stats: dict[str, dict[str, Any]] = {}
        check_stats["obis"] = check_obis_register_conflicts(db, target, issues)
        obis_map = get_obis_for_details(db, target, details, issues)
        attr_rows = get_attribute_rows(db, target, args.attribute_scope, details, obis_map)

        if "capture" in checks:
            check_stats["capture"] = check_capture_objects(
                db, target, profiles, details, obis_map, actual_data, live, issues
            )
        if "datatype" in checks:
            check_stats["datatype"] = check_datatype(
                target,
                attr_rows,
                actual_data,
                live,
                args.allow_placeholder_datatype,
                issues,
                comparison_rows,
                comparison_index,
            )
        if "uom" in checks:
            check_stats["uom"] = check_uom(
                db,
                target,
                attr_rows,
                actual_data,
                live,
                issues,
                comparison_rows,
                comparison_index,
            )

        finalize_comparison_rows(comparison_rows)
        summary = summarize(issues)
        status = "PASS"
        if summary["errors"] > 0 or (args.fail_on_warning and summary["warnings"] > 0):
            status = "FAIL"

        result = {
            "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
            "status": status,
            "target": target.__dict__,
            "checks": check_stats,
            "summary": summary,
            "comparison_rows": comparison_rows,
            "issues": issues,
            "outputs": {
                "json": str(output_dir / "result.json"),
                "markdown": str(output_dir / "report.md"),
            },
        }
        (output_dir / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2, cls=EnhancedJSONEncoder),
            encoding="utf-8",
        )
        write_report(output_dir / "report.md", result)

        print(json.dumps({"status": status, "summary": summary, "output_dir": str(output_dir)}, ensure_ascii=False))
        return 0 if status == "PASS" else 1
    finally:
        db.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate IoT DLMS capture objects, data types, units and scalars.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--config", help="DB config file. Supports KEY=VALUE .env or JSON.")
    parser.add_argument("--db-host")
    parser.add_argument("--db-port", type=int)
    parser.add_argument("--db-name")
    parser.add_argument("--db-user")
    parser.add_argument("--db-password")
    parser.add_argument("--db-schema", help="Optional PostgreSQL schema name.")

    parser.add_argument("--device-no", help="Resolve product_code/model_code/ptl_type from iot_ar_device.")
    parser.add_argument("--device-type", type=int, help="Device type for live getCommon URL placeholders.")
    parser.add_argument("--model-code", help="Resolve product_code/ptl_type from iot_sys_model.")
    parser.add_argument("--product-code", help="Target product_code. Required if not resolved.")
    parser.add_argument("--ptl-type", help="Target ptl_type. Required if not resolved.")

    parser.add_argument("--checks", default="capture,datatype,uom", help="Comma-separated checks.")
    parser.add_argument(
        "--profile-types",
        default="1,2,3,4,5",
        help=(
            "Comma-separated profile_type values. Common values: "
            "1=daily, 2=monthly, 3=load profile, 4=event profile, 5=daily frozen event, "
            "6=daily comm, 7=custom instant, 8=event alarm, 9=multi-instant."
        ),
    )
    parser.add_argument(
        "--attribute-scope",
        choices=["profile", "all"],
        default="profile",
        help="Check only profile capture attributes or all ptl_type attributes.",
    )
    parser.add_argument("--allow-placeholder-datatype", action="store_true", help="Do not warn on data_type_int=-1.")
    parser.add_argument("--fail-on-warning", action="store_true", help="Return non-zero when warnings exist.")

    parser.add_argument(
        "--actual-json",
        help=(
            "Optional actual result JSON. Keys: capture_objects[profile_id] and/or "
            "attributes[register_id or 'obis|class|index']."
        ),
    )
    parser.add_argument(
        "--api-config",
        help="Optional live API config file. Supports KEY=VALUE .env or JSON with an api object.",
    )
    parser.add_argument(
        "--api-mode",
        choices=["request-message", "get-template"],
        default="request-message",
        help="Live API mode. request-message follows IoT standard POST RequestMessage; get-template keeps legacy GET URL mode.",
    )
    parser.add_argument(
        "--request-url",
        help="IoT standard POST endpoint, usually http://host:port/api/v1/Request/RequestMessage.",
    )
    parser.add_argument(
        "--api-source",
        default="MDM",
        help="RequestMessage header.source.",
    )
    parser.add_argument(
        "--business-type",
        default="CHECK_CONFIG",
        help="RequestMessage header.businessType. IoT API returns it as-is.",
    )
    parser.add_argument("--client-id", type=int, help="Optional GET_COMMON data.clientId.")
    parser.add_argument("--access-selector", type=int, default=0, help="GET_COMMON data.accessSelector.")
    parser.add_argument(
        "--api-device-type",
        help=(
            "Payload deviceType for RequestMessage (int). Accepts 1 or alias METER/DCU/MODULE/REPEATER. "
            "Defaults to resolved device_type or 1 (meter)."
        ),
    )
    parser.add_argument(
        "--get-common-template",
        help=(
            "Legacy live GET URL template. Placeholders: {device_no}, {device_type}, "
            "{obis}, {class_id}, {index_id}, {product_code}, {ptl_type}."
        ),
    )
    parser.add_argument("--timeout", type=int, default=30, help="HTTP timeout for live getCommon calls.")
    parser.add_argument("--output-dir", default="check/output", help="Directory for result.json and report.md.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    provided_flags = {item.split("=", 1)[0] for item in raw_argv if item.startswith("--")}
    args = parser.parse_args(raw_argv)
    try:
        apply_api_config(args, provided_flags)
    except Exception as exc:
        error = {
            "status": "ERROR",
            "message": str(exc),
            "type": exc.__class__.__name__,
        }
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        return 2
    try:
        return run(args)
    except Exception as exc:
        error = {
            "status": "ERROR",
            "message": str(exc),
            "type": exc.__class__.__name__,
        }
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

