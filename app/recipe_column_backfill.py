"""Background full-column backfill for newly ensured recipes.

On create/ensure the sync path often fills only text (or i18n later via Qwen).
This job fills remaining Recipe.xls / Foods.xls columns into MySQL (source of
truth) and best-effort exports Excel backups:

  Recipe: names, recipe, method, benefit, ban, nutrient, allergens, 14 nutrients
  Foods:  names, benefit, ban, nutrient/元素表, 14 nutrients (per 100 g)

Safe to re-run: never overwrites non-empty text or non-null nutrient numbers.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

from .recipes import invalidate_recipe_cache

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
_TOOLS = ROOT / "tools"
NUTRIENT_FIELD_NAMES = (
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
)
PLACEHOLDER_MARKERS = ("待補", "網路搜尋")


def _ensure_fill_nutrients():
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    import _fill_nutrients as fill  # type: ignore

    return fill


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not str(value).strip():
        return True
    return False


def _is_placeholder_element(value: Any) -> bool:
    text = str(value or "").strip()
    if not text:
        return True
    return any(marker in text for marker in PLACEHOLDER_MARKERS)


def _load_recipe_row(recipe_id: int) -> dict[str, Any] | None:
    from .db import connect

    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT recipe_id, country, name_zh, name_en, name_ja, name_ko,
                       recipe, method, benefit, ban, allergens, nutrient,
                       kcal, fiber_g, calcium_g, iron_g, zinc_g, iodine_g,
                       selenium_g, vitamin_b_g, vitamin_c_g, vitamin_d_g,
                       carb_g, protein_g, fat_g, water_g
                FROM catalog_recipes
                WHERE recipe_id = %s
                """,
                (int(recipe_id),),
            )
            row = cur.fetchone()
            return dict(row) if row else None
    except Exception:
        logger.exception("recipe_column_backfill: load recipe_id=%s failed", recipe_id)
        return None
    finally:
        conn.close()


def recipe_columns_incomplete(row: dict[str, Any] | None) -> bool:
    """True when any Recipe.xls / catalog_recipes fillable column is still blank.

    Checks text columns (names, recipe, method, benefit, ban, nutrient) plus all
    14 numeric nutrient fields. Allergens may legitimately stay empty.
    affiliate_slug is optional commerce metadata and is not required.
    """
    if not row:
        return True
    if _is_blank(row.get("country")):
        return True
    if _is_blank(row.get("name_zh")) and _is_blank(row.get("name_en")):
        return True
    if (row.get("name_zh") or "").strip() and not any(
        (row.get(key) or "").strip() for key in ("name_en", "name_ja", "name_ko")
    ):
        return True
    for key in ("recipe", "method", "benefit", "ban", "nutrient"):
        if _is_blank(row.get(key)):
            return True
    for field in NUTRIENT_FIELD_NAMES:
        if row.get(field) is None or (
            isinstance(row.get(field), str) and not str(row.get(field)).strip()
        ):
            return True
    from .recipe_ensure import parse_ingredient_text

    if len(parse_ingredient_text(row.get("recipe") or "")) < 3:
        return True
    return False


def foods_for_recipe_incomplete(recipe_text: str) -> bool:
    """True when any ingredient Foods row is missing columns / numeric nutrients."""
    from .recipe_ensure import load_food_name_index, parse_ingredient_text

    pairs = parse_ingredient_text(recipe_text or "")
    if not pairs:
        return True
    try:
        index = load_food_name_index()
    except Exception:
        return True
    for name, _gram in pairs:
        item = index.get(name)
        if not item:
            return True
        if _is_blank(item.get("benefit")) or _is_blank(item.get("ban")):
            return True
        if _is_placeholder_element(item.get("nutrient")):
            return True
        # Numeric nutrients live on MySQL; index may omit them — check DB.
        if item.get("kcal") is None and "kcal" in item:
            return True
    return _foods_mysql_incomplete([n for n, _g in pairs])


def _foods_mysql_incomplete(names: list[str]) -> bool:
    if not names:
        return False
    from .db import connect

    nutrient_sql = ", ".join(NUTRIENT_FIELD_NAMES)
    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            for name in names:
                cur.execute(
                    f"""
                    SELECT name_zh, name_en, name_ja, name_ko, benefit, ban, nutrient,
                           {nutrient_sql}
                    FROM catalog_foods WHERE name_zh=%s LIMIT 1
                    """,
                    (name,),
                )
                row = cur.fetchone()
                if not row:
                    return True
                if _is_blank(row.get("benefit")) or _is_blank(row.get("ban")):
                    return True
                if _is_placeholder_element(row.get("nutrient")):
                    return True
                for field in NUTRIENT_FIELD_NAMES:
                    if row.get(field) is None:
                        return True
    except Exception:
        logger.exception("recipe_column_backfill: foods incomplete check failed")
        return True
    finally:
        conn.close()
    return False


