"""Prefer UI-lang titles when sorting; body_still_zh from coalesced text."""

from app.recipes import (
    has_dedicated_localized_name,
    public_recipe,
    recipe_name_sort_key,
)


def test_sort_prefers_dedicated_name():
    with_ko = {
        "id": 1,
        "name_zh": "北非優格杯",
        "name_en": "NA Yogurt cup",
        "name_ja": "",
        "name_ko": "요거트컵",
    }
    without_ko = {
        "id": 2,
        "name_zh": "阿爾及利亞古斯",
        "name_en": "Algerian couscous",
        "name_ja": "",
        "name_ko": "",
    }
    assert has_dedicated_localized_name(with_ko, "ko")
    assert not has_dedicated_localized_name(without_ko, "ko")
    assert recipe_name_sort_key(with_ko, "ko") < recipe_name_sort_key(without_ko, "ko")


def test_body_still_zh_false_when_translated_without_tr_map():
    row = {
        "id": 3639,
        "country": "Egypt",
        "name_zh": "古斯米燉菜",
        "name_en": "Couscous stew",
        "name_ja": "クスクス",
        "name_ko": "쿠스쿠스",
        "recipe": "鷹嘴豆 93克、番茄 80克",
        "method": "教學示範煮法（Egypt）：備齊鷹嘴豆",
        "benefit": "教學示範：均衡搭配蛋白質與蔬菜，可作日常參考餐。",
        "ban": "教學示範：過敏者避開標示過敏原；特殊飲食請諮詢專業人士。",
        "nutrient": "",
        "allergens": "",
        "category": "食品",
    }
    # Simulate already-coalesced English body via translations map.
    tr = {
        3639: {
            "recipe": "Chickpeas 93g, Tomato 80g",
            "method": "Teaching demonstration cooking method (Egypt): Prepare chickpeas",
            "benefit": "Teaching demonstration: Balanced combination of protein and vegetables.",
            "ban": "Teaching demonstration: Allergy sufferers avoid indicated allergens.",
            "allergens": "",
            "nutrient": "",
        }
    }
    payload = public_recipe(row, "en", 0, simplify=False, translations=tr)
    assert payload["method"].startswith("Teaching")
    assert payload["body_still_zh"] is False


def test_body_still_zh_true_for_zh_fallback():
    row = {
        "id": 53668,
        "country": "Egypt",
        "name_zh": "阿爾及利亞古斯",
        "name_en": "Algerian couscous",
        "name_ja": "",
        "name_ko": "",
        "recipe": "羊肉 108克、鷹嘴豆 75克",
        "method": "教學示範煮法（Egypt/主食）：備齊羊肉、鷹嘴豆",
        "benefit": "教學示範：以羊肉、鷹嘴豆搭配，均衡蛋白質與蔬菜，可作日常參考餐。",
        "ban": "教學示範：過敏者避開標示過敏原；特殊飲食請諮詢專業人士。",
        "nutrient": "",
        "allergens": "",
        "category": "食品",
    }
    payload = public_recipe(row, "ko", 0, simplify=False, translations={})
    assert "教學示範煮法" in payload["method"]
    assert payload["body_still_zh"] is True


if __name__ == "__main__":
    test_sort_prefers_dedicated_name()
    test_body_still_zh_false_when_translated_without_tr_map()
    test_body_still_zh_true_for_zh_fallback()
    print("ok")
