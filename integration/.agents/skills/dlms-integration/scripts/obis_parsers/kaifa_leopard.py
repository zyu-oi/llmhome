"""
HES Agent — iot_sys_ptl_obis Excel-to-SQL adapter for IDIS DLMS Object Model.

Parsing flow:
  1. Connect to DB (config/database.env), query iot_sys_ptl_obis directly for the
     register_code -> register_id / parse_data_type standard mapping.
  2. Read sheet "Object Model" from vendor Excel.
  3. Scan rows:
     - Object row: col 1 (Index) empty AND col 4 (Class) is numeric → new DLMS object.
     - Attribute/method row: col 1 (Index) numeric; any access column has "Action"
       OR Index decreases from previous OR SN decreases from previous
       → method mode (register_type=1); once entered, stays method for rest of object.
  4. Per object: parse scaler_unit {scalar, unit}; format OBIS; map data_type_int.
  5. Per register: DELETE + INSERT, wrapped in BEGIN / COMMIT.
"""

from __future__ import annotations

import datetime
import os
import re
import sys

import pandas as pd
import psycopg2

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
INPUT_FILE = os.environ["INPUT_EXCEL"]
OUTPUT_FILE = os.environ["OUTPUT_SQL"]
PTLTYPE = os.environ["PTL_TYPE"]  # 上一步集成 iot_sys_model 时生成的 ptl_type，必须传入
SHEET_NAME = "Object Model"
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
    # Vendor-specific aliases
    "visiblestring": "10", "doublelongunsigned": "6", "longunsigend": "18",
    "long64unsigned": "21", "doublelong": "5", "dlms_integer32": "5",
    "dlms_octetstring": "9", "dlms_unsigned32": "6", "octet_string": "9",
    "double_long": "5", "double_long_unsigned": "6", "long_unsigned": "18",
    "long_unsigned_int": "18", "bit_string": "4", "integer unsigned": "17",
    "scal_unit_type": "2", "scal-unit-type": "2", "object_list_type": "1",
    "associated_partners_type": "2", "mechanism_name_structure": "2",
    "user_list_entry": "2", "asslist_type": "1",
    "application_context_name": "2", "xDLMS_context_type": "2",
    "array (user_list_entry)": "1", "certificate_identification": "2",
    "capture_object_definition": "2", "CHOICE": "2", "scripts": "1",
    "script22": "2", "PPP_authentication_type": "2",
    "quality_of_service_type": "2", "IPv6_address": "9",
    "IPv6_address_entry": "2", "key_agreement": "2",
    "send_destination_and_method_type": "2", "visible_string": "10",
    "date_time": "25", "struct": "2", "capture_Object_definition": "2",
    "array(capture_Object_definition)": "1", "key_data": "2",
    "execution_time_date": "2",
    "array(execution_time_date)": "1",
}


# ---------------------------------------------------------------------------
# OBIS standard data loaders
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
                code_reg[str(reg_code).strip()] = str(reg_id).strip()
            if parse_type and str(parse_type).strip():
                parse_reg[str(reg_code).strip()] = str(parse_type).strip()
    print(f"Loaded {len(code_reg)} register_id, {len(parse_reg)} parse_data_type mappings from DB.")
    return code_reg, parse_reg


# ---------------------------------------------------------------------------
# DLMS helpers
# ---------------------------------------------------------------------------
def resolve_data_type_int(data_type_str) -> str:
    if pd.isna(data_type_str) or str(data_type_str).strip() == "":
        return "-1"
    dt_key = str(data_type_str).split("[")[0].split("(")[0].strip()
    if dt_key.lower().startswith("structure"):
        dt_key = "structure"
    dt_key = dt_key.split("\n")[0].strip()
    return TYPE_DICT.get(dt_key, TYPE_DICT.get(dt_key.lower(), "-1"))


def format_obis(raw) -> str:
    """Normalise OBIS: replace '-' and ':' with '.'."""
    return re.sub(r"[-:]", ".", str(raw)).strip()