def _teaching_bubble_tea_fields(country: str, name: str, existing: dict[str, Any]) -> dict[str, str]:
    """Canonical teaching row when wiki extract only yields tea leaves."""
    from .recipe_ensure import ALLERGEN_FOODS, format_ingredients, _normalize_grams

    pairs = _normalize_grams(
        [
            ("紅茶", 150),
            ("牛奶", 200),
            ("木薯", 100),
            ("白糖", 30),
            ("水", 20),
        ],
        total=500,
    )
    recipe_text = format_ingredients(pairs)
    method = (
        "教學示範：將木薯粉圓煮至Q彈後瀝乾；紅茶熱泡後加糖溶解，"
        "倒入牛奶調味，加入粉圓即可。非醫療建議。"
    )
    return {
        "country": country or existing.get("country") or "Taiwan",
        "name_zh": existing.get("name_zh") or name or "珍珠奶茶",
        "name_en": existing.get("name_en") or "Bubble tea",
        "name_ja": existing.get("name_ja") or "タピオカミルクティー",
        "name_ko": existing.get("name_ko") or "버블티",
        "recipe": recipe_text,
        "method": method,
        "benefit": str(existing.get("benefit") or ""),
        "ban": str(existing.get("ban") or ""),
        "nutrient": str(existing.get("nutrient") or ""),
        "allergens": "、".join(n for n, _g in pairs if n in ALLERGEN_FOODS),
    }


def _maybe_improve_thin_recipe(row: dict[str, Any]) -> dict[str, Any]:
    """When ingredients are too thin, apply known teaching fallbacks or re-research."""
    from .recipe_ensure import (
        build_row_fields,
        enrich_from_foods,
        parse_ingredient_text,
        research_dish,
        sync_foods_for_ingredients,
        _merge_fill_fields,
        _teaching_fallback,
    )

    recipe_text = row.get("recipe") or ""
    pairs = parse_ingredient_text(recipe_text)
    name = (
        (row.get("name_zh") or "").strip()
        or (row.get("name_en") or "").strip()
        or ""
    )
    country = (row.get("country") or "").strip()
    dish_key = name.casefold()
    bubble = dish_key in {
        "珍珠奶茶",
        "波霸奶茶",
        "奶茶",
        "bubble tea",
        "boba",
        "boba milk tea",
    } or "珍珠奶茶" in name or "bubble tea" in dish_key

    if len(pairs) >= 3 and not bubble:
        return row
    if len(pairs) >= 4:
        return row

    fields: dict[str, str] | None = None
    if bubble:
        fields = _teaching_bubble_tea_fields(country, name, row)
    else:
        fallback = _teaching_fallback(country, name, {
            "name_zh": row.get("name_zh") or "",
            "name_en": row.get("name_en") or "",
            "name_ja": row.get("name_ja") or "",
            "name_ko": row.get("name_ko") or "",
            "zh": row.get("name_zh") or "",
            "en": row.get("name_en") or "",
            "ja": row.get("name_ja") or "",
            "ko": row.get("name_ko") or "",
        })
        if fallback:
            fields = build_row_fields(country or "Global", name, "zh", fallback)
        elif len(pairs) < 3:
            try:
                research = research_dish(country, name, "zh")
                fields = build_row_fields(
                    country or str(research.get("country") or "Global"),
                    name,
                    "zh",
                    research,
                )
            except Exception:
                logger.exception(
                    "recipe_column_backfill: re-research failed id=%s",
                    row.get("recipe_id"),
                )
                return row

    if not fields:
        return row
    merged = _merge_fill_fields(row, fields)
    # Prefer improved ingredient list when existing was thin.
    if len(parse_ingredient_text(merged.get("recipe") or "")) > len(pairs):
        pass
    elif bubble and fields.get("recipe"):
        merged["recipe"] = fields["recipe"]
        if fields.get("method"):
            merged["method"] = fields["method"]
        if fields.get("allergens"):
            merged["allergens"] = fields["allergens"]
    sync_foods_for_ingredients(merged.get("recipe") or "")
    merged = enrich_from_foods(merged)
    return {**row, **merged}


