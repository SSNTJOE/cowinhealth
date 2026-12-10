"""Wait for a new android health_record after 401; replace provisional phone-6500 rows."""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    DEFAULT_LOG_CSV,
    DEFAULT_LOG_JSONL,
    LOG_COLUMNS,
    append_rows,
    extract_rows_from_report,
    summarize_batches,
)
from app.db import connect  # noqa: E402
from tools._persist_pc_kelvin_batches import DUMP_DIR, enrich, reports_from  # noqa: E402
from tools._persist_phone_kelvin import _device_of, _looks_phone  # noqa: E402


def strip_phone_kelvin(kelvin: int) -> int:
    csv_path = ROOT / DEFAULT_LOG_CSV
    jsonl_path = ROOT / DEFAULT_LOG_JSONL
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    kept = [
        r
        for r in rows
        if not (r.get("camera_kind") == "phone" and str(r.get("kelvin_announced")) == str(kelvin))
    ]
    removed = len(rows) - len(kept)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LOG_COLUMNS)
        w.writeheader()
        for r in kept:
            w.writerow({k: r.get(k, "") for k in LOG_COLUMNS})
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for r in kept:
            fh.write(json.dumps({k: r.get(k, "") for k in LOG_COLUMNS}, ensure_ascii=False) + "\n")
    print(f"stripped phone {kelvin}K rows removed={removed} kept={len(kept)}")
    return removed


def main() -> int:
    found = None
    device = ""
    samples_by_record: dict = {}
    polls = int(sys.argv[1]) if len(sys.argv) > 1 else 48  # default ~4 min @ 5s
    for i in range(polls):
        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT record_id, user_id, record_date, face_color, lip_color,
                           tongue_body_color, tongue_coat_color,
                           complexion_label, complexion_hex, complexion_hsv_json,
                           face_grid_json, tongue_grid_json, organ_composite_json
                    FROM health_records
                    WHERE user_id=%s AND record_id > 401
                    ORDER BY record_id DESC LIMIT 8
                    """,
                    ("user_902020",),
                )
                newer = list(cur.fetchall())
                cur.execute(
                    """
                    SELECT sample_id, record_id, device_key, modality, captured_at,
                           cct_raw, cct_used, L, a_star, b_star, class_label, delta_e
                    FROM color_calib_samples
                    WHERE record_id > 401 AND modality IN ('face','tongue')
                    ORDER BY sample_id DESC LIMIT 40
                    """
                )
                samples_by_record = {}
                for sample in cur.fetchall() or []:
                    rid = sample.get("record_id")
                    if rid is None:
                        continue
                    samples_by_record.setdefault(int(rid), []).append(sample)
                print(f"poll {i}/{polls}: newer_ids={[r['record_id'] for r in newer]}")
                for row in newer:
                    device = _device_of(row, samples_by_record)
                    if _looks_phone(device):
                        found = row
                        break
        finally:
            conn.close()
        if found is not None:
            break
        time.sleep(5)

    if found is None:
        print("NO_NEW_RECORD: keeping provisional phone 6500 from record 399")
        print("summary", json.dumps(summarize_batches(), ensure_ascii=False))
        return 0

    strip_phone_kelvin(6500)
    rid = int(found["record_id"])
    batch = f"phone-6500-record{rid}"
    conn = connect()
    try:
        with conn.cursor() as cur:
            reports, device2, lighting = reports_from(found)
            enrich(cur, reports, rid)
            rows = []
            for rep in reports:
                rows.extend(
                    extract_rows_from_report(
                        rep,
                        camera_kind="phone",
                        kelvin_announced=6500,
                        batch_id=batch,
                        source_path=f"health_records:{rid}",
                        device_key=device or device2,
                        notes=f"announced 6500K phone App record_id={rid}",
                    )
                )
            csv_path, jsonl_path, n = append_rows(rows)
            DUMP_DIR.mkdir(parents=True, exist_ok=True)
            dump = DUMP_DIR / f"{batch}.json"
            dump.write_text(
                json.dumps(
                    {
                        "record_id": rid,
                        "kelvin": 6500,
                        "camera": "phone",
                        "device_key": device or device2,
                        "face_color": found.get("face_color"),
                        "tongue_body_color": found.get("tongue_body_color"),
                        "tongue_coat_color": found.get("tongue_coat_color"),
                        "complexion_hex": found.get("complexion_hex"),
                        "reports": reports,
                        "lighting": lighting,
                    },
                    ensure_ascii=False,
                    default=str,
                ),
                encoding="utf-8",
            )
            print(f"=== phone 6500K record {rid} appended={n} ===")
            print(f"dump={dump.resolve()}")
            print(f"csv={csv_path.resolve()}")
            for r in rows:
                print(
                    f"  {r['modality']}: {r.get('judgment_label')} "
                    f"L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} hex={r.get('rgb_hex')}"
                )
    finally:
        conn.close()
    print("summary", json.dumps(summarize_batches(), ensure_ascii=False))
    from app.color_temp_capture import fit_micro_adjustments  # noqa: E402

    coeffs = fit_micro_adjustments(write=True)
    print("refit", json.dumps(coeffs.get("phone_to_pc_modality_offset", {}), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
