"""Shared Qwen recipe translation helpers (batch script + BackgroundTasks).

Titles live on catalog_recipes.name_zh/en/ja/ko.
Long plain-text fields use recipe_translations (COALESCE fallback to zh baseline).

Cost-saving defaults (HIRE-95):
  1) Fixed identical ``SYSTEM_PROMPT`` (DashScope prefix / context cache)
  2) Pack 5–10 recipes per request with short JSON keys; remap in Python
  3) One call returns en + ja + ko together
  4) ``enable_thinking=False`` + ``thinking_budget=0``
  5) Realtime chat/completions + ``service_tier=flex`` first; Batch/jsonl
     export helpers documented for after free quota
  6) Resume by MySQL recipe_id + per-item retry on bad JSON items

Default model: qwen3.7-flash. Never log API key values.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import time
import urllib.error
import urllib.request
from typing import Any

from .config import ROOT
from .recipes import NAME_FIELDS, normalize_lang

logger = logging.getLogger(__name__)

LONG_FIELDS = ("recipe", "method", "benefit", "ban", "allergens", "nutrient")
UI_LANGS = ("zh", "en", "ja", "ko")
TARGET_LANGS = ("en", "ja", "ko")
_LANG_NAMES = {
    "zh": "Traditional Chinese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
}

# Short wire keys <-> long field names (pack API).
SHORT_TO_LONG = {
    "t": "name",  # title
    "r": "recipe",
    "m": "method",
    "b": "benefit",
    "x": "ban",
    "a": "allergens",
    "n": "nutrient",
}
LONG_TO_SHORT = {v: k for k, v in SHORT_TO_LONG.items()}
# title maps to name_* columns, not LONG_FIELDS
LONG_TO_SHORT["name"] = "t"

# Identical every request — keep byte-stable for DashScope prefix caching.
SYSTEM_PROMPT = (
    "You translate Traditional Chinese recipe catalog rows into English, Japanese, "
    "and Korean. Return ONLY one JSON object (no markdown) shaped as:\n"
    '{"items":[{"id":<int>,"en":{"t":"","r":"","m":"","b":"","x":"","a":"","n":""},'
    '"ja":{...},"ko":{...}}, ...]}\n'
    "Short keys: id=recipe_id, t=title, r=ingredients, m=method, b=benefit, "
    "x=ban/contraindications, a=allergens, n=nutrient blurb.\n"
    "Rules: preserve amounts, units, newlines, and placeholders like {price}; "
    "keep empty strings empty; do not invent HTML/markdown; use natural dish "
    "names (not pinyin dumps); translate every requested item into en, ja, and ko."
)

DEFAULT_QWEN_MODEL = "qwen3.7-flash"
FAILOVER_QWEN_MODEL = "qwen3.7-flash"
DEFAULT_QWEN_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
_QWEN_TIMEOUT_SEC = 660
_QWEN_RETRIES = 5
_QWEN_SERVICE_TIER = "flex"
_QWEN_MAX_TOKENS = 16384
# Thinking off for flash cost/latency (DashScope Qwen3).
_QWEN_EXTRA_BODY = {"enable_thinking": False, "thinking_budget": 0}

# Expand-job English placeholders (prefix + optional CJK leftovers).
_PLACEHOLDER_EN_PREFIXES = (
    "generic ",
    "kr ",
    "it ",
    "fr ",
    "es ",
    "sea ",
    "sa ",
    "me ",
    "na ",
    "wa ",
    "ea ",
    "za ",
    "cb ",
    "mx ",
    "an ",
    "sam ",
    "nd ",
    "uk ",
    "de ",
    "ee ",
    "bk ",
    "ca ",
    "cas ",
    "pc ",
    "cn ",
    "hk ",
    "jp ",
    "us ",
    "mo ",
    "gen ",
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_MISSING_KEY_LOGGED = False
_active_model_override: str | None = None


def has_qwen_key() -> bool:
    return bool(os.getenv("QWEN_API_KEY") or os.getenv("DASHSCOPE_API_KEY"))


has_gemini_key = has_qwen_key


def qwen_model_name() -> str:
    if _active_model_override:
        return _active_model_override
    return (
        (os.getenv("QWEN_MODEL") or os.getenv("DASHSCOPE_MODEL") or DEFAULT_QWEN_MODEL)
        .strip()
        or DEFAULT_QWEN_MODEL
    )


def _promote_to_failover(reason: str) -> str:
    global _active_model_override
    _active_model_override = FAILOVER_QWEN_MODEL
    logger.warning(
        "Qwen HTTP 403 free-quota exhausted on primary — failover to %s "
        "(%s). Keep Free Quota Only enabled in console.",
        FAILOVER_QWEN_MODEL,
        reason,
    )
    return FAILOVER_QWEN_MODEL


def qwen_base_url() -> str:
    raw = (
        os.getenv("QWEN_API_BASE")
        or os.getenv("DASHSCOPE_API_BASE")
        or DEFAULT_QWEN_BASE_URL
    ).strip().rstrip("/")
    return raw or DEFAULT_QWEN_BASE_URL


def qwen_api_key() -> str | None:
    key = os.getenv("QWEN_API_KEY") or os.getenv("DASHSCOPE_API_KEY")
    return key.strip() if key else None


def log_missing_key_once() -> None:
    global _MISSING_KEY_LOGGED
    if _MISSING_KEY_LOGGED:
        return
    _MISSING_KEY_LOGGED = True
    logger.info(
        "recipe_translate: QWEN_API_KEY / DASHSCOPE_API_KEY not set — "
        "skipping background translate"
    )


def source_hash(row: dict[str, Any]) -> str:
    blob = "\n".join(str(row.get(f) or "") for f in LONG_FIELDS)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_glossary() -> dict[str, Any]:
    for path in (ROOT / "glossary.json", ROOT / "app" / "glossary.json"):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            logger.exception("failed to load glossary %s", path)
    return {}


def name_en_is_placeholder(name_en: str | None) -> bool:
    """True when name_en is blank or an expand-job stub (needs real EN)."""
    en = str(name_en or "").strip()
    if not en:
        return True
    low = en.casefold()
    if any(low.startswith(p) for p in _PLACEHOLDER_EN_PREFIXES):
        return True
    # "Pacific 燉-雞-飯" style leftovers
    if _CJK_RE.search(en) and " " in en and "-" in en:
        return True
    return False


def _scrub_secret(text: str, api_key: str) -> str:
    if api_key and api_key in text:
        return text.replace(api_key, "***")
    return text


def _extract_chat_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("Qwen returned no choices")
    message = (choices[0] or {}).get("message") or {}
    text = str(message.get("content") or "").strip()
    if not text:
        raise RuntimeError("Qwen returned empty content")
    return text


def _parse_model_json_text(text: str) -> dict[str, Any]:
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise RuntimeError("Qwen returned non-object JSON")
    return data


def _parse_model_json(raw: str) -> dict[str, Any]:
    envelope = json.loads(raw)
    return _parse_model_json_text(_extract_chat_text(envelope))


def _backoff_seconds(attempt: int) -> float:
    base = min(10.0, 5.0 * (2 ** max(0, attempt - 1)))
    low = max(5.0, base * 0.85)
    high = min(10.0, max(low, base))
    return random.uniform(low, high)


def _qwen_chat_json(
    messages: list[dict[str, str]],
    model: str,
    api_key: str,
    *,
    max_tokens: int = _QWEN_MAX_TOKENS,
) -> dict[str, Any]:
    """POST /chat/completions with fixed system+user messages."""
    url = f"{qwen_base_url()}/chat/completions"
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": int(max_tokens),
        "response_format": {"type": "json_object"},
        "service_tier": _QWEN_SERVICE_TIER,
        **_QWEN_EXTRA_BODY,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_QWEN_TIMEOUT_SEC) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
        except Exception:
            detail = str(exc.reason)
        scrubbed = _scrub_secret(detail, api_key)
        logger.warning("Qwen HTTP %s model=%s detail=%s", exc.code, model, scrubbed)
        raise RuntimeError(f"Qwen HTTP {exc.code}") from exc
    except Exception as exc:
        logger.warning("Qwen call failed model=%s err=%s", model, type(exc).__name__)
        raise RuntimeError(f"Qwen {type(exc).__name__}") from exc
    return _parse_model_json(raw)


def _qwen_generate_json_once(prompt: str, model: str, api_key: str) -> dict[str, Any]:
    """Legacy single-user-message helper (still uses fixed SYSTEM_PROMPT)."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    return _qwen_chat_json(messages, model, api_key)


