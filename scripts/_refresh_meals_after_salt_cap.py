"""Recompute nutrients from capped recipe text; refresh cowin user_meals."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect  # noqa: E402
from app.recipes import (  # noqa: E402
    RECIPE_NUTRIENT_HEADERS,
    RECIPE_TO_TARGET,
    _compute_nutrients_from_recipe_text,
    invalidate_recipe_cache,
    recipe_by_id,
)
from app.shared_catalog import invalidate_recipe_mysql_cache  # noqa: E402
from app.user_meals import _scale_nutrients  # noqa: E402

EMAIL = "cowin.parts@gmail.com"
DAY = "2026-12-12"


def nutrients_from_text(recipe_text: str) -> dict[str, float]:
    computed = _compute_nutrients_from_recipe_text(recipe_text or "")
    return computed or {}


def main() -> None:
    invalidate_recipe_cache()
    invalidate_recipe_mysql_cache()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE email=%s LIMIT 1", (EMAIL,))
            user = cur.fetchone()
            if not user:
                print("missing user")
                return
            uid = user["user_id"]
            cur.execute(
                """
                SELECT meal_id, meal_date, recipe_id, recipe_name, servings,
                       nutrients_json
                FROM user_meals WHERE user_id=%s
                """,
                (uid,),
            )
            meals = cur.fetchall() or []
            before = 0.0
            after = 0.0
            updated = 0
            details = []
            for meal in meals:
                day = (
                    meal["meal_date"].strftime("%Y-%m-%d")
                    if hasattr(meal["meal_date"], "strftime")
                    else str(meal["meal_date"])[:10]
                )
                try:
                    old = json.loads(meal["nutrients_json"] or "{}")
                except json.JSONDecodeError:
                    old = {}
                old_i = float(old.get("碘(克)") or 0)
                recipe = recipe_by_id(meal["recipe_id"])
                if not recipe:
                    continue
                base = nutrients_from_text(recipe.get("recipe") or "")
                if not base:
                    # Fall back to stored map with has_nutrients cleared.
                    forced = dict(recipe)
                    forced["has_nutrients"] = False
                    from app.recipes import recipe_nutrient_map

                    base = recipe_nutrient_map(forced)
                serv = float(meal.get("servings") or 1)
                new_map = _scale_nutrients(base, serv)
                new_i = float(new_map.get("碘(克)") or 0)
                if day == DAY:
                    before += old_i
                    after += new_i
                    details.append(
                        {
                            "name": meal["recipe_name"],
                            "before_ug": round(old_i * 1e6, 1),
                            "after_ug": round(new_i * 1e6, 1),
                            "salt_text": recipe.get("recipe"),
                        }
                    )
                cur.execute(
                    "UPDATE user_meals SET nutrients_json=%s WHERE meal_id=%s",
                    (json.dumps(new_map, ensure_ascii=False), meal["meal_id"]),
                )
                updated += 1

            # Sync catalog nutrient columns for recipes cowin ate today (cheap sample).
            for d in details:
                pass
            print("meals_updated", updated)
            print("day", DAY, "I_ug before", round(before * 1e6, 1), "after", round(after * 1e6, 1))
            for d in details:
                print(" ", d["name"], d["before_ug"], "->", d["after_ug"])
    finally:
        conn.close()


if __name__ == "__main__":
    main()
