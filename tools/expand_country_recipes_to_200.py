# -*- coding: utf-8 -*-
"""Grow each catalog_recipes country toward TARGET (~200) stem-only dishes.

Pipeline:
  1) Wikipedia harvest (cached) for country dish titles
  2) Curated cuisine extras (tools/data/cuisine_dishes_extra.json) + fill pools
  3) Related-pool merge when still short (no ·suffix / (tag) invent)
  4) Insert with full Recipe columns (text + soft nutrients) + Foods stubs
  5) Optional schedule_recipe_column_backfill when module present
  6) Checkpoint JSON for resume; --limit / --offset / --countries for batches

Usage:
  python tools/expand_country_recipes_to_200.py --report-only
  python tools/expand_country_recipes_to_200.py --countries Albania Taiwan --target 200
  python tools/expand_country_recipes_to_200.py --limit 5 --skip-export
  python tools/expand_country_recipes_to_200.py --resume
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import fill_recipes_per_country as fr  # noqa: E402
import wiki_dish_harvest as harvest  # noqa: E402
from app.db import connect  # noqa: E402
from app.recipe_ensure import ALLERGEN_FOODS, format_ingredients, _normalize_grams  # noqa: E402
from app.recipes import recipe_name_base  # noqa: E402
from app.shared_catalog import (  # noqa: E402
    COLUMN_FIELDS,
    NUTRIENT_FIELDS,
    append_missing_foods,
    export_foods_xls,
    export_recipes_xls,
    insert_recipe,
    invalidate_foods_mysql_cache,
    invalidate_recipe_mysql_cache,
)

TARGET_DEFAULT = 200
STATE_PATH = ROOT / "logs" / "country_recipe_200" / "expand_state.json"
LOG_PATH = ROOT / "logs" / "country_recipe_200" / "expand.log"
EXTRAS_PATH = ROOT / "tools" / "data" / "cuisine_dishes_extra.json"
NUT_KEYS = [f for f, _ in NUTRIENT_FIELDS]

# Map missing high-traffic countries onto cuisine pools.
EXTRA_COUNTRY_POOL = {
    "China": "china",
    "Japan": "japan",
    "Taiwan": "china_hk",
    "Global": "generic",
    "South Korea": "korea",
    "Korea": "korea",
}

RELATED_POOLS = {
    "balkans": ["eastern_europe", "italy", "middle_east", "generic"],
    "pacific": ["se_asia", "usa", "generic", "british"],
    "china": ["china_hk", "japan", "se_asia", "generic"],
    "china_hk": ["china", "se_asia", "japan", "generic"],
    "japan": ["korea", "china", "generic"],
    "korea": ["japan", "china", "generic"],
    "generic": ["china", "usa", "british", "italy", "france"],
    "usa": ["british", "mesoamerica", "generic"],
    "macau": ["china_hk", "china", "spain", "generic"],
}

# Soft nutrients from teaching table (same approach as _add_100_per_country).
_spec = importlib.util.spec_from_file_location(
    "fill_recipe_nutrients", ROOT / "_fill_recipe_nutrients.py"
)
_nut = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_nut)

EXTRA_ALIASES = {
    "薑": "生薑",
    "白菜": "大白菜",
    "起司": "起司",
    "雞蛋": "雞蛋",
    "味噌": "味噌",
    "海苔": "海苔",
    "醬油": "醬油",
    "麻油": "麻油",
    "花生油": "花生油",
    "橄欖油": "橄欖油",
    "優格": "優格",
    "奶油": "奶油",
    "牛奶": "牛奶",
    "食鹽": "食鹽",
    "辣椒": "辣椒",
    "蝦": "蝦",
    "羊肉": "羊肉",
    "牛肉": "牛肉",
    "豬肉": "豬肉",
    "雞肉": "雞肉",
    "鮭魚": "鮭魚",
    "鱸魚": "鱸魚",
    "椰漿": "椰漿",
    "豆腐": "豆腐",
    "蔥": "蔥",
    "大蒜": "大蒜",
    "洋蔥": "洋蔥",
    "番茄": "番茄",
    "胡蘿蔔": "胡蘿蔔",
    "馬鈴薯": "馬鈴薯",
    "粳米": "粳米",
    "小麥": "小麥",
    "玉米": "玉米",
    "菠菜": "菠菜",
    "甜椒": "甜椒",
    "香菜": "香菜",
    "檸檬": "檸檬",
    "蘋果": "蘋果",
    "黃瓜": "黃瓜",
    "核桃": "核桃",
    "花生": "花生",
}


def setup_log() -> logging.Logger:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("expand200")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(fh)
    log.addHandler(sh)
    return log


def apply_country_pool_patches() -> None:
    for country, pool in EXTRA_COUNTRY_POOL.items():
        fr.COUNTRY_POOL[country] = pool


def load_extras() -> dict[str, list[dict]]:
    if not EXTRAS_PATH.is_file():
        return {}
    return json.loads(EXTRAS_PATH.read_text(encoding="utf-8"))


def soft_nutrients(recipe_text: str) -> dict[str, float | None]:
    out: dict[str, float | None] = {k: None for k in NUT_KEYS}
    text = (recipe_text or "").strip()
    if not text:
        return out
    food_table = _nut.N
    sums = [0.0] * len(_nut.HEADERS)
    any_hit = False
    for chunk in text.split("、"):
        try:
            parts = _nut.parse_recipe(chunk)
        except Exception:
            continue
        for name, grams in parts:
            row = food_table.get(name)
            if row is None:
                alt = EXTRA_ALIASES.get(name) or fr._ING_ALIASES.get(name)
                row = food_table.get(alt) if alt else None
            if row is None:
                continue
            any_hit = True
            factor = float(grams) / 100.0
            for i, raw in enumerate(row):
                sums[i] += float(raw) * factor * float(_nut.TO_G[i])
    if not any_hit:
        return out
    values = [round(v, int(_nut.DIGITS[i])) for i, v in enumerate(sums)]
    for key, val in zip(NUT_KEYS, values):
        out[key] = val
    return out


def resolve_ing(name: str, food_set: set[str]) -> str:
    if name in food_set:
        return name
    for table in (EXTRA_ALIASES, fr._ING_ALIASES):
        alt = table.get(name)
        if alt and (alt in food_set or alt in _nut.N):
            return alt
    if name in _nut.N:
        return name
    return EXTRA_ALIASES.get(name) or fr._ING_ALIASES.get(name) or name


def build_pairs(country: str, food_set: set[str], dish_idx: int) -> list[tuple[str, int]]:
    base = fr.CUISINE_ING[fr.cuisine_for(country)]
    rot = dish_idx % len(base)
    rotated = base[rot:] + base[:rot]
    pairs = [(resolve_ing(n, food_set), g) for n, g in rotated[:8]]
    seen: dict[str, int] = {}
    for n, g in pairs:
        seen.setdefault(n, g)
    return _normalize_grams(list(seen.items()), total=500)


def load_state() -> dict:
    if not STATE_PATH.is_file():
        return {"version": 1, "countries": {}, "started_at": None}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"version": 1, "countries": {}, "started_at": None}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def country_names_stemmed(country: str) -> set[str]:
    """Existing stems + raw names (casefold) for dedupe."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name_zh, name_en, name_ja, name_ko FROM catalog_recipes WHERE country=%s",
                (country,),
            )
            rows = cur.fetchall() or []
    finally:
        conn.close()
    out: set[str] = set()
    for row in rows:
        for key in ("name_zh", "name_en", "name_ja", "name_ko"):
            val = (row.get(key) or "").strip()
            if not val:
                continue
            out.add(val.casefold())
            stem = recipe_name_base(val)
            if stem:
                out.add(stem.casefold())
    return out


