# -*- coding: utf-8 -*-
"""Collapse catalog_recipes name variants to one plain stem per country.

Rules (see app.recipes.recipe_name_base):
  - Strip · / . / ． commentary suffixes
  - Strip trailing (tag) / （tag） country/tag variants
  - Fix obvious same-family typos (海顯→海鮮) after normalize

Keeper preference: plain stem row if present; else richest variant renamed to stem.
Remaps user_meals.recipe_id to the keeper, then hard-deletes duplicate rows
(recipe_translations CASCADE). Exports Recipe.xls when applying.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import connect  # noqa: E402
from app.recipes import recipe_name_base  # noqa: E402
from app.shared_catalog import (  # noqa: E402
    best_effort_export,
    invalidate_recipe_mysql_cache,
)


def _label(row: dict[str, Any]) -> str:
    return str(row.get("name_zh") or "").strip()


def _richness(row: dict[str, Any]) -> tuple:
    """Higher is better when choosing among non-plain variants."""
    filled = 0
    for key in ("recipe", "method", "benefit", "ban", "nutrient", "allergens"):
        if str(row.get(key) or "").strip():
            filled += 1
    nutrients = 0
    for key in (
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
    ):
        if row.get(key) is not None:
            nutrients += 1
    try:
        rid = int(row.get("recipe_id") or 0)
    except (TypeError, ValueError):
        rid = 0
    # Prefer richer content, then lower id for stability.
    return (filled, nutrients, -rid)


def _keeper_rank(row: dict[str, Any], stem: str) -> tuple:
    """Lower is better — mirrors list dedupe: plain stem first."""
    label = _label(row)
    is_plain = 0 if label == stem else 1
    rich = _richness(row)
    # Invert richness so lower tuples win: use negatives.
    return (is_plain, -rich[0], -rich[1], -rich[2])


def _load_rows(country: str | None = None) -> list[dict[str, Any]]:
    conn = connect()
    try:
        with conn.cursor() as cur:
            if country:
                cur.execute(
                    """
                    SELECT recipe_id, country, name_zh, name_en, name_ja, name_ko,
                           recipe, method, benefit, ban, nutrient, allergens,
                           kcal, fiber_g, calcium_g, iron_g, zinc_g, iodine_g,
                           selenium_g, vitamin_b_g, vitamin_c_g, vitamin_d_g,
                           carb_g, protein_g, fat_g, water_g
                    FROM catalog_recipes WHERE country=%s
                    """,
                    (country,),
                )
            else:
                cur.execute(
                    """
                    SELECT recipe_id, country, name_zh, name_en, name_ja, name_ko,
                           recipe, method, benefit, ban, nutrient, allergens,
                           kcal, fiber_g, calcium_g, iron_g, zinc_g, iodine_g,
                           selenium_g, vitamin_b_g, vitamin_c_g, vitamin_d_g,
                           carb_g, protein_g, fat_g, water_g
                    FROM catalog_recipes
                    """
                )
            return list(cur.fetchall() or [])
    finally:
        conn.close()


def _group_rows(rows: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        country = str(row.get("country") or "").strip()
        stem = recipe_name_base(_label(row))
        if not stem:
            continue
        key = (country.casefold(), stem.casefold())
        groups[key].append(row)
    return groups


def plan_dedupe(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return actions: keep/rename/drop per stem group that needs work."""
    groups = _group_rows(rows)
    actions: list[dict[str, Any]] = []
    for (_ck, _sk), members in groups.items():
        stem = recipe_name_base(_label(members[0]))
        # Prefer stem derived from a plain member when present.
        for m in members:
            if _label(m) == recipe_name_base(_label(m)):
                stem = _label(m)
                break
            cand = recipe_name_base(_label(m))
            if cand:
                stem = cand
        needs = len(members) > 1 or any(_label(m) != stem for m in members)
        if not needs:
            continue
        ranked = sorted(members, key=lambda r: _keeper_rank(r, stem))
        keeper = ranked[0]
        drop_ids = [int(r["recipe_id"]) for r in ranked[1:]]
        actions.append(
            {
                "country": str(keeper.get("country") or ""),
                "stem": stem,
                "keep_id": int(keeper["recipe_id"]),
                "keep_name": _label(keeper),
                "rename": _label(keeper) != stem,
                "drop_ids": drop_ids,
                "drop_names": [_label(r) for r in ranked[1:]],
                "group_size": len(members),
            }
        )
    actions.sort(key=lambda a: (a["country"], a["stem"]))
    return actions


