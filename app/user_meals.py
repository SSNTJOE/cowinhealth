"""Logged meals + daily nutrient totals vs HPA targets. Teaching demo only."""

from __future__ import annotations

import json
from calendar import monthrange
from datetime import date, datetime, timedelta

from .advice import google_recipe_method_url, recipe_method_search_query
from .db import connect
from .health_flags import user_allergies, user_conditions
from .nutrient_targets import (
    NUTRIENT_KEYS,
    RECIPE_NUTRIENT_HEADERS,
    RECIPE_TO_TARGET,
    chart_labels,
    empty_totals,
    lookup_targets,
    progress_map,
    sum_nutrient_maps,
    surplus_map,
)
from .recipes import localized_name, recipe_by_id, recipe_nutrient_map


MEAL_SLOTS = ("早餐", "午餐", "晚餐", "點心", "餐點")
# 「餐點」可同日多筆；其餘固定餐次預設覆寫同 slot。
MULTI_ENTRY_SLOTS = frozenset({"餐點"})
MEAL_SLOT_ORDER = ("早餐", "午餐", "晚餐", "點心", "餐點")


def _parse_day(value: str | date | None) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    if not text:
        return date.today()
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("日期格式請用 YYYY-MM-DD") from exc


def _normalize_slot(slot: str | None) -> str:
    raw = str(slot or "").strip()
    if raw in MEAL_SLOTS:
        return raw
    aliases = {
        "breakfast": "早餐",
        "lunch": "午餐",
        "dinner": "晚餐",
        "snack": "點心",
        "meal": "餐點",
        "custom": "餐點",
        "extra": "餐點",
        "other": "餐點",
        "morning": "早餐",
        "noon": "午餐",
        "night": "晚餐",
        "中餐": "午餐",
    }
    # Chinese aliases are exact; English aliases are lowercased keys.
    if raw in aliases:
        return aliases[raw]
    return aliases.get(raw.lower(), "午餐")


def slot_allows_multiple(slot: str | None) -> bool:
    return _normalize_slot(slot) in MULTI_ENTRY_SLOTS


def _parse_servings(value) -> float:
    try:
        servings = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("份量不正確") from exc
    if servings <= 0 or servings > 20:
        raise ValueError("份量需介於 0 與 20 之間")
    return round(servings, 2)


def _scale_nutrients(base: dict[str, float], servings: float) -> dict[str, float]:
    return {key: round(float(base.get(key) or 0.0) * servings, 6) for key in NUTRIENT_KEYS}


def _loads_nutrients(raw) -> dict[str, float]:
    if isinstance(raw, dict):
        data = raw
    else:
        try:
            data = json.loads(raw or "{}")
        except (TypeError, json.JSONDecodeError):
            data = {}
    out = empty_totals()
    for key in NUTRIENT_KEYS:
        try:
            out[key] = float(data.get(key) or 0.0)
        except (TypeError, ValueError):
            out[key] = 0.0
    return out


def _meal_recipe_affiliate(recipe_id) -> dict | None:
    """Attach catalog recipe affiliate CTA when the meal points at a recipe row."""
    if recipe_id is None or recipe_id == "":
        return None
    try:
        from .affiliate import affiliate_payload_from_join
        from .recipes import recipe_by_id

        recipe = recipe_by_id(recipe_id)
    except Exception:
        return None
    if not recipe:
        return None
    aff = recipe.get("affiliate") if isinstance(recipe.get("affiliate"), dict) else None
    if aff and aff.get("go_url"):
        return aff
    return affiliate_payload_from_join(recipe)


def _display_recipe_name(row: dict, lang: str = "zh") -> str:
    """Prefer catalog name_zh/en/ja/ko for the UI lang; fall back to stored meal label."""
    stored = str(row.get("recipe_name") or "").strip()
    recipe_id = row.get("recipe_id")
    if recipe_id is None or recipe_id == "":
        return stored
    try:
        recipe = recipe_by_id(recipe_id)
    except Exception:
        recipe = None
    if not recipe:
        return stored
    return str(localized_name(recipe, lang) or stored).strip() or stored


