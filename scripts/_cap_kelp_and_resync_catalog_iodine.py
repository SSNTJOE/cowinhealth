"""Cap teaching kelp grams; rewrite catalog_recipes nutrient cols from recipe text;
refresh cowin.parts meals. Fixes stale has_nutrients after salt/kelp caps.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect, ensure_schema  # noqa: E402
from app.nutrient_targets import RECIPE_NUTRIENT_HEADERS, RECIPE_TO_TARGET  # noqa: E402
from app.recipes import (  # noqa: E402
    _compute_nutrients_from_recipe_text,
    invalidate_recipe_cache,
    recipe_by_id,
    recipe_nutrient_map,
)
from app.salt_nutrients import (  # noqa: E402
    KELP_CAP_G,
    SALT_CAP_G,
    SALT_IODINE_UG_PER_G,
    SALT_SODIUM_MG_PER_G,
)
from app.shared_catalog import NUTRIENT_FIELDS, invalidate_recipe_mysql_cache  # noqa: E402
from app.user_meals import _scale_nutrients  # noqa: E402

EMAIL = "cowin.parts@gmail.com"
DAY = "2026-12-12"

KELP_RE = re.compile(r"(海帶|昆布)\s*[：:]?\s*(\d+(?:\.\d+)?)\s*[g克]")
SALT_RE = re.compile(r"(食鹽|鹽巴|鹽)\s*[：:]?\s*(\d+(?:\.\d+)?)\s*[g克]")
# Target key -> catalog column
TARGET_TO_FIELD = {RECIPE_TO_TARGET[h]: f for f, h in NUTRIENT_FIELDS}


def cap_kelp_text(text: str, cap: float = KELP_CAP_G) -> tuple[str, float, float]:
    old = 0.0
    new = 0.0

    def repl(match: re.Match[str]) -> str:
        nonlocal old, new
        grams = float(match.group(2))
        old += grams
        capped = min(grams, cap)
        new += capped
        unit = "克" if "克" in match.group(0) else "g"
        return f"{match.group(1)} {capped:g}{unit}"

    out = KELP_RE.sub(repl, str(text or ""))
    return out, old, new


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
    print(
        "FACTORS",
        f"Na={SALT_SODIUM_MG_PER_G}mg/g",
        f"I={SALT_IODINE_UG_PER_G}ug/g",
        f"salt_cap={SALT_CAP_G}g",
        f"kelp_cap={KELP_CAP_G}g",
    )
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE email=%s LIMIT 1", (EMAIL,))
            uid = cur.fetchone()["user_id"]
            before = day_iodine_ug(cur, uid, DAY)
            print(f"BEFORE day={DAY} I_ug={before:.1f}")

            # Cap kelp in recipe text
            cur.execute(
                "SELECT recipe_id, name_zh, recipe FROM catalog_recipes "
                "WHERE recipe LIKE %s OR recipe LIKE %s",
                ("%海帶%", "%昆布%"),
            )
            kelp_rows = cur.fetchall() or []
            kelp_capped = 0
            for row in kelp_rows:
                new_text, old_g, new_g = cap_kelp_text(row.get("recipe") or "")
                if new_text != (row.get("recipe") or "") and abs(old_g - new_g) > 1e-9:
                    cur.execute(
                        "UPDATE catalog_recipes SET recipe=%s WHERE recipe_id=%s",
                        (new_text, row["recipe_id"]),
                    )
                    kelp_capped += 1
                    print(
                        f"  kelp cap id={row['recipe_id']} {row['name_zh']} "
                        f"{old_g:g}g -> {new_g:g}g"
                    )
            print(f"kelp_capped_rows={kelp_capped}")

            # Rewrite nutrient columns from current recipe text (all recipes).
            # Only update rows where compute succeeds — keeps empty/non-parseable as-is.
            invalidate_recipe_cache()
            invalidate_recipe_mysql_cache()
            cur.execute("SELECT recipe_id, recipe, iodine_g FROM catalog_recipes")
            all_rows = cur.fetchall() or []
            updated = 0
            iodine_changed = 0
            for row in all_rows:
                computed = _compute_nutrients_from_recipe_text(row.get("recipe") or "")
                if not computed:
                    continue
                sets = []
                vals: list = []
                for field, header in NUTRIENT_FIELDS:
                    key = RECIPE_TO_TARGET[header]
                    val = float(computed.get(key) or 0.0)
                    sets.append(f"{field}=%s")
                    vals.append(val)
                old_i = float(row["iodine_g"] or 0)
                new_i = float(computed.get("碘(克)") or 0)
                if abs(old_i - new_i) > 1e-12:
                    iodine_changed += 1
                vals.append(row["recipe_id"])
                cur.execute(
                    "UPDATE catalog_recipes SET " + ", ".join(sets) + " WHERE recipe_id=%s",
                    vals,
                )
                updated += 1
            print(f"catalog_nutrients_rewritten={updated} iodine_changed={iodine_changed}")

            # Refresh cowin meals from live map (text-preferring)
            invalidate_recipe_cache()
            invalidate_recipe_mysql_cache()
            cur.execute(
                "SELECT meal_id, recipe_id, servings FROM user_meals WHERE user_id=%s",
                (uid,),
            )
            meals = cur.fetchall() or []
            refreshed = 0
            for meal in meals:
                rid = meal.get("recipe_id")
                if rid is None:
                    continue
                recipe = recipe_by_id(rid)
                if not recipe:
                    continue
                base = recipe_nutrient_map(recipe)
                if not base:
                    continue
                serv = float(meal.get("servings") or 1.0)
                nutrients = _scale_nutrients(base, serv)
                cur.execute(
                    "UPDATE user_meals SET nutrients_json=%s WHERE meal_id=%s AND user_id=%s",
                    (json.dumps(nutrients, ensure_ascii=False), meal["meal_id"], uid),
                )
                refreshed += 1
            conn.commit()
            after = day_iodine_ug(cur, uid, DAY)
            print(f"cowin_meals_refreshed={refreshed}")
            print(f"AFTER day={DAY} I_ug={after:.1f}")

            cur.execute(
                """
                SELECT meal_id, recipe_name,
                       JSON_UNQUOTE(JSON_EXTRACT(nutrients_json, '$."碘(克)"')) AS iodine_g
                FROM user_meals WHERE user_id=%s AND meal_date=%s ORDER BY meal_id
                """,
                (uid, DAY),
            )
            for r in cur.fetchall() or []:
                print(
                    f"  meal={r['meal_id']} {r['recipe_name']} "
                    f"I_ug={float(r['iodine_g'] or 0) * 1e6:.1f}"
                )

            # Spot-check stored vs recompute for 牛肉串
            spot = recipe_by_id(4562)
            print(
                "spot 4562 stored_I_ug",
                round(float((spot or {}).get("iodine_g") or 0) * 1e6, 1),
                "map_I_ug",
                round(float(recipe_nutrient_map(spot).get("碘(克)") or 0) * 1e6, 1),
            )
            # Confirm salt still capped
            cur.execute("SELECT recipe FROM catalog_recipes")
            over_salt = 0
            for row in cur.fetchall() or []:
                for m in SALT_RE.finditer(row["recipe"] or ""):
                    if float(m.group(2)) > SALT_CAP_G + 0.01:
                        over_salt += 1
            over_kelp = 0
            cur.execute(
                "SELECT recipe FROM catalog_recipes WHERE recipe LIKE %s OR recipe LIKE %s",
                ("%海帶%", "%昆布%"),
            )
            for row in cur.fetchall() or []:
                for m in KELP_RE.finditer(row["recipe"] or ""):
                    if float(m.group(2)) > KELP_CAP_G + 0.01:
                        over_kelp += 1
            print(f"remaining over_salt={over_salt} over_kelp={over_kelp}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
