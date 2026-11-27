from datetime import date, datetime
import os
import re
from typing import Optional
from dotenv import load_dotenv
from openpyxl import load_workbook
import psycopg2

load_dotenv(".env.local")
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
XLSX_PATH = os.getenv("TRAINING_XLSX_PATH", "Copy of Training_Matrix_Modernised - JOANNE VERSION.xlsx")


def parse_date_val(val) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val

    s = str(val).strip()
    if not s or s.upper() in {"-", "N/A", "REQUIRED", "COMPLETED", "DONE"}:
        return None
    if re.fullmatch(r"\d{4}", s):
        return None

    formats = (
        "%d-%b-%y",
        "%d-%b-%Y",
        "%d/%m/%Y",
        "%d/%m/%y",
        "%d.%m.%Y",
        "%d.%m.%y",
        "%Y-%m-%d",
        "%b %d, %Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def classify_input_value(val) -> Optional[tuple[str, Optional[date], str]]:
    if val is None:
        return None
    raw = str(val).strip()
    if not raw or raw == "-":
        return None
    upper = raw.upper()
    if upper == "REQUIRED":
        return ("REQUIRED", None, raw)
    if upper in {"COMPLETED", "DONE"}:
        return ("COMPLETED", None, raw)
    parsed = parse_date_val(val)
    if parsed is not None:
        return ("EXPIRY_DATE", parsed, raw)
    return ("NOTE", None, raw)


def find_sheet_and_header(wb):
    sheet_name = next((name for name in wb.sheetnames if "LEAVER" in name.upper()), None)
    if not sheet_name:
        raise ValueError(f"Could not find a LEAVERS sheet in {wb.sheetnames}")

    ws = wb[sheet_name]
    for r_idx in range(1, min(ws.max_row + 1, 25)):
        row_vals = {
            str(ws.cell(r_idx, c_idx).value).strip(): c_idx
            for c_idx in range(1, ws.max_column + 1)
            if ws.cell(r_idx, c_idx).value is not None
        }
        if "UID" in row_vals and ("First Name" in row_vals or "Surname" in row_vals):
            return ws, r_idx, row_vals

    raise ValueError("Could not locate header row containing 'UID' on the LEAVERS sheet.")


def import_leavers_from_xlsx(xlsx_path: str):
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set.")

    wb = load_workbook(xlsx_path, data_only=True)
    ws, header_row, col_map = find_sheet_and_header(wb)

    uid_col = col_map["UID"]
    first_col = col_map.get("First Name")
    surname_col = col_map.get("Surname")
    role_col = col_map.get("Job Role")
    left_col = col_map.get("Date Left") or col_map.get("Date Left (on leaving)")

    known_meta_headers = {
        "UID", "Status", "First Name", "Surname", "Job Role",
        "Date Left", "Date Left (on leaving)", "Overall Status",
        "Expired", "Expiring Soon", "In Date", "No Record",
        "Next Expiry", "Induction Date", "Start Date", "Notes",
    }
    course_cols = {
        header.strip(): c_idx
        for header, c_idx in col_map.items()
        if header.strip() and header.strip() not in known_meta_headers
    }

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, course_name FROM training_courses")
            course_id_by_name = {
                row[1].strip(): row[0] for row in cur.fetchall() if row[1]
            }

            leaver_count = 0
            record_count = 0

            for r_idx in range(header_row + 1, ws.max_row + 1):
                raw_uid = ws.cell(r_idx, uid_col).value
                if raw_uid is None:
                    continue
                uid = str(raw_uid).strip()
                if not uid:
                    continue

                first_name = str(ws.cell(r_idx, first_col).value or "").strip() if first_col else ""
                surname = str(ws.cell(r_idx, surname_col).value or "").strip() if surname_col else ""
                job_role = str(ws.cell(r_idx, role_col).value or "").strip() if role_col else ""
                raw_left = ws.cell(r_idx, left_col).value if left_col else None
                date_left = parse_date_val(raw_left)

                cur.execute("""
                    INSERT INTO operatives (uid, status, first_name, surname, job_role, date_left)
                    VALUES (%s, 'leaver', %s, %s, %s, %s)
                    ON CONFLICT (uid) DO UPDATE SET
                        status = 'leaver',
                        first_name = COALESCE(NULLIF(EXCLUDED.first_name, ''), operatives.first_name),
                        surname = COALESCE(NULLIF(EXCLUDED.surname, ''), operatives.surname),
                        job_role = COALESCE(NULLIF(EXCLUDED.job_role, ''), operatives.job_role),
                        date_left = COALESCE(EXCLUDED.date_left, operatives.date_left);
                """, (uid, first_name, surname, job_role, date_left))
                leaver_count += 1

                for course_name, c_idx in course_cols.items():
                    course_id = course_id_by_name.get(course_name)
                    if not course_id:
                        continue
                    classified = classify_input_value(ws.cell(r_idx, c_idx).value)
                    if not classified:
                        continue
                    entry_kind, expiry_date, clean_raw = classified

                    cur.execute("""
                        INSERT INTO operative_training_records (
                            uid, course_id, entry_kind, expiry_date, raw_value, updated_at
                        )
                        VALUES (%s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (uid, course_id) DO UPDATE SET
                            entry_kind = EXCLUDED.entry_kind,
                            expiry_date = EXCLUDED.expiry_date,
                            raw_value = EXCLUDED.raw_value,
                            updated_at = NOW();
                    """, (uid, course_id, entry_kind, expiry_date, clean_raw))
                    record_count += 1

            conn.commit()
            print(f"Imported {leaver_count} leavers and {record_count} course records from '{xlsx_path}'.")


if __name__ == "__main__":
    import_leavers_from_xlsx(XLSX_PATH)
