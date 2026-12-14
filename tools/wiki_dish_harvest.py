# -*- coding: utf-8 -*-
"""Rate-limited Wikipedia harvest of country dish titles (stem candidates).

Caches JSON under logs/country_recipe_200/dish_cache/<country>.json so expand
jobs can resume without re-hitting the API.
"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "logs" / "country_recipe_200" / "dish_cache"
USER_AGENT = "HealthingCatalogExpand/1.0 (local offline catalog; rate-limited)"
MIN_INTERVAL_SEC = 1.2
MAX_RETRIES = 5

_last_http = 0.0

SKIP_TITLE = re.compile(
    r"(?i)^(list of|cuisine of|category:|template:|index of|outline of|"
    r"history of|culture of|portal:|file:|wikipedia:|help:)"
)
BULLET = re.compile(r"(?m)^\*\s*\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
PLAIN_BULLET = re.compile(r"(?m)^\*\s*([^\n\[]{2,60})")
SECTION = re.compile(r"(?m)^==+\s*(.+?)\s*==+")

# Map English section headers -> catalog category tags (for reporting).
SECTION_CAT = {
    "dessert": "甜點",
    "desserts": "甜點",
    "pastries": "甜點",
    "sweets": "甜點",
    "drink": "飲料",
    "drinks": "飲料",
    "beverage": "飲料",
    "beverages": "飲料",
    "tea": "飲料",
    "coffee": "飲料",
    "soup": "湯品",
    "soups": "湯品",
    "stew": "湯品",
    "stews": "湯品",
    "staple": "主食",
    "staples": "主食",
    "main": "主食",
    "mains": "主食",
    "meat": "主食",
    "seafood": "主食",
    "rice": "主食",
    "noodle": "主食",
    "noodles": "主食",
    "bread": "主食",
    "street": "小吃",
    "snack": "小吃",
    "snacks": "小吃",
    "appetizer": "開胃",
    "appetizers": "開胃",
    "meze": "開胃",
}


def _throttle() -> None:
    global _last_http
    gap = time.time() - _last_http
    if gap < MIN_INTERVAL_SEC:
        time.sleep(MIN_INTERVAL_SEC - gap)


def http_json(url: str, log: logging.Logger | None = None) -> dict:
    global _last_http
    last_err: Exception | None = None
    for attempt in range(MAX_RETRIES):
        _throttle()
        req = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            _last_http = time.time()
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except urllib.error.HTTPError as exc:
            _last_http = time.time()
            last_err = exc
            if exc.code == 429 or exc.code >= 500:
                wait = min(60.0, (2**attempt) * 2.0)
                if log:
                    log.warning("wiki HTTP %s; sleep %.1fs", exc.code, wait)
                time.sleep(wait)
                continue
            if exc.code == 404:
                return {}
            raise
        except Exception as exc:
            _last_http = time.time()
            last_err = exc
            time.sleep(min(30.0, (2**attempt) * 1.5))
    if log:
        log.warning("wiki give up: %s", last_err)
    return {}


def wiki_search(query: str, lang: str = "en", limit: int = 8, log=None) -> list[str]:
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": limit,
            "format": "json",
            "utf8": 1,
        }
    )
    data = http_json(f"https://{lang}.wikipedia.org/w/api.php?{params}", log)
    hits = ((data.get("query") or {}).get("search")) or []
    return [str(x.get("title") or "").strip() for x in hits if x.get("title")]


def wiki_wikitext(title: str, lang: str = "en", log=None) -> str:
    params = urllib.parse.urlencode(
        {
            "action": "parse",
            "page": title,
            "prop": "wikitext",
            "format": "json",
            "redirects": 1,
            "utf8": 1,
        }
    )
    data = http_json(f"https://{lang}.wikipedia.org/w/api.php?{params}", log)
    parse = data.get("parse") or {}
    wt = parse.get("wikitext")
    if isinstance(wt, dict):
        return str(wt.get("*") or "")
    return str(wt or "")


def category_members(cat: str, lang: str = "en", limit: int = 250, log=None) -> list[str]:
    out: list[str] = []
    cont = None
    while len(out) < limit:
        params: dict[str, str | int] = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": cat,
            "cmlimit": min(100, limit - len(out)),
            "cmtype": "page",
            "format": "json",
            "utf8": 1,
        }
        if cont:
            params["cmcontinue"] = cont
        data = http_json(
            f"https://{lang}.wikipedia.org/w/api.php?{urllib.parse.urlencode(params)}",
            log,
        )
        out.extend(
            str(m.get("title") or "").strip()
            for m in ((data.get("query") or {}).get("categorymembers") or [])
            if m.get("title")
        )
        cont = ((data.get("continue") or {}).get("cmcontinue"))
        if not cont:
            break
    return out


def _clean_name(raw: str) -> str:
    name = (raw or "").strip()
    name = name.split("|")[-1].strip()
    name = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip()
    name = re.sub(r"\s+", " ", name)
    if len(name) < 2 or len(name) > 60:
        return ""
    if SKIP_TITLE.search(name):
        return ""
    if name.lower().startswith("list of"):
        return ""
    return name


def _parse_wikitext_dishes(text: str) -> list[dict[str, str]]:
    """Return [{name_en, category}] from cuisine/list wikitext."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    cat = "主食"
    for line in (text or "").splitlines():
        sec = SECTION.match(line)
        if sec:
            key = sec.group(1).strip().lower()
            cat = "主食"
            for token, label in SECTION_CAT.items():
                if token in key:
                    cat = label
                    break
            continue
        name = ""
        m = BULLET.search(line)
        if m:
            name = _clean_name(m.group(1))
        else:
            m2 = PLAIN_BULLET.search(line)
            if m2 and "[[" not in line:
                name = _clean_name(m2.group(1).split("–")[0].split("—")[0].split(":")[0])
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append({"name_en": name, "name_zh": "", "category": cat})
    return out