def country_count(country: str) -> int:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS c FROM catalog_recipes WHERE country=%s", (country,)
            )
            row = cur.fetchone() or {}
            return int(row.get("c") or 0)
    finally:
        conn.close()


def pool_candidates(pool_key: str, extras: dict) -> list[tuple[str, str, str, str, str]]:
    """Return (zh, en, ja, ko, category)."""
    out: list[tuple[str, str, str, str, str]] = []
    seen: set[str] = set()
    for item in fr.POOLS.get(pool_key) or []:
        zh, en = item[0], item[1]
        ja = item[2] if len(item) > 2 else ""
        ko = item[3] if len(item) > 3 else ""
        stem = recipe_name_base(zh) or zh
        if stem.casefold() in seen:
            continue
        seen.add(stem.casefold())
        out.append((stem, en, ja, ko, "主食"))
    for item in extras.get(pool_key) or []:
        zh = recipe_name_base(item.get("name_zh") or "") or (item.get("name_zh") or "")
        en = (item.get("name_en") or zh).strip()
        if not zh or zh.casefold() in seen:
            continue
        seen.add(zh.casefold())
        out.append((zh, en, "", "", item.get("category") or "主食"))
    return out


def wiki_candidates(country: str, log: logging.Logger, enable_web: bool) -> list[tuple[str, str, str, str, str]]:
    if not enable_web:
        cached = harvest.load_cache(country)
        dishes = list((cached or {}).get("dishes") or [])
    else:
        dishes = harvest.harvest_country(country, log=log, min_dishes=60)
    out = []
    seen: set[str] = set()
    for d in dishes:
        en = recipe_name_base(d.get("name_en") or "") or (d.get("name_en") or "")
        zh = recipe_name_base(d.get("name_zh") or "") or (d.get("name_zh") or "")
        if not zh:
            # Prefer Chinese stem; fall back to English stem as name_zh when no zh.
            zh = en
        if not zh:
            continue
        key = zh.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append((zh, en or zh, "", "", d.get("category") or "主食"))
    return out


