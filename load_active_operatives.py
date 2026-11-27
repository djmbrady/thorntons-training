import os
import re
from datetime import date, datetime
from typing import Optional
import openpyxl
import psycopg2
from psycopg2.extras import execute_values

DATABASE_URL = os.environ.get("DATABASE_URL")
EXCEL_PATH = "Copy of Training_Matrix_Modernised - JOANNE VERSION.xlsx"
SHEET_NAME = "SUBCONTRACTORS"

# Columns A=UID (1), B=Status (2), C=Company (3), D=Name (4); matrix starts at Column E (5)
MATRIX_START_COL = 5


def col_to_excel_letter(col_idx: int) -> str:
    letters = []
    while col_idx > 0:
        col_idx, rem = divmod(col_idx - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def clean_str(val) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, float) and val.is_integer():
        return str(int(val)).strip()
    s = str(val).strip()
    return s if s != "" else None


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


def classify_matrix_cell(val) -> Optional[tuple]:
    raw = clean_str(val)
    if raw is None or raw in {"-", "N/A"}:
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


def detect_header_row(ws) -> int:
    for r in range(1, min(15, ws.max_row + 1)):
        a_val = (clean_str(ws.cell(row=r, column=1).value) or "").lower()
        c_val = (clean_str(ws.cell(row=r, column=3).value) or "").lower()
        d_val = (clean_str(ws.cell(row=r, column=4).value) or "").lower()
        if a_val == "uid" or ("company" in c_val and "name" in d_val):
            return r
    return 4


def load_subcontractor_workbook(excel_path: str):
    wb = openpyxl.load_workbook(excel_path, data_only=True)
    if SHEET_NAME not in wb.sheetnames:
        raise ValueError(f"Sheet '{SHEET_NAME}' not found. Available: {wb.sheetnames}")

    ws = wb[SHEET_NAME]
    header_row = detect_header_row(ws)
    data_start_row = header_row + 1

    courses = []
    seen_names = set()
    for col_idx in range(MATRIX_START_COL, ws.max_column + 1):
        raw_course = clean_str(ws.cell(row=header_row, column=col_idx).value)
        if not raw_course:
            continue
        course_name = raw_course
        if course_name in seen_names:
            course_name = f"{raw_course} ({col_to_excel_letter(col_idx)})"
        seen_names.add(course_name)

        courses.append({
            "column_index": col_idx,
            "excel_col": col_to_excel_letter(col_idx),
            "course_name": course_name,
            "renewal_cycle_text": None,
        })

    subs_by_uid = {}
    records_by_key = {}

    for r in range(data_start_row, ws.max_row + 1):
        uid = clean_str(ws.cell(row=r, column=1).value)
        if not uid:
            continue

        status = clean_str(ws.cell(row=r, column=2).value)
        company_name = clean_str(ws.cell(row=r, column=3).value)
        full_name = clean_str(ws.cell(row=r, column=4).value)

        subs_by_uid[uid] = (
            uid,
            status,
            company_name,
            full_name,
        )

        for c in courses:
            cell_val = ws.cell(row=r, column=c["column_index"]).value
            classified = classify_matrix_cell(cell_val)
            if classified is None:
                continue
            entry_kind, expiry_date, raw_value = classified
            records_by_key[(uid, c["course_name"])] = (
                uid,
                c["course_name"],
                entry_kind,
                expiry_date,
                raw_value,
            )

    sub_rows = list(subs_by_uid.values())
    training_rows = list(records_by_key.values())
    return courses, sub_rows, training_rows


def sync_subcontractors_to_neon(database_url: str, courses, sub_rows, training_rows):
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set.")

    conn = psycopg2.connect(database_url)
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE subcontractor_courses SET is_active = FALSE;")

                course_tuples = [
                    (c["column_index"], c["excel_col"], c["course_name"], c["renewal_cycle_text"])
                    for c in courses
                ]

                # Remove any stale rows holding a target course_name on a different column_index
                if courses:
                    stale_pairs = [
                        (c["course_name"], c["column_index"])
                        for c in courses
                    ]
                    cur.executemany(
                        """
                        DELETE FROM subcontractor_courses
                        WHERE course_name = %s AND column_index <> %s
                        """,
                        stale_pairs,
                    )

                execute_values(
                    cur,
                    """
                    INSERT INTO subcontractor_courses (column_index, excel_col, course_name, renewal_cycle_text)
                    VALUES %s
                    ON CONFLICT (column_index) DO UPDATE SET
                        excel_col = EXCLUDED.excel_col,
                        course_name = EXCLUDED.course_name,
                        renewal_cycle_text = COALESCE(EXCLUDED.renewal_cycle_text, subcontractor_courses.renewal_cycle_text),
                        is_active = TRUE
                    """,
                    course_tuples,
                )

                execute_values(
                    cur,
                    """
                    INSERT INTO subcontractors (uid, status, company_name, full_name)
                    VALUES %s
                    ON CONFLICT (uid) DO UPDATE SET
                        status = EXCLUDED.status,
                        company_name = EXCLUDED.company_name,
                        full_name = EXCLUDED.full_name,
                        updated_at = NOW()
                    """,
                    sub_rows,
                )

                cur.execute("SELECT id, course_name FROM subcontractor_courses")
                course_id_by_name = {name: cid for cid, name in cur.fetchall()}

                record_tuples = []
                for uid, course_name, entry_kind, expiry_date, raw_value in training_rows:
                    cid = course_id_by_name.get(course_name)
                    if cid is not None:
                        record_tuples.append((uid, cid, entry_kind, expiry_date, raw_value))

                execute_values(
                    cur,
                    """
                    INSERT INTO subcontractor_training_records (
                        uid, course_id, entry_kind, expiry_date, raw_value
                    )
                    VALUES %s
                    ON CONFLICT (uid, course_id) DO UPDATE SET
                        entry_kind = EXCLUDED.entry_kind,
                        expiry_date = EXCLUDED.expiry_date,
                        raw_value = EXCLUDED.raw_value,
                        updated_at = NOW()
                    """,
                    record_tuples,
                )

        print(
            f"Loaded {len(courses)} subcontractor courses, {len(sub_rows)} subcontractors, "
            f"and {len(record_tuples)} subcontractor training records into Neon."
        )
    finally:
        conn.close()


if __name__ == "__main__":
    courses_data, subs_data, recs_data = load_subcontractor_workbook(EXCEL_PATH)
    sync_subcontractors_to_neon(DATABASE_URL, courses_data, subs_data, recs_data)