def obis_is_valid(obis_str: str) -> bool:
    """Check OBIS is exactly 6 dot-separated octets, each 0-255."""
    parts = obis_str.split(".")
    if len(parts) != 6:
        return False
    for p in parts:
        try:
            v = int(p)
            if v < 0 or v > 255:
                return False
        except ValueError:
            return False
    return True


def parse_scaler_unit_pair(val) -> tuple[int, int]:
    """Parse {scalar, unit} from a cell value like '{-2,33}' or '{0,7}'."""
    if pd.isna(val) or not isinstance(val, str):
        return 0, 255
    m = re.search(r"\{([^}]+)\}", val)
    if not m:
        return 0, 255
    parts = m.group(1).split(",")
    if len(parts) < 2:
        return 0, 255
    try:
        return int(parts[0].strip()), int(parts[1].strip())
    except (ValueError, IndexError):
        return 0, 255


def scalar_unit_for_attribute(
    attr_name: str,
    register_type: int,
    obj_scalar: int,
    obj_unit: int,
) -> tuple[int, int]:
    """Apply scaler/unit to value-bearing attributes only."""
    if register_type != 0:
        return 0, 255
    name_l = str(attr_name).strip().lower()
    if name_l == "scaler_unit":
        return 0, 255
    if "value" in name_l:
        return obj_scalar, obj_unit
    return 0, 255


def determine_rw(access_cols: list[str]) -> str:
    """Determine rw from access rights across all client columns."""
    combined = " ".join(str(c) for c in access_cols).lower()
    if "action" in combined:
        return "w"
    if "set" in combined:
        return "rw"
    return "r"


def has_action(access_cols: list[str]) -> bool:
    """Check if any access column contains 'Action' (method indicator)."""
    for c in access_cols:
        if pd.notna(c) and "action" in str(c).lower():
            return True
    return False


