from __future__ import annotations

import re
import threading
import time
from functools import lru_cache

from .config import ROOT
from .health_flags import CONDITION_OPTIONS, allergy_exclude_tokens
from .nutrient_targets import RECIPE_NUTRIENT_HEADERS, RECIPE_TO_TARGET, empty_totals
from .syndrome import ORGAN_META

RECIPE_PATH = ROOT / "Recipe.xls"

# Short-lived scored/picked lists so page-2+ and App list→full hydrate skip re-filter.
_FILTER_PICK_LOCK = threading.Lock()
_FILTER_PICK_CACHE: dict[tuple, tuple[float, list[tuple[int, dict]]]] = {}
_FILTER_PICK_TTL_SEC = 60.0
_FILTER_PICK_MAX = 48


def active_recipe_path():
    """Prefer Recipe.xls.new when it is newer (Windows lock fallback from writers)."""
    primary = RECIPE_PATH
    fallback = ROOT / "Recipe.xls.new"
    try:
        if fallback.exists():
            if (not primary.exists()) or fallback.stat().st_mtime_ns >= primary.stat().st_mtime_ns:
                return fallback
    except OSError:
        pass
    return primary


SPLIT_MARKS = ("、", ",", ";", "/", "，")
LANGS = ("zh", "en", "ja", "ko")
NAME_FIELDS = {"zh": "name_zh", "en": "name_en", "ja": "name_ja", "ko": "name_ko"}
SKIP_PATTERNS = {"", "健康", "未定", "待觀察", "色差基準", "基本色"}
# Unit-test / ensure-mock leftovers must never appear in user-facing lists.
_FIXTURE_NAME_MARKERS = (
    "單元測試假菜",
    "unit test fake",
    "unittest fake",
)
_FIXTURE_NAME_EXACT = frozenset(
    {
        "mock dish",
        "fake dish",
        "test dish",
        "fixture recipe",
    }
)
COMPACT_ALIASES = {
    "實熱": "實熱",
    "實熱色": "實熱",
    "實證熱證": "實熱",
    "虛熱": "虛熱",
    "虛熱色": "虛熱",
    "虛證熱證": "虛熱",
    "實寒": "實寒",
    "實寒色": "實寒",
    "實證寒證": "實寒",
    "虛寒": "虛寒",
    "虛寒色": "虛寒",
    "虛證寒證": "虛寒",
    "濕": "濕",
    "濕熱": "濕",
    "濕熱證": "濕",
    "寒濕": "濕",
    "寒濕證": "濕",
    "濕氣較重": "濕",
    "濕症": "濕",
}
CONDITION_BAN_TOKENS = {
    "糖尿病": ("糖尿病", "消渴", "高糖"),
    "中風": ("中風", "卒中"),
    "痛風": ("痛風", "高普林", "尿酸"),
    "腎臟病": ("腎臟病", "腎衰竭", "肾病"),
    "肝病": ("肝病", "肝炎", "肝硬化"),
    "高血壓": ("高血壓", "高血压"),
    "心臟病": ("心臟病", "冠心病", "心脏"),
    "肺病": ("肺病", "肺炎", "哮喘"),
    "胃病": ("胃病", "胃炎", "胃潰瘍", "胃溃疡"),
    "服用抗凝血劑": ("抗凝血", "出血"),
}
TEACHING_DISCLAIMER = "教學示範，非中醫診斷或營養處方。食譜與禁忌／益處來自 Recipe.xls 欄位，不能取代醫師建議。"
# Header row of Recipe.xls, read by header name (not fixed column index):
# 國家, 中文食譜, 英文食譜, 日文食譜, 韓文食譜, 食譜, 煮法, 益處, 禁忌, 元素, 過敏原,
# then optional 熱量(大卡)…水分(克). 過敏原 stays valid after extra columns.
COLUMN_FIELDS = (
    ("country", "國家"),
    ("name_zh", "中文食譜"),
    ("name_en", "英文食譜"),
    ("name_ja", "日文食譜"),
    ("name_ko", "韓文食譜"),
    ("recipe", "食譜"),
    ("method", "煮法"),
    ("benefit", "益處"),
    ("ban", "禁忌"),
    ("nutrient", "元素"),
    ("allergens", "過敏原"),
    ("category", "分類"),
)
NUTRIENT_FIELDS = (
    ("kcal", "熱量(大卡)"),
    ("fiber_g", "膳食纖維(克)"),
    ("calcium_g", "鈣(克)"),
    ("iron_g", "鐵(克)"),
    ("zinc_g", "鋅(克)"),
    ("iodine_g", "碘(克)"),
    ("selenium_g", "硒(克)"),
    ("vitamin_b_g", "維生素B(克)"),
    ("vitamin_c_g", "維生素C(克)"),
    ("vitamin_d_g", "維生素D(克)"),
    ("carb_g", "碳水化合物(克)"),
    ("protein_g", "蛋白質(克)"),
    ("fat_g", "脂質(克)"),
    ("water_g", "水分(克)"),
)
# 禁忌篩選只用這些臟腑。膀胱不列入。子宮只在女生。
CONTRAINDICATION_ORGANS = (
    ("liver", "肝", "liver_score", "liver_pattern"),
    ("heart", "心", "heart_score", "heart_pattern"),
    ("spleen", "脾", "spleen_score", "spleen_pattern"),
    ("lung", "肺", "lung_score", "lung_pattern"),
    ("kidney", "腎", "kidney_score", "kidney_pattern"),
    ("gallbladder", "膽", "gallbladder_score", "gallbladder_pattern"),
    ("small_intestine", "小腸", "small_intestine_score", "small_intestine_pattern"),
    ("stomach", "胃", "stomach_score", "stomach_pattern"),
    ("large_intestine", "大腸", "large_intestine_score", "large_intestine_pattern"),
)
UTERUS_ORGAN = ("uterus", "子宮", "uterus_score", "uterus_pattern")
FILTER_PATTERNS = frozenset({"實熱", "實寒", "虛熱", "虛寒"})


def is_fixture_recipe(row: dict | None) -> bool:
    """True for unit-test / mock dishes that must not show in country grids."""
    if not row:
        return False
    names: list[str] = []
    for key in ("name_zh", "name_en", "name_ja", "name_ko", "name"):
        value = str(row.get(key) or "").strip()
        if value:
            names.append(value)
    if not names:
        return False
    for name in names:
        folded = name.casefold()
        if folded in _FIXTURE_NAME_EXACT:
            return True
        for marker in _FIXTURE_NAME_MARKERS:
            if marker.casefold() in folded:
                return True
    # Ensure-mock research stub used in _test_recipe_ensure.py
    method = str(row.get("method") or "").strip()
    if method == "炒熟盛盤（測試）" and any("單元測試假菜" in n for n in names):
        return True
    return False


# Catalog variants share a dish stem then commentary after · / . / ．
# or a trailing (tag) / （tag） such as （Albania2）.
# e.g. 海鮮炒麵 / 海鮮炒麵·晚膳 / 海鮮炒麵.燉煮3 / 保加利亞烤盤（Albania2） → one stem.
_RECIPE_NAME_VARIANT_SEPS = ("·", ".", "．")
_RECIPE_NAME_PAREN_RE = re.compile(r"[\(（][^\)）]*[\)）]\s*$")
# Only clear same-family typos used when grouping / renaming to stem.
_RECIPE_STEM_TYPOS = (("海顯", "海鮮"),)


def recipe_stem_typo_fix(stem: str) -> str:
    """Apply obvious same-family typo fixes on an already-stripped stem."""
    text = str(stem or "")
    for src, dst in _RECIPE_STEM_TYPOS:
        if src in text:
            text = text.replace(src, dst)
    return text