def _serialize_meal(
    row: dict,
    *,
    conditions: list[str] | None = None,
    allergies: list[str] | None = None,
    lang: str = "zh",
) -> dict:
    name = _display_recipe_name(row, lang)
    method_query = ""
    method_url = ""
    if str(name).strip():
        method_query = recipe_method_search_query(name, conditions, allergies)
        method_url = google_recipe_method_url(method_query) if method_query else ""
    recipe_id = int(row["recipe_id"]) if row.get("recipe_id") is not None else None
    return {
        "meal_id": int(row["meal_id"]),
        "meal_date": row["meal_date"].strftime("%Y-%m-%d")
        if hasattr(row["meal_date"], "strftime")
        else str(row["meal_date"])[:10],
        "meal_slot": row.get("meal_slot") or "午餐",
        "recipe_id": recipe_id,
        "recipe_name": name,
        "country": row.get("country") or "",
        "servings": float(row["servings"]) if row.get("servings") is not None else 1.0,
        "nutrients": _loads_nutrients(row.get("nutrients_json")),
        "method_query": method_query,
        "method_url": method_url,
        "affiliate": _meal_recipe_affiliate(recipe_id),
        "created_at": row["created_at"].isoformat(sep=" ", timespec="seconds")
        if hasattr(row.get("created_at"), "isoformat")
        else str(row.get("created_at") or ""),
    }


def list_meals(
    user_id: str,
    day: str | date | None = None,
    *,
    user: dict | None = None,
    conditions: list[str] | None = None,
    allergies: list[str] | None = None,
    lang: str = "zh",
) -> list[dict]:
    meal_day = _parse_day(day)
    conds = list(conditions) if conditions is not None else user_conditions(user)
    algs = list(allergies) if allergies is not None else user_allergies(user)
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT meal_id, meal_date, meal_slot, recipe_id, recipe_name, country,
                       servings, nutrients_json, created_at
                FROM user_meals
                WHERE user_id = %s AND meal_date = %s
                ORDER BY FIELD(meal_slot, '早餐', '午餐', '晚餐', '點心', '餐點'), meal_id
                """,
                (user_id, meal_day),
            )
            rows = cur.fetchall() or []
    finally:
        conn.close()
    return [
        _serialize_meal(row, conditions=conds, allergies=algs, lang=lang)
        for row in rows
    ]


def add_meal(
    user_id: str,
    *,
    recipe_id: int | str,
    meal_date: str | date | None = None,
    meal_slot: str | None = None,
    servings: float | str = 1,
    lang: str = "zh",
    replace_slot: bool = True,
) -> dict:
    """Log a meal. Fixed slots (早餐/午餐/晚餐/點心) default to replacing the
    same user/date/slot so changing that slot redraws day totals cleanly.
    「餐點」 always appends (multiple entries per day).
    """
    day = _parse_day(meal_date)
    slot = _normalize_slot(meal_slot)
    if slot in MULTI_ENTRY_SLOTS:
        replace_slot = False
    amount = _parse_servings(servings)
    row = recipe_by_id(recipe_id)
    if not row:
        raise ValueError("找不到食譜")
    base = recipe_nutrient_map(row)
    nutrients = _scale_nutrients(base, amount)
    # Store canonical Chinese title; API serializes localized name for the UI lang.
    name = str(row.get("name_zh") or localized_name(row, "zh") or localized_name(row, lang) or "").strip()
    country = row.get("country") or ""
    conn = connect()
    try:
        with conn.cursor() as cur:
            if replace_slot:
                cur.execute(
                    """
                    DELETE FROM user_meals
                    WHERE user_id = %s AND meal_date = %s AND meal_slot = %s
                    """,
                    (user_id, day, slot),
                )
            cur.execute(
                """
                INSERT INTO user_meals
                  (user_id, meal_date, meal_slot, recipe_id, recipe_name, country,
                   servings, nutrients_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    day,
                    slot,
                    int(row["id"]),
                    name,
                    country,
                    amount,
                    json.dumps(nutrients, ensure_ascii=False),
                ),
            )
            meal_id = int(cur.lastrowid)
            cur.execute(
                """
                SELECT meal_id, meal_date, meal_slot, recipe_id, recipe_name, country,
                       servings, nutrients_json, created_at
                FROM user_meals WHERE meal_id = %s
                """,
                (meal_id,),
            )
            saved = cur.fetchone()
            cur.execute(
                "SELECT conditions_json, allergies_json, medical_history FROM users WHERE user_id = %s",
                (user_id,),
            )
            profile_row = cur.fetchone() or {}
    finally:
        conn.close()
    return _serialize_meal(
        saved,
        conditions=user_conditions(profile_row),
        allergies=user_allergies(profile_row),
        lang=lang,
    )


