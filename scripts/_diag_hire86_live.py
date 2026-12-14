"""Live audit: salt factors, meal iodine, salt grams, kelp."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect
from app.salt_nutrients import (
    SALT_IODINE_G_PER_100G,
    SALT_IODINE_UG_PER_G,
    SALT_SODIUM_MG_PER_G,
)

EMAIL = "cowin.parts@gmail.com"
DAY = "2026-12-12"
# Match 食鹽 3克 / 食鹽：3g / 鹽 10 克 etc.
SALT_PAT = re.compile(r"(食鹽|鹽巴|鹽)\s*[：:]?\s*(\d+(?:\.\d+)?)\s*[g克]")


def main() -> None:
    print(
        "FACTORS",
        f"Na={SALT_SODIUM_MG_PER_G}mg/g",
        f"I={SALT_IODINE_UG_PER_G}ug/g",
        f"I_g_per_100g={SALT_IODINE_G_PER_100G}",
    )
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name_zh, iodine_g FROM catalog_foods "
                "WHERE name_zh IN ('食鹽','鹽','鹽巴','海帶','昆布')"
            )
            print("FOODS", cur.fetchall())

            cur.execute("SELECT user_id FROM users WHERE email=%s LIMIT 1", (EMAIL,))
            uid = cur.fetchone()["user_id"]

            cur.execute(
                """
                SELECT m.meal_id, m.recipe_id, m.meal_slot, m.recipe_name, m.servings,
                       JSON_UNQUOTE(JSON_EXTRACT(m.nutrients_json, '$."碘(克)"')) AS iodine_g,
                       r.recipe
                FROM user_meals m
                LEFT JOIN catalog_recipes r ON r.recipe_id = m.recipe_id
                WHERE m.user_id=%s AND m.meal_date=%s
                ORDER BY m.meal_id
                """,
                (uid, DAY),
            )
            rows = cur.fetchall() or []
            total = 0.0
            for r in rows:
                ig = float(r["iodine_g"] or 0)
                total += ig
                text = r.get("recipe") or ""
                salts = [(a, float(b)) for a, b in SALT_PAT.findall(text)]
                print(
                    f"meal={r['meal_id']} rid={r['recipe_id']} {r['meal_slot']} "
                    f"{r['recipe_name']} I_ug={ig * 1e6:.1f} salts={salts}"
                )
            print(f"DAY_TOTAL_I_ug={total * 1e6:.1f}")

            cur.execute("SELECT recipe FROM catalog_recipes")
            high = 0
            mentions = 0
            max_g = 0.0
            for row in cur.fetchall() or []:
                for m in SALT_PAT.finditer(row["recipe"] or ""):
                    mentions += 1
                    g = float(m.group(2))
                    max_g = max(max_g, g)
                    if g > 3.01:
                        high += 1
            print(f"salt_mentions={mentions} over_3g={high} max_g={max_g}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