def _qwen_generate_json(prompt: str) -> dict[str, Any]:
    """POST with 429 backoff and 403→flash free-quota failover."""
    api_key = qwen_api_key()
    if not api_key:
        raise RuntimeError("QWEN_API_KEY / DASHSCOPE_API_KEY not set")

    model = qwen_model_name()
    failover_tried = model == FAILOVER_QWEN_MODEL
    last_err: Exception | None = None
    attempt = 1
    while attempt <= _QWEN_RETRIES:
        try:
            return _qwen_generate_json_once(prompt, model, api_key)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            msg = str(exc)
            if (
                "HTTP 403" in msg
                and not failover_tried
                and model != FAILOVER_QWEN_MODEL
            ):
                model = _promote_to_failover(msg)
                failover_tried = True
                attempt = 1
                continue
            retryable = (
                "HTTP 429" in msg
                or "HTTP 503" in msg
                or "HTTP 502" in msg
                or "Timeout" in msg
                or "URLError" in msg
                or "ConnectionError" in msg
            )
            if retryable and attempt < _QWEN_RETRIES:
                delay = _backoff_seconds(attempt)
                logger.info(
                    "Qwen retry attempt=%s/%s model=%s sleep=%.1fs reason=%s",
                    attempt,
                    _QWEN_RETRIES,
                    model,
                    delay,
                    msg,
                )
                time.sleep(delay)
                attempt += 1
                continue
            break
    assert last_err is not None
    raise last_err


