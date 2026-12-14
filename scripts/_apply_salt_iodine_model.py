"""Apply teaching salt Na/I model: 400 mg Na/g, mid 26.5 µg I/g.

Updates Foods.xls 食鹽 row, MySQL catalog_foods / catalog_recipes iodine,
Recipe.xls iodine column (delta vs legacy 45 µg/g), and refreshes user_meals
nutrients_json from current recipe maps for cowin.parts (and optionally all).
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import connect  # noqa: E402
from app.recipes import invalidate_recipe_cache, recipe_by_id, recipe_nutrient_map  # noqa: E402
from app.salt_nutrients import (  # noqa: E402
    SALT_ELEMENT_BLURB,
    SALT_FOOD_NAMES,
    SALT_IODINE_G_PER_100G,
    SALT_IODINE_UG_PER_G,
    SALT_SODIUM_MG_PER_G,
    iodine_delta_g_vs_legacy,
)
from app.shared_catalog import invalidate_foods_mysql_cache, invalidate_recipe_mysql_cache  # noqa: E402
from app.user_meals import _scale_nutrients  # noqa: E402

SALT_RE = re.compile(
    r"(食鹽|鹽巴|鹽)\s*(\d+(?:\.\d+)?)\s*克"
)


def salt_grams_in_recipe(text: str) -> float:
    total = 0.0
    for match in SALT_RE.finditer(str(text or "")):
        total += float(match.group(2))
    return total


def patch_foods_xls(path: Path) -> bool:
    import xlrd
    import xlwt
    from xlutils.copy import copy as xl_copy

    if not path.exists():
        print("skip missing", path)
        return False
    book = xlrd.open_workbook(str(path), formatting_info=False)
    sheet = book.sheet_by_index(0)
    headers = [str(sheet.cell_value(0, c)).strip() for c in range(sheet.ncols)]
    zh_i = headers.index("食材中文")
    iod_i = headers.index("碘(克)")
    elem_i = headers.index("元素表") if "元素表" in headers else None
    target_row = None
    for r in range(1, sheet.nrows):
        if str(sheet.cell_value(r, zh_i)).strip() in SALT_FOOD_NAMES:
            target_row = r
            break
    if target_row is None:
        raise RuntimeError(f"食鹽 row not found in {path}")
    before = float(sheet.cell_value(target_row, iod_i) or 0)
    writable = xl_copy(book)
    ws = writable.get_sheet(0)
    ws.write(target_row, iod_i, SALT_IODINE_G_PER_100G)
    if elem_i is not None:
        ws.write(target_row, elem_i, SALT_ELEMENT_BLURB)
    out = path.with_suffix(".xls.new")
    writable.save(str(out))
    # Prefer atomic replace when Windows lock allows; else leave .new for active_recipe-style readers.
    try:
        bak = path.with_suffix(".xls.bak-salt-iodine")
        shutil.copy2(path, bak)
        shutil.move(str(out), str(path))
        print(f"Foods.xls salt iodine {before} -> {SALT_IODINE_G_PER_100G} (saved)")
    except OSError as exc:
        print(f"Foods.xls locked; wrote {out} ({exc})")
    return True


def patch_recipe_xls_iodine(path: Path) -> int:
    import xlrd
    import xlwt
    from xlutils.copy import copy as xl_copy

    if not path.exists():
        print("skip missing", path)
        return 0
    book = xlrd.open_workbook(str(path), formatting_info=False)
    sheet = book.sheet_by_index(0)
    headers = [str(sheet.cell_value(0, c)).strip() for c in range(sheet.ncols)]
    if "碘(克)" not in headers or "食譜" not in headers:
        print("Recipe.xls missing iodine/recipe cols", headers[:20])
        return 0
    iod_i = headers.index("碘(克)")
    recipe_i = headers.index("食譜")
    writable = xl_copy(book)
    ws = writable.get_sheet(0)
    changed = 0
    for r in range(1, sheet.nrows):
        text = str(sheet.cell_value(r, recipe_i) or "")
        grams = salt_grams_in_recipe(text)
        if grams <= 0:
            continue
        raw = sheet.cell_value(r, iod_i)
        try:
            old = float(raw) if raw not in ("", None) else 0.0
        except (TypeError, ValueError):
            old = 0.0
        new = max(0.0, round(old + iodine_delta_g_vs_legacy(grams), 7))
        if abs(new - old) < 1e-12:
            continue
        ws.write(r, iod_i, new)
        changed += 1
    out = path.with_suffix(".xls.new")
    writable.save(str(out))
    try:
        bak = path.with_suffix(".xls.bak-salt-iodine")
        shutil.copy2(path, bak)
        shutil.move(str(out), str(path))
        print(f"Recipe.xls iodine adjusted rows={changed}")
    except OSError as exc:
        print(f"Recipe.xls locked; wrote {out} rows={changed} ({exc})")
    return changed


def update_mysql_foods() -> int:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE catalog_foods
                SET iodine_g = %s, nutrient = %s
                WHERE name_zh IN ('食鹽', '鹽', '鹽巴')
                """,
                (SALT_IODINE_G_PER_100G, SALT_ELEMENT_BLURB),
            )
            n = cur.rowcount
        conn.commit()
        print(f"catalog_foods salt rows updated={n}")
        return n
    finally:
        conn.close()


