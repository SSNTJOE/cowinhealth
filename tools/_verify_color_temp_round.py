"""Log one verify round (camera + kelvin) from newest matching health_record.

Compares raw / micro-adjusted Lab to baseline + PC-4200 reference.
Does NOT write new coefficients.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    DEFAULT_VERIFY_CSV,
    DEFAULT_VERIFY_JSONL,
    append_rows,
    compare_verify_rows,
    ensure_log_files,
    extract_rows_from_report,
)
from app.db import connect  # noqa: E402
from tools._persist_pc_kelvin_batches import DUMP_DIR, enrich, reports_from  # noqa: E402
from tools._persist_phone_kelvin import _device_of, _looks_phone  # noqa: E402


def _looks_pc(device_key: str) -> bool:
    lower = (device_key or "").lower()
    return lower.startswith("chrome:") or "windows" in lower or lower == "pc"


def find_record(camera: str, after_id: int, polls: int, sleep_s: float) -> tuple[dict | None, str]:
    found = None
    device = ""
    for i in range(max(1, polls)):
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
                    LIMIT 12
                    """,
                    ("user_902020", after_id),
                )
                newer = list(cur.fetchall())
                cur.execute(
                    """
                    SELECT sample_id, record_id, device_key, modality, captured_at,
                           cct_raw, cct_used, L, a_star, b_star, class_label, delta_e
                    FROM color_calib_samples
                    WHERE record_id > %s AND modality IN ('face','tongue')
                    ORDER BY sample_id DESC LIMIT 60
                    """,
                    (after_id,),
                )
                samples_by_record: dict[int, list] = {}
                for sample in cur.fetchall() or []:
                    rid = sample.get("record_id")
                    if rid is None:
                        continue
                    samples_by_record.setdefault(int(rid), []).append(sample)
                print(f"poll {i}: newer_ids={[r['record_id'] for r in newer]}")
                for row in newer:
                    device = _device_of(row, samples_by_record)
                    if camera == "phone" and _looks_phone(device):
                        found = row
                        break
                    if camera == "pc" and (_looks_pc(device) or not _looks_phone(device)):
                        # Prefer chrome:windows; allow empty device if not android.
                        if _looks_phone(device):
                            continue
                        found = row
                        break
        finally:
            conn.close()
        if found is not None:
            break
        if polls > 1:
            time.sleep(sleep_s)
    return found, device


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera", choices=("pc", "phone"), required=True)
    parser.add_argument("--kelvin", type=int, required=True, choices=(6500, 4200, 2700))
    parser.add_argument("--after-id", type=int, default=0, help="Only accept record_id > this")
    parser.add_argument("--polls", type=int, default=1)
    parser.add_argument("--sleep", type=float, default=5.0)
    parser.add_argument("--notes", type=str, default="")
    args = parser.parse_args()

    ensure_log_files(DEFAULT_VERIFY_CSV, DEFAULT_VERIFY_JSONL)

    # Default after_id = current max so we pick a fresh verify shot.
    after_id = args.after_id
    if after_id <= 0:
        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT MAX(record_id) AS m FROM health_records")
                after_id = int((cur.fetchone() or {}).get("m") or 0)
        finally:
            conn.close()
        # If polls==1, allow current max (already shot); else wait for newer.
        if args.polls <= 1:
            after_id = max(0, after_id - 1)

    found, device = find_record(args.camera, after_id, args.polls, args.sleep)
    if found is None:
        print(json.dumps({"status": "no_record", "after_id": after_id, "camera": args.camera}, ensure_ascii=False))
        return 2

    rid = int(found["record_id"])
    batch = f"verify-{args.camera}-{args.kelvin}-record{rid}"
    notes = args.notes or f"verify round announced {args.camera} {args.kelvin}K record_id={rid}"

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
                        camera_kind=args.camera,
                        kelvin_announced=args.kelvin,
                        batch_id=batch,
                        source_path=f"health_records:{rid}",
                        device_key=device or device2,
                        notes=notes,
                    )
                )
            csv_path, jsonl_path, n = append_rows(
                rows, csv_path=DEFAULT_VERIFY_CSV, jsonl_path=DEFAULT_VERIFY_JSONL
            )
            DUMP_DIR.mkdir(parents=True, exist_ok=True)
            compare = compare_verify_rows(
                rows,
                camera_kind=args.camera,
                kelvin=args.kelvin,
                device_key=device or device2,
            )
            dump = DUMP_DIR / f"{batch}.json"
            payload = {
                "status": "ok",
                "record_id": rid,
                "camera": args.camera,
                "kelvin": args.kelvin,
                "device_key": device or device2,
                "batch_id": batch,
                "appended": n,
                "face_color": found.get("face_color"),
                "tongue_body_color": found.get("tongue_body_color"),
                "tongue_coat_color": found.get("tongue_coat_color"),
                "complexion_hex": found.get("complexion_hex"),
                "lighting": lighting,
                "compare": compare,
                "csv": str(csv_path.resolve()),
                "jsonl": str(jsonl_path.resolve()),
            }
            dump.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
            print(f"dump={dump.resolve()}")
            for c in compare.get("comparisons") or []:
                adj = c.get("vs_reference_adjusted") or {}
                base = c.get("vs_baseline_raw") or {}
                print(
                    f"  {c.get('modality')}: {c.get('judgment_label')} "
                    f"raw={c.get('raw_lab')} adj={c.get('adjusted_lab')} "
                    f"vs_base_dE={base.get('delta_e')} vs_ref_adj_dE={adj.get('delta_e')} "
                    f"confounded={c.get('confounded')} hint={c.get('refit_hint')}"
                )
            print("NOTE:", compare.get("note"))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
