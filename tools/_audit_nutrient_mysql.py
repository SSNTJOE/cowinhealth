# -*- coding: utf-8 -*-
"""One-shot audit of catalog_foods / catalog_recipes nutrient completeness."""
from __future__ import annotations

from app.db import connect

NUT = [
    "kcal",
    "fiber_g",
    "calcium_g",
    "iron_g",
    "zinc_g",
    "iodine_g",
    "selenium_g",
    "vitamin_b_g",
    "vitamin_c_g",
    "vitamin_d_g",
    "carb_g",
    "protein_g",
    "fat_g",
    "water_g",
]


def main() -> None:
    conn = connect(ensure=False)
    cur = conn.cursor()
    try:
        for table in ("catalog_foods", "catalog_recipes"):
            cur.execute(f"SELECT COUNT(*) AS n FROM {table}")
            total = cur.fetchone()["n"]
            print(f"=== {table} total={total} ===")
            for col in NUT:
                cur.execute(
                    f"SELECT SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END) AS nulls, "
                    f"SUM(CASE WHEN {col} IS NOT NULL THEN 1 ELSE 0 END) AS filled "
                    f"FROM {table}"
                )
                r = cur.fetchone()
                print(f"  {col}: filled={r['filled']} null={r['nulls']}")
            cond = " OR ".join(f"{c} IS NULL" for c in NUT)
            cur.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE {cond}")
            print(f"  rows with ANY nutrient NULL: {cur.fetchone()['n']}")
            allcond = " AND ".join(f"{c} IS NOT NULL" for c in NUT)
            cur.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE {allcond}")
            print(f"  rows with ALL nutrients filled: {cur.fetchone()['n']}")

        cur.execute(
            "SELECT COUNT(*) AS n FROM catalog_foods WHERE nutrient IS NULL OR TRIM(nutrient)='' "
            "OR nutrient LIKE %s OR nutrient LIKE %s",
            ("%待補%", "%網路搜尋%"),
        )
        print("foods nutrient/元素 text blank/placeholder:", cur.fetchone()["n"])
        cur.execute(
            "SELECT COUNT(*) AS n FROM catalog_recipes WHERE nutrient IS NULL OR TRIM(nutrient)='' "
            "OR nutrient LIKE %s OR nutrient LIKE %s",
            ("%待補%", "%網路搜尋%"),
        )
        print("recipes nutrient/元素 text blank/placeholder:", cur.fetchone()["n"])

        cond = " OR ".join(f"{c} IS NULL" for c in NUT)
        cur.execute(
            f"SELECT recipe_id, name_zh, country, kcal FROM catalog_recipes WHERE {cond} LIMIT 30"
        )
        print("sample null recipes:")
        for r in cur.fetchall():
            print(dict(r))

        food_cond = " OR ".join(f"{c} IS NULL" for c in NUT)
        cur.execute(
            f"SELECT food_id, name_zh, kcal FROM catalog_foods WHERE {food_cond} LIMIT 30"
        )
        print("sample null foods:")
        for r in cur.fetchall():
            print(dict(r))

        # kcal-only completeness (common UI gate)
        cur.execute("SELECT COUNT(*) AS n FROM catalog_recipes WHERE kcal IS NULL")
        print("recipes kcal NULL:", cur.fetchone()["n"])
        cur.execute("SELECT COUNT(*) AS n FROM catalog_foods WHERE kcal IS NULL")
        print("foods kcal NULL:", cur.fetchone()["n"])
    finally:
        conn.close()


if __name__ == "__main__":
    main()
