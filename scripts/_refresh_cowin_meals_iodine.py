"""Refresh cowin.parts user_meals nutrients from current recipe maps; report day I."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect, ensure_schema
from app.recipes import invalidate_recipe_cache, recipe_nutrient_map
from app.salt_nutrients import SALT_IODINE_UG_PER_G, SALT_SODIUM_MG_PER_G
from app.shared_catalog import invalidate_recipe_mysql_cache
from app.user_meals import _scale_nutrients

EMAIL = "cowin.parts@gmail.com"
DAY = "2026-12-12"


def day_iodine_ug(cur, uid: str, day: str) -> float:
    cur.execute(
        """
        SELECT JSON_UNQUOTE(JSON_EXTRACT(nutrients_json, '$."碘(克)"')) AS iodine_g
        FROM user_meals WHERE user_id=%s AND meal_date=%s
        """,
        (uid, day),
    )
    return sum(float(r["iodine_g"] or 0) for r in (cur.fetchall() or [])) * 1e6


def main() -> None:
    ensure_schema()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE email=%s LIMIT 1", (EMAIL,))
            u = cur.fetchone()
            if not u:
                print("no user")
                return
            uid = u["user_id"]
            before = day_iodine_ug(cur, uid, DAY)
            print(
                f"BEFORE day={DAY} I_ug={before:.1f} "
                f"(factors Na={SALT_SODIUM_MG_PER_G} I={SALT_IODINE_UG_PER_G})"
            )

            invalidate_recipe_cache()
            invalidate_recipe_mysql_cache()
            cur.execute(
                "SELECT meal_id, recipe_id, servings FROM user_meals WHERE user_id=%s",
                (uid,),
            )
            meals = cur.fetchall() or []
            refreshed = 0
            skipped = 0
            for meal in meals:
                rid = meal.get("recipe_id")
                if rid is None:
                    skipped += 1
                    continue
                try:
                    mapped = recipe_nutrient_map(str(int(rid)))
                except Exception:
                    skipped += 1
                    continue
                if not mapped:
                    skipped += 1
                    continue
                serv = float(meal.get("servings") or 1.0)
                nutrients = _scale_nutrients(mapped, serv)
                cur.execute(
                    "UPDATE user_meals SET nutrients_json=%s WHERE meal_id=%s AND user_id=%s",
                    (json.dumps(nutrients, ensure_ascii=False), meal["meal_id"], uid),
                )
                refreshed += 1
            conn.commit()
            after = day_iodine_ug(cur, uid, DAY)
            print(f"refreshed={refreshed} skipped={skipped}")
            print(f"AFTER day={DAY} I_ug={after:.1f}")

            # Historical kelp-heavy day
            for d in ("2026-11-25", "2026-12-12"):
                cur.execute(
                    """
                    SELECT meal_id, recipe_name,
                           JSON_UNQUOTE(JSON_EXTRACT(nutrients_json, '$."碘(克)"')) AS iodine_g
                    FROM user_meals WHERE user_id=%s AND meal_date=%s
                    ORDER BY meal_id
                    """,
                    (uid, d),
                )
                rows = cur.fetchall() or []
                tot = sum(float(r["iodine_g"] or 0) for r in rows) * 1e6
                print(f"--- {d} total_I_ug={tot:.1f} ---")
                for r in rows:
                    print(
                        f"  meal={r['meal_id']} {r['recipe_name']} "
                        f"I_ug={float(r['iodine_g'] or 0) * 1e6:.1f}"
                    )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