def recipe_name_base(name: str | None) -> str:
    """Strip ·/./． commentary and trailing (tag) suffixes; return plain dish stem."""
    text = str(name or "").strip()
    if not text:
        return ""
    for _ in range(8):
        prev = text
        paren_stripped = _RECIPE_NAME_PAREN_RE.sub("", text).strip()
        if paren_stripped:
            text = paren_stripped
        for sep in _RECIPE_NAME_VARIANT_SEPS:
            if sep not in text:
                continue
            base, _sep, rest = text.partition(sep)
            base = base.strip()
            rest = rest.strip()
            if not base or not rest:
                continue
            # Keep decimals / dotted versions (3.14, v1.2) intact.
            if (
                sep == "."
                and base.replace("v", "").replace("V", "").isdigit()
                and rest[:1].isdigit()
            ):
                continue
            text = base
            break
        if text == prev:
            break
    return recipe_stem_typo_fix(text)

def recipe_row_base_key(row: dict | None, lang: str = "zh") -> str:
    """Stable dedupe key: country + zh (or localized) name stem."""
    if not row:
        return ""
    country = str(row.get("country") or "").strip().casefold()
    zh = str(row.get("name_zh") or "").strip()
    label = zh or localized_name(row, lang) or str(row.get("name") or "").strip()
    base = recipe_name_base(label).casefold()
    if not base:
        rid = row.get("id")
        return f"{country}#id:{rid}" if rid is not None else country
    return f"{country}::{base}"


def _variant_plain_rank(row: dict, lang: str) -> tuple:
    """Lower is better: exact base name, then shorter, then lower id."""
    zh = str(row.get("name_zh") or "").strip()
    label = zh or localized_name(row, lang) or str(row.get("name") or "").strip()
    base = recipe_name_base(label)
    is_plain = 0 if label == base else 1
    try:
        rid = int(row.get("id") or 0)
    except (TypeError, ValueError):
        rid = 0
    return (is_plain, len(label), rid)


def dedupe_scored_recipes(
    items: list[tuple[int, dict]],
    lang: str = "zh",
) -> list[tuple[int, dict]]:
    """Keep one row per country+base name; prefer plain stem over ·suffix variants."""
    best: dict[str, tuple[tuple, int, dict]] = {}
    for score, row in items:
        key = recipe_row_base_key(row, lang)
        if not key:
            key = f"#row:{id(row)}"
        rank = (_variant_plain_rank(row, lang), -int(score or 0))
        cur = best.get(key)
        if cur is None or rank < cur[0]:
            best[key] = (rank, int(score or 0), row)
    winners = [(score, row) for _rank, score, row in best.values()]
    winners.sort(key=lambda item: (-item[0], localized_name(item[1], lang)))
    return winners


def dedupe_ranked_recipes(
    items: list[tuple[int, int, dict]],
    lang: str = "zh",
) -> list[tuple[int, int, dict]]:
    """Like dedupe_scored_recipes for (match_rank, benefit, row) name-search hits."""
    best: dict[str, tuple[tuple, int, int, dict]] = {}
    for match_rank, benefit, row in items:
        key = recipe_row_base_key(row, lang)
        if not key:
            key = f"#row:{id(row)}"
        rank = (-int(match_rank or 0), _variant_plain_rank(row, lang), -int(benefit or 0))
        cur = best.get(key)
        if cur is None or rank < cur[0]:
            best[key] = (rank, int(match_rank or 0), int(benefit or 0), row)
    winners = [
        (match_rank, benefit, row) for _rank, match_rank, benefit, row in best.values()
    ]
    winners.sort(
        key=lambda item: (
            -item[0],
            -item[1],
            localized_name(item[2], lang),
            item[2].get("country") or "",
        )
    )
    return winners


def split_tokens(text: str | None) -> list[str]:
    blob = (text or "").strip()
    if not blob:
        return []
    for mark in SPLIT_MARKS[1:]:
        blob = blob.replace(mark, SPLIT_MARKS[0])
    seen: set[str] = set()
    tokens: list[str] = []
    for part in blob.split(SPLIT_MARKS[0]):
        token = part.strip()
        if token and token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens


def _open_sheet():
    try:
        import xlrd
    except ImportError as exc:
        raise RuntimeError("讀取 Recipe.xls 需要 xlrd==1.2.0") from exc
    path = active_recipe_path()
    if not path.exists():
        raise FileNotFoundError(str(RECIPE_PATH))
    return xlrd.open_workbook(str(path)).sheet_by_index(0)


