"""Inspect day_modalities chain for cowin.parts records 646-648."""
from __future__ import annotations

import json

from app.db import connect


def main() -> None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            for rid in (646, 647, 648):
                cur.execute(
                    """
                    SELECT record_id, record_date, face_color, lip_color,
                           tongue_body_color, tongue_coat_color,
                           CASE WHEN face_grid_json IS NULL OR face_grid_json='' THEN 0 ELSE LENGTH(face_grid_json) END fg,
                           CASE WHEN tongue_grid_json IS NULL OR tongue_grid_json='' THEN 0 ELSE LENGTH(tongue_grid_json) END tg,
                           organ_composite_json
                    FROM health_records WHERE record_id=%s
                    """,
                    (rid,),
                )
                r = cur.fetchone()
                oh = json.loads(r["organ_composite_json"]) if r.get("organ_composite_json") else {}
                dm = oh.get("day_modalities") or {}
                su = oh.get("stool_urine") or {}
                sk = oh.get("source_keys") or []
                print("=" * 60)
                print(
                    "RID",
                    r["record_id"],
                    r["record_date"],
                    "fg_len",
                    r["fg"],
                    "tg_len",
                    r["tg"],
                )
                print(" face_color", (r.get("face_color") or "")[:50])
                print(" tongue_body", (r.get("tongue_body_color") or "")[:50])
                print(" tongue_coat", (r.get("tongue_coat_color") or "")[:50])
                print(" source_keys", sk)
                print(" dm keys", list(dm.keys()) if isinstance(dm, dict) else dm)
                if isinstance(dm, dict):
                    for k, v in dm.items():
                        if isinstance(v, dict):
                            print(
                                f"  dm.{k}.color_label=",
                                str(v.get("color_label"))[:90],
                                " note?",
                                isinstance(v.get("note"), dict),
                                " findings",
                                len(v.get("findings") or []),
                            )
                print(
                    " stool_urine keys",
                    list(su.keys()) if isinstance(su, dict) else su,
                )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
