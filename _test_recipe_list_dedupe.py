# -*- coding: utf-8 -*-
"""Unit checks: hide fixture dishes + collapse ·suffix name variants in lists."""
from __future__ import annotations

from app.recipes import (
    dedupe_scored_recipes,
    filter_recipes,
    is_fixture_recipe,
    recipe_name_base,
    recipe_row_base_key,
)


def test_name_base_strips_commentary() -> None:
    assert recipe_name_base("海鮮炒麵") == "海鮮炒麵"
    assert recipe_name_base("海鮮炒麵·晚膳") == "海鮮炒麵"
    assert recipe_name_base("海鮮炒麵.燉煮3") == "海鮮炒麵"
    assert recipe_name_base("海鮮炒麵．家常") == "海鮮炒麵"
    assert recipe_name_base("3.14 special") == "3.14 special"  # decimal, not commentary
    assert recipe_name_base("保加利亞烤盤（Albania2）") == "保加利亞烤盤"
    assert recipe_name_base("保加利亞烤盤(Albania2)") == "保加利亞烤盤"
    assert recipe_name_base("保加利亞烤盤·午膳") == "保加利亞烤盤"
    assert recipe_name_base("海顯炒麵.晚膳") == "海鮮炒麵"
    # Create/ensure input must collapse to the same stem key.
    assert recipe_name_base("海鮮炒麵.晚膳") == recipe_name_base("海鮮炒麵")


def test_fixture_detection() -> None:
    assert is_fixture_recipe(
        {"name_zh": "單元測試假菜1730000000", "name_en": "Mock Dish", "method": "炒熟盛盤（測試）"}
    )
    assert is_fixture_recipe({"name_en": "Mock Dish"})
    assert not is_fixture_recipe({"name_zh": "海鮮炒麵", "name_en": "Seafood noodles"})


def test_dedupe_prefers_plain_stem() -> None:
    rows = [
        (0, {"id": 3, "country": "Taiwan", "name_zh": "海鮮炒麵·燉煮3"}),
        (0, {"id": 1, "country": "Taiwan", "name_zh": "海鮮炒麵"}),
        (0, {"id": 2, "country": "Taiwan", "name_zh": "海鮮炒麵·晚膳"}),
        (1, {"id": 9, "country": "Japan", "name_zh": "海鮮炒麵·晚膳"}),
        (0, {"id": 11, "country": "Albania", "name_zh": "保加利亞烤盤·午膳"}),
        (0, {"id": 10, "country": "Albania", "name_zh": "保加利亞烤盤（Albania2）"}),
        (0, {"id": 12, "country": "Albania", "name_zh": "保加利亞烤盤"}),
    ]
    out = dedupe_scored_recipes(rows, "zh")
    names = [(r["country"], r["name_zh"]) for _s, r in out]
    assert ("Taiwan", "海鮮炒麵") in names
    assert ("Taiwan", "海鮮炒麵·晚膳") not in names
    assert ("Taiwan", "海鮮炒麵·燉煮3") not in names
    # Other country keeps its own variant when no plain stem exists there.
    assert ("Japan", "海鮮炒麵·晚膳") in names
    assert ("Albania", "保加利亞烤盤") in names
    assert ("Albania", "保加利亞烤盤（Albania2）") not in names
    assert recipe_row_base_key(rows[1][1]) == recipe_row_base_key(rows[2][1])


def test_filter_recipes_hides_fixture_and_variants(monkey_rows) -> None:
    payload = filter_recipes(country="Taiwan", lang="zh", limit=500)
    names = [r["name"] for r in payload["recipes"]]
    assert not any("單元測試假菜" in n for n in names)
    assert "Mock Dish" not in names
    # 海鮮炒麵 variants collapse to one.
    seafood = [n for n in names if recipe_name_base(n) == "海鮮炒麵"]
    assert len(seafood) == 1
    assert seafood[0] == "海鮮炒麵"


def main() -> None:
    test_name_base_strips_commentary()
    test_fixture_detection()
    test_dedupe_prefers_plain_stem()
    # Live catalog path (Excel / MySQL): skip soft if Recipe.xls missing.
    try:
        test_filter_recipes_hides_fixture_and_variants(None)
    except FileNotFoundError:
        print("skip live filter_recipes (no Recipe.xls)")
    print("ok")


if __name__ == "__main__":
    main()