def _cell_number(raw) -> float | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip().replace(",", "").replace("，", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


@lru_cache(maxsize=4)
def _rows_cached(mtime_ns: int) -> tuple[dict, ...]:
    sheet = _open_sheet()
    headers = [str(sheet.cell_value(0, col)).strip() for col in range(sheet.ncols)]
    index = {name: pos for pos, name in enumerate(headers)}

    def read(row: int, header: str) -> str:
        col = index.get(header)
        if col is None or col < 0 or col >= sheet.ncols:
            return ""
        return str(sheet.cell_value(row, col)).strip()

    def read_number(row: int, header: str) -> float | None:
        col = index.get(header)
        if col is None or col < 0 or col >= sheet.ncols:
            return None
        return _cell_number(sheet.cell_value(row, col))

    rows: list[dict] = []
    for row in range(1, sheet.nrows):
        item: dict = {"id": str(row), "_headers": "\t".join(headers)}
        for field, header in COLUMN_FIELDS:
            item[field] = read(row, header)
        for field, header in NUTRIENT_FIELDS:
            item[field] = read_number(row, header)
        nutrients = empty_totals()
        has_any = False
        for field, recipe_header in NUTRIENT_FIELDS:
            target_key = RECIPE_TO_TARGET[recipe_header]
            value = item.get(field)
            if value is not None:
                nutrients[target_key] = float(value)
                has_any = True
        item["nutrients"] = nutrients
        item["has_nutrients"] = has_any
        rows.append(item)
    return tuple(rows)


def recipe_rows() -> tuple[dict, ...]:
    try:
        from .shared_catalog import fetch_recipe_rows

        mysql_rows = fetch_recipe_rows()
        if mysql_rows is not None:
            return mysql_rows
    except Exception:
        pass
    path = active_recipe_path()
    mtime = path.stat().st_mtime_ns if path.exists() else 0
    # Include which file we read so cache busts when .new appears/disappears.
    return _rows_cached(mtime)


def recipe_rows_for_country(country: str) -> tuple[dict, ...]:
    """Rows for one country — prefer indexed MySQL country query for dropdown speed."""
    wanted = (country or "").strip()
    if not wanted:
        return ()
    try:
        from .shared_catalog import fetch_recipe_rows_for_country

        mysql_rows = fetch_recipe_rows_for_country(wanted)
        if mysql_rows is not None:
            return mysql_rows
    except Exception:
        pass
    return tuple(
        row for row in recipe_rows() if (row.get("country") or "").strip() == wanted
    )


def recipe_by_id(recipe_id: int | str | None) -> dict | None:
    if recipe_id is None or recipe_id == "":
        return None
    needle = str(recipe_id).strip()
    for row in recipe_rows():
        if str(row.get("id")) == needle:
            return row
    return None


_fill_nutrient_mod = None


def _fill_nutrient_module():
    global _fill_nutrient_mod
    if _fill_nutrient_mod is not None:
        return _fill_nutrient_mod
    import importlib.util

    path = ROOT / "_fill_recipe_nutrients.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("fill_recipe_nutrients", path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _fill_nutrient_mod = mod
    return mod


def _compute_nutrients_from_recipe_text(recipe_text: str) -> dict[str, float] | None:
    """Fallback when Recipe.xls nutrient columns are missing; uses _fill_recipe_nutrients.

    Skips unknown/unparsed ingredients so a single missing food does not zero the meal.
    """
    text = (recipe_text or "").strip()
    if not text:
        return None
    try:
        mod = _fill_nutrient_module()
        if mod is None:
            return None
        try:
            values = mod.totals(text)
        except Exception:
            # Soft path: accumulate known ingredients only.
            food_table = getattr(mod, "N", None) or {}
            to_g = getattr(mod, "TO_G", None)
            digits = getattr(mod, "DIGITS", None)
            headers = getattr(mod, "HEADERS", None)
            parse = getattr(mod, "parse_recipe", None)
            if not food_table or to_g is None or digits is None or not headers or parse is None:
                return None
            try:
                parts = parse(text)
            except Exception:
                # Parse parts individually when the whole string fails.
                parts = []
                for chunk in text.split("、"):
                    try:
                        parts.extend(parse(chunk))
                    except Exception:
                        continue
            if not parts:
                return None
            sums = [0.0] * len(headers)
            any_hit = False
            for name, grams in parts:
                row = food_table.get(name)
                if row is None:
                    continue
                any_hit = True
                factor = float(grams) / 100.0
                for index, raw in enumerate(row):
                    sums[index] += float(raw) * factor * float(to_g[index])
            if not any_hit:
                return None
            values = [round(value, int(digits[index])) for index, value in enumerate(sums)]
    except Exception:
        return None
    out = empty_totals()
    for header, value in zip(RECIPE_NUTRIENT_HEADERS, values):
        out[RECIPE_TO_TARGET[header]] = float(value)
    return out


def recipe_nutrient_map(row: dict | None) -> dict[str, float]:
    """Prefer live parse of recipe text so meal-add tracks salt/kelp caps.

    Stored catalog nutrient columns can lag after teaching-portion caps
    (食鹽 ~3 g, 海帶 ~5 g). Recompute from ingredients when parse succeeds;
    fall back to stored has_nutrients only when text yields nothing.
    """
    if not row:
        return empty_totals()
    computed = _compute_nutrients_from_recipe_text(row.get("recipe") or "")
    if computed is not None:
        return computed
    if row.get("has_nutrients"):
        nutrients = row.get("nutrients") or {}
        out = empty_totals()
        for key in out:
            try:
                out[key] = float(nutrients.get(key) or 0.0)
            except (TypeError, ValueError):
                out[key] = 0.0
        return out
    return empty_totals()


def invalidate_recipe_cache() -> None:
    """Drop row caches after Recipe.xls / MySQL catalog changes."""
    _rows_cached.cache_clear()
    with _FILTER_PICK_LOCK:
        _FILTER_PICK_CACHE.clear()
    try:
        from .shared_catalog import invalidate_recipe_mysql_cache

        invalidate_recipe_mysql_cache()
    except Exception:
        pass


def warm_recipe_catalog(countries: tuple[str, ...] = ("Taiwan", "Japan", "China")) -> None:
    """Prefetch foods + a few country slices so the first phone select is not cold-MySQL."""
    try:
        foods_index()
    except Exception:
        pass
    for name in countries:
        try:
            recipe_rows_for_country(name)
        except Exception:
            continue


def _filter_pick_cache_key(
    country: str,
    lang: str,
    organ_tags: list[str],
    allergy_tokens: list[str],
    condition_tokens: list[str],
    by_body: bool,
) -> tuple:
    return (
        (country or "").strip().casefold(),
        normalize_lang(lang),
        tuple(organ_tags or ()),
        tuple(allergy_tokens or ()),
        tuple(condition_tokens or ()),
        bool(by_body),
    )


def _get_cached_picked(key: tuple) -> list[tuple[int, dict]] | None:
    now = time.monotonic()
    with _FILTER_PICK_LOCK:
        hit = _FILTER_PICK_CACHE.get(key)
        if not hit:
            return None
        stamped, picked = hit
        if now - stamped > _FILTER_PICK_TTL_SEC:
            _FILTER_PICK_CACHE.pop(key, None)
            return None
        return list(picked)


def _store_cached_picked(key: tuple, picked: list[tuple[int, dict]]) -> None:
    now = time.monotonic()
    with _FILTER_PICK_LOCK:
        if len(_FILTER_PICK_CACHE) >= _FILTER_PICK_MAX:
            oldest = min(_FILTER_PICK_CACHE.items(), key=lambda item: item[1][0])[0]
            _FILTER_PICK_CACHE.pop(oldest, None)
        _FILTER_PICK_CACHE[key] = (now, list(picked))


def countries(prefix: str | None = None) -> list[str]:
    needle = (prefix or "").strip().casefold()
    seen: set[str] = set()
    ordered: list[str] = []
    for row in recipe_rows():
        name = row.get("country") or ""
        if not name or name in seen:
            continue
        if needle and not name.casefold().startswith(needle):
            continue
        seen.add(name)
        ordered.append(name)
    return ordered


def recipe_excluded(
    row: dict[str, str],
    allergy_tokens: list[str],
    condition_tokens: list[str],
    organ_tags: list[str],
    foods: dict[str, dict[str, str]] | None = None,
) -> bool:
    if recipe_contains_allergen(row.get("allergens") or "", allergy_tokens):
        return True
    ban = row.get("ban") or ""
    if _text_has_any(ban, condition_tokens):
        return True
    # Organ-pattern filters use Foods.xls tags for top ingredients (plain 益處／禁忌 are for UI).
    return ban_has_pattern(recipe_filter_ban_blob(row, foods), organ_tags)


def _filter_context(
    patterns: dict[str, str] | None,
    allergies: list[str] | None,
    conditions: list[str] | None,
    scores: dict | None,
    female: bool,
    by_body: bool,
) -> tuple[list[str], list[str], list[str]]:
    organ_tags = active_contraindications(scores, patterns, female) if by_body else []
    return organ_tags, condition_ban_tokens(conditions), allergy_exclude_tokens(allergies)


def usable_countries(
    prefix: str | None = None,
    patterns: dict[str, str] | None = None,
    pattern_labels: list[str] | None = None,
    allergies: list[str] | None = None,
    conditions: list[str] | None = None,
    scores: dict | None = None,
    female: bool = False,
    by_body: bool = False,
) -> list[str]:
    """Countries that still have at least one recipe after the active filters."""
    del pattern_labels
    needle = (prefix or "").strip().casefold()
    organ_tags, condition_tokens, allergy_tokens = _filter_context(
        patterns, allergies, conditions, scores, female, by_body
    )
    foods = foods_index()
    seen: set[str] = set()
    ordered: list[str] = []
    for row in recipe_rows():
        if is_fixture_recipe(row):
            continue
        name = row.get("country") or ""
        if not name or name in seen:
            continue
        if needle and not name.casefold().startswith(needle):
            continue
        if recipe_excluded(row, allergy_tokens, condition_tokens, organ_tags, foods):
            continue
        seen.add(name)
        ordered.append(name)
    return ordered


def allergen_labels() -> tuple[str, ...]:
    seen: set[str] = set()
    labels: list[str] = []
    try:
        rows = recipe_rows()
    except Exception:
        return ()
    for row in rows:
        for token in split_tokens(row.get("allergens")):
            if token not in seen:
                seen.add(token)
                labels.append(token)
    return tuple(sorted(labels))


def recipe_contains_allergen(allergen_cell: str, tokens: list[str]) -> bool:
    if not tokens:
        return False
    cell_tokens = set(split_tokens(allergen_cell))
    blob = allergen_cell or ""
    for token in tokens:
        if not token:
            continue
        if token in cell_tokens or token in blob:
            return True
    return False


def normalize_lang(lang: str | None) -> str:
    raw = (lang or "zh").strip().lower()
    if raw in ("zh-hant", "zh-tw", "zh-cn", "cn", "中文"):
        return "zh"
    if raw in ("en", "english", "eng"):
        return "en"
    if raw in ("ja", "jp", "日本語", "日文"):
        return "ja"
    if raw in ("ko", "kr", "한국어", "韓文", "韩文"):
        return "ko"
    return raw if raw in LANGS else "zh"


def localized_name(row: dict[str, str], lang: str) -> str:
    field = NAME_FIELDS.get(normalize_lang(lang), "name_zh")
    return row.get(field) or row.get("name_zh") or row.get("name_en") or ""


def compact_pattern(label: str | None) -> str | None:
    text = (label or "").strip()
    if text in SKIP_PATTERNS:
        return None
    if text in COMPACT_ALIASES:
        return COMPACT_ALIASES[text]
    if "濕" in text:
        return "濕"
    if "虛" in text and "熱" in text:
        return "虛熱"
    if "實" in text and "熱" in text:
        return "實熱"
    if "虛" in text and "寒" in text:
        return "虛寒"
    if "實" in text and "寒" in text:
        return "實寒"
    return None


def split_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    blob = raw.replace("|", ",")
    return [part.strip() for part in blob.split(",") if part.strip()]


def condition_ban_tokens(conditions: list[str] | None) -> list[str]:
    tokens: list[str] = []
    seen: set[str] = set()
    for label in conditions or []:
        words = CONDITION_BAN_TOKENS.get(label, (label,))
        for word in words:
            if word and word not in seen:
                seen.add(word)
                tokens.append(word)
        if label in CONDITION_OPTIONS and label not in seen:
            seen.add(label)
            tokens.append(label)
    return tokens


def organ_pattern_tags(patterns: dict[str, str] | None, extra: list[str] | None = None) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()

    def add(tag: str | None) -> None:
        if tag and tag not in seen and tag not in SKIP_PATTERNS:
            seen.add(tag)
            tags.append(tag)

    mapping = patterns or {}
    for key, name, _score_key, pattern_key in ORGAN_META:
        label = mapping.get(pattern_key) or mapping.get(key) or mapping.get(name) or ""
        compact = compact_pattern(label)
        if compact and compact != "濕":
            add(f"{name}{compact}")
        elif compact == "濕":
            add("濕")
    for item in extra or []:
        compact = compact_pattern(item)
        if item.endswith(("實熱", "虛熱", "實寒", "虛寒")) and len(item) >= 3:
            add(item)
        elif compact == "濕":
            add("濕")
        elif compact and item == compact:
            add(compact)
        elif compact:
            add(item if item not in COMPACT_ALIASES else compact)
        else:
            add(item)
    return tags


def _text_has_any(blob: str, tokens: list[str]) -> bool:
    if not blob or not tokens:
        return False
    return any(token and token in blob for token in tokens)


def ban_condition_tokens(ban: str) -> set[str]:
    """Column 禁忌 is ingredient:證型,證型;ingredient:證型."""
    tokens: set[str] = set()
    for part in (ban or "").split(";"):
        chunk = part.strip()
        if not chunk:
            continue
        haystack = chunk.split(":", 1)[1] if ":" in chunk else chunk
        tokens.update(split_tokens(haystack))
    return tokens


def ban_has_pattern(ban: str, pattern_tags: list[str]) -> bool:
    if not ban or not pattern_tags:
        return False
    tokens = ban_condition_tokens(ban)
    return any(tag and tag in tokens for tag in pattern_tags)


def parse_score(raw) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        raw = text
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return int(round(number))


def _first_present(mapping: dict | None, keys: tuple[str, ...]):
    if not mapping:
        return None
    for key in keys:
        if key in mapping:
            return mapping.get(key)
    return None


def active_contraindications(
    scores: dict | None,
    patterns: dict | None,
    female: bool = False,
) -> list[str]:
    """Organ+證型 tags for scores 1–7 only. Healthy 8–10 and missing scores do not filter."""
    organs = list(CONTRAINDICATION_ORGANS)
    if female:
        organs.append(UTERUS_ORGAN)
    tags: list[str] = []
    seen: set[str] = set()
    for key, name, score_key, pattern_key in organs:
        score = parse_score(_first_present(scores, (score_key, key, name)))
        if score is None or score < 1 or score > 7:
            continue
        raw_pattern = _first_present(patterns, (pattern_key, key, name))
        compact = compact_pattern("" if raw_pattern is None else str(raw_pattern))
        if compact not in FILTER_PATTERNS:
            continue
        tag = f"{name}{compact}"
        if tag not in seen:
            seen.add(tag)
            tags.append(tag)
    return tags


def benefit_score(benefit: str, organ_tags: list[str]) -> int:
    if not benefit:
        return 0
    return sum(1 for tag in organ_tags if tag != "濕" and tag in benefit)


_INGREDIENT_GRAM_RE = re.compile(r"^(.+?)\s+(\d+(?:\.\d+)?)\s*克$")
_ORGAN_DISPLAY_ORDER = (
    "心",
    "肝",
    "脾",
    "肺",
    "腎",
    "胃",
    "膽",
    "小腸",
    "大腸",
    "膀胱",
    "子宮",
)
_PATTERN_SUFFIXES = ("實熱", "虛熱", "實寒", "虛寒")
# Common kitchen foods often framed as helping clear dampness in teaching copy.
_DAMP_CLEARING_FOODS = frozenset(
    {
        "薏仁",
        "薏苡仁",
        "赤小豆",
        "紅豆",
        "綠豆",
        "冬瓜",
        "荷葉",
        "茯苓",
        "玉米鬚",
        "黃瓜",
        "小黃瓜",
        "西瓜",
        "芹菜",
    }
)


def _parse_ingredient_grams(recipe: str) -> list[tuple[str, float]]:
    pairs: list[tuple[str, float]] = []
    for part in (recipe or "").replace(",", "、").split("、"):
        piece = part.strip()
        if not piece:
            continue
        match = _INGREDIENT_GRAM_RE.match(piece)
        if not match:
            continue
        try:
            gram = float(match.group(2))
        except ValueError:
            continue
        name = match.group(1).strip()
        if name and gram > 0:
            pairs.append((name, gram))
    return pairs


def top_ingredient_names(recipe: str, limit: int = 4) -> list[str]:
    """Largest gram ingredients first (teaching UI focuses on these)."""
    ranked = sorted(_parse_ingredient_grams(recipe), key=lambda item: (-item[1], item[0]))
    names: list[str] = []
    seen: set[str] = set()
    for name, _gram in ranked:
        if name in seen:
            continue
        seen.add(name)
        names.append(name)
        if len(names) >= max(1, limit):
            break
    return names


_VITAMIN_TOKEN_RE = re.compile(
    r"\b(?:vitamin\s*)?(folate|folic\s*acid|[A-EK]|B\d*)\b",
    re.I,
)
_OTHER_ELEMENT_RE = re.compile(
    r"\b(protein|iron|zinc|calcium|selenium|iodine|potassium|magnesium|"
    r"phosphorus|fiber)\b",
    re.I,
)


def _vitamin_display_label(token: str) -> str:
    """Map a vitamin token to a UI label like ``Vitamins B`` / ``Vitamins C``."""
    raw = re.sub(r"\s+", "", (token or "")).strip()
    if not raw:
        return ""
    upper = raw.upper()
    if upper.startswith("FOLATE") or upper.startswith("FOLIC"):
        return "Folate"
    if upper.startswith("B"):
        return "Vitamins B"
    if upper in {"A", "C", "D", "E", "K"}:
        return f"Vitamins {upper}"
    return ""


def _extract_element_labels(blurb: str) -> list[str]:
    """Nutrient/vitamin labels from one 元素表 blurb — no amounts / 克重."""
    labels: list[str] = []
    seen: set[str] = set()

    def add(label: str) -> None:
        text = (label or "").strip()
        if not text or text in seen:
            return
        seen.add(text)
        labels.append(text)

    for part in re.split(r"[,;]", blurb or ""):
        piece = part.strip()
        if not piece:
            continue
        low = piece.lower()
        if low.startswith("vitamins"):
            body = piece.split(None, 1)[1] if len(piece.split(None, 1)) > 1 else ""
            for match in _VITAMIN_TOKEN_RE.finditer(body):
                add(_vitamin_display_label(match.group(1)))
            continue
        if low.startswith("fiber"):
            if not re.search(r"\bnone\b", low):
                add("Fiber")
            continue
        if low.startswith("enzymes"):
            # Skip empty “none significant”; keep named enzymes as Enzymes only.
            if not re.search(r"\bnone\b", low):
                add("Enzymes")
            continue
        if low.startswith("other"):
            body = piece.split(None, 1)[1] if len(piece.split(None, 1)) > 1 else ""
            for match in _OTHER_ELEMENT_RE.finditer(body):
                word = match.group(1).lower()
                add("Fiber" if word == "fiber" else word.capitalize())
            continue
        # Bare vitamin mentions outside the usual clauses.
        for match in _VITAMIN_TOKEN_RE.finditer(piece):
            # Avoid treating lone mineral words as vitamins via the shared regex.
            if match.group(0).lower().startswith("vitamin") or match.group(1).upper()[:1] in {
                "A",
                "B",
                "C",
                "D",
                "E",
                "K",
            } or match.group(1).lower().startswith("fol"):
                add(_vitamin_display_label(match.group(1)))
    return labels


def limit_nutrient_display_by_portion(
    nutrient: str | None,
    recipe: str | None,
    *,
    limit: int = 8,
) -> str:
    """Top-8 元素 nutrient labels from heaviest ingredients (web + App API).

    Stored ``nutrient`` text is ``食材:元素表;…`` with mg/g amounts. Keep blurbs
    for the heaviest ``limit`` ingredients (``top_ingredient_names``), then show
    vitamin/element **labels** only (e.g. ``Vitamins C``、``Vitamins B``) —
    never ingredient food names and never 克重 / mg amounts.
    """
    blob = (nutrient or "").strip()
    if not blob:
        return ""
    cap = max(1, int(limit or 8))
    by_name: dict[str, str] = {}
    named_order: list[str] = []
    for chunk in blob.split(";"):
        piece = chunk.strip()
        if not piece or ":" not in piece:
            continue
        name, rest = piece.split(":", 1)
        name = name.strip()
        rest = rest.strip()
        gram_match = _INGREDIENT_GRAM_RE.match(name)
        if gram_match:
            name = gram_match.group(1).strip()
        if not name or not rest or name in by_name:
            continue
        by_name[name] = rest
        named_order.append(name)

    top = top_ingredient_names(recipe or "", limit=cap)
    kept_foods: list[str] = []
    used: set[str] = set()
    if by_name:
        for name in top:
            if name not in by_name or name in used:
                continue
            used.add(name)
            kept_foods.append(name)
            if len(kept_foods) >= cap:
                break
        if len(kept_foods) < cap:
            for name in named_order:
                if name in used:
                    continue
                used.add(name)
                kept_foods.append(name)
                if len(kept_foods) >= cap:
                    break
    grams = {name: gram for name, gram in _parse_ingredient_grams(recipe or "")}
    scores: dict[str, float] = {}
    first_seen: list[str] = []

    def absorb(blurb: str, weight: float) -> None:
        for label in _extract_element_labels(blurb):
            if label not in scores:
                first_seen.append(label)
                scores[label] = 0.0
            scores[label] += weight if weight > 0 else 1.0

    if kept_foods:
        for name in kept_foods:
            absorb(by_name.get(name) or "", float(grams.get(name) or 0.0))
    else:
        # Unstructured blob: still strip amounts into labels (no food names).
        absorb(blob, 1.0)

    if not scores:
        return ""
    ranked = sorted(scores.keys(), key=lambda label: (-scores[label], first_seen.index(label)))
    return "、".join(ranked[:cap])


def _effect_tags_by_ingredient(blob: str) -> dict[str, list[str]]:
    """Parse `食材:證型,證型;食材:證型` (also bare comma lists)."""
    out: dict[str, list[str]] = {}
    for part in (blob or "").split(";"):
        chunk = part.strip()
        if not chunk:
            continue
        if ":" in chunk:
            name, rest = chunk.split(":", 1)
            name = name.strip()
        else:
            name, rest = "", chunk
        tags = split_tokens(rest)
        if not tags:
            continue
        key = name or "_"
        bucket = out.setdefault(key, [])
        for tag in tags:
            if tag not in bucket:
                bucket.append(tag)
    return out


def _split_organ_pattern(tag: str) -> tuple[str, str] | None:
    text = (tag or "").strip()
    if not text:
        return None
    if text in {"濕", "濕熱", "寒濕"} or text.endswith("濕"):
        return "", "濕"
    for suffix in _PATTERN_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)], suffix
    return None


