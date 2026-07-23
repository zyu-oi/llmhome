"""
HES Agent — iot_sys_ptl_obis parser for KAIFA vendor Excel (Object Model1 sheet).

Parsing flow:
  1. Connect to DB (config/database.env), query iot_sys_ptl_obis directly for the
     register_code -> register_id / parse_data_type standard mapping.
     (This table already holds the full standard data, so we read it live instead
     of maintaining a separate exported copy that could go stale.)
  2. Read "Object Model1" sheet (header_row=2); scan rows:
     - Class (col4) numeric + OBIS (col7) present → new DLMS object row.
     - # (col1) set with current_object → attribute or method row.
     - # decrease → method mode.
  3. Per object block: parse scaler_unit, format OBIS, build DELETE + INSERT.
  4. Wrap in BEGIN / COMMIT; write to OUTPUT_SQL.
"""
from __future__ import annotations

import datetime
import os
import re
import sys

import pandas as pd
import psycopg2

# ---------------------------------------------------------------------------
# Configuration (environment variables + config/database.env)
# ---------------------------------------------------------------------------
INPUT_FILE = os.environ["INPUT_EXCEL"]
OUTPUT_FILE = os.environ["OUTPUT_SQL"]
PTLTYPE = os.environ["PTL_TYPE"]  # 上一步集成 iot_sys_model 时生成的 ptl_type，必须传入
SHEET_NAME = "Object Model1"
HEADER_ROW = 2

DB_ENV_PATH = os.environ.get("DB_ENV_PATH", "config/database.env")


def load_db_config(env_path: str) -> dict[str, str]:
    cfg: dict[str, str] = {}
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    return cfg


def get_connection():
    cfg = load_db_config(DB_ENV_PATH)
    return psycopg2.connect(
        host=cfg["DB_HOST"],
        port=cfg["DB_PORT"],
        dbname=cfg["DB_NAME"],
        user=cfg["DB_USER"],
        password=cfg["DB_PASSWORD"],
    )


# ---------------------------------------------------------------------------
# DLMS data type string → integer
# ---------------------------------------------------------------------------
TYPE_DICT: dict[str, str] = {
    "null-data": "0", "array": "1", "structure": "2", "boolean": "3",
    "bit-string": "4", "double-long": "5", "double-long-unsigned": "6",
    "octet-string": "9", "visible-string": "10", "utf8-string": "12",
    "bcd": "13", "integer": "15", "long": "16", "unsigned": "17",
    "long-unsigned": "18", "compact array": "19", "long64": "20",
    "long64-unsigned": "21", "enum": "22", "float32": "23", "float64": "24",
    "date-time": "25", "date": "26", "time": "27",
    "visiblestring": "10", "doublelongunsigned": "6",
    "longunsigend": "18", "long64unsigned": "21", "doublelong": "5",
    "dlms_integer32": "5", "dlms_octetstring": "9", "dlms_unsigned32": "6",
    "octet_string": "9", "double_long": "5", "double_long_unsigned": "6",
    "long_unsigned": "18", "long_unsigned_int": "18", "bit_string": "4",
    "integer unsigned": "17", "scal_unit_type": "2", "scal-unit-type": "2",
    "object_list_type": "1", "associated_partners_type": "2",
    "mechanism_name_structure": "2", "user_list_entry": "2",
    "asslist_type": "1", "application_context_name": "2",
    "xDLMS_context_type": "2", "array (user_list_entry)": "1",
    "certificate_identification": "2", "capture_object_definition": "2",
    "CHOICE": "2", "scripts": "1", "script22": "2",
    "PPP_authentication_type": "2", "quality_of_service_type": "2",
    "IPv6_address": "9", "IPv6_address_entry": "2", "key_agreement": "2",
    "send_destination_and_method_type": "2", "visible_string": "10",
    "date_time": "25", "struct": "2",
    "array(execution_time_date)": "1",
}