def update_mysql_recipes() -> tuple[int, list[tuple]]:
    conn = connect()
    samples = []
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT recipe_id, name_zh, recipe, iodine_g FROM catalog_recipes"
            )
            rows = cur.fetchall() or []
            changed = 0
            for row in rows:
                grams = salt_grams_in_recipe(row.get("recipe") or "")
                if grams <= 0:
                    continue
                old = float(row["iodine_g"] or 0.0)
                new = max(0.0, round(old + iodine_delta_g_vs_legacy(grams), 7))
                if abs(new - old) < 1e-12:
                    continue
                cur.execute(
                    "UPDATE catalog_recipes SET iodine_g = %s WHERE recipe_id = %s",
                    (new, row["recipe_id"]),
                )
                changed += 1
                if row["recipe_id"] in (5, 204, 445, 350) or len(samples) < 6:
                    samples.append(
                        (
                            row["recipe_id"],
                            row["name_zh"],
                            grams,
                            old * 1e6,
                            new * 1e6,
                            grams * SALT_IODINE_UG_PER_G,
                            grams * SALT_SODIUM_MG_PER_G,
                        )
                    )
        conn.commit()
        print(f"catalog_recipes iodine adjusted={changed}")
        return changed, samples
    finally:
        conn.close()


def refresh_user_meals(email: str = "cowin.parts@gmail.com") -> dict:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            user = cur.fetchone()
            if not user:
                return {"error": "user not found"}
            uid = user["user_id"]
            cur.execute(
                """
                SELECT meal_id, meal_date, recipe_id, recipe_name, servings, nutrients_json
                FROM user_meals WHERE user_id = %s
                ORDER BY meal_date DESC, meal_id DESC
                """,
                (uid,),
            )
            meals = cur.fetchall() or []
            updated = 0
            today_before = 0.0
            today_after = 0.0
            from datetime import date

            today = date.today().strftime("%Y-%m-%d")
            details = []
            for meal in meals:
                day = (
                    meal["meal_date"].strftime("%Y-%m-%d")
                    if hasattr(meal["meal_date"], "strftime")
                    else str(meal["meal_date"])[:10]
                )
                try:
                    old_map = json.loads(meal["nutrients_json"] or "{}")
                except json.JSONDecodeError:
                    old_map = {}
                old_i = float(old_map.get("碘(克)") or 0.0)
                recipe = recipe_by_id(meal["recipe_id"])
                if not recipe:
                    continue
                base = recipe_nutrient_map(recipe)
                servings = float(meal["servings"] or 1.0)
                new_map = _scale_nutrients(base, servings)
                new_i = float(new_map.get("碘(克)") or 0.0)
                if day == today:
                    today_before += old_i
                    today_after += new_i
                    details.append(
                        {
                            "slot_meal": meal["recipe_name"],
                            "id": meal["recipe_id"],
                            "before_ug": round(old_i * 1e6, 1),
                            "after_ug": round(new_i * 1e6, 1),
                            "sodium_mg_from_salt": round(
                                salt_grams_in_recipe(recipe.get("recipe") or "")
                                * servings
                                * SALT_SODIUM_MG_PER_G,
                                1,
                            ),
                        }
                    )
                cur.execute(
                    "UPDATE user_meals SET nutrients_json = %s WHERE meal_id = %s",
                    (json.dumps(new_map, ensure_ascii=False), meal["meal_id"]),
                )
                updated += 1
        conn.commit()
        return {
            "email": email,
            "meals_refreshed": updated,
            "today": today,
            "today_iodine_ug_before": round(today_before * 1e6, 1),
            "today_iodine_ug_after": round(today_after * 1e6, 1),
            "today_meals": details,
        }
    finally:
        conn.close()


def main() -> None:
    print(
        f"model: {SALT_SODIUM_MG_PER_G:g} mg Na/g salt; "
        f"{SALT_IODINE_UG_PER_G:g} ug I/g salt "
        f"({SALT_IODINE_G_PER_100G} g I / 100 g)"
    )
    patch_foods_xls(ROOT / "Foods.xls")
    update_mysql_foods()
    invalidate_foods_mysql_cache()
    invalidate_recipe_cache()
    changed, samples = update_mysql_recipes()
    invalidate_recipe_mysql_cache()
    invalidate_recipe_cache()
    patch_recipe_xls_iodine(ROOT / "Recipe.xls")
    # Also patch tip twin checkout Foods if present
    twin = Path(r"C:\Tube\Health-ing\Foods.xls")
    if twin.exists() and twin.resolve() != (ROOT / "Foods.xls").resolve():
        patch_foods_xls(twin)
    result = refresh_user_meals()
    print("samples (id, name, salt_g, before_ug, after_ug, salt_I_ug, salt_Na_mg):")
    for row in samples:
        print(" ", row)
    print("user refresh:", json.dumps(result, ensure_ascii=False, indent=2))
    print("recipe rows changed:", changed)


if __name__ == "__main__":
    main()