def _ordered_organs(names: set[str]) -> list[str]:
    ordered = [name for name in _ORGAN_DISPLAY_ORDER if name in names]
    extras = sorted(name for name in names if name not in _ORGAN_DISPLAY_ORDER)
    return ordered + extras


def foods_index() -> dict[str, dict[str, str]]:
    """Prefer MySQL catalog_foods; fall back to Foods.xls mtime cache."""
    try:
        from .shared_catalog import fetch_foods_index

        mysql_foods = fetch_foods_index()
        if mysql_foods is not None:
            return mysql_foods
    except Exception:
        pass
    path = ROOT / "Foods.xls"
    try:
        mtime = path.stat().st_mtime if path.exists() else 0.0
    except OSError:
        mtime = 0.0
    return _foods_index_cached(mtime)


@lru_cache(maxsize=4)
def _foods_index_cached(_mtime: float) -> dict[str, dict[str, str]]:
    from .recipe_ensure import load_food_name_index

    try:
        return load_food_name_index()
    except FileNotFoundError:
        return {}


def invalidate_foods_cache() -> None:
    _foods_index_cached.cache_clear()
    try:
        from .shared_catalog import invalidate_foods_mysql_cache

        invalidate_foods_mysql_cache()
    except Exception:
        pass


def food_effect_tag_maps(
    recipe: str,
    foods: dict[str, dict[str, str]] | None = None,
    *,
    limit: int = 4,
) -> tuple[dict[str, list[str]], dict[str, list[str]], list[str]]:
    """Top ingredients → Foods.xls 益處／禁忌證型 maps."""
    top = top_ingredient_names(recipe or "", limit=limit)
    index = foods if foods is not None else foods_index()
    benefit_map: dict[str, list[str]] = {}
    ban_map: dict[str, list[str]] = {}
    for name in top:
        item = (index or {}).get(name) or {}
        benefit_tags = split_tokens(item.get("benefit") or "")
        ban_tags = split_tokens(item.get("ban") or "")
        if benefit_tags:
            benefit_map[name] = benefit_tags
        if ban_tags:
            ban_map[name] = ban_tags
    return benefit_map, ban_map, top