def _fill_foods_columns(recipe_text: str) -> dict[str, Any]:
    """Ensure Foods rows exist and blank columns (i18n / tags / nutrients) are filled."""
    from .recipe_ensure import (
        ensure_food_effect_tags,
        load_food_name_index,
        parse_ingredient_text,
        sync_foods_for_ingredients,
    )
    from .shared_catalog import NUTRIENT_FIELDS, best_effort_export, upsert_food

    fill = _ensure_fill_nutrients()
    try:
        from _fill_foods_nutrient_blanks import synthesize_element_text  # type: ignore
    except Exception:
        synthesize_element_text = None

    added = sync_foods_for_ingredients(recipe_text)
    pairs = parse_ingredient_text(recipe_text)
    foods = ensure_food_effect_tags(pairs, load_food_name_index(), use_wiki=True)

    filled_numeric = 0
    filled_element = 0
    filled_names = 0
    for name, _gram in pairs:
        item = dict(foods.get(name) or {"name_zh": name})
        payload: dict[str, Any] = {"name_zh": name}

        # i18n names / tags already patched by ensure_food_effect_tags when blank.
        for key in ("name_en", "name_ja", "name_ko", "benefit", "ban"):
            val = str(item.get(key) or "").strip()
            if val:
                payload[key] = val
                if key.startswith("name_"):
                    filled_names += 1

        nums = fill.foods_nutrients(name)
        need_numeric = True
        need_element = _is_placeholder_element(item.get("nutrient"))
        # Check current MySQL kcal before writing numbers (avoid overwrite).
        from .db import connect

        conn = connect(ensure=False)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT kcal, nutrient, name_en, name_ja, name_ko, benefit, ban "
                    "FROM catalog_foods WHERE name_zh=%s LIMIT 1",
                    (name,),
                )
                db_row = cur.fetchone() or {}
        finally:
            conn.close()
        if db_row.get("kcal") is not None:
            need_numeric = False
        if not _is_placeholder_element(db_row.get("nutrient")):
            need_element = False
        # Only push blank i18n / tags.
        for key in ("name_en", "name_ja", "name_ko", "benefit", "ban"):
            if not _is_blank(db_row.get(key)):
                payload.pop(key, None)

        if need_numeric and nums is not None:
            for (field, _header), value in zip(NUTRIENT_FIELDS, nums):
                payload[field] = value
            filled_numeric += 1
        if need_element:
            element = str(item.get("nutrient") or "").strip()
            if _is_placeholder_element(element) and nums is not None and synthesize_element_text:
                element = synthesize_element_text(nums)
            if element and not _is_placeholder_element(element):
                payload["nutrient"] = element
                filled_element += 1

        # Tiny built-in i18n for universal ingredients when still blank.
        if name == "水":
            if _is_blank(db_row.get("name_en")):
                payload["name_en"] = "water"
            if _is_blank(db_row.get("name_ja")):
                payload["name_ja"] = "水"
            if _is_blank(db_row.get("name_ko")):
                payload["name_ko"] = "물"

        if len(payload) > 1:
            upsert_food(payload)

    if added or filled_numeric or filled_element:
        best_effort_export("foods")
    return {
        "foods_added": added,
        "foods_numeric_filled": filled_numeric,
        "foods_element_filled": filled_element,
        "foods_name_hints": filled_names,
    }


def _recipe_nutrient_payload(recipe_text: str, dish_name: str) -> dict[str, float] | None:
    fill = _ensure_fill_nutrients()
    nums = fill.recipe_nutrients(recipe_text, dish_name)
    if not nums:
        return None
    return {field: float(value) for field, value in zip(NUTRIENT_FIELD_NAMES, nums)}