def update_meal(
    user_id: str,
    meal_id: int,
    *,
    recipe_id: int | str | None = None,
    meal_date: str | date | None = None,
    meal_slot: str | None = None,
    servings: float | str | None = None,
    lang: str = "zh",
) -> dict:
    """Edit an existing meal row (recipe / date / slot / servings)."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT meal_id, meal_date, meal_slot, recipe_id, recipe_name, country,
                       servings, nutrients_json, created_at
                FROM user_meals
                WHERE meal_id = %s AND user_id = %s
                """,
                (int(meal_id), user_id),
            )
            existing = cur.fetchone()
            if not existing:
                raise ValueError("找不到這筆飲食紀錄")

            day = _parse_day(meal_date) if meal_date is not None else existing["meal_date"]
            if isinstance(day, str):
                day = _parse_day(day)
            slot = (
                _normalize_slot(meal_slot)
                if meal_slot is not None and str(meal_slot).strip() != ""
                else (existing.get("meal_slot") or "午餐")
            )
            amount = (
                _parse_servings(servings)
                if servings is not None and str(servings).strip() != ""
                else float(existing["servings"] if existing.get("servings") is not None else 1.0)
            )

            use_recipe_id = existing.get("recipe_id")
            if recipe_id is not None and str(recipe_id).strip() != "":
                use_recipe_id = recipe_id
            row = recipe_by_id(use_recipe_id) if use_recipe_id is not None else None
            if not row:
                raise ValueError("找不到食譜")
            base = recipe_nutrient_map(row)
            nutrients = _scale_nutrients(base, amount)
            name = str(
                row.get("name_zh") or localized_name(row, "zh") or localized_name(row, lang) or ""
            ).strip()
            country = row.get("country") or ""

            # Fixed slots still keep a single row when editing into them.
            if slot not in MULTI_ENTRY_SLOTS:
                cur.execute(
                    """
                    DELETE FROM user_meals
                    WHERE user_id = %s AND meal_date = %s AND meal_slot = %s
                      AND meal_id <> %s
                    """,
                    (user_id, day, slot, int(meal_id)),
                )

            cur.execute(
                """
                UPDATE user_meals
                SET meal_date = %s,
                    meal_slot = %s,
                    recipe_id = %s,
                    recipe_name = %s,
                    country = %s,
                    servings = %s,
                    nutrients_json = %s
                WHERE meal_id = %s AND user_id = %s
                """,
                (
                    day,
                    slot,
                    int(row["id"]),
                    name,
                    country,
                    amount,
                    json.dumps(nutrients, ensure_ascii=False),
                    int(meal_id),
                    user_id,
                ),
            )
            cur.execute(
                """
                SELECT meal_id, meal_date, meal_slot, recipe_id, recipe_name, country,
                       servings, nutrients_json, created_at
                FROM user_meals WHERE meal_id = %s
                """,
                (int(meal_id),),
            )
            saved = cur.fetchone()
            cur.execute(
                "SELECT conditions_json, allergies_json, medical_history FROM users WHERE user_id = %s",
                (user_id,),
            )
            profile_row = cur.fetchone() or {}
    finally:
        conn.close()
    return _serialize_meal(
        saved,
        conditions=user_conditions(profile_row),
        allergies=user_allergies(profile_row),
        lang=lang,
    )


def delete_meal(user_id: str, meal_id: int) -> bool:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM user_meals WHERE meal_id = %s AND user_id = %s",
                (int(meal_id), user_id),
            )
            return cur.rowcount > 0
    finally:
        conn.close()


def day_summary(
    user_id: str,
    user: dict,
    day: str | date | None = None,
    *,
    lang: str = "zh",
) -> dict:
    meal_day = _parse_day(day)
    meals = list_meals(user_id, meal_day, user=user, lang=lang)
    totals = sum_nutrient_maps([m.get("nutrients") for m in meals])
    age = user.get("age")
    if age is None and user.get("birth_year"):
        age = datetime.now().year - int(user["birth_year"])
    targets_payload = lookup_targets(age, user.get("gender"))
    targets = targets_payload["targets"]
    surplus = surplus_map(totals, targets)
    progress = progress_map(totals, targets)
    return {
        "date": meal_day.strftime("%Y-%m-%d"),
        "meals": meals,
        "meal_count": len(meals),
        "totals": totals,
        "targets": targets,
        "ranges": targets_payload["ranges"],
        "surplus": surplus,
        "progress": progress,
        "age_band": targets_payload["age_band"],
        "gender": targets_payload["gender"],
        "group": targets_payload["group"],
        "nutrient_keys": list(NUTRIENT_KEYS),
        "chart_labels": chart_labels(),
        "recipe_headers": list(RECIPE_NUTRIENT_HEADERS),
        "recipe_to_target": dict(RECIPE_TO_TARGET),
        "disclaimer": targets_payload["disclaimer"],
    }