def sql_escape(value: str) -> str:
    return str(value).replace("'", "''")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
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

    update_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print(f"Reading {INPUT_FILE} sheet '{SHEET_NAME}' ...")
    df = pd.read_excel(INPUT_FILE, sheet_name=SHEET_NAME)
    if max_rows:
        df = df.head(max_rows + 50)

    # Current object state
    class_id: int | None = None
    obj_obis: str = ""
    obj_name: str = ""
    obj_scalar: int = 0
    obj_unit: int = 255
    sn_prev: int = -1
    idx_prev: int = -1
    in_method_mode: bool = False
    register_count = 0

    def flush_register(
        file_handle,
        idx: int,
        name: str,
        data_type: str,
        access_cols: list[str],
        is_method: bool,
    ) -> None:
        nonlocal register_count
        if class_id is None:
            return

        reg_type = 1 if is_method else 0
        data_type_int = resolve_data_type_int(data_type)
        rw = determine_rw(access_cols)
        item_name = f"{obj_name}-{name}"
        reg_code = f"{class_id}_{obj_obis}_{reg_type}_{idx}"
        reg_id = code_reg.get(reg_code, reg_code)
        parse_type = parse_reg.get(reg_code, "")

        curr_scalar, curr_unit = scalar_unit_for_attribute(
            name, reg_type, obj_scalar, obj_unit
        )

        esc = sql_escape
        file_handle.write(
            f"DELETE FROM iot_sys_ptl_obis WHERE register_code = '{esc(reg_code)}' "
            f"AND ptl_type = '{esc(PTLTYPE)}';\n"
        )
        file_handle.write(
            f"INSERT INTO iot_sys_ptl_obis "
            f"(ptl_type, obis, class_id, index_id, register_type, register_id, "
            f"data_type_int, name, scalar, unit, update_time, parse_data_type, "
            f"register_code, rw, obis_name) VALUES "
            f"('{esc(PTLTYPE)}', '{esc(obj_obis)}', {class_id}, {idx}, {reg_type}, "
            f"'{esc(reg_id)}', {data_type_int}, '{esc(item_name)}', "
            f"{curr_scalar}, {curr_unit}, '{update_time}', '{esc(parse_type)}', "
            f"'{esc(reg_code)}', '{rw}', '{esc(item_name)}');\n"
        )
        register_count += 1

    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        out.write(f"--- {update_time} ---\n")
        out.write("BEGIN;\n")

        for _, row in df.iterrows():
            idx_val = row.iloc[0]  # col 1: Index
            attr_name = row.iloc[1]  # col 2: Object / Attribute Name
            attr_type = row.iloc[2]  # col 3: Attribute Type
            class_val = row.iloc[3]  # col 4: Class
            sn_val = row.iloc[5]     # col 6: SN
            obis_val = row.iloc[6]   # col 7: OBIS Code / Default Value

            # Access rights: cols 8-12
            access_cols = [
                row.iloc[7] if pd.notna(row.iloc[7]) else "",
                row.iloc[8] if pd.notna(row.iloc[8]) else "",
                row.iloc[9] if pd.notna(row.iloc[9]) else "",
                row.iloc[10] if pd.notna(row.iloc[10]) else "",
                row.iloc[11] if pd.notna(row.iloc[11]) else "",
            ]

            # Parse Index
            try:
                idx_num = int(float(idx_val))
            except (ValueError, TypeError):
                idx_num = None

            if idx_num is None:
                # Not an attribute row → could be object row
                try:
                    class_num = int(float(class_val))
                except (ValueError, TypeError):
                    # Section header or empty row — skip
                    continue
                # Object row: has numeric Class, empty Index
                raw_obis = str(obis_val).strip() if pd.notna(obis_val) else ""
                if raw_obis.startswith('"') or raw_obis.startswith("'"):
                    raw_obis = raw_obis.strip('"').strip("'")
                obis_fmt = format_obis(raw_obis)
                if not obis_is_valid(obis_fmt):
                    continue
                class_id = class_num
                obj_obis = obis_fmt
                obj_name = str(attr_name).strip() if pd.notna(attr_name) else ""
                sn_prev = -1
                idx_prev = -1
                in_method_mode = False
                obj_scalar = 0
                obj_unit = 255
            else:
                # Attribute or method row
                if class_id is None:
                    continue

                name_str = str(attr_name).strip() if pd.notna(attr_name) else ""
                type_str = str(attr_type).strip() if pd.notna(attr_type) else ""

                # Parse SN
                sn_cur = 0
                if pd.notna(sn_val):
                    try:
                        if isinstance(sn_val, str) and sn_val.strip().startswith("0x"):
                            sn_cur = int(sn_val.strip(), 16)
                        else:
                            sn_cur = int(float(sn_val))
                    except (ValueError, TypeError):
                        sn_cur = 0

                # Check if scaler_unit row → parse {scalar, unit} for the object
                if name_str.lower() == "scaler_unit" or "scal_unit" in type_str.lower():
                    if pd.notna(obis_val):
                        su, uu = parse_scaler_unit_pair(obis_val)
                        obj_scalar = su
                        obj_unit = uu
                    flush_register(out, idx_num, name_str, type_str,
                                   access_cols, False)
                    sn_prev = sn_cur
                    idx_prev = idx_num
                    continue

                # Detect method: Action column, Index restart, or SN rollback.
                # Clock-like objects often keep SN increasing across methods (0x40→0x48),
                # so Index decrease is the reliable signal for gray method rows.
                is_method = in_method_mode or has_action(access_cols) or (
                    idx_num < idx_prev and idx_prev > 0
                ) or (
                    sn_cur < sn_prev and sn_prev > 0
                )
                if is_method:
                    in_method_mode = True
                sn_prev = sn_cur
                idx_prev = idx_num

                flush_register(out, idx_num, name_str, type_str,
                               access_cols, is_method)

        out.write("COMMIT;\n")

    print(f"Done: {register_count} registers written to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()