def _qwen_chat_json_retry(messages: list[dict[str, str]]) -> dict[str, Any]:
    api_key = qwen_api_key()
    if not api_key:
        raise RuntimeError("QWEN_API_KEY / DASHSCOPE_API_KEY not set")
    model = qwen_model_name()
    failover_tried = model == FAILOVER_QWEN_MODEL
    last_err: Exception | None = None
    attempt = 1
    while attempt <= _QWEN_RETRIES:
        try:
            return _qwen_chat_json(messages, model, api_key)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            msg = str(exc)
            if (
                "HTTP 403" in msg
                and not failover_tried
                and model != FAILOVER_QWEN_MODEL
            ):
                model = _promote_to_failover(msg)
                failover_tried = True
                attempt = 1
                continue
            retryable = (
                "HTTP 429" in msg
                or "HTTP 503" in msg
                or "HTTP 502" in msg
                or "Timeout" in msg
                or "URLError" in msg
                or "ConnectionError" in msg
            )
            if retryable and attempt < _QWEN_RETRIES:
                delay = _backoff_seconds(attempt)
                time.sleep(delay)
                attempt += 1
                continue
            break
    assert last_err is not None
    raise last_err


def _row_to_short_payload(row: dict[str, Any]) -> dict[str, Any]:
    rid = int(row["recipe_id"])
    title = str(row.get("name_zh") or row.get("name") or "").strip()
    out: dict[str, Any] = {"id": rid, "t": title}
    for long_name, short in LONG_TO_SHORT.items():
        if long_name == "name":
            continue
        out[short] = str(row.get(long_name) or "")
    return out


def _expand_lang_block(block: Any) -> dict[str, str]:
    """Map short keys → long field dict including name."""
    if not isinstance(block, dict):
        return {}
    out: dict[str, str] = {}
    for short, long_name in SHORT_TO_LONG.items():
        val = block.get(short)
        if val is None and long_name in block:
            val = block.get(long_name)
        if long_name == "name":
            out["name"] = str(val or "").strip()
        else:
            out[long_name] = str(val or "")
    return out