def collect_candidates(
    country: str,
    need: int,
    extras: dict,
    log: logging.Logger,
    enable_web: bool,
) -> list[tuple[str, str, str, str, str]]:
    pool_key = fr.cuisine_for(country)
    ordered: list[tuple[str, str, str, str, str]] = []
    seen: set[str] = set()

    def add_list(items: list[tuple[str, str, str, str, str]]) -> None:
        for row in items:
            zh = recipe_name_base(row[0]) or row[0]
            if not zh or zh.casefold() in seen:
                continue
            # Reject suffix/tag-looking leftovers
            if "·" in zh or "．" in zh or "(" in zh or "（" in zh:
                continue
            seen.add(zh.casefold())
            ordered.append((zh, row[1], row[2], row[3], row[4]))

    add_list(wiki_candidates(country, log, enable_web))
    add_list(pool_candidates(pool_key, extras))
    for rel in RELATED_POOLS.get(pool_key, ["generic"]):
        if len(ordered) >= need + 80:
            break
        add_list(pool_candidates(rel, extras))
    # Last resort: all extras pools
    if len(ordered) < need + 40:
        for key in extras:
            if len(ordered) >= need + 80:
                break
            add_list(pool_candidates(key, extras))
    return ordered


def make_row(
    country: str,
    zh: str,
    en: str,
    ja: str,
    ko: str,
    category: str,
    pairs: list[tuple[str, int]],
) -> dict:
    recipe = format_ingredients(pairs)
    allergens = "、".join(n for n, _ in pairs if n in ALLERGEN_FOODS)
    top = "、".join(n for n, _ in pairs[:4])
    method = (
        f"教學示範煮法（{country}/{category}）：備齊{'、'.join(n for n, _ in pairs[:5])}等材料，"
        f"依常法清洗切配後加熱至熟透，調味盛盤。請依實際食材調整。"
    )
    benefit = f"教學示範：以{top}搭配，均衡蛋白質與蔬菜，可作日常參考餐。"
    ban = "教學示範：過敏者避開標示過敏原；特殊飲食請諮詢專業人士。"
    nutrient = "、".join(f"{n}:待補" for n, _ in pairs[:4])
    row = {
        "country": country,
        "name_zh": zh,
        "name_en": en,
        "name_ja": ja or "",
        "name_ko": ko or "",
        "recipe": recipe,
        "method": method,
        "benefit": benefit,
        "ban": ban,
        "nutrient": nutrient,
        "allergens": allergens,
    }
    row.update(soft_nutrients(recipe))
    return row