# ---------------------------------------------------------------------------
# OBIS standard maps — 直接查库，不再读本地 Excel
# ---------------------------------------------------------------------------
def load_obis_standard_maps(conn) -> tuple[dict[str, str], dict[str, str]]:
    """
    从 iot_sys_ptl_obis 表现查 register_code -> register_id / parse_data_type 的标准映射。
    同一个 register_code（IDIS标准命名）跨 ptl_type 应保持一致，
    这里按 register_code 去重，每个 register_code 取 update_time 最新的一条。
    """
    code_reg: dict[str, str] = {}
    parse_reg: dict[str, str] = {}
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (register_code)
                register_code, register_id, parse_data_type
            FROM iot_sys_ptl_obis
            WHERE register_code IS NOT NULL AND register_code <> ''
            ORDER BY register_code, update_time DESC NULLS LAST
            """
        )
        for reg_code, reg_id, parse_type in cur.fetchall():
            if reg_id:
                code_reg[reg_code] = str(reg_id).strip()
            if parse_type and str(parse_type).strip():
                parse_reg[reg_code] = str(parse_type).strip()
    print(f"Loaded {len(code_reg)} register_id, {len(parse_reg)} parse_data_type mappings from DB.")
    return code_reg, parse_reg


def resolve_data_type_int(dt) -> str:
    if pd.isna(dt):
        return "-1"
    key = str(dt).split("[")[0].split("(")[0].strip()
    if key.lower().startswith("structure"):
        key = "structure"
    key = key.split("\n")[0].strip()
    return TYPE_DICT.get(key, TYPE_DICT.get(key.lower(), "-1"))


def format_obis(raw) -> str:
    return re.sub(r"[-:]", ".", str(raw))


def parse_scaler_unit(attrs: list[dict]) -> tuple[int, int]:
    """Read {scalar, unit} from the scaler_unit attribute row."""
    scalar, unit = 0, 255
    for a in attrs:
        name_l = str(a.get("name", "")).strip().lower()
        dt_l = str(a.get("data_type", "")).lower()
        if name_l != "scaler_unit" and "scal_unit" not in dt_l:
            continue
        val = a.get("value_field")
        if isinstance(val, str) and "{" in val and "}" in val:
            try:
                content = val.split("{", 1)[1].split("}", 1)[0]
                parts = content.split(",")
                if len(parts) >= 2:
                    scalar = int(parts[0].strip())
                    unit = int(parts[1].strip())
            except (ValueError, IndexError):
                pass
        break
    return scalar, unit


def scalar_unit_for_attribute(attr_name: str, register_type: int,
                               obj_scalar: int, obj_unit: int) -> tuple[int, int]:
    """Apply object-level scaler/unit to value-bearing attributes."""
    if register_type != 0:
        return 0, 255
    name_l = str(attr_name).strip().lower()
    if name_l == "scaler_unit":
        return 0, 255
    if "value" in name_l:
        return obj_scalar, obj_unit
    return 0, 255


def determine_rw(*cols) -> str:
    combined = " ".join(str(c) for c in cols).lower()
    if "set" in combined:
        return "rw"
    if "action" in combined:
        return "w"
    return "r"


def sql_escape(v: str) -> str:
    return str(v).replace("'", "''")


# ---------------------------------------------------------------------------
# Object-block processor
# ---------------------------------------------------------------------------
def process_object_block(obj: dict, attrs: list[dict],
                          code_reg, parse_reg, fh,
                          *, ptl_type: str, update_time: str):
    if not obj:
        return
    class_id = int(float(obj["class_id"]))
    obis_fmt = format_obis(obj["obis"])
    obj_name = str(obj["name"]).strip()
    scalar, unit = parse_scaler_unit(attrs)

    for a in attrs:
        idx = int(float(a["index"]))
        aname = str(a["name"]).strip()
        rtype = 1 if a.get("is_method") else 0
        dt_int = resolve_data_type_int(a.get("data_type"))
        item_name = f"{obj_name}-{aname}"
        rw_val = determine_rw(a.get("rw1", ""), a.get("rw2", ""),
                              a.get("rw3", ""), a.get("rw4", ""),
                              a.get("rw5", ""), a.get("rw6", ""))

        reg_code = f"{class_id}_{obis_fmt}_{rtype}_{idx}"
        reg_id = code_reg.get(reg_code, reg_code)
        parse_type = parse_reg.get(reg_code, "")

        cs, cu = scalar_unit_for_attribute(aname, rtype, scalar, unit)
        e = sql_escape

        fh.write(
            f"DELETE FROM iot_sys_ptl_obis WHERE register_code = '{e(reg_code)}' "
            f"AND ptl_type = '{e(ptl_type)}';\n"
        )
        fh.write(
            f"INSERT INTO iot_sys_ptl_obis "
            f"(ptl_type, obis, class_id, index_id, register_type, register_id, "
            f"data_type_int, name, scalar, unit, update_time, parse_data_type, "
            f"register_code, rw, obis_name) VALUES "
            f"('{e(ptl_type)}', '{e(obis_fmt)}', {class_id}, {idx}, {rtype}, "
            f"'{e(reg_id)}', {dt_int}, '{e(item_name)}', {cs}, {cu}, "
            f"'{update_time}', '{e(parse_type)}', '{e(reg_code)}', '{rw_val}', "
            f"'{e(item_name)}');\n"
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    if not INPUT_FILE or not OUTPUT_FILE:
        print("ERROR: set INPUT_EXCEL and OUTPUT_SQL.", file=sys.stderr)
        sys.exit(1)
    if not PTLTYPE:
        print("ERROR: set PTL_TYPE (来自 iot_sys_model 集成步骤生成的 ptl_type).", file=sys.stderr)
        sys.exit(1)

    row_limit_env = os.environ.get("INPUT_EXCEL_ROW_LIMIT", "")
    max_rows = int(row_limit_env) if row_limit_env else None

    conn = get_connection()
    try:
        code_reg, parse_reg = load_obis_standard_maps(conn)
    finally:
        conn.close()

    update_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")

    print(f"Reading {INPUT_FILE} sheet '{SHEET_NAME}' (header_row={HEADER_ROW}) ...")
    df = pd.read_excel(INPUT_FILE, sheet_name=SHEET_NAME, header=HEADER_ROW - 1)
    if max_rows:
        df = df.head(max_rows + 50)

    cols = list(df.columns)

    col_sharp = col_name = col_attr_type = col_class = col_obis = None
    for i, c in enumerate(cols):
        c_str = str(c).strip()
        if c_str == "#":
            col_sharp = i
        elif c_str == "Object / Attribute Name":
            col_name = i
        elif c_str == "Attribute Type":
            col_attr_type = i
        elif c_str == "Class":
            col_class = i
        elif c_str == "OBIS code / Default Value":
            col_obis = i

    if col_sharp is None:
        col_sharp = 0
    if col_name is None:
        col_name = 1
    if col_attr_type is None:
        col_attr_type = 2
    if col_class is None:
        col_class = 3
    if col_obis is None:
        col_obis = 6

    # Access rights: find columns by header keywords
    rw_cols: list[int] = []
    for i, c in enumerate(cols):
        c_str = str(c).strip().lower()
        if any(
            kw in c_str
            for kw in [
                "public",
                "data readout",
                "installation",
                "maintenance",
                "preestablished",
                "management",
            ]
        ):
            rw_cols.append(i)
    if not rw_cols and len(cols) > 12:
        rw_cols = list(range(7, min(13, len(cols))))

    current_object = None
    object_rows: list[dict] = []
    last_sharp = 0.0
    in_method_mode = False

    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        out.write(f"--- {update_time[:19]} ---\n")
        out.write("BEGIN;\n")

        for _, row in df.iterrows():
            vals = row.values
            sharp_raw = vals[col_sharp] if col_sharp < len(vals) else None
            name_raw = vals[col_name] if col_name < len(vals) else None
            type_raw = vals[col_attr_type] if col_attr_type < len(vals) else None
            class_raw = vals[col_class] if col_class < len(vals) else None
            obis_raw = vals[col_obis] if col_obis < len(vals) else None
            rw_v = [vals[rc] if rc < len(vals) else "" for rc in rw_cols]

            # Object row: Class is numeric and OBIS present
            is_obj = False
            if pd.notna(class_raw):
                cs = str(class_raw).strip()
                if cs.lower() != "class":
                    try:
                        float(cs)
                        is_obj = True
                    except (ValueError, TypeError):
                        pass
            if is_obj and (pd.isna(obis_raw) or not str(obis_raw).strip()):
                is_obj = False

            has_sharp = pd.notna(sharp_raw)
            if has_sharp:
                try:
                    float(str(sharp_raw).strip())
                except (ValueError, TypeError):
                    has_sharp = False

            if is_obj:
                if current_object:
                    process_object_block(
                        current_object,
                        object_rows,
                        code_reg,
                        parse_reg,
                        out,
                        ptl_type=PTLTYPE,
                        update_time=update_time,
                    )
                current_object = {
                    "class_id": class_raw,
                    "name": name_raw if pd.notna(name_raw) else "",
                    "obis": obis_raw,
                }
                object_rows = []
                last_sharp = 0.0
                in_method_mode = False
            elif has_sharp and current_object:
                try:
                    sv = float(str(sharp_raw).strip())
                    if sv < last_sharp:
                        in_method_mode = True
                    last_sharp = sv
                except (ValueError, TypeError):
                    pass
                object_rows.append(
                    {
                        "index": sharp_raw,
                        "name": name_raw if pd.notna(name_raw) else "",
                        "data_type": type_raw if pd.notna(type_raw) else "",
                        "rw1": rw_v[0] if len(rw_v) > 0 else "",
                        "rw2": rw_v[1] if len(rw_v) > 1 else "",
                        "rw3": rw_v[2] if len(rw_v) > 2 else "",
                        "rw4": rw_v[3] if len(rw_v) > 3 else "",
                        "rw5": rw_v[4] if len(rw_v) > 4 else "",
                        "rw6": rw_v[5] if len(rw_v) > 5 else "",
                        "value_field": obis_raw if pd.notna(obis_raw) else "",
                        "is_method": in_method_mode,
                    }
                )

        if current_object:
            process_object_block(
                current_object,
                object_rows,
                code_reg,
                parse_reg,
                out,
                ptl_type=PTLTYPE,
                update_time=update_time,
            )
        out.write("COMMIT;\n")

    print(f"Done: SQL written to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
