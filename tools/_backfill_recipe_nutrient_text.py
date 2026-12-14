# -*- coding: utf-8 -*-
"""Replace placeholder catalog_recipes.nutrient text from Foods 元素表.

Safe: only updates rows whose nutrient is blank / 待補 / 網路搜尋.
Does not change the 14 numeric nutrient columns.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect
from app.recipe_ensure import parse_ingredient_text
from app.recipes import invalidate_recipe_cache
from app.shared_catalog import invalidate_recipe_mysql_cache

PLACEHOLDER_MARKERS = ("待補", "網路搜尋")
BATCH = 500


def _is_placeholder(value) -> bool:
    text = str(value or "").strip()
    if not text:
        return True
    return any(marker in text for marker in PLACEHOLDER_MARKERS)


def main() -> None:
    conn = connect(ensure=False)
    food_index: dict[str, str] = {}
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name_zh, nutrient FROM catalog_foods")
            for row in cur.fetchall() or []:
                name = str((row or {}).get("name_zh") or "").strip()
                text = str((row or {}).get("nutrient") or "").strip()
                if name and text and not _is_placeholder(text):
                    food_index[name] = text

            cur.execute(
                "SELECT recipe_id, recipe, nutrient FROM catalog_recipes WHERE "
                "nutrient IS NULL OR TRIM(nutrient)='' OR nutrient LIKE %s OR nutrient LIKE %s",
                ("%待補%", "%網路搜尋%"),
            )
            rows = list(cur.fetchall() or [])

            updated = 0
            skipped_no_parts = 0
            pending: list[tuple[str, int]] = []
            for row in rows:
                rid = int(row["recipe_id"])
                pairs = parse_ingredient_text(str(row.get("recipe") or ""))
                parts: list[str] = []
                for name, _gram in pairs:
                    text = food_index.get(name)
                    if text:
                        parts.append(f"{name}:{text}")
                if not parts:
                    skipped_no_parts += 1
                    continue
                pending.append((";".join(parts), rid))
                if len(pending) >= BATCH:
                    cur.executemany(
                        "UPDATE catalog_recipes SET nutrient=%s WHERE recipe_id=%s",
                        pending,
                    )
                    updated += len(pending)
                    pending.clear()
            if pending:
                cur.executemany(
                    "UPDATE catalog_recipes SET nutrient=%s WHERE recipe_id=%s",
                    pending,
                )
                updated += len(pending)
        conn.commit()
    finally:
        conn.close()

    invalidate_recipe_mysql_cache()
    invalidate_recipe_cache()

    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS n FROM catalog_recipes WHERE "
                "nutrient IS NULL OR TRIM(nutrient)='' OR nutrient LIKE %s OR nutrient LIKE %s",
                ("%待補%", "%網路搜尋%"),
            )
            remaining = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM catalog_recipes")
            total = int(cur.fetchone()["n"])
    finally:
        conn.close()

    print(
        {
            "candidates": len(rows),
            "updated": updated,
            "skipped_no_parts": skipped_no_parts,
            "remaining_placeholder": remaining,
            "total_recipes": total,
            "foods_with_element": len(food_index),
        }
    )


if __name__ == "__main__":
    main()
