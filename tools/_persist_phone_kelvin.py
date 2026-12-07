"""Persist one announced phone kelvin row from newest android-tagged health_records."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    append_rows,
    ensure_log_files,
    extract_rows_from_report,
    read_log_rows,
    summarize_batches,
)
from app.db import connect  # noqa: E402
from tools._persist_pc_kelvin_batches import DUMP_DIR, enrich, reports_from  # noqa: E402


def _loads(raw):
    if not raw:
        return None
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


def _device_of(row: dict, samples_by_record: dict[int, list[dict]]) -> str:
    organ = _loads(row.get("organ_composite_json")) or {}
    lighting = organ.get("lighting") if isinstance(organ, dict) else {}
    key = ""
    if isinstance(organ, dict):
        key = str(organ.get("device_key") or (lighting or {}).get("device_key") or "")
    if not key:
        for sample in samples_by_record.get(int(row.get("record_id") or 0), []):
            if sample.get("device_key"):
                return str(sample.get("device_key"))
    return key


def _looks_phone(device_key: str) -> bool:
    lower = (device_key or "").lower()
    return lower.startswith("android:") or "android" in lower


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kelvin", type=int, required=True)
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()

    ensure_log_files()
    existing = read_log_rows()
    have = {
        (r.get("camera_kind"), str(r.get("kelvin_announced")), r.get("modality"))
        for r in existing
    }
    already = [r for r in existing if r.get("camera_kind") == "phone" and str(r.get("kelvin_announced")) == str(args.kelvin)]
    if already:
        print(f"phone {args.kelvin}K already logged ({len(already)} rows)")
        for r in already:
            print(
                f"  {r.get('modality')}: {r.get('judgment_label')} "
                f"L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} hex={r.get('rgb_hex')}"
            )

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
                WHERE user_id=%s
                ORDER BY record_id DESC
                LIMIT %s
                """,
                ("user_902020", args.limit),
            )
            records = list(cur.fetchall())
            cur.execute(
                """
                SELECT sample_id, record_id, device_key, modality, captured_at,
                       cct_raw, cct_used, L, a_star, b_star, class_label, delta_e
                FROM color_calib_samples
                WHERE modality IN ('face','tongue')
                ORDER BY sample_id DESC
                LIMIT 80
                """
            )
            samples_by_record: dict[int, list[dict]] = {}
            for sample in cur.fetchall() or []:
                rid = sample.get("record_id")
                if rid is None:
                    continue
                samples_by_record.setdefault(int(rid), []).append(sample)

            # Skip records already used for another phone kelvin in the comparison log.
            used_record_ids = set()
            for r in existing:
                if r.get("camera_kind") != "phone":
                    continue
                src = str(r.get("source_path") or "")
                if src.startswith("health_records:"):
                    try:
                        used_record_ids.add(int(src.split(":", 1)[1]))
                    except ValueError:
                        pass

            phone_candidates = []
            for row in records:
                if not (
                    row.get("face_grid_json")
                    or row.get("tongue_grid_json")
                    or row.get("face_color")
                    or row.get("tongue_body_color")
                ):
                    continue
                device = _device_of(row, samples_by_record)
                phone_candidates.append((row, device, _looks_phone(device)))
                print(
                    f"candidate record={row['record_id']} date={row['record_date']} "
                    f"device={device!r} phone={_looks_phone(device)} hex={row.get('complexion_hex')} "
                    f"used={int(row['record_id']) in used_record_ids}"
                )

            chosen = None
            device_key = ""
            for row, device, is_phone in phone_candidates:
                if not is_phone:
                    continue
                rid = int(row["record_id"])
                if rid in used_record_ids:
                    print(f"skip already-logged phone record {rid}")
                    continue
                chosen = row
                device_key = device
                break
            if chosen is None:
                print("ERROR: no unused android/phone device_key record found yet", file=sys.stderr)
                # Show newest sample device keys for debugging
                flat = [s for samples in samples_by_record.values() for s in samples]
                flat.sort(key=lambda s: int(s.get("sample_id") or 0), reverse=True)
                for s in flat[:12]:
                    print(
                        f"  sample {s.get('sample_id')} rec={s.get('record_id')} "
                        f"device={s.get('device_key')} mod={s.get('modality')} cct_raw={s.get('cct_raw')}",
                        file=sys.stderr,
                    )
                return 2

            if already:
                print(f"using existing phone {args.kelvin}K rows; newest phone record={chosen['record_id']}")
                print("summary", json.dumps(summarize_batches(), ensure_ascii=False))
                return 0

            rid = int(chosen["record_id"])
            batch = f"phone-{args.kelvin}-record{rid}"
            reports, device, lighting = reports_from(chosen)
            if not device_key:
                device_key = device
            enrich(cur, reports, rid)
            rows = []
            for rep in reports:
                rows.extend(
                    extract_rows_from_report(
                        rep,
                        camera_kind="phone",
                        kelvin_announced=args.kelvin,
                        batch_id=batch,
                        source_path=f"health_records:{rid}",
                        device_key=device_key,
                        notes=f"announced {args.kelvin}K phone App record_id={rid}",
                    )
                )
            filtered = []
            for r in rows:
                key = (r["camera_kind"], str(r["kelvin_announced"]), r["modality"])
                if key in have:
                    print("skip existing", key)
                    continue
                filtered.append(r)
                have.add(key)
            csv_path, jsonl_path, n = append_rows(filtered)
            DUMP_DIR.mkdir(parents=True, exist_ok=True)
            dump = DUMP_DIR / f"{batch}.json"
            dump.write_text(
                json.dumps(
                    {
                        "record_id": rid,
                        "kelvin": args.kelvin,
                        "camera": "phone",
                        "device_key": device_key,
                        "face_color": chosen.get("face_color"),
                        "tongue_body_color": chosen.get("tongue_body_color"),
                        "tongue_coat_color": chosen.get("tongue_coat_color"),
                        "complexion_hex": chosen.get("complexion_hex"),
                        "reports": reports,
                        "lighting": lighting,
                    },
                    ensure_ascii=False,
                    default=str,
                ),
                encoding="utf-8",
            )
            print(f"=== phone {args.kelvin}K record {rid} appended={n} ===")
            print(f"device_key={device_key}")
            print(f"dump={dump.resolve()}")
            print(f"csv={csv_path.resolve()}")
            print(f"jsonl={jsonl_path.resolve()}")
            for r in filtered or rows:
                print(
                    f"  {r['modality']}: {r.get('judgment_label')} bias={r.get('judgment_bias')} "
                    f"L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} hex={r.get('rgb_hex')} "
                    f"cct_est={r.get('cct_estimated')} cct_raw={r.get('cct_raw')}"
                )
    finally:
        conn.close()

    summary = summarize_batches()
    print("summary", json.dumps(summary, ensure_ascii=False))
    phone_ks = set((summary.get("cameras") or {}).get("phone") or [])
    for need in (6500, 4200, 2700):
        status = "OK" if need in phone_ks else "MISSING"
        print(f"phone {need}K: {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
