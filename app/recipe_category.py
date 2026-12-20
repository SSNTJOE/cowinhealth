"""Recipe dish-type for picker filtering: 餐點 → 點心 → 飲料.

Prefs: auto-classify on create/ensure (keywords + optional model);
default 餐點 when unsure. Canonical UI+DB labels are 餐點/點心/飲料.
Legacy 食品/主食→餐點 and 甜點→點心 map through normalize_category so
older rows and clients keep working during the rename.
"""

from __future__ import annotations

import os
import re
from typing import Any

# Canonical picker order (UI filter dropdown).
PICKER_CATEGORIES = ("餐點", "點心", "飲料")
DEFAULT_CATEGORY = "餐點"

# Expand/fill may use finer or legacy labels; fold into picker buckets.
_ALIAS_TO_PICKER = {
    "餐點": "餐點",
    "食品": "餐點",
    "主食": "餐點",
    "湯品": "餐點",
    "小吃": "餐點",
    "開胃": "餐點",
    "點心": "點心",
    "甜點": "點心",
    "甜点": "點心",
    "飲料": "飲料",
    "dessert": "點心",
    "snack": "點心",
    "drink": "飲料",
    "beverage": "飲料",
    "main": "餐點",
    "staple": "餐點",
    "food": "餐點",
    "meal": "餐點",
}

_DRINK_RE = re.compile(
    r"(飲料|奶茶|果汁|豆漿|咖啡|可樂|汽水|氣泡水|啤酒|紅酒|白酒|清酒|燒酒|"
    r"奶昔|沙冰|冰沙|smoothie|latte|coffee|tea\b|juice|soda|beer|wine|"
    r"cocktail|shake|牛奶$|優格飲|優酪乳|運動飲料|能量飲料|"
    r"红茶|綠茶|烏龍|花茶|抹茶拿鐵|可可$|熱巧克力)",
    re.I,
)
_SNACK_RE = re.compile(
    r"(點心|甜點|甜点|蛋糕|布丁|冰淇淋|雪糕|霜淇淋|巧克力蛋糕|餅乾|曲奇|馬卡龍|"
    r"慕斯|布朗尼|甜甜圈|蛋塔|蛋撻|豆花|仙草|愛玉|麻糬|和菓子|糖葫蘆|"
    r"奶酪|芝士蛋糕|提拉米蘇|鬆餅|華夫|可麗餅|泡芙|舒芙蕾|焦糖布丁|"
    r"dessert|cake|pudding|cookie|brownie|donut|doughnut|macaron|"
    r"tiramisu|mousse|parfait|gelato|icecream|ice\s*cream|waffle|crepe|"
    r"pastry|tart(?!\s*ar)|mochi|菓子|snack)",
    re.I,
)


def normalize_category(raw: str | None) -> str:
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_CATEGORY
    mapped = _ALIAS_TO_PICKER.get(text) or _ALIAS_TO_PICKER.get(text.lower())
    if mapped in PICKER_CATEGORIES:
        return mapped
    if text in PICKER_CATEGORIES:
        return text
    return DEFAULT_CATEGORY


def classify_recipe_category(
    name: str | None,
    *,
    recipe_text: str | None = None,
    hint: str | None = None,
    use_model: bool | None = None,
) -> str:
    """Return 餐點 / 點心 / 飲料.

    Priority: explicit hint → keyword on name/recipe → optional model → 餐點.
    """
    if hint:
        return normalize_category(hint)

    blob = f"{name or ''} {recipe_text or ''}".strip()
    if not blob:
        return DEFAULT_CATEGORY

    # Drink before snack so 「奶茶蛋糕」 still drinks if name is drink-led;
    # prefer name-only signals when both match.
    name_only = str(name or "").strip()
    if name_only and _DRINK_RE.search(name_only):
        return "飲料"
    if name_only and _SNACK_RE.search(name_only):
        return "點心"
    if _DRINK_RE.search(blob):
        return "飲料"
    if _SNACK_RE.search(blob):
        return "點心"

    if use_model is None:
        use_model = (os.getenv("RECIPE_CATEGORY_USE_MODEL") or "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
    if use_model:
        guessed = _optional_model_classify(name_only or blob)
        if guessed:
            return guessed
    return DEFAULT_CATEGORY


def _optional_model_classify(text: str) -> str | None:
    """Best-effort Qwen one-shot; never raises; None → caller defaults to 餐點."""
    try:
        from .recipe_translate import has_qwen_key, _qwen_generate_json
    except Exception:
        return None
    if not has_qwen_key() or not text:
        return None
    prompt = (
        "Classify this dish into exactly one Chinese label: 餐點, 點心, or 飲料. "
        "Soups, snacks-as-meals, savory meals → 餐點. Desserts/sweets/snacks → 點心. "
        "Drinks/beverages → 飲料. Reply JSON {\"category\":\"餐點\"}.\n"
        f"Dish: {text[:200]}"
    )
    try:
        data = _qwen_generate_json(prompt)
        if isinstance(data, dict):
            return normalize_category(data.get("category"))
    except Exception:
        return None
    return None


def sort_key_for_picker(category: str | None) -> int:
    cat = normalize_category(category)
    try:
        return PICKER_CATEGORIES.index(cat)
    except ValueError:
        return 0


def group_rows_for_picker(rows: list[dict[str, Any]], *, label_key: str = "name") -> list[dict[str, Any]]:
    """Return [{category, items}] in 餐點→點心→飲料 order; skip empty groups."""
    buckets: dict[str, list[dict[str, Any]]] = {c: [] for c in PICKER_CATEGORIES}
    for row in rows:
        cat = normalize_category(row.get("category"))
        buckets[cat].append(row)
    out = []
    for cat in PICKER_CATEGORIES:
        items = buckets[cat]
        if items:
            out.append({"category": cat, "items": items})
    return out