def insert_full(row: dict) -> int | None:
    """Insert recipe with nutrient columns; return recipe_id when available."""
    fields = {f: (row.get(f) or "") for f, _ in COLUMN_FIELDS}
    for f, _ in NUTRIENT_FIELDS:
        v = row.get(f)
        fields[f] = None if v is None or v == "" else float(v)
    inserted = insert_recipe(fields)
    rid = None
    if isinstance(inserted, dict):
        rid = inserted.get("recipe_id") or inserted.get("id")
    return int(rid) if rid is not None else None


def maybe_schedule_backfill(recipe_ids: list[int], log: logging.Logger) -> int:
    try:
        from app.recipe_column_backfill import backfill_recipe_columns
    except Exception:
        log.info("recipe_column_backfill not on this tip; relying on soft nutrient fill")
        return 0
    ok = 0
    for rid in recipe_ids:
        try:
            backfill_recipe_columns(int(rid))
            ok += 1
        except Exception as exc:
            log.warning("backfill %s: %s", rid, exc)
    return ok


def expand_one(
    country: str,
    target: int,
    extras: dict,
    food_set: set[str],
    log: logging.Logger,
    enable_web: bool,
    run_backfill: bool,
) -> dict:
    have = country_count(country)
    if have >= target:
        log.info("SKIP %s already=%s", country, have)
        return {"country": country, "before": have, "added": 0, "after": have, "skipped": True}

    need = target - have
    used = country_names_stemmed(country)
    cands = collect_candidates(country, need, extras, log, enable_web)
    log.info(
        "EXPAND %s have=%s need=%s candidates=%s web=%s",
        country,
        have,
        need,
        len(cands),
        enable_web,
    )

    added = 0
    foods_used: list[str] = []
    new_ids: list[int] = []
    cats = Counter()

    for idx, (zh, en, ja, ko, cat) in enumerate(cands):
        if added >= need:
            break
        stem = recipe_name_base(zh) or zh
        if stem.casefold() in used or zh.casefold() in used or en.casefold() in used:
            continue
        pairs = build_pairs(country, food_set, added + idx)
        row = make_row(country, stem, en, ja, ko, cat, pairs)
        try:
            rid = insert_full(row)
        except Exception as exc:
            log.exception("insert fail %s %s: %s", country, stem, exc)
            continue
        used.add(stem.casefold())
        used.add(en.casefold())
        foods_used.extend(n for n, _ in pairs)
        cats[cat] += 1
        added += 1
        if rid is not None:
            new_ids.append(rid)

    try:
        stubs = append_missing_foods(sorted({f for f in foods_used if f}))
        log.info("%s foods_stubs=%s", country, len(stubs))
    except Exception as exc:
        log.exception("append_missing_foods %s: %s", country, exc)

    if run_backfill and new_ids:
        # Cap synchronous backfill cost; remainder left for soft nutrients already written.
        bf = maybe_schedule_backfill(new_ids[:20], log)
        log.info("%s backfill_ok=%s of %s", country, bf, min(20, len(new_ids)))

    after = country_count(country)
    log.info("OK %s +%s -> %s cats=%s", country, added, after, dict(cats))
    print(f"OK {country} +{added} -> {after} cats={dict(cats)}")
    return {
        "country": country,
        "before": have,
        "added": added,
        "after": after,
        "categories": dict(cats),
        "skipped": False,
        "shortfall": max(0, target - after),
    }


