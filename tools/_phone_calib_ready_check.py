"""Confirm capture log ready for phone 6500/4200/2700; peek latest DB shots."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import ensure_log_files, read_log_rows, summarize_batches
from app.db import connect


def main() -> None:
    csv_path, jsonl_path = ensure_log_files()
    rows = read_log_rows()
    phone = [r for r in rows if r.get("camera_kind") == "phone"]
    pc = [r for r in rows if r.get("camera_kind") == "pc"]
    print(f"csv={csv_path.resolve()}")
    print(f"jsonl={jsonl_path.resolve()}")
    print("summary", summarize_batches())
    print(f"pc_rows={len(pc)} phone_rows={len(phone)}")
    print("ready_commands:")
    print("  python scripts/color_temp_capture_log.py from-db --camera phone --kelvin 6500")
    print("  python scripts/color_temp_capture_log.py from-db --camera phone --kelvin 4200")
    print("  python scripts/color_temp_capture_log.py from-db --camera phone --kelvin 2700")

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT record_id, record_date, complexion_hex, face_color,
                       tongue_body_color, tongue_coat_color
                FROM health_records
                WHERE user_id=%s
                ORDER BY record_id DESC
                LIMIT 6
                """,
                ("user_902020",),
            )
            print("latest_records:")
            for r in cur.fetchall():
                print(dict(r))
            cur.execute(
                """
                SELECT sample_id, record_id, device_key, modality, captured_at, cct_raw, cct_used
                FROM color_calib_samples
                ORDER BY sample_id DESC
                LIMIT 8
                """
            )
            print("latest_samples:")
            for r in cur.fetchall():
                print(dict(r))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
