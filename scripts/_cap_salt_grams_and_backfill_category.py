"""Cap teaching salt grams in recipes + backfill picker category; refresh cowin meals.

Salt: replace 食鹽/鹽 N克 where N > CAP with CAP (default 3), then recompute
recipe iodine via recipe_nutrient_map / apply delta, refresh user_meals nutrients.

Category: set catalog_recipes.category via keyword classify (default 主食).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect, ensure_schema  # noqa: E402
from app.recipe_category import classify_recipe_category, normalize_category  # noqa: E402
from app.recipes import invalidate_recipe_cache, recipe_nutrient_map  # noqa: E402
from app.salt_nutrients import SALT_IODINE_UG_PER_G  # noqa: E402
from app.shared_catalog import invalidate_recipe_mysql_cache  # noqa: E402
from app.user_meals import _scale_nutrients  # noqa: E402

SALT_CAP_G = 3.0
SALT_RE = re.compile(r"(食鹽|鹽巴|鹽)\s*(\d+(?:\.\d+)?)\s*克")
EMAIL = "cowin.parts@gmail.com"


def cap_salt_text(text: str, cap: float = SALT_CAP_G) -> tuple[str, float, float]:
    """Return (new_text, old_grams, new_grams)."""
    old = 0.0
    new = 0.0

    def repl(match: re.Match[str]) -> str:
        nonlocal old, new
        grams = float(match.group(2))
        old += grams
        capped = min(grams, cap)
        new += capped
        return f"{match.group(1)} {capped:g}克"

    out = SALT_RE.sub(repl, str(text or ""))
    return out, old, new


def main() -> None:
    ensure_schema()
    conn = connect()
    capped_rows = 0
    cat_rows = 0
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT recipe_id, name_zh, recipe, category FROM catalog_recipes")
            rows = cur.fetchall() or []
            for row in rows:
                rid = int(row["recipe_id"])
                text = row.get("recipe") or ""
                new_text, old_g, new_g = cap_salt_text(text)
                cat = normalize_category(row.get("category"))
                guessed = classify_recipe_category(row.get("name_zh"), recipe_text=new_text)
                updates = []
                vals: list = []
                if new_text != text and abs(old_g - new_g) > 1e-9:
                    updates.append("recipe=%s")
                    vals.append(new_text)
                    capped_rows += 1
                if not (row.get("category") or "").strip() or cat != guessed:
                    # Always stamp keyword classification for picker grouping.
                    updates.append("category=%s")
                    vals.append(guessed)
                    cat_rows += 1
                if not updates:
                    continue
                vals.append(rid)
                cur.execute(
                    "UPDATE catalog_recipes SET " + ", ".join(updates) + " WHERE recipe_id=%s",
                    vals,
                )
            print(f"salt_capped_rows={capped_rows} category_updated={cat_rows} total={len(rows)}")

            # Refresh nutrients_json for cowin meals from current recipe maps.
            cur.execute("SELECT user_id FROM users WHERE email=%s LIMIT 1", (EMAIL,))
            u = cur.fetchone()
            if not u:
                print("no cowin user")
                return
            uid = u["user_id"]
            invalidate_recipe_cache()
            invalidate_recipe_mysql_cache()
            cur.execute(
                """
                SELECT meal_id, recipe_id, servings, nutrients_json
                FROM user_meals WHERE user_id=%s
                """,
                (uid,),
            )
            meals = cur.fetchall() or []
            refreshed = 0
            for meal in meals:
                rid = meal.get("recipe_id")
                if rid is None:
                    continue
                try:
                    mapped = recipe_nutrient_map(str(int(rid)))
                except Exception:
                    continue
                if not mapped:
                    continue
                serv = float(meal.get("servings") or 1.0)
                nutrients = _scale_nutrients(mapped, serv)
                import json

                cur.execute(
                    "UPDATE user_meals SET nutrients_json=%s WHERE meal_id=%s AND user_id=%s",
                    (json.dumps(nutrients, ensure_ascii=False), meal["meal_id"], uid),
                )
                refreshed += 1
            print(f"cowin_meals_refreshed={refreshed}")

            # Day iodine after
            cur.execute(
                """
                SELECT JSON_UNQUOTE(JSON_EXTRACT(nutrients_json, '$."碘(克)"')) AS iodine_g
                FROM user_meals WHERE user_id=%s AND meal_date=%s
                """,
                (uid, "2026-12-12"),
            )
            total = sum(float(r["iodine_g"] or 0) for r in (cur.fetchall() or []))
            print(f"cowin_2026-12-12_I_ug={total * 1e6:.1f} (salt mid {SALT_IODINE_UG_PER_G} ug/g, cap {SALT_CAP_G}g)")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