def machine_effect_blob(tag_map: dict[str, list[str]]) -> str:
    """Serialize ingredient→tags for organ-pattern filters."""
    parts: list[str] = []
    for name, tags in tag_map.items():
        clean = [tag for tag in tags if tag]
        if name and clean:
            parts.append(f"{name}:{','.join(clean)}")
    return ";".join(parts)


def recipe_filter_benefit_blob(row: dict, foods: dict[str, dict[str, str]] | None = None) -> str:
    benefit_map, _ban_map, _top = food_effect_tag_maps(row.get("recipe") or "", foods)
    blob = machine_effect_blob(benefit_map)
    if blob:
        return blob
    # Legacy rows may still store machine tags in 益處.
    raw = row.get("benefit") or ""
    if raw.startswith("依主要食材"):
        return ""
    return raw


def recipe_filter_ban_blob(row: dict, foods: dict[str, dict[str, str]] | None = None) -> str:
    _benefit_map, ban_map, _top = food_effect_tag_maps(row.get("recipe") or "", foods)
    blob = machine_effect_blob(ban_map)
    if blob:
        return blob
    raw = row.get("ban") or ""
    if raw.startswith("依主要食材"):
        return ""
    return raw


def simplify_organ_effects(
    row: dict,
    *,
    foods: dict[str, dict[str, str]] | None = None,
    limit: int = 4,
) -> tuple[str, str]:
    """Plain organ / heat-cold / damp copy from Foods.xls via top ingredients by weight."""
    benefit_map, ban_map, top = food_effect_tag_maps(row.get("recipe") or "", foods, limit=limit)
    if not benefit_map and not ban_map:
        # Fallback: parse legacy Recipe.xls machine tags if present.
        benefit_map = _effect_tags_by_ingredient(row.get("benefit") or "")
        ban_map = _effect_tags_by_ingredient(row.get("ban") or "")
        if not top:
            listed = [name for name in benefit_map if name != "_"] + [
                name for name in ban_map if name != "_"
            ]
            seen: set[str] = set()
            top = []
            for name in listed:
                if name in seen:
                    continue
                seen.add(name)
                top.append(name)
                if len(top) >= max(1, limit):
                    break
        # Drop already-plain columns from the fallback maps.
        if (row.get("benefit") or "").startswith("依主要食材"):
            benefit_map = {}
        if (row.get("ban") or "").startswith("依主要食材"):
            ban_map = {}

    def collect(mapping: dict[str, list[str]]) -> list[str]:
        tags: list[str] = []
        if not top:
            for values in mapping.values():
                tags.extend(values)
            return tags
        for name in top:
            tags.extend(mapping.get(name) or [])
        tags.extend(mapping.get("_") or [])
        return tags

    benefit_tags = collect(benefit_map)
    ban_tags = collect(ban_map)
    if not benefit_tags and not ban_tags and not top:
        return "", ""

    help_organs: set[str] = set()
    care_organs: set[str] = set()
    benefit_heat = benefit_cold = 0
    ban_heat = ban_cold = 0
    damp = False

    for tag in benefit_tags:
        split = _split_organ_pattern(tag)
        if not split:
            continue
        organ, kind = split
        if kind == "濕":
            damp = True
            continue
        if organ:
            help_organs.add(organ)
        if "熱" in kind:
            benefit_heat += 1
        if "寒" in kind:
            benefit_cold += 1

    for tag in ban_tags:
        split = _split_organ_pattern(tag)
        if not split:
            continue
        organ, kind = split
        if kind == "濕":
            damp = True
            continue
        if organ:
            care_organs.add(organ)
        if "熱" in kind:
            ban_heat += 1
        if "寒" in kind:
            ban_cold += 1

    if any(name in _DAMP_CLEARING_FOODS for name in top):
        damp = True

    food_bit = "、".join(top) if top else "主要食材"
    help_bit = "、".join(_ordered_organs(help_organs)) if help_organs else ""
    care_bit = "、".join(_ordered_organs(care_organs)) if care_organs else ""

    if benefit_heat > benefit_cold * 1.2:
        nature = "性質偏清涼，較有助於緩解偏熱、想降火的情況"
    elif benefit_cold > benefit_heat * 1.2:
        nature = "性質偏溫暖，較有助於緩解怕冷、偏寒的情況"
    elif benefit_heat or benefit_cold:
        nature = "性質較平和，溫涼效果都有一些"
    else:
        nature = "性質資料不足，僅供教學參考"

    if ban_heat > ban_cold * 1.2:
        caution = "偏熱、容易上火時宜少吃"
    elif ban_cold > ban_heat * 1.2:
        caution = "很怕冷、偏寒時宜少吃"
    elif ban_heat or ban_cold:
        caution = "寒熱偏盛時都宜斟酌份量"
    else:
        caution = "無明顯寒熱禁忌資料"

    benefit_parts = [f"依主要食材（{food_bit}）"]
    if help_bit:
        benefit_parts.append(f"較有助於：{help_bit}")
    else:
        benefit_parts.append("對五臟六腑的幫助標示不多")
    benefit_parts.append(nature)
    if damp:
        benefit_parts.append("部分食材有助去濕氣")
    benefit_text = "。".join(benefit_parts) + "。"

    ban_parts = [f"依主要食材（{food_bit}）"]
    if care_bit:
        ban_parts.append(f"需特別留意：{care_bit}")
    else:
        ban_parts.append("沒有列出明確的臟腑禁忌")
    ban_parts.append(caution)
    ban_text = "。".join(ban_parts) + "。"
    return benefit_text, ban_text