def _remap_meals(cur, old_id: int, new_id: int, new_name: str) -> int:
    cur.execute(
        """
        UPDATE user_meals
        SET recipe_id=%s, recipe_name=%s
        WHERE recipe_id=%s
        """,
        (new_id, new_name, old_id),
    )
    return int(cur.rowcount or 0)


def apply_actions(actions: list[dict[str, Any]], *, export: bool = True) -> dict[str, int]:
    renamed = 0
    dropped = 0
    meals_remapped = 0
    conn = connect(autocommit=False)
    try:
        with conn.cursor() as cur:
            for action in actions:
                keep_id = int(action["keep_id"])
                stem = action["stem"]
                if action["rename"]:
                    # Rename via shared helper after commit batch is awkward;
                    # do SQL here then invalidate once.
                    cur.execute(
                        """
                        UPDATE catalog_recipes
                        SET name_zh=%s,
                            name_en=CASE
                              WHEN name_en IS NULL OR name_en='' THEN name_en
                              ELSE name_en
                            END
                        WHERE recipe_id=%s
                        """,
                        (stem, keep_id),
                    )
                    # Also stem-clean other language titles when they share suffix noise.
                    cur.execute(
                        "SELECT name_en, name_ja, name_ko FROM catalog_recipes WHERE recipe_id=%s",
                        (keep_id,),
                    )
                    langs = cur.fetchone() or {}
                    updates = {}
                    for field in ("name_en", "name_ja", "name_ko"):
                        raw = str(langs.get(field) or "").strip()
                        if not raw:
                            continue
                        base = recipe_name_base(raw)
                        if base and base != raw:
                            updates[field] = base
                    if updates:
                        sets = ", ".join(f"`{k}`=%s" for k in updates)
                        cur.execute(
                            f"UPDATE catalog_recipes SET {sets} WHERE recipe_id=%s",
                            [*updates.values(), keep_id],
                        )
                    renamed += 1
                for drop_id in action["drop_ids"]:
                    meals_remapped += _remap_meals(cur, drop_id, keep_id, stem)
                    cur.execute(
                        "DELETE FROM catalog_recipes WHERE recipe_id=%s",
                        (drop_id,),
                    )
                    dropped += int(cur.rowcount or 0)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    invalidate_recipe_mysql_cache()
    if export:
        best_effort_export("recipes")
    return {
        "groups": len(actions),
        "renamed": renamed,
        "dropped": dropped,
        "meals_remapped": meals_remapped,
    }


def country_counts(rows: list[dict[str, Any]], countries: list[str]) -> dict[str, int]:
    out = {c: 0 for c in countries}
    for row in rows:
        c = str(row.get("country") or "")
        if c in out:
            out[c] += 1
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply deletes/renames")
    parser.add_argument("--country", default="", help="Limit to one country")
    parser.add_argument(
        "--report",
        default="",
        help="Optional JSON path for the plan / result summary",
    )
    args = parser.parse_args()
    country = args.country.strip() or None
    rows = _load_rows(country)
    before_total = len(rows)
    sample_countries = ["Albania", "Taiwan"]
    before_samples = country_counts(rows, sample_countries)
    actions = plan_dedupe(rows)
    drop_n = sum(len(a["drop_ids"]) for a in actions)
    rename_n = sum(1 for a in actions if a["rename"])
    summary: dict[str, Any] = {
        "before_total": before_total,
        "before_samples": before_samples,
        "groups": len(actions),
        "would_drop": drop_n,
        "would_rename": rename_n,
        "apply": bool(args.apply),
        "sample_actions": actions[:12],
    }
    print(
        f"before={before_total} groups={len(actions)} "
        f"drop={drop_n} rename={rename_n} samples={before_samples}"
    )
    if args.apply:
        result = apply_actions(actions, export=True)
        after_rows = _load_rows(country)
        summary["result"] = result
        summary["after_total"] = len(after_rows)
        summary["after_samples"] = country_counts(after_rows, sample_countries)
        print(
            f"after={summary['after_total']} result={result} "
            f"samples={summary['after_samples']}"
        )
    if args.report:
        Path(args.report).write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