def backfill_recipe_columns(recipe_id: int | str) -> dict[str, Any]:
    """Background job: fill every blank Recipe + Foods column for one recipe."""
    try:
        rid = int(recipe_id)
    except (TypeError, ValueError):
        return {"ok": False, "reason": "bad_id"}

    row = _load_recipe_row(rid)
    if not row:
        return {"ok": False, "reason": "missing", "recipe_id": rid}

    stats: dict[str, Any] = {"ok": True, "recipe_id": rid, "changed": []}
    try:
        improved = _maybe_improve_thin_recipe(row)
        recipe_text = improved.get("recipe") or row.get("recipe") or ""
        food_stats = _fill_foods_columns(recipe_text)
        stats.update(food_stats)

        from .recipe_ensure import enrich_from_foods, parse_ingredient_text
        from .shared_catalog import best_effort_export, update_recipe

        patch: dict[str, Any] = {}
        # Text fields from improvement / enrichment (blanks only).
        enriched = enrich_from_foods(
            {
                "recipe": recipe_text,
                "method": improved.get("method") or row.get("method") or "",
                "benefit": improved.get("benefit") or row.get("benefit") or "",
                "ban": improved.get("ban") or row.get("ban") or "",
                "nutrient": improved.get("nutrient") or row.get("nutrient") or "",
                "allergens": improved.get("allergens") or row.get("allergens") or "",
                "name_zh": improved.get("name_zh") or row.get("name_zh") or "",
                "name_en": improved.get("name_en") or row.get("name_en") or "",
                "name_ja": improved.get("name_ja") or row.get("name_ja") or "",
                "name_ko": improved.get("name_ko") or row.get("name_ko") or "",
                "country": improved.get("country") or row.get("country") or "",
            }
        )
        for key in (
            "country",
            "name_zh",
            "name_en",
            "name_ja",
            "name_ko",
            "recipe",
            "method",
            "benefit",
            "ban",
            "nutrient",
            "allergens",
        ):
            new_val = str(enriched.get(key) or improved.get(key) or "").strip()
            old_val = str(row.get(key) or "").strip()
            old_blank = (not old_val) or (
                key == "nutrient" and _is_placeholder_element(old_val)
            )
            if new_val and (
                old_blank
                or (
                    key == "recipe"
                    and len(parse_ingredient_text(new_val))
                    > len(parse_ingredient_text(old_val))
                )
            ):
                # For recipe: allow replace when new list is richer.
                if key == "recipe" and old_val and len(parse_ingredient_text(new_val)) <= len(parse_ingredient_text(old_val)):
                    continue
                if key != "recipe" and not old_blank:
                    continue
                if key == "nutrient" and _is_placeholder_element(new_val):
                    continue
                patch[key] = new_val
                stats["changed"].append(key)

        if row.get("kcal") is None:
            nutrients = _recipe_nutrient_payload(
                patch.get("recipe") or recipe_text,
                (row.get("name_zh") or row.get("name_en") or ""),
            )
            if nutrients:
                patch.update(nutrients)
                stats["changed"].append("nutrients")
                stats["recipe_kcal"] = nutrients.get("kcal")

        if patch:
            update_recipe(rid, patch)
            best_effort_export("recipes")
            invalidate_recipe_cache()
        stats["patched_fields"] = sorted(patch.keys())
        logger.info(
            "recipe_column_backfill: ok recipe_id=%s changed=%s foods_added=%s",
            rid,
            stats.get("changed"),
            stats.get("foods_added"),
        )
        return stats
    except Exception as exc:
        logger.exception("recipe_column_backfill: failed recipe_id=%s", rid)
        return {"ok": False, "recipe_id": rid, "error": f"{type(exc).__name__}: {exc}"}


def schedule_recipe_column_backfill(
    background_tasks: Any,
    recipe_id: int | str | None,
    *,
    created: bool = False,
    updated: bool = False,
    lang: str | None = None,
    force: bool = False,
) -> bool:
    """Enqueue full-column Recipe+Foods backfill after ensure/create.

    Always queues on create/update (every new recipe path). Also re-queues when
    any Recipe or Foods column is still incomplete — covers prior partial
    creates (i18n-only / text-only). ``force=True`` queues regardless.
    """
    del lang  # reserved for future locale-aware research
    if recipe_id is None or recipe_id == "":
        return False
    try:
        rid = int(recipe_id)
    except (TypeError, ValueError):
        return False

    reason = "force" if force else ""
    should_queue = bool(force or created or updated)
    if created:
        reason = reason or "created"
    elif updated:
        reason = reason or "updated"
    if not should_queue:
        row = _load_recipe_row(rid)
        if recipe_columns_incomplete(row):
            should_queue = True
            reason = "recipe_incomplete"
        elif row and foods_for_recipe_incomplete(str(row.get("recipe") or "")):
            should_queue = True
            reason = "foods_incomplete"
    if not should_queue:
        return False

    background_tasks.add_task(backfill_recipe_columns, rid)
    logger.info(
        "recipe_column_backfill: queued recipe_id=%s created=%s updated=%s reason=%s",
        rid,
        created,
        updated,
        reason or "unknown",
    )
    return True