def nutrient_line(row: dict | None) -> str:
    nutrients = recipe_nutrient_map(row)
    parts: list[str] = []
    for header, target in RECIPE_TO_TARGET.items():
        value = nutrients.get(target)
        if value is None or value == 0:
            continue
        if abs(value) >= 1:
            shown = str(int(value)) if float(value).is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")
        else:
            shown = f"{value:.6f}".rstrip("0").rstrip(".")
        parts.append(f"{header} {shown}")
    return "、".join(parts)


def ingredient_affiliates(
    row: dict,
    *,
    foods: dict[str, dict[str, str]] | None = None,
    limit: int = 4,
) -> list[dict]:
    """Top recipe ingredients that have an affiliate_slug on catalog_foods.

    Pass a shared ``foods`` index when serializing many rows — calling
    ``foods_index()`` per recipe re-validates MySQL and was ~24s for Taiwan.
    """
    index = foods if foods is not None else (foods_index() or {})
    out: list[dict] = []
    seen: set[str] = set()
    for name in top_ingredient_names(row.get("recipe") or "", limit=max(limit, 8)):
        item = index.get(name) or {}
        slug = str(item.get("affiliate_slug") or "").strip()
        if not slug or slug in seen:
            continue
        seen.add(slug)
        kcal = item.get("kcal")
        protein = item.get("protein_g")
        try:
            kcal_num = float(kcal) if kcal is not None and kcal != "" else None
        except (TypeError, ValueError):
            kcal_num = None
        try:
            protein_num = float(protein) if protein is not None and protein != "" else None
        except (TypeError, ValueError):
            protein_num = None
        aff = item.get("affiliate") if isinstance(item.get("affiliate"), dict) else None
        if not aff:
            from .affiliate import affiliate_payload_from_join

            aff = affiliate_payload_from_join({"aff_slug": slug, **item}) or {
                "slug": slug,
                "title": str(item.get("name_zh") or name).strip() or name,
                "platform_name": str(item.get("platform_name") or "").strip(),
                "button_text": "🛒 購買推薦食材（iHerb / Amazon）",
                "go_url": "/go/" + slug,
            }
        out.append(
            {
                "name": str(item.get("name_zh") or name).strip() or name,
                "affiliate_slug": slug,
                "affiliate": aff,
                "kcal": kcal_num,
                "protein_g": protein_num,
            }
        )
        if len(out) >= max(1, limit):
            break
    return out