def qwen_translate_pack(
    rows: list[dict[str, Any]],
    *,
    retry_solo_on_item_fail: bool = True,
) -> dict[int, dict[str, dict[str, str]]]:
    """Translate 1–10 recipes in one call → {recipe_id: {en|ja|ko: fields}}.

    Each fields dict has name + LONG_FIELDS. Missing/bad items optionally
    retried solo (per-item retry).
    """
    if not rows:
        return {}
    if not has_qwen_key():
        raise RuntimeError("QWEN_API_KEY / DASHSCOPE_API_KEY not set")
    if len(rows) > 10:
        raise ValueError("pack size must be <= 10")

    payload = {"items": [_row_to_short_payload(r) for r in rows]}
    user_content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    data = _qwen_chat_json_retry(messages)
    items = data.get("items")
    if not isinstance(items, list):
        # Some models nest under "data"
        items = data.get("data") if isinstance(data.get("data"), list) else None
    if not isinstance(items, list):
        raise RuntimeError("Qwen pack response missing items[]")

    by_id: dict[int, dict[str, dict[str, str]]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            rid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        lang_map: dict[str, dict[str, str]] = {}
        for lang in TARGET_LANGS:
            block = item.get(lang)
            expanded = _expand_lang_block(block)
            if expanded:
                lang_map[lang] = expanded
        if lang_map:
            by_id[rid] = lang_map

    wanted = {int(r["recipe_id"]) for r in rows}
    missing = sorted(wanted - set(by_id.keys()))
    if missing and retry_solo_on_item_fail:
        logger.warning("pack missing ids=%s — solo retry", missing)
        row_by_id = {int(r["recipe_id"]): r for r in rows}
        for rid in missing:
            row = row_by_id.get(rid)
            if not row:
                continue
            try:
                solo = qwen_translate_pack([row], retry_solo_on_item_fail=False)
                by_id.update(solo)
            except Exception:
                logger.exception("solo retry failed recipe_id=%s", rid)
    return by_id


def apply_pack_translations(
    row: dict[str, Any],
    lang_map: dict[str, dict[str, str]],
    *,
    overwrite_placeholder_en: bool = True,
    skip_name_langs: set[str] | None = None,
    skip_body_langs: set[str] | None = None,
) -> dict[str, Any]:
    """Write pack result into name_* + recipe_translations. Returns stats."""
    rid = int(row["recipe_id"])
    skip_names = set(skip_name_langs or ())
    skip_bodies = set(skip_body_langs or ())
    digest = source_hash({f: str(row.get(f) or "") for f in LONG_FIELDS})
    stats = {"names": 0, "bodies": 0}

    # Title columns
    name_updates: dict[str, str] = {}
    for lang in TARGET_LANGS:
        if lang in skip_names:
            continue
        fields = lang_map.get(lang) or {}
        title = str(fields.get("name") or "").strip()
        if not title:
            continue
        col = NAME_FIELDS[lang]
        existing = str(row.get(col) or "").strip()
        if lang == "en" and overwrite_placeholder_en and name_en_is_placeholder(existing):
            name_updates[col] = title
        elif not existing:
            name_updates[col] = title
    if name_updates:
        update_name_columns(rid, name_updates)
        stats["names"] = len(name_updates)

    for lang in TARGET_LANGS:
        if lang in skip_bodies:
            continue
        fields = lang_map.get(lang) or {}
        body = {f: str(fields.get(f) or "") for f in LONG_FIELDS}
        if not any(v.strip() for v in body.values()):
            continue
        upsert_translation(lang, rid, body, digest)
        stats["bodies"] += 1
    return stats


def qwen_translate(
    row: dict[str, Any],
    target_lang: str,
    *,
    source_lang: str = "zh",
    include_title: bool = False,
) -> dict[str, str]:
    """Single-lang helper kept for callers; prefers pack under the hood when possible."""
    if not has_qwen_key():
        raise RuntimeError("QWEN_API_KEY / DASHSCOPE_API_KEY not set")

    code = normalize_lang(target_lang)
    src = normalize_lang(source_lang)
    if code == src:
        raise ValueError("target_lang must differ from source_lang")

    # Prefer one-shot pack when translating from zh with a recipe_id present.
    rid = row.get("recipe_id")
    if rid is not None and src == "zh":
        pack_row = dict(row)
        pack_row["recipe_id"] = int(rid)
        if include_title and not pack_row.get("name_zh"):
            pack_row["name_zh"] = str(row.get("name") or "")
        packed = qwen_translate_pack([pack_row], retry_solo_on_item_fail=True)
        lang_map = packed.get(int(rid)) or {}
        fields = lang_map.get(code) or {}
        out = {f: str(fields.get(f) or "") for f in LONG_FIELDS}
        if include_title:
            out["name"] = str(fields.get("name") or "").strip()
        return out

    # Fallback: single-lang user payload (still uses fixed SYSTEM_PROMPT).
    payload: dict[str, str] = {field: str(row.get(field) or "") for field in LONG_FIELDS}
    keys = list(LONG_FIELDS)
    if include_title:
        title = (
            str(row.get("name") or "").strip()
            or str(row.get(NAME_FIELDS.get(src, "name_zh")) or "").strip()
        )
        payload["name"] = title
        keys = ["name", *LONG_FIELDS]

    glossary = load_glossary()
    glossary_note = ""
    if glossary:
        glossary_note = (
            " Prefer these glossary mappings when present: "
            + json.dumps(glossary, ensure_ascii=False)[:2000]
            + "."
        )

    src_name = _LANG_NAMES.get(src, src)
    tgt_name = _LANG_NAMES.get(code, code)
    # User message only — system prompt stays identical for caching.
    user_prompt = (
        f"Translate these {src_name} fields into {tgt_name} only. "
        f'Return JSON {{"items":[{{"id":0,"{code}":{{short keys}}}}]}} '
        f"using short keys t/r/m/b/x/a/n for {keys}."
        f"{glossary_note}\n"
        + json.dumps({"id": 0, **{LONG_TO_SHORT.get(k, k): payload.get(k) or "" for k in keys}}, ensure_ascii=False)
    )
    data = _qwen_generate_json(user_prompt)
    # Accept either pack shape or flat long keys.
    items = data.get("items")
    if isinstance(items, list) and items:
        block = (items[0] or {}).get(code) or items[0]
        expanded = _expand_lang_block(block)
        if expanded:
            out = {f: str(expanded.get(f) or "") for f in LONG_FIELDS}
            if include_title:
                out["name"] = str(expanded.get("name") or "").strip()
            return out
    out = {field: str(data.get(field) or "") for field in LONG_FIELDS}
    if include_title:
        out["name"] = str(data.get("name") or data.get("t") or "").strip()
    return out


gemini_translate = qwen_translate


def upsert_translation(
    lang: str,
    recipe_id: int,
    fields: dict[str, Any],
    digest: str,
) -> None:
    from .db import connect
    from .health_labels import ensure_label_tables

    code = normalize_lang(lang)
    if code == "zh":
        return
    ensure_label_tables()
    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO recipe_translations
                  (recipe_id, lang, recipe, method, benefit, ban, allergens, nutrient, source_hash)
                VALUES
                  (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  recipe=VALUES(recipe),
                  method=VALUES(method),
                  benefit=VALUES(benefit),
                  ban=VALUES(ban),
                  allergens=VALUES(allergens),
                  nutrient=VALUES(nutrient),
                  source_hash=VALUES(source_hash)
                """,
                (
                    int(recipe_id),
                    code,
                    fields.get("recipe") or "",
                    fields.get("method") or "",
                    fields.get("benefit") or "",
                    fields.get("ban") or "",
                    fields.get("allergens") or "",
                    fields.get("nutrient") or "",
                    digest,
                ),
            )
    finally:
        conn.close()


def update_name_columns(recipe_id: int, names: dict[str, str]) -> None:
    from .db import connect
    from .shared_catalog import invalidate_recipe_mysql_cache

    sets: list[str] = []
    values: list[Any] = []
    for lang, col in NAME_FIELDS.items():
        text = str(names.get(col) or names.get(lang) or "").strip()
        if not text:
            continue
        sets.append(f"`{col}` = %s")
        values.append(text)
    if not sets:
        return
    values.append(int(recipe_id))
    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE catalog_recipes SET " + ", ".join(sets) + " WHERE recipe_id = %s",
                values,
            )
    finally:
        conn.close()
    invalidate_recipe_mysql_cache()


def _load_recipe_row(recipe_id: int) -> dict[str, Any] | None:
    from .db import connect

    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT recipe_id, name_zh, name_en, name_ja, name_ko,
                       recipe, method, benefit, ban, allergens, nutrient
                FROM catalog_recipes
                WHERE recipe_id = %s
                """,
                (int(recipe_id),),
            )
            row = cur.fetchone()
            return dict(row) if row else None
    except Exception:
        logger.exception("recipe_translate: load recipe_id=%s failed", recipe_id)
        return None
    finally:
        conn.close()


def _existing_translation_langs(recipe_id: int) -> set[str]:
    from .db import connect
    from .health_labels import ensure_label_tables

    ensure_label_tables()
    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT lang FROM recipe_translations
                WHERE recipe_id = %s
                  AND (
                    NULLIF(recipe,'') IS NOT NULL
                    OR NULLIF(method,'') IS NOT NULL
                    OR NULLIF(benefit,'') IS NOT NULL
                  )
                """,
                (int(recipe_id),),
            )
            return {normalize_lang(r["lang"]) for r in (cur.fetchall() or [])}
    except Exception:
        logger.exception("recipe_translate: list translations failed id=%s", recipe_id)
        return set()
    finally:
        conn.close()


def write_source_lang_fields(
    recipe_id: int,
    source_lang: str,
    *,
    title: str | None = None,
    body: dict[str, str] | None = None,
) -> None:
    code = normalize_lang(source_lang)
    if title and str(title).strip():
        col = NAME_FIELDS.get(code, "name_zh")
        update_name_columns(recipe_id, {col: str(title).strip()})
    if not body:
        return
    fields = {f: str(body.get(f) or "") for f in LONG_FIELDS}
    if not any(fields.values()):
        return
    if code == "zh":
        from .shared_catalog import update_recipe

        update_recipe(recipe_id, fields)
    else:
        upsert_translation(code, recipe_id, fields, source_hash(fields))


def translate_recipe_missing_langs(
    recipe_id: int,
    source_lang: str = "zh",
    *,
    skip_name_langs: list[str] | tuple[str, ...] | None = None,
    skip_body_langs: list[str] | tuple[str, ...] | None = None,
) -> None:
    """Background job: one pack call fills empty name_* + bodies for en/ja/ko."""
    if not has_qwen_key():
        log_missing_key_once()
        return

    rid = int(recipe_id)
    src = normalize_lang(source_lang)
    row = _load_recipe_row(rid)
    if not row:
        logger.warning("recipe_translate: recipe_id=%s not found", rid)
        return

    skip_names = {normalize_lang(x) for x in (skip_name_langs or [])}
    skip_bodies = {normalize_lang(x) for x in (skip_body_langs or [])}
    skip_names.add(src)

    for lang, col in NAME_FIELDS.items():
        existing = str(row.get(col) or "").strip()
        if not existing:
            continue
        if lang == "en" and name_en_is_placeholder(existing):
            continue  # still needs real EN
        skip_names.add(lang)

    skip_bodies |= _existing_translation_langs(rid)
    skip_bodies.add("zh")

    need_any_name = any(lang not in skip_names for lang in TARGET_LANGS)
    need_any_body = any(lang not in skip_bodies for lang in TARGET_LANGS)
    if not need_any_name and not need_any_body:
        return

    try:
        packed = qwen_translate_pack([row], retry_solo_on_item_fail=True)
        lang_map = packed.get(rid) or {}
        if not lang_map:
            logger.warning("recipe_translate: empty pack for recipe_id=%s", rid)
            return
        stats = apply_pack_translations(
            row,
            lang_map,
            overwrite_placeholder_en=True,
            skip_name_langs=skip_names,
            skip_body_langs=skip_bodies,
        )
        logger.info(
            "recipe_translate: ok recipe_id=%s pack names=%s bodies=%s",
            rid,
            stats["names"],
            stats["bodies"],
        )
    except Exception:
        logger.exception("recipe_translate: pack failed recipe_id=%s", rid)


def schedule_recipe_translate(
    background_tasks: Any,
    recipe_id: int | str | None,
    source_lang: str,
    *,
    created: bool = False,
    updated: bool = False,
    skip_name_langs: list[str] | None = None,
    skip_body_langs: list[str] | None = None,
) -> bool:
    if not created and not updated:
        return False
    if recipe_id is None or recipe_id == "":
        return False
    try:
        rid = int(recipe_id)
    except (TypeError, ValueError):
        return False
    if not has_qwen_key():
        log_missing_key_once()
        return False
    background_tasks.add_task(
        translate_recipe_missing_langs,
        rid,
        normalize_lang(source_lang),
        skip_name_langs=skip_name_langs,
        skip_body_langs=skip_body_langs,
    )
    return True


def export_batch_jsonl(
    rows: list[dict[str, Any]],
    out_path: str | os.PathLike[str],
    *,
    pack_size: int = 8,
) -> int:
    """Write DashScope/OpenAI-style Batch JSONL (one pack request per line).

    Use after free quota for non-urgent bulk. Does not submit the job —
    upload via DashScope Batch console/API. Returns line count.
    """
    path = os.fspath(out_path)
    n = 0
    with open(path, "w", encoding="utf-8") as fh:
        for i in range(0, len(rows), max(1, min(10, pack_size))):
            chunk = rows[i : i + max(1, min(10, pack_size))]
            payload = {"items": [_row_to_short_payload(r) for r in chunk]}
            body = {
                "model": qwen_model_name(),
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": json.dumps(
                            payload, ensure_ascii=False, separators=(",", ":")
                        ),
                    },
                ],
                "temperature": 0.2,
                "max_tokens": _QWEN_MAX_TOKENS,
                "response_format": {"type": "json_object"},
                "service_tier": _QWEN_SERVICE_TIER,
                **_QWEN_EXTRA_BODY,
            }
            line = {
                "custom_id": f"pack-{chunk[0]['recipe_id']}-{chunk[-1]['recipe_id']}",
                "method": "POST",
                "url": "/v1/chat/completions",
                "body": body,
            }
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
            n += 1
    return n