def month_overview(user_id: str, user: dict, year: int, month: int) -> dict:
    if month < 1 or month > 12:
        raise ValueError("月份不正確")
    last_day = monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last_day)
    age = user.get("age")
    if age is None and user.get("birth_year"):
        age = datetime.now().year - int(user["birth_year"])
    targets_payload = lookup_targets(age, user.get("gender"))
    kcal_key = "每日熱量(大卡)"
    kcal_target = float(targets_payload["targets"].get(kcal_key) or 0.0)

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT meal_date, nutrients_json
                FROM user_meals
                WHERE user_id = %s AND meal_date BETWEEN %s AND %s
                ORDER BY meal_date, meal_id
                """,
                (user_id, start, end),
            )
            rows = cur.fetchall() or []
    finally:
        conn.close()

    by_day: dict[str, list[dict[str, float]]] = {}
    for row in rows:
        day_key = (
            row["meal_date"].strftime("%Y-%m-%d")
            if hasattr(row["meal_date"], "strftime")
            else str(row["meal_date"])[:10]
        )
        by_day.setdefault(day_key, []).append(_loads_nutrients(row.get("nutrients_json")))

    targets = targets_payload["targets"]
    days = []
    for day_num in range(1, last_day + 1):
        day_key = f"{year:04d}-{month:02d}-{day_num:02d}"
        parts = by_day.get(day_key) or []
        totals = sum_nutrient_maps(parts)
        surplus = surplus_map(totals, targets)
        kcal = float(totals.get(kcal_key) or 0.0)
        pct = round(100.0 * kcal / kcal_target, 1) if kcal_target > 0 else None
        days.append(
            {
                "date": day_key,
                "meal_count": len(parts),
                "kcal": kcal,
                "kcal_pct": pct,
                "has_meals": bool(parts),
                "totals": totals,
                "surplus": surplus,
            }
        )
    return {
        "year": year,
        "month": month,
        "days": days,
        "kcal_target": kcal_target,
        "targets": dict(targets),
        "nutrient_keys": list(NUTRIENT_KEYS),
        "chart_labels": chart_labels(),
        "age_band": targets_payload["age_band"],
        "gender": targets_payload["gender"],
        "disclaimer": targets_payload["disclaimer"],
    }


def trend_overview(user_id: str, user: dict, days: int = 90) -> dict:
    """Nutrient-gap trend window (default 90 days), not limited to calendar month.

    Returns the same day-shaped payload the chart already consumes, but only for
    days that have meals inside the lookback window (plus empty padding skipped
    by the client ``has_meals`` filter).
    """
    window = max(1, min(int(days or 90), 365))
    end = date.today()
    start = end - timedelta(days=window - 1)
    age = user.get("age")
    if age is None and user.get("birth_year"):
        age = datetime.now().year - int(user["birth_year"])
    targets_payload = lookup_targets(age, user.get("gender"))
    kcal_key = "每日熱量(大卡)"
    kcal_target = float(targets_payload["targets"].get(kcal_key) or 0.0)
    targets = targets_payload["targets"]

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT meal_date, nutrients_json
                FROM user_meals
                WHERE user_id = %s AND meal_date BETWEEN %s AND %s
                ORDER BY meal_date, meal_id
                """,
                (user_id, start, end),
            )
            rows = cur.fetchall() or []
    finally:
        conn.close()

    by_day: dict[str, list[dict[str, float]]] = {}
    for row in rows:
        day_key = (
            row["meal_date"].strftime("%Y-%m-%d")
            if hasattr(row["meal_date"], "strftime")
            else str(row["meal_date"])[:10]
        )
        by_day.setdefault(day_key, []).append(_loads_nutrients(row.get("nutrients_json")))

    days_out = []
    cursor = start
    while cursor <= end:
        day_key = cursor.strftime("%Y-%m-%d")
        parts = by_day.get(day_key) or []
        totals = sum_nutrient_maps(parts)
        surplus = surplus_map(totals, targets)
        kcal = float(totals.get(kcal_key) or 0.0)
        pct = round(100.0 * kcal / kcal_target, 1) if kcal_target > 0 else None
        days_out.append(
            {
                "date": day_key,
                "meal_count": len(parts),
                "kcal": kcal,
                "kcal_pct": pct,
                "has_meals": bool(parts),
                "totals": totals,
                "surplus": surplus,
            }
        )
        cursor += timedelta(days=1)

    return {
        "days_window": window,
        "start": start.strftime("%Y-%m-%d"),
        "end": end.strftime("%Y-%m-%d"),
        "days": days_out,
        "kcal_target": kcal_target,
        "targets": dict(targets),
        "nutrient_keys": list(NUTRIENT_KEYS),
        "chart_labels": chart_labels(),
        "age_band": targets_payload["age_band"],
        "gender": targets_payload["gender"],
        "disclaimer": targets_payload["disclaimer"],
    }