def report(target: int) -> int:
    counts, _ = fr.load_counts_and_names()
    under = [(c, n) for c, n in sorted(counts.items()) if c != "(empty)" and n < target]
    print(f"countries={len(counts)} total={sum(counts.values())} under{target}={len(under)}")
    print(f"need_inserts~{sum(target - n for _, n in under)}")
    for c, n in sorted(under, key=lambda x: (x[1], x[0]))[:30]:
        print(f"  {n:4d}  {c}")
    if len(under) > 30:
        print(f"  ... +{len(under) - 30} more")
    samples = ["Albania", "Taiwan", "Japan", "China", "Global", "Nauru", "United States"]
    print("--- samples ---")
    for s in samples:
        print(f"  {s}: {counts.get(s, 0)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=TARGET_DEFAULT)
    parser.add_argument("--countries", nargs="*", default=None)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0, help="Max underfilled countries this run")
    parser.add_argument("--skip-export", action="store_true")
    parser.add_argument("--export-every", type=int, default=10)
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--no-web", action="store_true", help="Skip live wiki; use cache+pools only")
    parser.add_argument("--backfill", action="store_true", help="Run column backfill on new ids when module exists")
    parser.add_argument("--resume", action="store_true", help="Skip countries already at target in state/DB")
    args = parser.parse_args()

    apply_country_pool_patches()
    log = setup_log()
    t0 = time.time()

    if args.report_only:
        return report(args.target)

    extras = load_extras()
    state = load_state()
    if not state.get("started_at"):
        state["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    state["target"] = args.target

    counts, _ = fr.load_counts_and_names()
    under = sorted(
        ((c, n) for c, n in counts.items() if c and c != "(empty)" and n < args.target),
        key=lambda x: (x[1], x[0]),
    )
    if args.countries:
        wanted = set(args.countries)
        under = [(c, n) for c, n in under if c in wanted]
        # allow explicit countries even if somehow missing from counts
        for c in args.countries:
            if c not in counts:
                under.append((c, 0))
    if args.resume:
        under = [(c, n) for c, n in under if n < args.target]
    if args.offset:
        under = under[args.offset :]
    if args.limit and args.limit > 0:
        under = under[: args.limit]

    food_set = fr.load_food_set()
    log.info(
        "START expand target=%s batch=%s web=%s extras_pools=%s",
        args.target,
        len(under),
        not args.no_web,
        len(extras),
    )
    print(f"batch_countries={len(under)} target={args.target} web={not args.no_web}")

    results = []
    for i, (country, have) in enumerate(under, start=1):
        log.info("[%s/%s] %s have=%s", i, len(under), country, have)
        try:
            res = expand_one(
                country,
                args.target,
                extras,
                food_set,
                log,
                enable_web=not args.no_web,
                run_backfill=args.backfill,
            )
        except Exception as exc:
            log.exception("country failed %s", country)
            res = {"country": country, "before": have, "added": 0, "after": have, "error": str(exc)}
        results.append(res)
        state["countries"][country] = res
        state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        save_state(state)
        # refresh food set lightly every few countries
        if i % 5 == 0:
            food_set = fr.load_food_set()
        if not args.skip_export and args.export_every and i % args.export_every == 0:
            try:
                export_recipes_xls()
                export_foods_xls()
                invalidate_recipe_mysql_cache()
                invalidate_foods_mysql_cache()
                log.info("mid-export after %s countries", i)
            except Exception as exc:
                log.exception("mid-export: %s", exc)

    invalidate_recipe_mysql_cache()
    invalidate_foods_mysql_cache()
    if not args.skip_export:
        rp = export_recipes_xls()
        fp = export_foods_xls()
        log.info("exported %s %s", rp, fp)
        print(f"EXPORTED {rp} {fp}")

    added_total = sum(int(r.get("added") or 0) for r in results)
    short = [r for r in results if int(r.get("shortfall") or 0) > 0]
    log.info(
        "DONE batch=%s added=%s shortfalls=%s elapsed=%.1fs",
        len(results),
        added_total,
        len(short),
        time.time() - t0,
    )
    print(
        f"DONE batch={len(results)} added={added_total} "
        f"shortfalls={len(short)} elapsed={time.time()-t0:.1f}s"
    )
    state["last_batch"] = {
        "countries": len(results),
        "added": added_total,
        "shortfalls": len(short),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    save_state(state)
    return 0 if not short else 1


if __name__ == "__main__":
    raise SystemExit(main())