def public_recipe(
    row: dict,
    lang: str,
    score: int,
    *,
    simplify: bool = True,
    foods: dict[str, dict[str, str]] | None = None,
    translations: dict[int, dict[str, str]] | None = None,
) -> dict:
    """Serialize a catalog row for API clients.

    ``simplify=False`` skips Foods.xls organ-effect rewriting — required for
    country dropdown lists (100+ rows) so /api/recipes stays under a second.
    Single-recipe ensure/detail may keep ``simplify=True``.
    Pass ``foods`` when building a list so ingredient affiliates reuse one index.

    Long text uses recipe_translations via COALESCE(NULLIF(tr,''), zh).
    Titles stay on catalog_recipes.name_zh/en/ja/ko. Content is plain text
    (not HTML/JSON) in current MySQL rows.
    """
    code = normalize_lang(lang)
    working = dict(row)
    if translations is not None:
        from .health_labels import coalesce_recipe_long_fields

        working = coalesce_recipe_long_fields(
            working, translations.get(int(row.get("id") or 0))
        )
    elif code != "zh":
        from .health_labels import coalesce_recipe_long_fields, fetch_recipe_translations

        rid = int(row.get("id") or 0)
        tr_map = fetch_recipe_translations([rid], code) if rid else {}
        working = coalesce_recipe_long_fields(working, tr_map.get(rid))

    mapped = recipe_nutrient_map(working)
    line = nutrient_line(working)
    stored_benefit = working.get("benefit") or ""
    stored_ban = working.get("ban") or ""
    # Prefer columns already rewritten to plain teaching copy; else derive from Foods.xls.
    if stored_benefit.startswith("依主要食材") and stored_ban.startswith("依主要食材"):
        benefit, ban = stored_benefit, stored_ban
    elif simplify:
        plain_benefit, plain_ban = simplify_organ_effects(working)
        benefit = plain_benefit or stored_benefit
        ban = plain_ban or stored_ban
    else:
        benefit, ban = stored_benefit, stored_ban

    # 元素 display: top-8 vitamin/element labels by portion (shared web + App).
    nutrient_display = limit_nutrient_display_by_portion(
        working.get("nutrient") or "",
        working.get("recipe") or "",
        limit=8,
    )

    body_lang = code
    # If non-zh UI still shows zh body (no translation row), surface a soft note.
    body_still_zh = False
    if code != "zh":
        zh_markers = ("依主要食材", "克、", "較有助於", "需特別留意")
        sample = f"{benefit}{ban}{working.get('method') or ''}"
        body_still_zh = any(marker in sample for marker in zh_markers) or (
            not (translations or {}).get(int(row.get("id") or 0))
            and code != "zh"
        )

    payload = {
        "id": int(row["id"]),
        "country": working.get("country") or row.get("country") or "",
        "name": localized_name(row, code),
        "name_zh": row.get("name_zh") or "",
        "name_en": row.get("name_en") or "",
        "name_ja": row.get("name_ja") or "",
        "name_ko": row.get("name_ko") or "",
        "recipe": working.get("recipe") or "",
        "method": working.get("method") or "",
        "benefit": benefit,
        "ban": ban,
        "nutrient": nutrient_display,
        "allergens": working.get("allergens") or "",
        "category": _recipe_category(working.get("category") or row.get("category")),
        "nutrients": mapped,
        "has_nutrients": bool(working.get("has_nutrients")) or bool(line),
        "nutrient_line": line,
        "benefit_match": score > 0,
        "benefit_score": score,
        "affiliate_slug": str(working.get("affiliate_slug") or row.get("affiliate_slug") or "").strip(),
        "affiliate": working.get("affiliate")
        if isinstance(working.get("affiliate"), dict)
        else row.get("affiliate")
        if isinstance(row.get("affiliate"), dict)
        else None,
        "ingredient_affiliates": ingredient_affiliates(working, foods=foods),
        "lang": code,
        "body_lang": "zh" if body_still_zh else body_lang,
        "body_still_zh": bool(body_still_zh and code != "zh"),
    }
    if not payload["affiliate"]:
        from .affiliate import affiliate_payload_from_join

        payload["affiliate"] = affiliate_payload_from_join(working) or affiliate_payload_from_join(row)
    for field, _header in NUTRIENT_FIELDS:
        payload[field] = working.get(field, row.get(field))
    return payload


def _recipe_category(raw) -> str:
    from .recipe_category import normalize_category

    return normalize_category(raw)


def public_recipe_list_item(row: dict, lang: str, score: int) -> dict:
    """Slim picker row: id + localized name + category for grid grouping."""
    code = normalize_lang(lang)
    return {
        "id": int(row["id"]),
        "country": row.get("country") or "",
        "name": localized_name(row, code),
        # Keep all title columns so web/App can follow UI lang without a refetch gap.
        "name_zh": row.get("name_zh") or "",
        "name_en": row.get("name_en") or "",
        "name_ja": row.get("name_ja") or "",
        "name_ko": row.get("name_ko") or "",
        "category": _recipe_category(row.get("category")),
        "benefit_match": score > 0,
        "benefit_score": score,
        "lang": code,
        "fields": "list",
    }


def _normalize_recipe_fields(fields: str | None) -> str:
    value = (fields or "full").strip().lower()
    if value in {"list", "names", "grid", "summary"}:
        return "list"
    return "full"


def filter_recipes(
    country: str,
    lang: str = "zh",
    patterns: dict[str, str] | None = None,
    pattern_labels: list[str] | None = None,
    allergies: list[str] | None = None,
    conditions: list[str] | None = None,
    scores: dict | None = None,
    female: bool = False,
    by_body: bool = False,
    limit: int | None = None,
    offset: int = 0,
    fields: str | None = None,
) -> dict:
    del pattern_labels  # tags without a 1–5 score must not filter
    wanted = (country or "").strip()
    if not wanted:
        raise ValueError("請選擇國家")
    lang = normalize_lang(lang)
    field_mode = _normalize_recipe_fields(fields)
    # Off: allergens (and listed conditions) only. On: also today's 1–5 organ patterns, including 脾／胃.
    organ_tags, condition_tokens, allergy_tokens = _filter_context(
        patterns, allergies, conditions, scores, female, by_body
    )
    foods = foods_index()
    cache_key = _filter_pick_cache_key(
        wanted, lang, organ_tags, allergy_tokens, condition_tokens, by_body
    )
    picked = _get_cached_picked(cache_key)
    matched_count = 0
    if picked is None:
        matched: list[tuple[int, dict[str, str]]] = []
        safe: list[tuple[int, dict[str, str]]] = []
        for row in recipe_rows_for_country(wanted):
            if is_fixture_recipe(row):
                continue
            if recipe_excluded(row, allergy_tokens, condition_tokens, organ_tags, foods):
                continue
            score = benefit_score(recipe_filter_benefit_blob(row, foods), organ_tags)
            item = (score, row)
            if score > 0:
                matched.append(item)
            else:
                safe.append(item)
        matched.sort(key=lambda item: (-item[0], localized_name(item[1], lang)))
        safe.sort(key=lambda item: localized_name(item[1], lang))
        # Collapse 海鮮炒麵·晚膳 / ·燉煮3 style variants to one dish (prefer plain stem).
        picked = dedupe_scored_recipes(matched + safe, lang)
        matched_count = len(matched)
        _store_cached_picked(cache_key, picked)
    else:
        matched_count = sum(1 for score, _row in picked if score > 0)
    total = len(picked)
    start = max(0, int(offset or 0))
    page_limit = None if limit is None else max(1, int(limit))
    if page_limit is not None:
        page = picked[start : start + page_limit]
    else:
        page = picked[start:]
    if field_mode == "list":
        recipes = [public_recipe_list_item(row, lang, score) for score, row in page]
    else:
        # List/dropdown path: skip per-row Foods.xls rewrite; reuse one foods index.
        from .health_labels import fetch_recipe_translations

        tr_map = fetch_recipe_translations(
            [int(row.get("id") or 0) for _score, row in page],
            lang,
        )
        recipes = [
            public_recipe(
                row, lang, score, simplify=False, foods=foods, translations=tr_map
            )
            for score, row in page
        ]
    end = start + len(recipes)
    return {
        "country": wanted,
        "lang": lang,
        "by_body": bool(by_body),
        "patterns": organ_tags,
        "fields": field_mode,
        "count": len(recipes),
        "total": total,
        "offset": start,
        "limit": page_limit,
        "has_more": end < total,
        "benefit_matches": matched_count,
        "recipes": recipes,
        "disclaimer": TEACHING_DISCLAIMER,
    }


