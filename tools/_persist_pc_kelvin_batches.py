"""One-shot: persist announced PC 6500K + 4200K rows from health_records into comparison log."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    append_rows,
    ensure_log_files,
    extract_rows_from_report,
    read_log_rows,
    summarize_batches,
)
from app.db import connect  # noqa: E402

DUMP_DIR = ROOT / "docs" / "color-temp-captures"


def _loads(raw):
    if not raw:
        return None
    if isinstance(raw, dict):
        return raw
    return json.loads(raw)


def reports_from(row: dict) -> tuple[list[dict], str, dict]:
    fg = _loads(row.get("face_grid_json"))
    tg = _loads(row.get("tongue_grid_json"))
    org = _loads(row.get("organ_composite_json")) or {}
    lighting = org.get("lighting") or {}
    device = org.get("device_key") or lighting.get("device_key") or "chrome:windows"
    per = lighting.get("per_shot") or {}
    out: list[dict] = []
    if fg:
        face_light = per.get("face") or {}
        out.append(
            {
                "shot_type": "face",
                "face_grid": fg,
                "region_colors": {"face_color": row.get("face_color")},
                "color_label": row.get("complexion_label") or row.get("face_color"),
                "dominant_color": row.get("complexion_hex"),
                "color_temperature_k": face_light.get("color_temperature_k")
                or lighting.get("color_temperature_k"),
                "cct_raw": None,
                "brightness": face_light.get("brightness") or lighting.get("brightness"),
                "brightness_raw": None,
            }
        )
    if tg:
        tongue_light = per.get("tongue") or {}
        out.append(
            {
                "shot_type": "tongue",
                "tongue_grid": tg,
                "region_colors": {
                    "tongue_body_color": row.get("tongue_body_color"),
                    "tongue_coat_color": row.get("tongue_coat_color"),
                },
                "color_temperature_k": tongue_light.get("color_temperature_k")
                or lighting.get("color_temperature_k"),
                "cct_raw": None,
                "brightness": tongue_light.get("brightness") or lighting.get("brightness"),
                "brightness_raw": None,
            }
        )
    return out, str(device), lighting


def enrich(cur, reports: list[dict], rid: int) -> None:
    cur.execute(
        """
        SELECT modality, cct_raw, cct_used, L, a_star, b_star
        FROM color_calib_samples WHERE record_id=%s
        """,
        (rid,),
    )
    by = {s["modality"]: s for s in cur.fetchall()}
    for rep in reports:
        sample = by.get(rep["shot_type"])
        if not sample:
            continue
        if rep.get("cct_raw") is None:
            rep["cct_raw"] = sample.get("cct_raw")
        if rep.get("color_temperature_k") is None:
            rep["color_temperature_k"] = sample.get("cct_used")


def main() -> None:
    ensure_log_files()
    existing = read_log_rows()
    have = {
        (r.get("camera_kind"), str(r.get("kelvin_announced")), r.get("modality"))
        for r in existing
    }
    print("existing", sorted(have))
    DUMP_DIR.mkdir(parents=True, exist_ok=True)

    pairs = [
        (386, 6500, "pc-6500-record386"),
        (390, 4200, "pc-4200-record390"),
    ]
    conn = connect()
    try:
        with conn.cursor() as cur:
            for rid, kelvin, batch in pairs:
                cur.execute(
                    """
                    SELECT record_id, record_date, face_color, tongue_body_color,
                           tongue_coat_color, complexion_label, complexion_hex,
                           face_grid_json, tongue_grid_json, organ_composite_json
                    FROM health_records WHERE record_id=%s
                    """,
                    (rid,),
                )
                row = cur.fetchone()
                if not row:
                    print(f"missing record {rid}")
                    continue
                reports, device, lighting = reports_from(row)
                enrich(cur, reports, rid)
                rows = []
                for rep in reports:
                    rows.extend(
                        extract_rows_from_report(
                            rep,
                            camera_kind="pc",
                            kelvin_announced=kelvin,
                            batch_id=batch,
                            source_path=f"health_records:{rid}",
                            device_key=device,
                            notes=f"announced {kelvin}K PC baseline record_id={rid}",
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
                dump = DUMP_DIR / f"{batch}.json"
                dump.write_text(
                    json.dumps(
                        {
                            "record_id": rid,
                            "kelvin": kelvin,
                            "camera": "pc",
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
                print(f"=== {kelvin}K record {rid} appended={n} ===")
                print(f"dump={dump.resolve()}")
                print(f"csv={csv_path.resolve()}")
                print(f"jsonl={jsonl_path.resolve()}")
                for r in filtered or rows:
                    print(
                        f"  {r['modality']}: {r.get('judgment_label')} "
                        f"bias={r.get('judgment_bias')} "
                        f"L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} "
                        f"hex={r.get('rgb_hex')} coat_ratio={r.get('coating_ratio')} "
                        f"cct_est={r.get('cct_estimated')} cct_raw={r.get('cct_raw')}"
                    )
    finally:
        conn.close()
    print("summary", json.dumps(summarize_batches(), ensure_ascii=False))


if __name__ == "__main__":
    main()