def cache_path(country: str) -> Path:
    safe = re.sub(r"[^\w\-]+", "_", country.strip())[:80] or "unknown"
    return CACHE_DIR / f"{safe}.json"


def load_cache(country: str) -> dict | None:
    path = cache_path(country)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_cache(country: str, payload: dict) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = cache_path(country)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def harvest_country(
    country: str,
    *,
    force: bool = False,
    log: logging.Logger | None = None,
    min_dishes: int = 80,
) -> list[dict[str, str]]:
    """Harvest dish dicts for a country. Uses disk cache unless force=True."""
    log = log or logging.getLogger("wiki_dish_harvest")
    if not force:
        cached = load_cache(country)
        if cached and len(cached.get("dishes") or []) >= min(40, min_dishes // 2):
            return list(cached.get("dishes") or [])

    dishes: list[dict[str, str]] = []
    seen: set[str] = set()

    def add_many(items: list[dict[str, str]]) -> None:
        for item in items:
            en = _clean_name(item.get("name_en") or "")
            if not en:
                continue
            key = en.casefold()
            if key in seen:
                continue
            seen.add(key)
            dishes.append(
                {
                    "name_en": en,
                    "name_zh": (item.get("name_zh") or "").strip(),
                    "category": item.get("category") or "主食",
                }
            )

    queries = [
        f"List of {country} dishes",
        f"{country} cuisine",
        f"Cuisine of {country}",
        f"List of {country} foods",
        f"{country} desserts",
        f"{country} drinks",
    ]
    seed_titles: list[str] = []
    for q in queries:
        try:
            for t in wiki_search(q, "en", limit=6, log=log):
                if t and t not in seed_titles:
                    seed_titles.append(t)
        except Exception as exc:
            log.warning("search %s: %s", q, exc)

    # Prefer list/cuisine pages first.
    seed_titles.sort(
        key=lambda t: (
            0 if t.lower().startswith("list of") else 1,
            0 if "cuisine" in t.lower() else 1,
            len(t),
        )
    )

    for title in seed_titles[:10]:
        try:
            if title.lower().startswith("category:"):
                for m in category_members(title, "en", 200, log=log):
                    add_many([{"name_en": m, "category": "主食"}])
                continue
            wt = wiki_wikitext(title, "en", log=log)
            add_many(_parse_wikitext_dishes(wt))
            if "cuisine" in title.lower() and not title.lower().startswith("list"):
                for cat in (f"Category:{title}", f"Category:{country} cuisine"):
                    try:
                        for m in category_members(cat, "en", 200, log=log):
                            add_many([{"name_en": m, "category": "主食"}])
                    except Exception:
                        pass
        except Exception as exc:
            log.warning("parse %s: %s", title, exc)
        if len(dishes) >= min_dishes * 2:
            break

    # Category fallbacks
    for cat in (
        f"Category:{country} cuisine",
        f"Category:Cuisine of {country}",
        f"Category:{country} dishes",
        f"Category:{country} desserts",
    ):
        if len(dishes) >= min_dishes:
            break
        try:
            members = category_members(cat, "en", 200, log=log)
            label = "甜點" if "dessert" in cat.lower() else "主食"
            add_many([{"name_en": m, "category": label} for m in members])
        except Exception as exc:
            log.warning("cat %s: %s", cat, exc)

    payload = {
        "country": country,
        "harvested_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "count": len(dishes),
        "dishes": dishes,
    }
    save_cache(country, payload)
    log.info("harvest %s dishes=%s", country, len(dishes))
    return dishes