def _name_match_rank(row: dict, needle: str, lang: str) -> int:
    """Higher is better. Exact localized/zh/en/ja/ko match beats substring."""
    if not needle:
        return 0
    fields = (
        localized_name(row, lang),
        row.get("name_zh") or "",
        row.get("name_en") or "",
        row.get("name_ja") or "",
        row.get("name_ko") or "",
    )
    best = 0
    for label in fields:
        text = (label or "").strip()
        if not text:
            continue
        folded = text.casefold()
        if folded == needle:
            best = max(best, 100)
        elif needle in folded or folded in needle:
            best = max(best, 40)
    return best


def find_recipes_by_name(
    name: str,
    lang: str = "zh",
    patterns: dict[str, str] | None = None,
    allergies: list[str] | None = None,
    conditions: list[str] | None = None,
    scores: dict | None = None,
    female: bool = False,
    by_body: bool = False,
    limit: int = 40,
    offset: int = 0,
    fields: str | None = None,
) -> dict:
    """Search Recipe.xls across all countries by dish name (exact preferred)."""
    needle = (name or "").strip().casefold()
    lang = normalize_lang(lang)
    field_mode = _normalize_recipe_fields(fields)
    organ_tags, condition_tokens, allergy_tokens = _filter_context(
        patterns, allergies, conditions, scores, female, by_body
    )
    foods = foods_index()
    ranked: list[tuple[int, int, dict]] = []
    if needle:
        for row in recipe_rows():
            if is_fixture_recipe(row):
                continue
            rank = _name_match_rank(row, needle, lang)
            if rank <= 0:
                continue
            if recipe_excluded(row, allergy_tokens, condition_tokens, organ_tags, foods):
                continue
            benefit = benefit_score(recipe_filter_benefit_blob(row, foods), organ_tags)
            ranked.append((rank, benefit, row))
        ranked = dedupe_ranked_recipes(ranked, lang)
    total = len(ranked)
    start = max(0, int(offset or 0))
    page_limit = None if limit is None else max(1, int(limit))
    if page_limit is not None:
        page = ranked[start : start + page_limit]
    else:
        page = ranked[start:]
    if field_mode == "list":
        recipes = [
            public_recipe_list_item(row, lang, benefit) for _rank, benefit, row in page
        ]
    else:
        from .health_labels import fetch_recipe_translations

        tr_map = fetch_recipe_translations(
            [int(row.get("id") or 0) for _rank, _benefit, row in page],
            lang,
        )
        recipes = [
            public_recipe(
                row, lang, benefit, simplify=False, foods=foods, translations=tr_map
            )
            for _rank, benefit, row in page
        ]
    end = start + len(recipes)
    return {
        "name": (name or "").strip(),
        "lang": lang,
        "by_body": bool(by_body),
        "patterns": organ_tags,
        "fields": field_mode,
        "count": len(recipes),
        "total": total,
        "offset": start,
        "limit": page_limit,
        "has_more": end < total,
        "recipes": recipes,
        "disclaimer": TEACHING_DISCLAIMER,
    }


HEALTH_FILTER_REJECT_NOTE = (
    "此食譜含有您的過敏原，或禁忌不符合您的特殊疾病限制，已從建議中排除。"
)


def recipe_blocked_by_health(
    row: dict | None,
    allergies: list[str] | None = None,
    conditions: list[str] | None = None,
    *,
    patterns: dict[str, str] | None = None,
    scores: dict | None = None,
    female: bool = False,
    by_body: bool = False,
    foods: dict[str, dict[str, str]] | None = None,
) -> bool:
    """Hard exclude via the same recipe_excluded path used by /api/recipes."""
    if not row:
        return True
    organ_tags, condition_tokens, allergy_tokens = _filter_context(
        patterns, allergies, conditions, scores, female, by_body
    )
    return recipe_excluded(
        row,
        allergy_tokens,
        condition_tokens,
        organ_tags,
        foods if foods is not None else foods_index(),
    )


def _diet_keyword_rank(row: dict, keywords: list[str], lang: str) -> int:
    """Rank local diet hits: name matches beat benefit/recipe substring hits."""
    if not keywords:
        return 1
    name_blob = " ".join(
        [
            localized_name(row, lang),
            row.get("name_zh") or "",
            row.get("name_en") or "",
            row.get("name_ja") or "",
            row.get("name_ko") or "",
        ]
    )
    body_blob = " ".join(
        [
            row.get("benefit") or "",
            row.get("recipe") or "",
            row.get("method") or "",
            row.get("ban") or "",
        ]
    )
    score = 0
    for raw in keywords:
        token = (raw or "").strip()
        if not token or token in {"食譜", "影片", "穴道", "照片", "圖片"}:
            continue
        if token.startswith("-") or token.startswith("不含"):
            continue
        if token in name_blob:
            score += 40
        elif token in body_blob:
            score += 10
    return score


def search_diet_safe_recipes(
    keywords: list[str] | None = None,
    allergies: list[str] | None = None,
    conditions: list[str] | None = None,
    *,
    lang: str = "zh",
    limit: int = 12,
    patterns: dict[str, str] | None = None,
    scores: dict | None = None,
    female: bool = False,
    by_body: bool = False,
) -> list[dict]:
    """Local diet candidates hard-filtered by allergens + special-disease bans.

    Same exclude rules as /api/recipes (recipe_excluded / allergy_exclude_tokens /
    CONDITION_BAN_TOKENS). Used by recipe article + video advice paths so Google
    soft keywords are not the only gate.
    """
    lang = normalize_lang(lang)
    organ_tags, condition_tokens, allergy_tokens = _filter_context(
        patterns, allergies, conditions, scores, female, by_body
    )
    foods = foods_index()
    keys = [str(k).strip() for k in (keywords or []) if str(k or "").strip()]
    ranked: list[tuple[int, int, dict]] = []
    safe_fallback: list[tuple[int, int, dict]] = []
    for row in recipe_rows():
        if is_fixture_recipe(row):
            continue
        if recipe_excluded(row, allergy_tokens, condition_tokens, organ_tags, foods):
            continue
        benefit = benefit_score(recipe_filter_benefit_blob(row, foods), organ_tags)
        kw_rank = _diet_keyword_rank(row, keys, lang)
        item = (kw_rank, benefit, row)
        safe_fallback.append(item)
        if not keys or kw_rank > 0:
            ranked.append(item)
    # Prefer keyword hits; if none, still return hard-filtered catalog rows.
    pool = ranked if ranked else safe_fallback
    pool = dedupe_ranked_recipes(pool, lang)
    page_limit = max(1, min(int(limit or 12), 40))
    page = pool[:page_limit]
    from .health_labels import fetch_recipe_translations

    tr_map = fetch_recipe_translations(
        [int(row.get("id") or 0) for _kw, _benefit, row in page],
        lang,
    )
    return [
        public_recipe(
            row, lang, benefit, simplify=False, foods=foods, translations=tr_map
        )
        for _kw, benefit, row in page
    ]
