"""Latest same-day modality rows for cowin.parts."""
from __future__ import annotations

import json
from datetime import datetime

from app.db import connect
from app.main import _is_same_local_day, _merge_same_day_modality_context


def main() -> None:
    print("now", datetime.now())
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT record_id, record_date,
                       LEFT(COALESCE(face_color,''),30) fc,
                       LEFT(COALESCE(tongue_body_color,''),40) tb,
                       CASE WHEN face_grid_json IS NULL OR face_grid_json='' THEN 0 ELSE 1 END fg,
                       CASE WHEN tongue_grid_json IS NULL OR tongue_grid_json='' THEN 0 ELSE 1 END tg,
                       organ_composite_json
                FROM health_records
                WHERE user_id = %s
                ORDER BY record_date DESC, record_id DESC
                LIMIT 12
                """,
                ("user_902020",),
            )
            rows = list(cur.fetchall())
            for r in rows:
                oh = {}
                if r.get("organ_composite_json"):
                    try:
                        oh = json.loads(r["organ_composite_json"])
                    except json.JSONDecodeError:
                        oh = {}
                dm = oh.get("day_modalities") or {}
                su = oh.get("stool_urine") or {}
                print(
                    "RID",
                    r["record_id"],
                    r["record_date"],
                    "same_day",
                    _is_same_local_day(r["record_date"]),
                    "fc",
                    r["fc"],
                    "tb",
                    r["tb"],
                    "fg",
                    r["fg"],
                    "tg",
                    r["tg"],
                )
                print("  dm", list(dm.keys()) if isinstance(dm, dict) else dm)
                print(
                    "  su",
                    list(su.keys()) if isinstance(su, dict) else su,
                    "stool?",
                    isinstance(su.get("stool"), dict) if isinstance(su, dict) else False,
                    "urine?",
                    isinstance(su.get("urine"), dict) if isinstance(su, dict) else False,
                )
                for k in ("stool", "urine", "tongue", "face"):
                    block = dm.get(k) if isinstance(dm, dict) else None
                    if isinstance(block, dict):
                        print("   ", k, "label=", str(block.get("color_label"))[:70])
            merged = _merge_same_day_modality_context(rows)
            print("--- merged same-day ---")
            print("dm", list((merged.get("day_modalities") or {}).keys()))
            print("su", list((merged.get("stool_urine") or {}).keys()))
            print("tongue_grid?", merged.get("tongue_grid") is not None)
            print("region", {k: (v[:40] if isinstance(v, str) else v) for k, v in (merged.get("region_colors") or {}).items()})
    finally:
        conn.close()


if __name__ == "__main__":
    main()
