"""Normalize + classify catalog_recipes.category to 餐點/點心/飲料; export Recipe.xls.

Maps legacy 食品/主食→餐點 and 甜點→點心, then keyword-classifies every row
(default 餐點). Prints per-category counts after update.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect, ensure_schema  # noqa: E402
from app.recipe_category import (  # noqa: E402
    PICKER_CATEGORIES,
    classify_recipe_category,
    normalize_category,
)
from app.recipes import invalidate_recipe_cache  # noqa: E402
from app.shared_catalog import (  # noqa: E402
    export_recipes_xls,
    invalidate_recipe_mysql_cache,
)


def main() -> None:
    ensure_schema()
    conn = connect()
    updated = 0
    total = 0
    before = Counter()
    after = Counter()
    try:
        with conn.cursor() as cur:
            # Align column default/comment when MySQL already had legacy default.
            try:
                cur.execute(
                    "ALTER TABLE catalog_recipes "
                    "MODIFY COLUMN category VARCHAR(16) NULL DEFAULT '餐點' "
                    "COMMENT 'picker: 餐點|點心|飲料'"
                )
            except Exception as exc:
                print(f"alter_category_note={exc}")

            cur.execute(
                "SELECT recipe_id, name_zh, recipe, category FROM catalog_recipes"
            )
            rows = cur.fetchall() or []
            total = len(rows)
            for row in rows:
                rid = int(row["recipe_id"])
                old_raw = row.get("category")
                before[normalize_category(old_raw)] += 1
                # Keyword classify every row; normalize maps legacy 主食/甜點.
                new_cat = classify_recipe_category(
                    row.get("name_zh"),
                    recipe_text=row.get("recipe") or "",
                    hint=None,
                    use_model=False,
                )
                after[new_cat] += 1
                if str(old_raw or "") != new_cat:
                    cur.execute(
                        "UPDATE catalog_recipes SET category=%s WHERE recipe_id=%s",
                        (new_cat, rid),
                    )
                    updated += 1
        conn.commit()
    finally:
        conn.close()

    invalidate_recipe_cache()
    invalidate_recipe_mysql_cache()
    xls_path = export_recipes_xls()
    print(f"total={total} updated={updated}")
    print("before=" + ",".join(f"{k}:{before[k]}" for k in PICKER_CATEGORIES))
    print("after=" + ",".join(f"{k}:{after[k]}" for k in PICKER_CATEGORIES))
    print(f"Recipe.xls={xls_path}")


if __name__ == "__main__":
    main()
