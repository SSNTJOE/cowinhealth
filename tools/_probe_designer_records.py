"""Probe cowin.parts / ssnt.joe recent modality records."""
from __future__ import annotations

import json

from app.db import connect


def main() -> None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT user_id, email FROM users WHERE email LIKE %s OR email LIKE %s LIMIT 10",
                ("%cowin%", "%ssnt%"),
            )
            users = cur.fetchall()
            print("users", users)
            for u in users:
                uid = u["user_id"]
                cur.execute(
                    """
                    SELECT record_id, record_date,
                      LEFT(COALESCE(tongue_body_color,''),60) tb,
                      LEFT(COALESCE(tongue_coat_color,''),60) tc,
                      LEFT(COALESCE(face_color,''),40) fc,
                      CASE WHEN organ_composite_json IS NULL OR organ_composite_json='' THEN 0 ELSE 1 END oh
                    FROM health_records WHERE user_id=%s
                    ORDER BY record_date DESC LIMIT 6
                    """,
                    (uid,),
                )
                print("---", u["email"], uid)
                for r in cur.fetchall():
                    print(dict(r))
                cur.execute(
                    """
                    SELECT organ_composite_json FROM health_records
                    WHERE user_id=%s ORDER BY record_date DESC LIMIT 1
                    """,
                    (uid,),
                )
                row = cur.fetchone()
                if not row or not row.get("organ_composite_json"):
                    print("no organ_composite")
                    continue
                oh = json.loads(row["organ_composite_json"])
                dm = oh.get("day_modalities") or {}
                print("dm keys", list(dm.keys()))
                for k in ("face", "tongue", "stool", "urine"):
                    block = dm.get(k)
                    if isinstance(block, dict):
                        print(
                            k,
                            "label=",
                            str(block.get("color_label"))[:80],
                            "findings=",
                            len(block.get("findings") or []),
                        )
                    else:
                        print(k, "ABSENT")
                su = oh.get("stool_urine") or {}
                print(
                    "stool_urine",
                    "stool" if isinstance(su.get("stool"), dict) else None,
                    "urine" if isinstance(su.get("urine"), dict) else None,
                )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
