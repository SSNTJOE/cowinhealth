"""Remove phone-4200 rows that reused record 401 (2700), then wait briefly for a newer android record."""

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


def rewrite_without_bad_4200() -> None:
    csv_path = ROOT / DEFAULT_LOG_CSV
    jsonl_path = ROOT / DEFAULT_LOG_JSONL
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    kept = []
    removed = 0
    for row in rows:
        if (
            row.get("camera_kind") == "phone"
            and str(row.get("kelvin_announced")) == "4200"
            and "401" in str(row.get("source_path") or "")
        ):
            removed += 1
            continue
        kept.append(row)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=LOG_COLUMNS)
        writer.writeheader()
        for row in kept:
            writer.writerow({k: row.get(k, "") for k in LOG_COLUMNS})
    # rebuild jsonl from kept
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for row in kept:
            fh.write(json.dumps({k: row.get(k, "") for k in LOG_COLUMNS}, ensure_ascii=False) + "\n")
    bad_dump = DUMP_DIR / "phone-4200-record401.json"
    if bad_dump.exists():
        bad_dump.unlink()
        print(f"removed dump {bad_dump}")
    print(f"removed {removed} bad phone-4200 rows tied to record 401; kept={len(kept)}")


def latest_phone_record(min_id: int = 401):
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
                WHERE user_id=%s AND record_id > %s
                ORDER BY record_id DESC
                LIMIT 10
                """,
                ("user_902020", min_id),
            )
            records = list(cur.fetchall())
            cur.execute(
                """
                SELECT sample_id, record_id, device_key, modality, captured_at,
                       cct_raw, cct_used, L, a_star, b_star, class_label, delta_e
                FROM color_calib_samples
                WHERE record_id > %s AND modality IN ('face','tongue')
                ORDER BY sample_id DESC
                LIMIT 40
                """,
                (min_id,),
            )
            samples_by_record: dict[int, list[dict]] = {}
            for sample in cur.fetchall() or []:
                rid = sample.get("record_id")
                if rid is None:
                    continue
                samples_by_record.setdefault(int(rid), []).append(sample)
            for row in records:
                device = _device_of(row, samples_by_record)
                if _looks_phone(device):
                    return row, device, samples_by_record, cur
            return None, "", samples_by_record, cur
    finally:
        # keep connection closed outside; we need cur only inside
        pass


def persist_4200_from(row, device_key: str, samples_by_record) -> None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            rid = int(row["record_id"])
            batch = f"phone-4200-record{rid}"
            reports, device, lighting = reports_from(row)
            enrich(cur, reports, rid)
            rows = []
            for rep in reports:
                rows.extend(
                    extract_rows_from_report(
                        rep,
                        camera_kind="phone",
                        kelvin_announced=4200,
                        batch_id=batch,
                        source_path=f"health_records:{rid}",
                        device_key=device_key or device,
                        notes=f"announced 4200K phone App record_id={rid}",
                    )
                )
            csv_path, jsonl_path, n = append_rows(rows)
            DUMP_DIR.mkdir(parents=True, exist_ok=True)
            dump = DUMP_DIR / f"{batch}.json"
            dump.write_text(
                json.dumps(
                    {
                        "record_id": rid,
                        "kelvin": 4200,
                        "camera": "phone",
                        "device_key": device_key or device,
                        "face_color": row.get("face_color"),
                        "tongue_body_color": row.get("tongue_body_color"),
                        "tongue_coat_color": row.get("tongue_coat_color"),
                        "complexion_hex": row.get("complexion_hex"),
                        "reports": reports,
                        "lighting": lighting,
                    },
                    ensure_ascii=False,
                    default=str,
                ),
                encoding="utf-8",
            )
            print(f"=== phone 4200K record {rid} appended={n} ===")
            print(f"device_key={device_key or device}")
            print(f"dump={dump.resolve()}")
            print(f"csv={csv_path.resolve()}")
            print(f"jsonl={jsonl_path.resolve()}")
            for r in rows:
                print(
                    f"  {r['modality']}: {r.get('judgment_label')} bias={r.get('judgment_bias')} "
                    f"L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} hex={r.get('rgb_hex')} "
                    f"cct_est={r.get('cct_estimated')} cct_raw={r.get('cct_raw')}"
                )
    finally:
        conn.close()


def main() -> int:
    rewrite_without_bad_4200()
    # Wait up to ~45s for a record newer than 401 (2700).
    for i in range(6):
        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT record_id, record_date, complexion_hex
                    FROM health_records WHERE user_id=%s ORDER BY record_id DESC LIMIT 5
                    """,
                    ("user_902020",),
                )
                latest = list(cur.fetchall())
                print(f"poll {i}: latest={[ (r['record_id'], str(r['record_date']), r['complexion_hex']) for r in latest ]}")
                cur.execute(
                    """
                    SELECT record_id, user_id, record_date, face_color, lip_color,
                           tongue_body_color, tongue_coat_color,
                           complexion_label, complexion_hex, complexion_hsv_json,
                           face_grid_json, tongue_grid_json, organ_composite_json
                    FROM health_records
                    WHERE user_id=%s AND record_id > 401
                    ORDER BY record_id DESC LIMIT 5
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
                samples_by_record: dict[int, list[dict]] = {}
                for sample in cur.fetchall() or []:
                    rid = sample.get("record_id")
                    if rid is None:
                        continue
                    samples_by_record.setdefault(int(rid), []).append(sample)
                for row in newer:
                    device = _device_of(row, samples_by_record)
                    if _looks_phone(device):
                        print(f"found newer phone record {row['record_id']} device={device}")
                        # persist outside this cursor/connection
                        chosen = row
                        break
                else:
                    chosen = None
                    device = ""
        finally:
            conn.close()
        if chosen is not None:
            persist_4200_from(chosen, device, samples_by_record)
            print("summary", json.dumps(summarize_batches(), ensure_ascii=False))
            return 0
        time.sleep(8)
    print("NO_NEW_PHONE_RECORD_AFTER_401")
    print("summary", json.dumps(summarize_batches(), ensure_ascii=False))
    phone_ks = set((summarize_batches().get("cameras") or {}).get("phone") or [])
    for need in (6500, 4200, 2700):
        print(f"phone {need}K: {'OK' if need in phone_ks else 'MISSING'}")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
