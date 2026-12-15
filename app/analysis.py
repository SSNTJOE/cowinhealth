from __future__ import annotations

import base64
import re
from collections import Counter
from io import BytesIO
from typing import Any

from PIL import Image, ImageFilter

from .health_flags import (
    CONDITION_OPTIONS,
    canonicalize_condition_label,
    disease_affected_organs,
)
from .syndrome import (
    ORGAN_LABEL,
    ORGAN_META,
    SYMPTOM_RULES,
    add,
    apply_color_findings,
    apply_pulse,
    apply_text,
    compose_organ_health,
    empty_evidence,
    finalize,
    apply_pattern_scores_to_evidence,
    organ_patterns_from_color_blocks,
    organ_scores_from_color_blocks,
    omit_uterus_judgment,
    overlay_from_pattern_label,
    pattern_kinds_gained,
    score_spleen_stomach_symptoms,
    serialize_organ_health,
)


def clamp(value: float, low: int = 1, high: int = 10) -> int:
    return max(low, min(high, int(round(value))))


_USER_PROSE_KEYS = frozenset(
    {
        "interpretation",
        "meaning",
        "reading",
        "text",
        "note",
        "tip_heat_flag_text",
        "liver_side_flag_text",
        "root_flag_text",
        "sixth_note",
        "lab_text",
        "color_label",
    }
)


def strip_color_measurement_prose(text: str) -> str:
    """Drop Lab / YCrCb / hex / ΔE teaching numbers; keep short clinical words."""
    s = str(text or "").strip()
    if not s:
        return ""
    s = re.sub(
        r"（[^）]*(?:Cr|Cb|Δ[CELab\*]|ΔE|L\*|a\*|b\*|YCrCb|CIELAB|教學|色澤|健康分|#(?:[0-9A-Fa-f]{6}))[^）]*）",
        "",
        s,
    )
    s = re.sub(
        r"\([^)]*(?:Cr|Cb|Δ[CELab\*]|ΔE|L\*|a\*|b\*|YCrCb|CIELAB|#(?:[0-9A-Fa-f]{6}))[^)]*\)",
        "",
        s,
    )
    s = re.sub(r"#[0-9A-Fa-f]{6}", "", s)
    s = re.sub(r"[Δ]?Cr\s*[-+]?\d+(?:\.\d+)?", "", s)
    s = re.sub(r"[Δ]?Cb\s*[-+]?\d+(?:\.\d+)?", "", s)
    s = re.sub(r"[Δ]?L\*\s*[=:]?\s*[-+]?\d+(?:\.\d+)?", "", s)
    s = re.sub(r"[Δ]?[ab]\*\s*[=:]?\s*[-+]?\d+(?:\.\d+)?", "", s)
    s = re.sub(r"ΔE\*?/?\d*", "", s)
    s = re.sub(r"／a\*", "", s)
    s = re.sub(r"(?:L\*|a\*|b\*|YCrCb|CIELAB)", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s.strip("，,／/ →\-")


def sanitize_user_prose_tree(obj: Any) -> Any:
    """Walk analysis payloads and strip measurement teaching from user prose fields."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for key, value in obj.items():
            if key == "lab_text":
                out[key] = ""
            elif key in _USER_PROSE_KEYS and isinstance(value, str):
                out[key] = strip_color_measurement_prose(value)
            elif key == "findings" and isinstance(value, list):
                out[key] = [
                    strip_color_measurement_prose(str(item)) if item is not None else item
                    for item in value
                ]
            else:
                out[key] = sanitize_user_prose_tree(value)
        return out
    if isinstance(obj, list):
        return [sanitize_user_prose_tree(item) for item in obj]
    return obj


# User-facing face summary: short organ patterns only (no gate / threshold jargon).
_FACE_GATE_JARGON = (
    "門檻",
    "對比",
    "擴散",
    "訊號",
    "未達",
    "教學示範",
    "物理陰影",
)
_FACE_EMPTY_MEANINGS = frozenset(
    {
        "",
        "未見明顯偏色",
        "未見明顯色差",
        "接近基本色",
        "未見全臉色偏",
        "基本色",
        "臉色基準",
        "眼色以白與黑為主",
    }
)
_OVERLAY_BIAS_SHORT = {
    "strong-hot.png": "實熱",
    "weak-hot.png": "虛熱",
    "strong-cold.png": "實寒",
    "weak-cold.png": "虛寒",
    "mositure.png": "濕氣",
    "moisture.png": "濕氣",
}
_ORGAN_HIT_RE = re.compile(
    r"(?:腸胃|脾胃|肝膽|心肺|脾腎|肝腎|心和肺|"
    r"小腸|大腸|膀胱|子宮|肺|心|肝|膽|脾|胃|腎)"
    r"(?:實熱|虛熱|實寒|虛寒|寒濕|濕熱|濕氣|陰虛|陽虛|血虛|火|寒凝)?"
)


def _is_face_gate_jargon(text: str) -> bool:
    s = str(text or "")
    return any(token in s for token in _FACE_GATE_JARGON)


def _short_organ_hit(text: str) -> str | None:
    """Extract a brief organ-pattern phrase for user UI, or None."""
    s = strip_color_measurement_prose(str(text or "")).strip()
    if not s or s in _FACE_EMPTY_MEANINGS or _is_face_gate_jargon(s):
        return None
    if "→" in s:
        s = s.split("→")[-1].strip()
    s = re.sub(r"（[^）]*）", "", s).strip()
    s = re.sub(r"\([^)]*\)", "", s).strip()
    if not s or s in _FACE_EMPTY_MEANINGS or _is_face_gate_jargon(s):
        return None
    # Drop cell/grid teaching leftovers.
    if re.search(r"第\d+格|區塊|格下半|格上半", s):
        return None
    if len(s) > 16:
        return None
    hit = _ORGAN_HIT_RE.fullmatch(s) or _ORGAN_HIT_RE.search(s)
    if not hit:
        return None
    phrase = hit.group(0)
    # Prefer full string when it is already a compact organ hit.
    if _ORGAN_HIT_RE.fullmatch(s):
        phrase = s
    # Normalize a few spoken variants.
    phrase = phrase.replace("心和肺", "心肺")
    if phrase.endswith(("實熱", "虛熱", "實寒", "虛寒", "寒濕", "濕熱", "濕氣", "陰虛", "陽虛", "血虛", "寒凝")):
        return phrase
    # Flag text like "→ 胃" with pattern carried separately — skip bare organ here.
    if phrase in FACE_ZH_TO_ORGAN or phrase in ("腸胃", "脾胃", "肝膽", "心肺", "脾腎", "肝腎"):
        return None
    return phrase


def _bias_from_overlay_and_patterns(
    overlay: str | None,
    patterns: tuple[tuple[str, float], ...] | list[tuple[str, float]] | None,
) -> str:
    bias = _OVERLAY_BIAS_SHORT.get(str(overlay or ""), "")
    names = {str(name) for name, _w in (patterns or ())}
    if "寒濕" in names:
        return "寒濕"
    if "濕熱" in names:
        return "濕熱"
    if "濕氣" in names and not bias:
        return "濕氣"
    if "熱證" in names and "虛證" in names:
        return "虛熱"
    if "熱證" in names and "實證" in names:
        return "實熱"
    if "寒證" in names and "虛證" in names:
        return "虛寒"
    if "寒證" in names and "實證" in names:
        return "實寒"
    return bias


def brief_face_organ_summary(
    flags: list[dict[str, Any]] | None,
    cells: list[dict[str, Any]] | None,
    best_overlay: dict[str, tuple[float, str, tuple[tuple[str, float], ...]]] | None = None,
) -> str:
    """Brief user-facing face result: 肺實熱、腸胃實熱、腎寒濕 …"""
    ordered: list[str] = []
    seen: set[str] = set()

    def push(phrase: str | None) -> None:
        if not phrase or phrase in seen:
            return
        seen.add(phrase)
        ordered.append(phrase)

    for flag in flags or []:
        text = str(flag.get("text") or "")
        hit = _short_organ_hit(text)
        if hit:
            push(hit)
            continue
        # Reconstruct from organ-ish conclusion + pattern, e.g. "→ 胃" + 實熱.
        pattern = str(flag.get("pattern") or "").strip()
        if not pattern or pattern in _FACE_EMPTY_MEANINGS:
            continue
        tail = text.split("→")[-1].strip() if "→" in text else ""
        tail = re.sub(r"（[^）]*）", "", tail).strip()
        if tail in FACE_ZH_TO_ORGAN or tail in ("腸胃", "脾胃", "肝膽", "心肺", "脾腎", "肝腎"):
            push(f"{tail}{pattern}")

    for cell in cells or []:
        push(_short_organ_hit(str(cell.get("meaning") or "")))
        for part in (cell.get("split") or []) + (cell.get("subregions") or []):
            push(_short_organ_hit(str(part.get("meaning") or "")))

    for organ, payload in (best_overlay or {}).items():
        try:
            _score, overlay, patterns = payload
        except (TypeError, ValueError):
            continue
        bias = _bias_from_overlay_and_patterns(overlay, patterns)
        zh = ORGAN_LABEL.get(organ) or ""
        if not zh or not bias:
            continue
        push(f"{zh}{bias}")

    return "、".join(ordered[:6])


def face_user_interpretation(
    overall: dict[str, Any] | None,
    flags: list[dict[str, Any]] | None,
    cells: list[dict[str, Any]] | None,
    best_overlay: dict[str, tuple[float, str, tuple[tuple[str, float], ...]]] | None = None,
) -> str:
    """Prefer organ hits; never expose local-contrast / threshold gate jargon."""
    summary = brief_face_organ_summary(flags, cells, best_overlay)
    if summary:
        return summary
    raw = strip_color_measurement_prose(
        str((overall or {}).get("meaning") or (overall or {}).get("bias") or "")
    )
    if raw and not _is_face_gate_jargon(raw) and raw not in _FACE_EMPTY_MEANINGS:
        # Keep short whole-face labels like 全臉實寒 without measurement asides.
        short = re.sub(r"（[^）]*）", "", raw).strip()
        if short.startswith("全臉") and len(short) <= 8:
            return short
        if short in ("實熱", "實寒", "虛熱", "虛寒", "濕氣", "寒濕", "濕熱"):
            return short
    if (overall or {}).get("suppressed"):
        return "未見明顯偏色"
    return "未見明顯偏色" if not raw or raw in _FACE_EMPTY_MEANINGS or _is_face_gate_jargon(raw) else raw


# --- Multi-source organ summary consensus (face × tongue body × coating + disease/symptoms) ---

_HEALTHY_PATTERN_LABELS = frozenset(
    {"健康", "待觀察", "未定", "正常", "接近正常", "接近基本色", "基本色", "", None}
)
_PATTERN_FAMILY_HEAT = "heat"
_PATTERN_FAMILY_COLD = "cold"
_PATTERN_FAMILY_DAMP_HEAT = "damp_heat"
_PATTERN_FAMILY_COLD_DAMP = "cold_damp"
_PATTERN_FAMILY_DAMP = "damp"
_PATTERN_FAMILY_NONE = "none"

_API_TO_SHORT_BIAS = {
    "實證熱證": "實熱",
    "虛證熱證": "虛熱",
    "實證寒證": "實寒",
    "虛證寒證": "虛寒",
    "濕熱證": "濕熱",
    "寒濕證": "寒濕",
    "濕氣較重": "濕氣",
    "實熱": "實熱",
    "虛熱": "虛熱",
    "實寒": "實寒",
    "虛寒": "虛寒",
    "濕熱": "濕熱",
    "寒濕": "寒濕",
    "濕氣": "濕氣",
}


def pattern_short_bias(label: str | None) -> str:
    """Map stored api_pattern / bias to a short user-facing cold/heat token."""
    raw = str(label or "").strip()
    if not raw or raw in _HEALTHY_PATTERN_LABELS:
        return ""
    if raw in _API_TO_SHORT_BIAS:
        return _API_TO_SHORT_BIAS[raw]
    for token in ("濕熱", "寒濕", "實熱", "虛熱", "實寒", "虛寒", "濕氣"):
        if token in raw:
            return token
    if "熱" in raw:
        return "虛熱" if "虛" in raw else "實熱"
    if "寒" in raw or "冷" in raw:
        return "虛寒" if "虛" in raw else "實寒"
    if "濕" in raw:
        return "濕氣"
    return ""


def pattern_cold_heat_family(label: str | None) -> str:
    """Coarse family for agreement checks (heat vs cold vs damp variants)."""
    bias = pattern_short_bias(label)
    if not bias:
        return _PATTERN_FAMILY_NONE
    if bias == "濕熱":
        return _PATTERN_FAMILY_DAMP_HEAT
    if bias == "寒濕":
        return _PATTERN_FAMILY_COLD_DAMP
    if bias == "濕氣":
        return _PATTERN_FAMILY_DAMP
    if bias in ("實熱", "虛熱") or "熱" in bias:
        return _PATTERN_FAMILY_HEAT
    if bias in ("實寒", "虛寒") or "寒" in bias:
        return _PATTERN_FAMILY_COLD
    return _PATTERN_FAMILY_NONE


def _families_conflict(a: str, b: str) -> bool:
    if a in (_PATTERN_FAMILY_NONE, "") or b in (_PATTERN_FAMILY_NONE, ""):
        return False
    heatish = {_PATTERN_FAMILY_HEAT, _PATTERN_FAMILY_DAMP_HEAT}
    coldish = {_PATTERN_FAMILY_COLD, _PATTERN_FAMILY_COLD_DAMP}
    if a in heatish and b in coldish:
        return True
    if a in coldish and b in heatish:
        return True
    return False


def _prefer_api_label(*labels: str | None) -> str:
    """Prefer the most specific non-healthy api_pattern among candidates."""
    rank = {
        "實證熱證": 6,
        "虛證熱證": 5,
        "實證寒證": 6,
        "虛證寒證": 5,
        "濕熱證": 4,
        "寒濕證": 4,
        "濕氣較重": 3,
        "實熱": 6,
        "虛熱": 5,
        "實寒": 6,
        "虛寒": 5,
        "濕熱": 4,
        "寒濕": 4,
        "濕氣": 3,
    }
    best = ""
    best_score = -1
    for raw in labels:
        label = str(raw or "").strip()
        if not label or label in _HEALTHY_PATTERN_LABELS:
            continue
        score = rank.get(label, 1)
        if score > best_score:
            best = label
            best_score = score
    if best in ("實熱", "虛熱", "實寒", "虛寒", "濕熱", "寒濕", "濕氣"):
        return {
            "實熱": "實證熱證",
            "虛熱": "虛證熱證",
            "實寒": "實證寒證",
            "虛寒": "虛證寒證",
            "濕熱": "濕熱證",
            "寒濕": "寒濕證",
            "濕氣": "濕氣較重",
        }.get(best, best)
    return best


def _bias_from_text_blob(text: str) -> str:
    """Infer a coarse cold/heat lean from 今日感覺／不舒服 wording."""
    blob = text or ""
    heat_hits = sum(
        1
        for w in (
            "口苦",
            "口乾",
            "口渴",
            "發燒",
            "黃痰",
            "咽痛",
            "長痘",
            "發炎",
            "心煩",
            "易怒",
            "灼熱",
            "小便黃",
            "便秘",
            "口氣",
        )
        if w in blob
    )
    cold_hits = sum(
        1
        for w in (
            "怕冷",
            "畏寒",
            "手腳冰",
            "腰酸",
            "夜尿",
            "耳鳴",
            "腹瀉",
            "腸鳴",
            "小便清長",
            "沒力",
            "疲倦",
            "氣短",
        )
        if w in blob
    )
    if heat_hits > cold_hits and heat_hits > 0:
        return _PATTERN_FAMILY_HEAT
    if cold_hits > heat_hits and cold_hits > 0:
        return _PATTERN_FAMILY_COLD
    return _PATTERN_FAMILY_NONE


def symptom_organ_leans(
    symptoms: str = "",
    discomfort: str = "",
) -> dict[str, str]:
    """Per-organ cold/heat lean from 今日感覺／不舒服 (SYMPTOM_RULES)."""
    blob = f"{symptoms or ''} {discomfort or ''}"
    scores: dict[str, dict[str, float]] = {}
    for keywords, organ, pattern, weight in SYMPTOM_RULES:
        if not any(word in blob for word in keywords):
            continue
        bucket = scores.setdefault(organ, {"heat": 0.0, "cold": 0.0, "vacuity": 0.0, "excess": 0.0})
        if pattern == "熱證":
            bucket["heat"] += float(weight)
        elif pattern == "寒證":
            bucket["cold"] += float(weight)
        elif pattern == "虛證":
            bucket["vacuity"] += float(weight)
        elif pattern == "實證":
            bucket["excess"] += float(weight)
    out: dict[str, str] = {}
    for organ, bucket in scores.items():
        if bucket["heat"] > bucket["cold"] and bucket["heat"] > 0:
            out[organ] = (
                "虛證熱證" if bucket["vacuity"] >= bucket["excess"] else "實證熱證"
            )
        elif bucket["cold"] > bucket["heat"] and bucket["cold"] > 0:
            out[organ] = (
                "虛證寒證" if bucket["vacuity"] >= bucket["excess"] else "實證寒證"
            )
    return out


def _label_from_modality_blob(text: str | None) -> str:
    """Pull a usable pattern/bias token from tongue color strings like '偏紅／胃腸實熱'."""
    s = strip_color_measurement_prose(str(text or "")).strip()
    if not s:
        return ""
    s = s.replace("→", "／")
    for part in re.split(r"[／/;；、]", s):
        part = part.strip()
        if not part:
            continue
        bias = pattern_short_bias(part)
        if bias:
            return _prefer_api_label(part, bias)
        hit = _short_organ_hit(part)
        if hit:
            for token in ("實熱", "虛熱", "實寒", "虛寒", "寒濕", "濕熱", "濕氣"):
                if hit.endswith(token):
                    return _prefer_api_label(token)
    # Whole-string bias words without organ prefix.
    for token in ("偏紅", "鮮紅", "深紅"):
        if token in s:
            return "實證熱證"
    for token in ("偏青紫", "青紫", "偏白", "淡白", "晄白"):
        if token in s:
            return "虛證寒證" if ("淡" in s or "白" in s) else "實證寒證"
    for token in ("黃苔", "焦黃"):
        if token in s:
            return "濕熱證"
    for token in ("白厚苔", "白苔"):
        if token in s:
            return "寒濕證"
    return ""


def reconcile_organ_pattern_sources(
    *,
    face_label: str | None,
    body_label: str | None,
    coat_label: str | None,
    organ_key: str,
    conditions: list[str] | tuple[str, ...] | None = None,
    symptom_lean: str | None = None,
    global_symptom_family: str = _PATTERN_FAMILY_NONE,
) -> dict[str, Any]:
    """Reconcile face / tongue-body / coating for one organ.

    Agree → keep strongest label (status=agree).
    Heat↔cold conflict → prefer symptom/disease lean, else 待觀察 (status=conflict).
    Single source → keep, boosted if disease-affected (status=single).
    """
    sources = {
        "face": str(face_label or "").strip(),
        "tongue_body": str(body_label or "").strip(),
        "tongue_coat": str(coat_label or "").strip(),
    }
    active = {
        key: label
        for key, label in sources.items()
        if label and label not in _HEALTHY_PATTERN_LABELS
    }
    disease_hit = organ_key in disease_affected_organs(conditions)
    lean_label = str(symptom_lean or "").strip()
    # Organ-specific 今日感覺 first; global today-feel only tips disease-affected organs.
    lean_family = pattern_cold_heat_family(lean_label) if lean_label else _PATTERN_FAMILY_NONE
    if lean_family == _PATTERN_FAMILY_NONE and disease_hit:
        lean_family = global_symptom_family

    if not active and not lean_label:
        return {
            "label": "待觀察",
            "status": "empty",
            "note": "",
            "short": "",
            "disease": disease_hit,
        }

    families = {key: pattern_cold_heat_family(label) for key, label in active.items()}
    family_votes = [fam for fam in families.values() if fam != _PATTERN_FAMILY_NONE]

    # Detect pairwise conflicts among color sources.
    conflict = False
    keys = list(families.keys())
    for i, ka in enumerate(keys):
        for kb in keys[i + 1 :]:
            if _families_conflict(families[ka], families[kb]):
                conflict = True
                break
        if conflict:
            break

    def pack(label: str, status: str, note: str) -> dict[str, Any]:
        short = pattern_short_bias(label)
        return {
            "label": label if label else "待觀察",
            "status": status,
            "note": note,
            "short": short,
            "disease": disease_hit,
        }

    if conflict:
        # Prefer explicit symptom lean for this organ; else global today-feeling;
        # disease alone does not pick a side (avoids inventing cold/heat).
        preferred_family = lean_family
        if preferred_family != _PATTERN_FAMILY_NONE:
            matching = [
                sources[k]
                for k, fam in families.items()
                if fam == preferred_family
                or (
                    preferred_family == _PATTERN_FAMILY_HEAT
                    and fam == _PATTERN_FAMILY_DAMP_HEAT
                )
                or (
                    preferred_family == _PATTERN_FAMILY_COLD
                    and fam == _PATTERN_FAMILY_COLD_DAMP
                )
            ]
            if lean_label:
                matching.append(lean_label)
            chosen = _prefer_api_label(*matching) or lean_label or "待觀察"
            zh = ORGAN_LABEL.get(organ_key) or ""
            short = pattern_short_bias(chosen) or "傾向"
            if disease_hit:
                note = f"{zh}面舌不一致，參考特殊疾病與今日感覺暫從{short}"
            else:
                note = f"{zh}面舌不一致，依今日感覺暫從{short}"
            return pack(chosen if chosen else "待觀察", "conflict_resolved", note)
        zh = ORGAN_LABEL.get(organ_key) or ""
        return pack("待觀察", "conflict", f"{zh}臉色與舌象不一致，暫待觀察")

    if active:
        chosen = _prefer_api_label(*active.values())
        agree = len(active) >= 2
        zh = ORGAN_LABEL.get(organ_key) or ""
        short = pattern_short_bias(chosen)
        if agree:
            note = f"{zh}{short}（面舌相符）" if zh and short else "面舌相符"
            if disease_hit or lean_family == pattern_cold_heat_family(chosen):
                if disease_hit and lean_family == pattern_cold_heat_family(chosen):
                    note = f"{zh}{short}（面舌與特殊疾病／今日感覺相符）"
                elif lean_family == pattern_cold_heat_family(chosen):
                    note = f"{zh}{short}（面舌與今日感覺相符）"
                elif disease_hit:
                    note = f"{zh}{short}（面舌相符，並參考特殊疾病）"
            return pack(chosen, "agree", note)
        # Single color source.
        if lean_family != _PATTERN_FAMILY_NONE and _families_conflict(
            pattern_cold_heat_family(chosen), lean_family
        ):
            # Symptom contradicts the only color source → soften.
            return pack(
                "待觀察",
                "softened",
                f"{zh}色象與今日感覺不一致，暫待觀察",
            )
        if disease_hit or lean_family == pattern_cold_heat_family(chosen):
            tag = "特殊疾病" if disease_hit else "今日感覺"
            return pack(chosen, "single_supported", f"{zh}{short}（與{tag}相符）")
        return pack(chosen, "single", f"{zh}{short}" if zh and short else short)

    # Symptoms / disease only — do not invent stickers without color; leave watch.
    if lean_label and disease_hit:
        zh = ORGAN_LABEL.get(organ_key) or ""
        short = pattern_short_bias(lean_label)
        return pack(
            "待觀察",
            "symptom_only",
            f"{zh}今日感覺偏{short or '異常'}，尚待面舌互參",
        )
    return pack("待觀察", "empty", "")


def apply_multi_source_organ_consensus(
    patterns: dict[str, str],
    overlays: dict[str, str | None],
    *,
    face_patterns: dict[str, str] | None,
    body_patterns: dict[str, str] | None,
    coat_patterns: dict[str, str] | None,
    conditions: list[str] | tuple[str, ...] | None = None,
    symptoms: str = "",
    discomfort: str = "",
    female: bool = False,
    scores: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Rewrite organ patterns/overlays using face×tongue×coat (+ disease/symptoms) consensus."""
    leans = symptom_organ_leans(symptoms, discomfort)
    global_family = _bias_from_text_blob(f"{symptoms or ''} {discomfort or ''}")
    face_patterns = face_patterns or {}
    body_patterns = body_patterns or {}
    coat_patterns = coat_patterns or {}
    per_organ: dict[str, Any] = {}
    notes: list[str] = []

    for key, _name, score_key, pattern_key in ORGAN_META:
        if not female and key == "uterus":
            continue
        if scores is not None and score_key not in (scores or {}):
            # No real score this session — leave pattern alone (UI shows shoot prompt).
            continue
        score = int((scores or {}).get(score_key) or 0) if scores is not None else 0
        if scores is not None and score >= HEALTHY_SCORE_MIN:
            patterns[pattern_key] = "健康"
            overlays[key] = None
            per_organ[key] = {"label": "健康", "status": "healthy", "note": "", "short": ""}
            continue

        prior_label = str(patterns.get(pattern_key) or "").strip()
        result = reconcile_organ_pattern_sources(
            face_label=face_patterns.get(key),
            body_label=body_patterns.get(key),
            coat_label=coat_patterns.get(key),
            organ_key=key,
            conditions=conditions,
            symptom_lean=leans.get(key),
            global_symptom_family=global_family,
        )
        status = str(result.get("status") or "")
        # No color sources: keep evidence/finalize pattern; only attach a soft note.
        if status in ("empty", "symptom_only"):
            result = dict(result)
            if prior_label and prior_label not in _HEALTHY_PATTERN_LABELS:
                result["label"] = prior_label
                result["short"] = pattern_short_bias(prior_label)
            else:
                result["label"] = prior_label or "待觀察"
            per_organ[key] = result
            note = str(result.get("note") or "").strip()
            if note and status == "symptom_only":
                notes.append(note)
            continue

        per_organ[key] = result
        label = result.get("label") or "待觀察"
        patterns[pattern_key] = label
        if label in _HEALTHY_PATTERN_LABELS or label == "待觀察":
            overlays[key] = None
        else:
            overlay = overlay_from_pattern_label(label)
            if overlay:
                overlays[key] = overlay
        note = str(result.get("note") or "").strip()
        if note and status in (
            "agree",
            "conflict",
            "conflict_resolved",
            "softened",
            "single_supported",
        ):
            notes.append(note)

    # Dedupe notes, keep a few for findings.
    seen: set[str] = set()
    compact_notes: list[str] = []
    for note in notes:
        if note in seen:
            continue
        seen.add(note)
        compact_notes.append(note)
        if len(compact_notes) >= 6:
            break

    return {
        "organs": per_organ,
        "notes": compact_notes,
        "symptom_leans": leans,
        "global_symptom_family": global_family,
    }


def _overall_modality_family(
    patterns: dict[str, str] | None,
    fallback_text: str | None = None,
) -> str:
    votes: Counter[str] = Counter()
    for label in (patterns or {}).values():
        fam = pattern_cold_heat_family(label)
        if fam != _PATTERN_FAMILY_NONE:
            votes[fam] += 1
    if votes:
        return votes.most_common(1)[0][0]
    return pattern_cold_heat_family(_label_from_modality_blob(fallback_text))


def _active_organ_pattern_keys(patterns: dict[str, str] | None) -> set[str]:
    """Organ keys with a non-healthy color-derived pattern label."""
    out: set[str] = set()
    for key, label in (patterns or {}).items():
        raw = str(label or "").strip()
        if raw and raw not in _HEALTHY_PATTERN_LABELS:
            out.add(key)
    return out


def _families_compatible(a: str, b: str) -> bool:
    """True when cold/heat families match or are damp variants of the same side."""
    if a in (_PATTERN_FAMILY_NONE, "") or b in (_PATTERN_FAMILY_NONE, ""):
        return False
    if a == b:
        return True
    heatish = {_PATTERN_FAMILY_HEAT, _PATTERN_FAMILY_DAMP_HEAT}
    coldish = {_PATTERN_FAMILY_COLD, _PATTERN_FAMILY_COLD_DAMP}
    if a in heatish and b in heatish:
        return True
    if a in coldish and b in coldish:
        return True
    return False


def face_tongue_overlapping_organs(
    face_patterns: dict[str, str] | None,
    body_patterns: dict[str, str] | None,
    coat_patterns: dict[str, str] | None,
) -> set[str]:
    """雷同 organs for summary display.

    Shared zangfu keys present on face AND on tongue body and/or coat, with
    compatible (non heat↔cold) families. Summary-only gate; detail panels keep
    fuller single-source organ text.
    """
    face = face_patterns or {}
    body = body_patterns or {}
    coat = coat_patterns or {}
    shared = _active_organ_pattern_keys(face) & (
        _active_organ_pattern_keys(body) | _active_organ_pattern_keys(coat)
    )
    overlap: set[str] = set()
    for key in shared:
        face_fam = pattern_cold_heat_family(face.get(key))
        compatible_hit = False
        conflict_hit = False
        for src in (body, coat):
            label = str(src.get(key) or "").strip()
            if not label or label in _HEALTHY_PATTERN_LABELS:
                continue
            fam = pattern_cold_heat_family(label)
            if fam == _PATTERN_FAMILY_NONE:
                # Shared organ tag without a clear family still counts as overlap.
                compatible_hit = True
                continue
            if face_fam != _PATTERN_FAMILY_NONE and _families_conflict(face_fam, fam):
                conflict_hit = True
            elif face_fam == _PATTERN_FAMILY_NONE or _families_compatible(face_fam, fam):
                compatible_hit = True
        if compatible_hit and not conflict_hit:
            overlap.add(key)
    return overlap


def _filter_summary_organ_phrases(text: str, allowed_keys: set[str]) -> str:
    """Keep only 五臟六腑 organ-hit phrases whose organs intersect allowed_keys."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    # Drop comparison tags; callers re-attach when needed.
    raw = re.sub(r"（[^）]*）", "", raw).strip()
    parts = re.split(r"[、,，]", raw)
    kept: list[str] = []
    for part in parts:
        piece = part.strip()
        if not piece:
            continue
        organs = organs_from_zh(piece)
        organish = bool(_ORGAN_HIT_RE.search(piece)) or (
            bool(organs) and bool(pattern_short_bias(piece))
        )
        if organish or (organs and any(piece.endswith(tok) for tok in (
            "實熱", "虛熱", "實寒", "虛寒", "寒濕", "濕熱", "濕氣", "陰虛", "陽虛", "血虛", "火", "寒凝",
        ))):
            if organs and any(key in allowed_keys for key in organs):
                kept.append(piece)
            continue
        kept.append(piece)
    return "、".join(kept)


def _filter_modality_organ_claims(text: str, allowed_keys: set[str] | None) -> str:
    """Summary tongue lines: drop organ claims outside allowed_keys; keep color tokens.

    allowed_keys=None → no filtering (face absent, cannot require 雷同).
    """
    if allowed_keys is None:
        return str(text or "").strip()
    s = strip_color_measurement_prose(str(text or "")).strip()
    if not s:
        return ""
    s = re.sub(r"（[^）]*）", "", s).strip()
    joiner = "／" if ("／" in s or "/" in s) else ("、" if "、" in s else "／")
    chunks = re.split(r"[／/;；、]", s)
    kept: list[str] = []
    for chunk in chunks:
        piece = chunk.strip()
        if not piece:
            continue
        organs = organs_from_zh(piece)
        organish = bool(_ORGAN_HIT_RE.search(piece)) or (
            bool(organs) and bool(pattern_short_bias(piece))
        )
        if organs or organish:
            if organs and any(key in allowed_keys for key in organs):
                kept.append(piece)
            continue
        kept.append(piece)
    return joiner.join(kept)


# Day-summary tip parentheticals (面舌／特殊疾病／與臉色…). Keep judgment; drop the tip.
_SUMMARY_TIP_PAREN_RE = re.compile(
    r"[（(]\s*(?:"
    r"與臉色不一致\s*[，,]\s*暫[時待]觀察|"
    r"與臉色相符|"
    r"面舌相符(?:\s*[，,]\s*並參考特殊疾病)?|"
    r"面舌與特殊疾病／今日感覺相符|"
    r"面舌與今日感覺相符|"
    r"與特殊疾病／今日感覺相符|"
    r"與特殊疾病相符|"
    r"與今日感覺相符"
    r")\s*[）)]"
)


def strip_summary_tip_parens(text: str) -> str:
    """Strip tip/paren qualifiers from summary lines; keep underlying judgment text.

    Used by day summary / 今日檢測總結 surfaces (web + App). Detail panels may still
    show fuller consensus notes via findings when not passed through this helper.
    """
    s = str(text or "").strip()
    if not s:
        return ""
    prev = None
    while prev != s:
        prev = s
        s = _SUMMARY_TIP_PAREN_RE.sub("", s)
    s = re.sub(r"[ \t]{2,}", " ", s).strip(" 、，,")
    return s


def _normalize_face_organ_brief(text: str) -> str:
    """Strip face prefix / empty bias / tip parens; keep 肺實熱、腸胃實熱… brief."""
    brief = strip_summary_tip_parens(str(text or "").strip())
    if brief.startswith("臉：") or brief.startswith("臉色："):
        brief = re.sub(r"^臉(?:色)?[：:]\s*", "", brief).strip()
    # Unwrap prior empty+brief forms so we do not nest.
    if "臉色簡結" in brief:
        m = re.search(r"臉色簡結[：:]\s*(.+)$", brief)
        brief = (m.group(1) if m else "").strip()
    if brief in _FACE_EMPTY_MEANINGS or brief == "未見明顯偏色":
        return ""
    organish = bool(_ORGAN_HIT_RE.search(brief)) or any(
        tok in brief
        for tok in (
            "實熱",
            "虛熱",
            "實寒",
            "虛寒",
            "寒濕",
            "濕熱",
            "濕氣",
            "陰虛",
            "陽虛",
            "血虛",
            "寒凝",
        )
    )
    return brief if organish else ""


def attach_face_organ_brief_when_empty(core: str, brief_src: str | None) -> str:
    """If summary is only 未見明顯偏色, still attach a short face organ brief when present.

    HIRE-77 keeps primary 雷同 organ claims elsewhere; this only fills the empty-bias case
    so 今日檢測總結 is not left without organ meaning.
    """
    cleaned = strip_summary_tip_parens(str(core or "").strip()) or "未見明顯偏色"
    if cleaned != "未見明顯偏色":
        return cleaned
    brief = _normalize_face_organ_brief(brief_src or "")
    if not brief:
        return cleaned
    return f"未見明顯偏色；臉色簡結：{brief}"


def build_cross_checked_face_summary(
    base_summary: str,
    *,
    face_patterns: dict[str, str] | None,
    body_patterns: dict[str, str] | None,
    coat_patterns: dict[str, str] | None,
    consensus: dict[str, Any] | None,
    region_colors: dict[str, str | None] | None = None,
    face_organ_brief: str | None = None,
) -> str:
    """Face summary line; organ (五臟六腑) bits only when face×tongue 雷同.

    When the filtered core is only 未見明顯偏色, still attach a short face organ
    brief (臉色簡結) when available — tip tags stay stripped.
    """
    base = str(base_summary or "").strip()
    if base.startswith("臉：") or base.startswith("臉色："):
        base = re.sub(r"^臉(?:色)?[：:]\s*", "", base).strip()
    brief_src = face_organ_brief if face_organ_brief is not None else base
    face_fam = _overall_modality_family(
        face_patterns, (region_colors or {}).get("face_color") if region_colors else None
    )
    body_fam = _overall_modality_family(
        body_patterns,
        (region_colors or {}).get("tongue_body_color") if region_colors else None,
    )
    coat_fam = _overall_modality_family(
        coat_patterns,
        (region_colors or {}).get("tongue_coat_color") if region_colors else None,
    )
    tongue_fams = [f for f in (body_fam, coat_fam) if f != _PATTERN_FAMILY_NONE]
    has_tongue = bool(tongue_fams) or bool(
        _active_organ_pattern_keys(body_patterns) | _active_organ_pattern_keys(coat_patterns)
    )
    has_face = face_fam != _PATTERN_FAMILY_NONE or (
        base and base not in _FACE_EMPTY_MEANINGS and base != "未見明顯偏色"
    )
    # 雷同: only these organ keys may appear as 五臟六腑 lines in the summary.
    overlap = (
        face_tongue_overlapping_organs(face_patterns, body_patterns, coat_patterns)
        if has_tongue
        else set()
    )

    # Prefer consensus organ hits when available — summary only shows 雷同 organs.
    organ_bits: list[str] = []
    for key, info in ((consensus or {}).get("organs") or {}).items():
        if not isinstance(info, dict):
            continue
        if has_tongue:
            # Face + tongue present → require organ-name 雷同 (compatible shared keys).
            if key not in overlap:
                continue
        elif info.get("status") not in (
            "agree",
            "single_supported",
            "conflict_resolved",
            "single",
        ):
            continue
        short = str(info.get("short") or "").strip()
        zh = ORGAN_LABEL.get(key) or ""
        if zh and short:
            organ_bits.append(f"{zh}{short}")
        if len(organ_bits) >= 5:
            break

    if organ_bits:
        core = "、".join(organ_bits)
    elif has_tongue:
        # Do not dump face-only organ phrases into the summary when tongue exists.
        core = _filter_summary_organ_phrases(base, overlap)
    else:
        core = base
    if not core or core in _FACE_EMPTY_MEANINGS:
        core = "未見明顯偏色"
    core = strip_summary_tip_parens(core) or "未見明顯偏色"
    # Empty-bias case: keep HIRE-77 primary filter, but still state face organ brief.
    core = attach_face_organ_brief_when_empty(core, brief_src)

    if not has_tongue:
        return core
    if not has_face and core.startswith("未見明顯偏色"):
        return core

    tongue_conflict = any(_families_conflict(face_fam, tf) for tf in tongue_fams)
    # Summary surface: no tip parentheticals (面舌相符 / 與特殊疾病…). Conflict still
    # gets a plain judgment line; agree just returns the organ/color core.
    if tongue_conflict:
        face_word = {
            _PATTERN_FAMILY_HEAT: "偏熱",
            _PATTERN_FAMILY_DAMP_HEAT: "偏濕熱",
            _PATTERN_FAMILY_COLD: "偏寒",
            _PATTERN_FAMILY_COLD_DAMP: "偏寒濕",
            _PATTERN_FAMILY_DAMP: "偏濕",
        }.get(face_fam, "有偏色")
        tongue_word = {
            _PATTERN_FAMILY_HEAT: "偏熱",
            _PATTERN_FAMILY_DAMP_HEAT: "偏濕熱",
            _PATTERN_FAMILY_COLD: "偏寒",
            _PATTERN_FAMILY_COLD_DAMP: "偏寒濕",
            _PATTERN_FAMILY_DAMP: "偏濕",
        }.get(tongue_fams[0], "有偏色")
        return f"臉色{face_word}、舌象{tongue_word}，暫待觀察"
    return core


def build_cross_checked_tongue_lines(
    *,
    body_text: str | None,
    coat_text: str | None,
    face_patterns: dict[str, str] | None,
    body_patterns: dict[str, str] | None,
    coat_patterns: dict[str, str] | None,
    region_colors: dict[str, str | None] | None = None,
) -> tuple[str, str]:
    """Tongue body/coat summary lines; organ claims only when face×tongue 雷同."""
    body = strip_color_measurement_prose(str(body_text or "")).strip()
    coat = strip_color_measurement_prose(str(coat_text or "")).strip()
    face_fam = _overall_modality_family(
        face_patterns, (region_colors or {}).get("face_color") if region_colors else None
    )
    has_face = face_fam != _PATTERN_FAMILY_NONE or bool(
        _active_organ_pattern_keys(face_patterns)
    )
    # Summary-only: when face is present, keep organ claims only for 雷同 keys.
    overlap = (
        face_tongue_overlapping_organs(face_patterns, body_patterns, coat_patterns)
        if has_face
        else None
    )
    body = _filter_modality_organ_claims(body, overlap)
    coat = _filter_modality_organ_claims(coat, overlap)
    # Day summary / 今日檢測總結: keep judgment, drop tip parentheticals.
    return strip_summary_tip_parens(body), strip_summary_tip_parens(coat)


COLOR_DELTA_TINY = 1.0
DELTA_E_REF = 20.0
TONGUE_COAT_DELTA_E_REF = 24.0
# Face Lab health bands (widened 2026-12-12 for mild 壯年 near-healthy):
# ΔE ≤ 8 → 8–10 healthy; 8–15 → 5–7 待觀察; >15 → 1–4 syndrome stickers.
# 實寒／實熱／虛寒／虛熱 only when Lab/judgment deviation is large (extreme band).
NORMAL_DELTA_E = 8.0
TENDENCY_DELTA_E = 15.0
# Legacy severe cut (~0.65·ΔE_ref) kept for tongue / older callers.
SEVERE_DELTA_E_FRAC = 0.65
# Quiet cohort (no special disease / severe wording): never show below this.
# Raised 2026-12-13 with prior teaching +1 shift; kept after ORGAN_SCORE_BIAS→0 (2026-12-15).
QUIET_HEALTH_FLOOR = 5
# Composites ≥ this may clear to 健康 (was 8; +1 shift → 7).
HEALTHY_SCORE_MIN = 7
# Soft menopause/BMI stickers skip only at strong numeric health (keep 8 so score 7
# can still show 腎虛／肺虛寒 hints).
SOFT_PATTERN_SKIP_SCORE = 8
# Teaching bump on every 五臟六腑 composite. Disabled 2026-12-15 (product: no +1).
ORGAN_SCORE_BIAS = 0
# Disease organ without 4-modality damage consensus: floor after bias (was 2 → 3).
SEVERE_MIN_WITHOUT_CONSENSUS = 3
# Cold/heat stickers only when health ≤ this (scores 5–6 stay 待觀察; ≥7 健康).
PATTERN_SCORE_MAX = 4
# Near-healthy face/tongue/coat → lift composites toward this target (not childlike 9–10).
# Recalibrated 2026-12-12: all-9 was too high for mild 壯年 HTN/GERD/fatty liver.
HEALTHY_PROXIMITY_TARGET = 8
# Blend weight at full lean (0–1). Softer so mild disease ceilings still show.
HEALTHY_PROXIMITY_BLEND = 0.45
# Soft floor for organs NOT mapped by mild special disease (≥2/3 healthy votes).
HEALTHY_PROXIMITY_SOFT_FLOOR = 7
# Skip boost for an organ when its measured modality min is ≤ this AND a pathologic label exists.
# Only used when face/tongue/coat are NOT near-healthy overall (sticker patterns alone
# must not block the boost for mild 高血壓／胃病).
HEALTHY_PROXIMITY_PATHOLOGY_MAX = 4
# Lab ΔE within normal band counts as healthy-leaning even if a zone bias is noisy.
HEALTHY_PROXIMITY_LAB_DE_MAX = NORMAL_DELTA_E
# Mid-band health_score still counts as near-healthy Lab/judgment proximity.
HEALTHY_PROXIMITY_LAB_SCORE_MIN = 7
# When bianzheng is 正常, soft modality health toward this (not full 8–10).
NEAR_NORMAL_MODALITY_FLOOR = 7
# Dual-modality organ hit (face × tongue body × coat): any two indicate the same
# organ among 心/肝/脾/胃/腎/大腸/小腸 → composite must drop (beats proximity alone).
DUAL_MODALITY_HIT_ORGANS = frozenset(
    {
        "heart",
        "liver",
        "spleen",
        "stomach",
        "kidney",
        "large_intestine",
        "small_intestine",
    }
)
# Subtract this many points from the composite after proximity/bias, then hard-cap.
DUAL_MODALITY_HIT_PENALTY = 2
# Hard ceiling after dual-hit (below HEALTHY_SCORE_MIN so card stays off 健康).
DUAL_MODALITY_HIT_MAX = 5
# Mild special-disease ceilings when modalities lean near-healthy (ballpark for
# ~50yo 壯年). Caps kept at prior +1-era levels; ORGAN_SCORE_BIAS is now 0.
MILD_DISEASE_ORGAN_CEILING: dict[str, dict[str, int]] = {
    "高血壓": {"heart": 8, "kidney": 7, "liver": 7},
    "心臟病": {"heart": 7, "lung": 8},
    "胃病": {"stomach": 6, "spleen": 7},
    "肝病": {"liver": 6, "gallbladder": 6, "spleen": 7},
    "腎臟病": {"kidney": 6, "spleen": 7, "lung": 8, "heart": 7},
    "糖尿病": {"spleen": 6, "lung": 7, "kidney": 6},
    "肺病": {"lung": 6, "spleen": 7},
    "痛風": {"spleen": 7, "kidney": 6},
    "中風": {"liver": 6, "heart": 7, "kidney": 6},
}
# Climacteric / menopause-adjacent age bands from profile sex+age.
# Women 45–55; men slower (andropause-like) symptoms often 40–55.
MENOPAUSE_AGE_FEMALE = (45, 55)
MENOPAUSE_AGE_MALE = (40, 55)
# 腎虛本位 + soft 肝實熱 / 肺虛寒（乾皮）when age band matches. (+1 with bias)
MENOPAUSE_ORGAN_CEILING: dict[str, int] = {
    "kidney": 6,
    "liver": 7,
    "lung": 7,
}
MENOPAUSE_SOFT_PATTERNS: dict[str, str] = {
    "kidney": "虛證寒證",  # 腎虛本位
    "liver": "實證熱證",  # 肝實熱 soft
    "lung": "虛證寒證",  # 肺虛寒 / dry skin
}
# Taiwan HPA BMI fatty-liver teaching risk — same cutoffs for male and female.
# ≥24 過重 risk on; ≥27 obesity risk rises sharply; ≥30 ~80–85% fatty-liver probability.
BMI_FATTY_LIVER_OVERWEIGHT = 24.0
BMI_FATTY_LIVER_OBESE = 27.0
BMI_FATTY_LIVER_SEVERE = 30.0
# Soft-caps escalate by tier (liver primary; gallbladder tracks mildly).
BMI_FATTY_LIVER_TIER_CAPS: dict[str, dict[str, int]] = {
    "overweight": {"liver": 6, "gallbladder": 7},  # ≥24 (+1 with bias)
    "obese": {"liver": 5, "gallbladder": 6},  # ≥27
    "severe": {"liver": 4, "gallbladder": 5},  # ≥30 ~80–85%
}
BMI_FATTY_LIVER_TIER_SOFT: dict[str, dict[str, str]] = {
    "overweight": {"liver": "濕熱證"},
    "obese": {"liver": "濕熱證"},
    "severe": {"liver": "濕熱證"},
}
# Back-compat aliases used by older tests / callers.
BMI_FATTY_LIVER_RISK = BMI_FATTY_LIVER_OVERWEIGHT
BMI_FATTY_LIVER_HIGH = BMI_FATTY_LIVER_OBESE
BMI_FATTY_LIVER_CEILING = BMI_FATTY_LIVER_TIER_CAPS["overweight"]
BMI_FATTY_LIVER_SOFT_PATTERNS = BMI_FATTY_LIVER_TIER_SOFT["overweight"]
# Whole-face YCrCb 實寒 (tightened vs older Cb≥126/Cr≤158 which hit ~75% cold).
YCRCB_SHI_HAN_CB_MIN = 138.0
YCRCB_SHI_HAN_CR_MAX = 148.0
# Intra-face Base_Lab mix (Phase 2): forehead + zygoma; uneven → forehead-only.
BASE_LAB_FOREHEAD_WEIGHT = 0.70
BASE_LAB_ZYGOMA_WEIGHT = 0.15
BASE_LAB_UNEVEN_DL = 8.0
SHADOW_CELL_IDS = (1, 3, 10, 11)
SHADOW_DL_MAX = -6.0
SHADOW_DA_ABS = 3.0
SHADOW_DB_ABS = 4.0
SCLERA_BRIGHT_L_MIN = 55.0
# Score 1 needs face+tongue+stool+urine all ≤ this (severe band).
SCORE_ONE_AGREE_MAX = 3
# Bias / coat tokens that count as healthy-leaning for proximity boost.
# Keep 待觀察／未定 out — those are watch/unknown, not near-normal.
HEALTHY_BIAS_LABELS = frozenset(
    {
        "基本色",
        "接近基本色",
        "接近正常",
        "正常",
        "健康",
        "中性",
        "苔色中性",
        "未見明顯偏色",
    }
)
# Opens the 1–3 band when ΔE is extreme (checked conditions or severe symptom wording).
SEVERE_SYMPTOM_KEYWORDS = (
    "很痛",
    "劇痛",
    "極度",
    "非常不舒服",
    "難受",
    "痛到",
    "無法",
    "嚴重",
)
FACE_ZH_TO_ORGAN = {
    "小腸": "small_intestine",
    "大腸": "large_intestine",
    "肺": "lung",
    "肝": "liver",
    "膽": "gallbladder",
    "脾": "spleen",
    "胃": "stomach",
    "心": "heart",
    "腎": "kidney",
}
SCORE_KEY_TO_ORGAN = {score_key: key for key, _name, score_key, _pk in ORGAN_META}


def organs_from_zh(text: str) -> list[str]:
    organs: list[str] = []
    blob = (text or "").replace("／", "、")
    for zh in sorted(FACE_ZH_TO_ORGAN, key=len, reverse=True):
        if zh in blob:
            key = FACE_ZH_TO_ORGAN[zh]
            if key not in organs:
                organs.append(key)
    return organs


def _lab_channels(stats: dict[str, float]) -> tuple[float, float, float]:
    a_val = stats.get("a_star")
    if a_val is None:
        a_val = stats.get("a") or 0
    b_val = stats.get("b_star")
    if b_val is None:
        b_val = stats.get("b") or 0
    return float(stats.get("L") or 0), float(a_val), float(b_val)


def lab_cie76(sample: dict[str, float], base: dict[str, float]) -> float:
    s_l, s_a, s_b = _lab_channels(sample)
    b_l, b_a, b_b = _lab_channels(base)
    return ((s_l - b_l) ** 2 + (s_a - b_a) ** 2 + (s_b - b_b) ** 2) ** 0.5


def relative_delta_health_score(
    delta_e: float,
    d_min: float,
    d_max: float,
    tiny: float = COLOR_DELTA_TINY,
) -> int:
    span = d_max - d_min
    if span < tiny:
        return 10
    return clamp(10 - 9 * (delta_e - d_min) / span)


def severe_symptom_wording(symptoms: str = "", discomfort: str = "") -> bool:
    """True when今日感覺／不舒服 wording alone opens the severe 1–3 band."""
    blob = f"{symptoms or ''} {discomfort or ''}"
    return any(keyword in blob for keyword in SEVERE_SYMPTOM_KEYWORDS)


def severe_health_gate(
    conditions: list[str] | tuple[str, ...] | None = None,
    symptoms: str = "",
    discomfort: str = "",
) -> bool:
    """True when extreme ΔE may enter 1–3 before per-organ floors apply.

    Any checked CONDITION_OPTIONS label (aliases OK) or severe wording opens the
    color band; organ_allows_severe then floors organs outside the disease map.
    """
    if severe_symptom_wording(symptoms, discomfort):
        return True
    allowed = set(CONDITION_OPTIONS)
    for label in conditions or ():
        canon = canonicalize_condition_label(str(label or ""))
        text = canon or str(label or "").strip()
        if text and text in allowed:
            return True
    return False


def organ_allows_severe(
    organ_key: str,
    conditions: list[str] | tuple[str, ...] | None = None,
    symptoms: str = "",
    discomfort: str = "",
) -> bool:
    """Whether this organ may score below quiet floor 4.

    Severe symptom wording → all organs. Special disease → only TCM-affected set.
    """
    if severe_symptom_wording(symptoms, discomfort):
        return True
    if not organ_key:
        return False
    return organ_key in disease_affected_organs(conditions)


def modalities_agree_organ_damage(
    score_key: str,
    source_maps: dict[str, dict[str, int] | None] | None,
    *,
    agree_max: int = SCORE_ONE_AGREE_MAX,
) -> bool:
    """True when face + tongue + stool + urine all score this organ ≤ agree_max.

    Tongue = min(tongue_body, tongue_coat) when either is present. Missing any of
    the four modalities → no score-1 consensus.
    """
    if not score_key or not isinstance(source_maps, dict):
        return False
    face = source_maps.get("face") or {}
    stool = source_maps.get("stool") or {}
    urine = source_maps.get("urine") or {}
    body = source_maps.get("tongue_body") or {}
    coat = source_maps.get("tongue_coat") or {}
    if score_key not in face or score_key not in stool or score_key not in urine:
        return False
    tongue_vals = [int(body[score_key])] if score_key in body else []
    if score_key in coat:
        tongue_vals.append(int(coat[score_key]))
    if not tongue_vals:
        return False
    try:
        face_v = int(face[score_key])
        stool_v = int(stool[score_key])
        urine_v = int(urine[score_key])
        tongue_v = min(tongue_vals)
    except (TypeError, ValueError):
        return False
    return (
        face_v <= agree_max
        and tongue_v <= agree_max
        and stool_v <= agree_max
        and urine_v <= agree_max
    )


def clamp_organ_health_score(
    score: int | float,
    severe_gate: bool = False,
    *,
    allow_one: bool = True,
) -> int:
    """1–10 organ health; without severe_gate never below QUIET_HEALTH_FLOOR.

    When severe_gate is open but allow_one is False, floor at
    SEVERE_MIN_WITHOUT_CONSENSUS (score 1–2 needs face+tongue+stool+urine consensus).
    """
    n = max(1, min(10, int(round(float(score)))))
    if not severe_gate and n < QUIET_HEALTH_FLOOR:
        return QUIET_HEALTH_FLOOR
    if n < SEVERE_MIN_WITHOUT_CONSENSUS and not allow_one:
        return SEVERE_MIN_WITHOUT_CONSENSUS
    return n


def apply_organ_score_bias(
    scores: dict[str, int] | None,
    bias: int = ORGAN_SCORE_BIAS,
) -> dict[str, int] | None:
    """Optional teaching bump on every organ composite (cap 10). None-safe.

    Product 2026-12-15: ORGAN_SCORE_BIAS defaults to 0 (no +1).
    """
    if not scores:
        return scores
    bump = int(bias)
    if bump == 0:
        return dict(scores)
    return {
        key: max(1, min(10, int(value) + bump))
        for key, value in scores.items()
        if value is not None
    }


_COMPOUND_ZH_ORGANS: dict[str, tuple[str, ...]] = {
    "腸胃": ("large_intestine", "stomach"),
    "胃腸": ("stomach", "large_intestine"),
    "脾胃": ("spleen", "stomach"),
    "肝膽": ("liver", "gallbladder"),
    "心肺": ("heart", "lung"),
    "脾腎": ("spleen", "kidney"),
    "肝腎": ("liver", "kidney"),
}

_DUAL_HIT_PATH_TOKENS = (
    "實熱",
    "虛熱",
    "實寒",
    "虛寒",
    "濕熱",
    "寒濕",
    "濕氣",
    "陰虛",
    "陽虛",
    "血虛",
    "血瘀",
    "寒凝",
    "胃虛",
    "脾虛",
    "腎虛",
    "實證",
    "虛證",
    "熱證",
    "寒證",
)


def _text_has_pathology_token(text: str) -> bool:
    raw = str(text or "").strip()
    if not raw:
        return False
    if pattern_short_bias(raw):
        return True
    return any(tok in raw for tok in _DUAL_HIT_PATH_TOKENS)


def organs_from_teaching_text(text: str) -> set[str]:
    """Organ keys named in teaching/pattern prose (incl. 腸胃／脾胃 compounds)."""
    blob = str(text or "")
    out = set(organs_from_zh(blob))
    for compound, keys in _COMPOUND_ZH_ORGANS.items():
        if compound in blob:
            out.update(keys)
    return out


def _label_indicates_organ_pathology(label: str | None) -> bool:
    """True for syndrome/teaching labels that implicate an organ (not 健康/待觀察)."""
    raw = str(label or "").strip()
    if not raw:
        return False
    if raw in _HEALTHY_PATTERN_LABELS:
        return False
    if is_healthy_leaning_label(raw):
        return False
    if pattern_short_bias(raw):
        return True
    return _text_has_pathology_token(raw)


def _add_indicated_organs(bucket: set[str], organ_keys: Any) -> None:
    if isinstance(organ_keys, str):
        keys = organs_from_teaching_text(organ_keys) or {organ_keys}
    elif isinstance(organ_keys, (list, tuple, set)):
        keys = set()
        for item in organ_keys:
            if isinstance(item, str) and item in SCORE_KEY_TO_ORGAN.values():
                keys.add(item)
            elif isinstance(item, str):
                keys.update(organs_from_teaching_text(item))
                if item in {k for k, *_ in ORGAN_META}:
                    keys.add(item)
            else:
                continue
    else:
        return
    for key in keys:
        if key in DUAL_MODALITY_HIT_ORGANS:
            bucket.add(str(key))


def _indicate_from_pattern_map(
    bucket: set[str],
    patterns: dict[str, str] | None,
) -> None:
    for organ_key, label in (patterns or {}).items():
        if organ_key not in DUAL_MODALITY_HIT_ORGANS:
            continue
        if _label_indicates_organ_pathology(label):
            bucket.add(str(organ_key))


def _indicate_from_marks(
    bucket: set[str],
    marks: list[dict[str, Any]] | None,
    *,
    source_filter: str | None = None,
) -> None:
    for mark in marks or []:
        if not isinstance(mark, dict):
            continue
        if source_filter is not None:
            src = str(mark.get("source") or "").strip()
            # Face marks omit source; tongue marks use body/coat.
            if source_filter == "face":
                if src and src not in ("face", ""):
                    continue
            elif src and src != source_filter:
                # Empty source on tongue marks: treat as body unless coat-only filter.
                if source_filter == "coat":
                    continue
                if source_filter == "body" and src not in ("body", ""):
                    continue
        organ = str(mark.get("organ") or "").strip()
        pattern = str(mark.get("pattern") or "").strip()
        if not organ or organ not in DUAL_MODALITY_HIT_ORGANS:
            continue
        # Marks are syndrome weights (實證/熱證/…) — any weight indicates the organ.
        if pattern or mark.get("weight") is not None:
            bucket.add(organ)


def _indicate_from_text_blobs(bucket: set[str], *blobs: Any) -> None:
    for blob in blobs:
        if blob is None:
            continue
        if isinstance(blob, (list, tuple)):
            texts = [str(x) for x in blob if x]
        else:
            texts = [str(blob)]
        for text in texts:
            if not _text_has_pathology_token(text):
                # Still allow plain organ+虛/實 compounds already covered by tokens;
                # skip healthy-only lines.
                if not any(tok in text for tok in ("虛", "實", "寒", "熱", "濕", "火", "瘀")):
                    continue
            organs = organs_from_teaching_text(text)
            for key in organs:
                if key in DUAL_MODALITY_HIT_ORGANS:
                    bucket.add(key)


def collect_modality_organ_indications(
    *,
    face_grid: dict[str, Any] | None = None,
    tongue_grid: dict[str, Any] | None = None,
    face_patterns: dict[str, str] | None = None,
    body_patterns: dict[str, str] | None = None,
    coat_patterns: dict[str, str] | None = None,
    face_findings: list[str] | None = None,
    tongue_findings: list[str] | None = None,
) -> dict[str, set[str]]:
    """Organs implicated by 臉色 / 舌色 / 舌苔 teaching text or syndrome mapping."""
    face_hit: set[str] = set()
    body_hit: set[str] = set()
    coat_hit: set[str] = set()

    _indicate_from_pattern_map(face_hit, face_patterns)
    _indicate_from_pattern_map(body_hit, body_patterns)
    _indicate_from_pattern_map(coat_hit, coat_patterns)

    if isinstance(face_grid, dict):
        _indicate_from_marks(face_hit, face_grid.get("marks"), source_filter="face")
        for organ, filename in (face_grid.get("organ_overlays") or {}).items():
            if filename and organ in DUAL_MODALITY_HIT_ORGANS:
                face_hit.add(str(organ))
        complexion = face_grid.get("complexion") if isinstance(face_grid.get("complexion"), dict) else {}
        _indicate_from_text_blobs(
            face_hit,
            complexion.get("meaning"),
            complexion.get("pattern"),
            complexion.get("bias"),
            face_findings,
        )
        for cell in face_grid.get("cells") or []:
            if not isinstance(cell, dict):
                continue
            meaning = str(cell.get("meaning") or cell.get("bias") or "")
            if not _text_has_pathology_token(meaning) and not any(
                tok in meaning for tok in ("虛", "實", "寒", "熱", "濕", "火")
            ):
                continue
            named = organs_from_teaching_text(meaning)
            if named:
                _add_indicated_organs(face_hit, named)
            else:
                _add_indicated_organs(face_hit, cell.get("organs") or cell.get("targets"))

    if isinstance(tongue_grid, dict):
        marks = tongue_grid.get("marks")
        _indicate_from_marks(body_hit, marks, source_filter="body")
        _indicate_from_marks(coat_hit, marks, source_filter="coat")
        for organ, filename in (tongue_grid.get("organ_overlays") or {}).items():
            if not filename or organ not in DUAL_MODALITY_HIT_ORGANS:
                continue
            # Overlay alone: attribute to body unless coating meaning names it.
            body_hit.add(str(organ))
        body_obj = tongue_grid.get("body") if isinstance(tongue_grid.get("body"), dict) else {}
        coat_obj = tongue_grid.get("coating") if isinstance(tongue_grid.get("coating"), dict) else {}
        _indicate_from_text_blobs(
            body_hit,
            body_obj.get("meaning"),
            body_obj.get("bias"),
            tongue_grid.get("tongue_body_color"),
        )
        _indicate_from_text_blobs(
            coat_hit,
            coat_obj.get("meaning"),
            coat_obj.get("bias"),
            coat_obj.get("reading"),
            coat_obj.get("interpretation"),
        )
        # Zone cells: center body→脾, center coat→胃 teaching split.
        for zone in tongue_grid.get("cells") or []:
            if not isinstance(zone, dict):
                continue
            zid = str(zone.get("id") or "")
            meaning = str(zone.get("meaning") or zone.get("bias") or zone.get("interpretation") or "")
            if not meaning:
                continue
            named = organs_from_teaching_text(meaning)
            pathologic = _text_has_pathology_token(meaning) or any(
                tok in meaning for tok in ("虛", "實", "寒", "熱", "濕", "火")
            )
            if not pathologic:
                continue
            if zid == "center":
                # Teaching: 舌中質偏脾、苔偏胃.
                if named:
                    for key in named:
                        if key == "stomach":
                            coat_hit.add(key)
                        elif key == "spleen":
                            body_hit.add(key)
                        elif key in DUAL_MODALITY_HIT_ORGANS:
                            body_hit.add(key)
                            coat_hit.add(key)
                elif "苔" in meaning:
                    coat_hit.add("stomach")
                else:
                    body_hit.add("spleen")
            else:
                target = body_hit
                if "苔" in meaning or "coat" in str(zone.get("part") or ""):
                    target = coat_hit
                if named:
                    _add_indicated_organs(target, named)
                else:
                    _add_indicated_organs(target, zone.get("organs"))
        # Split tongue findings: 舌苔 lines → coat; otherwise body.
        for line in tongue_findings or []:
            text = str(line or "")
            if "舌苔" in text or "苔" in text[:6]:
                _indicate_from_text_blobs(coat_hit, text)
            else:
                _indicate_from_text_blobs(body_hit, text)

    return {
        "face": face_hit,
        "tongue_body": body_hit,
        "tongue_coat": coat_hit,
    }


def dual_modality_hit_organs(
    indications: dict[str, set[str]] | None,
) -> set[str]:
    """Organs indicated by any two of face / tongue_body / tongue_coat."""
    if not indications:
        return set()
    face = set(indications.get("face") or ())
    body = set(indications.get("tongue_body") or ())
    coat = set(indications.get("tongue_coat") or ())
    hits: set[str] = set()
    for organ in DUAL_MODALITY_HIT_ORGANS:
        n = sum(1 for bucket in (face, body, coat) if organ in bucket)
        if n >= 2:
            hits.add(organ)
    return hits


def apply_dual_modality_organ_drop(
    scores: dict[str, int] | None,
    hit_organs: set[str] | None,
    *,
    penalty: int = DUAL_MODALITY_HIT_PENALTY,
    score_max: int = DUAL_MODALITY_HIT_MAX,
) -> tuple[dict[str, int], dict[str, Any]]:
    """Lower composites for dual-modality hits so proximity/bias cannot keep them high.

    Formula: next = min(current − penalty, score_max), clamped 1–10.
    Default penalty=2, max=5 (below 健康 threshold 7).
    """
    meta: dict[str, Any] = {
        "applied": False,
        "penalty": int(penalty),
        "score_max": int(score_max),
        "hit_organs": sorted(hit_organs or ()),
        "dropped": {},
    }
    if not scores:
        return {}, meta
    out = {k: int(v) for k, v in scores.items() if v is not None}
    if not hit_organs:
        return out, meta
    dropped: dict[str, dict[str, int]] = {}
    for organ in hit_organs:
        if organ not in DUAL_MODALITY_HIT_ORGANS:
            continue
        score_key = next((sk for k, _n, sk, _pk in ORGAN_META if k == organ), None)
        if not score_key or score_key not in out:
            continue
        curr = int(out[score_key])
        nxt = min(curr - int(penalty), int(score_max))
        nxt = max(1, min(10, nxt))
        if nxt != curr:
            dropped[score_key] = {"before": curr, "after": nxt}
            out[score_key] = nxt
    meta["applied"] = bool(dropped)
    meta["dropped"] = dropped
    return out, meta


def clamp_score_map_for_conditions(
    scores: dict[str, int] | None,
    conditions: list[str] | tuple[str, ...] | None,
    symptoms: str = "",
    discomfort: str = "",
    *,
    source_maps: dict[str, dict[str, int] | None] | None = None,
    apply_one_consensus: bool = False,
) -> dict[str, int] | None:
    """Clamp *_score ints with per-organ disease floors and optional score-1 gate."""
    if not scores:
        return scores
    out: dict[str, int] = {}
    for score_key, value in scores.items():
        if value is None:
            continue
        organ_key = SCORE_KEY_TO_ORGAN.get(score_key, "")
        gate = organ_allows_severe(organ_key, conditions, symptoms, discomfort)
        allow_one = True
        if apply_one_consensus and gate:
            allow_one = modalities_agree_organ_damage(score_key, source_maps)
        out[score_key] = clamp_organ_health_score(
            value, severe_gate=gate, allow_one=allow_one
        )
    return out


def is_healthy_leaning_label(label: str | None) -> bool:
    """True for 基本色 / 接近正常 / 苔色中性 / 中性 and other near-normal bias tokens."""
    raw = str(label or "").strip()
    if not raw:
        return False
    # Watch / unknown — not near-healthy for proximity boost.
    if raw in ("待觀察", "未定"):
        return False
    if raw in HEALTHY_BIAS_LABELS:
        return True
    if raw in ("健康", "正常", "接近正常", "接近基本色", "基本色"):
        return True
    # Prefix / embedded healthy tokens (e.g. "接近基本色（教學）").
    for token in ("基本色", "接近正常", "接近基本色", "苔色中性"):
        if token in raw:
            return True
    if raw == "中性" or raw.startswith("中性"):
        return True
    return False


def _first_bias(*candidates: Any) -> str:
    for raw in candidates:
        text = str(raw or "").strip()
        if text:
            return text
    return ""


def _as_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _lab_band_lean(
    *,
    delta_e: Any = None,
    health_score: Any = None,
) -> bool | None:
    """True/False when Lab/judgment band is decisive; None when unknown."""
    de = _as_float(delta_e)
    hs = _as_float(health_score)
    if de is not None and de <= HEALTHY_PROXIMITY_LAB_DE_MAX:
        return True
    if hs is not None and hs >= HEALTHY_PROXIMITY_LAB_SCORE_MIN:
        return True
    if de is not None and de > TENDENCY_DELTA_E:
        return False
    if hs is not None and hs <= PATTERN_SCORE_MAX:
        return False
    return None


def _mean_block_lab(
    color_health: dict[str, Any] | None,
) -> tuple[float | None, float | None]:
    """Mean ΔE / health_score from color_health blocks when present."""
    if not isinstance(color_health, dict):
        return None, None
    blocks = color_health.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        # Some paths stash organ-level scores only.
        scores = color_health.get("organ_scores")
        if isinstance(scores, dict) and scores:
            vals = [int(v) for v in scores.values() if v is not None]
            if vals:
                return None, round(sum(vals) / len(vals), 2)
        return None, None
    deltas: list[float] = []
    healths: list[float] = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        de = _as_float(block.get("delta_e"))
        hs = _as_float(block.get("health_score"))
        if de is not None:
            deltas.append(de)
        if hs is not None:
            healths.append(hs)
    mean_de = round(sum(deltas) / len(deltas), 2) if deltas else None
    mean_hs = round(sum(healths) / len(healths), 2) if healths else None
    return mean_de, mean_hs


def assess_healthy_proximity(
    *,
    face_grid: dict[str, Any] | None = None,
    tongue_grid: dict[str, Any] | None = None,
    face_scores: dict[str, int] | None = None,
    body_scores: dict[str, int] | None = None,
    coat_scores: dict[str, int] | None = None,
    face_patterns: dict[str, str] | None = None,
    body_patterns: dict[str, str] | None = None,
    coat_patterns: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Score how strongly face / tongue body / coat lean near-normal.

    Prefers Lab/judgment bands (基本色／接近正常／苔色中性, normal ΔE) over
    per-organ cold/heat stickers. Mild 高血壓／胃病 are ignored here — proximity
    is visual/modality only so they cannot keep lean_ratio low.
    """
    votes: list[dict[str, Any]] = []

    if face_grid:
        complexion = face_grid.get("complexion") if isinstance(face_grid.get("complexion"), dict) else {}
        color_health = face_grid.get("color_health") if isinstance(face_grid.get("color_health"), dict) else {}
        face_bias = _first_bias(
            complexion.get("bias"),
            complexion.get("pattern"),
            color_health.get("bias") if isinstance(color_health, dict) else "",
        )
        face_mean = None
        if face_scores:
            vals = [int(v) for v in face_scores.values() if v is not None]
            face_mean = round(sum(vals) / len(vals), 2) if vals else None
        mean_de, mean_hs = _mean_block_lab(color_health if isinstance(color_health, dict) else None)
        # Prefer judgment label, then Lab band, then mean organ score.
        lean = is_healthy_leaning_label(face_bias)
        lab_lean = _lab_band_lean(delta_e=mean_de, health_score=mean_hs)
        if not lean and lab_lean is True:
            lean = True
        if not face_bias and lab_lean is None and face_mean is not None:
            lean = face_mean >= HEALTHY_PROXIMITY_LAB_SCORE_MIN
        if face_bias or face_mean is not None or mean_de is not None or mean_hs is not None:
            votes.append(
                {
                    "modality": "face",
                    "bias": face_bias or None,
                    "mean_score": face_mean,
                    "mean_delta_e": mean_de,
                    "mean_health_score": mean_hs,
                    "lean": bool(lean),
                }
            )

    if tongue_grid:
        body_obj = tongue_grid.get("body") if isinstance(tongue_grid.get("body"), dict) else {}
        coat_obj = tongue_grid.get("coating") if isinstance(tongue_grid.get("coating"), dict) else {}
        bian = tongue_grid.get("bianzheng") if isinstance(tongue_grid.get("bianzheng"), dict) else {}
        body_health_obj = (
            tongue_grid.get("body_color_health")
            if isinstance(tongue_grid.get("body_color_health"), dict)
            else {}
        )
        coat_health_obj = (
            tongue_grid.get("coat_color_health")
            if isinstance(tongue_grid.get("coat_color_health"), dict)
            else {}
        )
        # Prefer bianzheng / teaching judgment over noisy zone body bias (e.g. 偏白).
        body_bias = _first_bias(
            bian.get("bias"),
            bian.get("label"),
            body_obj.get("bias"),
        )
        coat_bias = _first_bias(
            coat_obj.get("bias"),
            bian.get("coat_bias"),
            coat_obj.get("meaning"),
        )
        body_mean = None
        coat_mean = None
        if body_scores:
            vals = [int(v) for v in body_scores.values() if v is not None]
            body_mean = round(sum(vals) / len(vals), 2) if vals else None
        if coat_scores:
            vals = [int(v) for v in coat_scores.values() if v is not None]
            coat_mean = round(sum(vals) / len(vals), 2) if vals else None
        body_de = _as_float(bian.get("body_delta_e"))
        coat_de = _as_float(coat_obj.get("delta_e"))
        if coat_de is None:
            coat_de = _as_float(bian.get("coat_delta_e"))
        body_hs = _as_float(bian.get("body_health"))
        coat_hs = _as_float(coat_obj.get("health_score"))
        if coat_hs is None:
            coat_hs = _as_float(bian.get("coat_health"))
        # Fall back to body/coat color_health block means.
        body_block_de, body_block_hs = _mean_block_lab(body_health_obj)
        coat_block_de, coat_block_hs = _mean_block_lab(coat_health_obj)
        if body_de is None:
            body_de = body_block_de
        if coat_de is None:
            coat_de = coat_block_de
        if body_hs is None:
            body_hs = body_block_hs
        if coat_hs is None:
            coat_hs = coat_block_hs

        body_lean = is_healthy_leaning_label(body_bias)
        body_lab = _lab_band_lean(delta_e=body_de, health_score=body_hs)
        if not body_lean and body_lab is True:
            body_lean = True
        if not body_bias and body_lab is None and body_mean is not None:
            body_lean = body_mean >= HEALTHY_PROXIMITY_LAB_SCORE_MIN

        coat_lean = is_healthy_leaning_label(coat_bias)
        coat_lab = _lab_band_lean(delta_e=coat_de, health_score=coat_hs)
        # Coat meaning "未見黃／黑灰／少白苔" with 苔色中性 is already healthy via label.
        if not coat_lean and coat_lab is True:
            coat_lean = True
        if not coat_bias and coat_lab is None and coat_mean is not None:
            coat_lean = coat_mean >= HEALTHY_PROXIMITY_LAB_SCORE_MIN

        if body_bias or body_mean is not None or body_de is not None or body_hs is not None:
            votes.append(
                {
                    "modality": "tongue_body",
                    "bias": body_bias or None,
                    "mean_score": body_mean,
                    "mean_delta_e": body_de,
                    "mean_health_score": body_hs,
                    "lean": bool(body_lean),
                }
            )
        if coat_bias or coat_mean is not None or coat_de is not None or coat_hs is not None:
            votes.append(
                {
                    "modality": "tongue_coat",
                    "bias": coat_bias or None,
                    "mean_score": coat_mean,
                    "mean_delta_e": coat_de,
                    "mean_health_score": coat_hs,
                    "lean": bool(coat_lean),
                }
            )

    # Pattern maps are secondary: cold/heat stickers often fire because mild disease
    # opened severe_gate — do not let them dominate face/tongue/coat judgment bands.
    pattern_votes: list[bool] = []
    for patterns in (face_patterns, body_patterns, coat_patterns):
        for label in (patterns or {}).values():
            if not label:
                continue
            pattern_votes.append(is_healthy_leaning_label(label))
    pattern_healthy_frac = (
        (sum(1 for v in pattern_votes if v) / len(pattern_votes)) if pattern_votes else None
    )

    lean_count = sum(1 for v in votes if v.get("lean"))
    lean_ratio = (lean_count / len(votes)) if votes else 0.0
    # Prefer modality Lab/judgment votes; patterns only a light nudge when mixed.
    if pattern_healthy_frac is not None and votes:
        lean_ratio = min(1.0, 0.9 * lean_ratio + 0.1 * pattern_healthy_frac)
    elif pattern_healthy_frac is not None and not votes:
        lean_ratio = float(pattern_healthy_frac)

    return {
        "lean_ratio": round(float(lean_ratio), 3),
        "lean_count": lean_count,
        "vote_count": len(votes),
        "votes": votes,
        "pattern_healthy_frac": (
            round(pattern_healthy_frac, 3) if pattern_healthy_frac is not None else None
        ),
        "near_healthy": lean_ratio >= (2.0 / 3.0) and lean_count >= 1,
    }


def _organ_has_pathology_guard(
    score_key: str,
    organ_key: str,
    source_maps: dict[str, dict[str, int] | None] | None,
    pathologic_organs: set[str] | None,
    *,
    near_healthy: bool = False,
) -> bool:
    """True when this organ shows real low modality scores + unhealthy label — skip boost.

    When face/tongue/coat already lean near-healthy, sticker patterns (虛證寒證 etc.)
    alone must not block the lift — mild 高血壓／胃病 often open severe_gate and paint
    those stickers even though complexion/tongue judgments look healthy.
    """
    if near_healthy:
        return False
    if pathologic_organs and organ_key in pathologic_organs:
        mins: list[int] = []
        for scores in (source_maps or {}).values():
            if not scores or score_key not in scores:
                continue
            try:
                mins.append(int(scores[score_key]))
            except (TypeError, ValueError):
                continue
        if mins and min(mins) <= HEALTHY_PROXIMITY_PATHOLOGY_MAX:
            return True
    return False


def pathologic_organs_from_patterns(
    *pattern_maps: dict[str, str] | None,
) -> set[str]:
    """Organ keys whose face/tongue/coat label is not healthy-leaning."""
    out: set[str] = set()
    for patterns in pattern_maps:
        for organ_key, label in (patterns or {}).items():
            if label and not is_healthy_leaning_label(label):
                out.add(str(organ_key))
    return out


def mild_disease_organ_ceilings(
    conditions: list[str] | tuple[str, ...] | None = None,
) -> dict[str, int]:
    """Per-organ mild ceilings from checked special diseases (min across labels)."""
    ceilings: dict[str, int] = {}
    for raw in conditions or ():
        canon = canonicalize_condition_label(str(raw or ""))
        if not canon:
            text = str(raw or "").strip()
            # Accept 脂肪肝 even when written as free text.
            if "脂肪肝" in text or "fatty liver" in text.lower():
                canon = "肝病"
            else:
                continue
        for organ, cap in (MILD_DISEASE_ORGAN_CEILING.get(canon) or {}).items():
            prev = ceilings.get(organ)
            ceilings[organ] = int(cap) if prev is None else min(prev, int(cap))
    return ceilings


def _merge_organ_ceilings(*maps: dict[str, int] | None) -> dict[str, int]:
    """Min ceiling across maps (stricter wins)."""
    out: dict[str, int] = {}
    for caps in maps:
        for organ, cap in (caps or {}).items():
            prev = out.get(organ)
            out[organ] = int(cap) if prev is None else min(prev, int(cap))
    return out


def compute_bmi_value(height_cm: Any = None, weight_kg: Any = None) -> float | None:
    """BMI from profile height (cm) + weight (kg); None if incomplete."""
    try:
        h = float(height_cm) if height_cm is not None else None
        w = float(weight_kg) if weight_kg is not None else None
    except (TypeError, ValueError):
        return None
    if h is None or w is None or h <= 0 or w <= 0:
        return None
    meters = h / 100.0
    if meters <= 0:
        return None
    return round(w / (meters * meters), 1)


def in_menopause_age_band(age: Any = None, *, female: bool = False) -> bool:
    """True when profile age sits in climacteric window for that sex."""
    try:
        years = int(age) if age is not None else None
    except (TypeError, ValueError):
        return False
    if years is None or years <= 0:
        return False
    lo, hi = MENOPAUSE_AGE_FEMALE if female else MENOPAUSE_AGE_MALE
    return lo <= years <= hi


def assess_profile_tcm_context(
    *,
    age: Any = None,
    female: bool = False,
    height_cm: Any = None,
    weight_kg: Any = None,
    conditions: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Age/BMI teaching context for soft ceilings + soft cold/heat patterns.

    Menopause band (女 45–55 / 男 40–55): 腎虛本位, soft 肝實熱 + 肺虛寒.
    BMI (same M/F, Taiwan HPA): ≥24 過重 fatty-liver risk; ≥27 obesity risk
    rises sharply; ≥30 ~80–85% fatty-liver probability — soft-cap liver/pattern.
    Merged with mild special-disease ceilings (min wins). Never forces all-9.
    """
    bmi = compute_bmi_value(height_cm, weight_kg)
    menopause = in_menopause_age_band(age, female=female)
    fatty_tier: str | None = None
    if bmi is not None:
        if bmi >= BMI_FATTY_LIVER_SEVERE:
            fatty_tier = "severe"
        elif bmi >= BMI_FATTY_LIVER_OBESE:
            fatty_tier = "obese"
        elif bmi >= BMI_FATTY_LIVER_OVERWEIGHT:
            fatty_tier = "overweight"
    fatty_risk = fatty_tier is not None
    fatty_high = fatty_tier in ("obese", "severe")
    fatty_severe = fatty_tier == "severe"

    profile_caps: dict[str, int] = {}
    soft_patterns: dict[str, str] = {}
    reasons: list[str] = []

    if menopause:
        profile_caps = _merge_organ_ceilings(profile_caps, MENOPAUSE_ORGAN_CEILING)
        soft_patterns.update(MENOPAUSE_SOFT_PATTERNS)
        sex_zh = "女" if female else "男"
        lo, hi = MENOPAUSE_AGE_FEMALE if female else MENOPAUSE_AGE_MALE
        reasons.append(f"{sex_zh}{lo}–{hi}歲更年期帶→腎虛本位（可兼肝實熱／肺虛寒）")

    if fatty_tier:
        liver_caps = dict(BMI_FATTY_LIVER_TIER_CAPS[fatty_tier])
        profile_caps = _merge_organ_ceilings(profile_caps, liver_caps)
        soft_patterns.update(BMI_FATTY_LIVER_TIER_SOFT[fatty_tier])
        if fatty_tier == "severe":
            tag = "肥胖BMI≥30｜脂肪肝機率約80–85%"
        elif fatty_tier == "obese":
            tag = "輕度肥胖BMI≥27｜脂肪肝風險明顯升高"
        else:
            tag = "過重BMI≥24｜脂肪肝風險"
        reasons.append(f"BMI {bmi}（{tag}）→調肝")

    disease_caps = mild_disease_organ_ceilings(conditions)
    ceilings = _merge_organ_ceilings(disease_caps, profile_caps)

    age_i: int | None
    try:
        age_i = int(age) if age is not None else None
    except (TypeError, ValueError):
        age_i = None
    if age_i is not None and age_i <= 0:
        age_i = None
    return {
        "age": age_i,
        "female": bool(female),
        "bmi": bmi,
        "menopause_band": menopause,
        "fatty_liver_risk": fatty_risk,
        "fatty_liver_high": fatty_high,
        "fatty_liver_severe": fatty_severe,
        "fatty_liver_tier": fatty_tier,
        "disease_ceilings": disease_caps,
        "profile_ceilings": profile_caps,
        "ceilings": ceilings,
        "soft_patterns": soft_patterns,
        "reasons": reasons,
    }


def apply_profile_soft_patterns(
    patterns: dict[str, str],
    overlays: dict[str, str | None],
    *,
    scores: dict[str, int] | None,
    profile_ctx: dict[str, Any] | None,
    female: bool = False,
) -> dict[str, Any]:
    """Soft-assign menopause/BMI TCM patterns when Lab did not already diverge hard.

    Only fills 健康／待觀察／空白. Never overrides extreme Lab stickers (health≤4 path).
    Scores ≥ SOFT_PATTERN_SKIP_SCORE stay 健康 (strong numeric wins over soft age hints).
    """
    soft = dict((profile_ctx or {}).get("soft_patterns") or {})
    applied: list[str] = []
    if not soft or not scores:
        return {"applied": applied, "soft_patterns": soft}
    healthy_or_watch = {
        "健康",
        "待觀察",
        "未定",
        "正常",
        "接近正常",
        "接近基本色",
        "",
        None,
    }
    for key, _name, score_key, pattern_key in ORGAN_META:
        if not female and key == "uterus":
            continue
        if score_key not in scores or scores.get(score_key) is None:
            continue
        hint = soft.get(key)
        if not hint:
            continue
        score = int(scores[score_key])
        if score >= SOFT_PATTERN_SKIP_SCORE:
            # Strong healthy numeric → keep 健康; soft age/BMI must not paint disease.
            continue
        if score <= PATTERN_SCORE_MAX:
            # Extreme band already carries Lab-driven stickers.
            continue
        prior = str(patterns.get(pattern_key) or "").strip()
        if prior not in healthy_or_watch and prior not in ("",):
            continue
        patterns[pattern_key] = hint
        overlay = overlay_from_pattern_label(hint)
        overlays[key] = overlay
        applied.append(key)
    return {"applied": applied, "soft_patterns": soft}


# Neutral adult prior before face/tongue/coat refine (not childlike 9–10).
PRELIM_BASELINE_SCORE = 7


def _soft_label_to_evidence_axes(label: str) -> tuple[tuple[str, float], ...]:
    """Map api / short cold-heat labels onto 虛實寒熱 axes for preliminary evidence."""
    raw = str(label or "").strip()
    short = pattern_short_bias(raw) or raw
    if short in ("實熱",) or raw in ("實證熱證", "實熱"):
        return (("實證", 1.2), ("熱證", 1.2))
    if short in ("虛熱",) or raw in ("虛證熱證", "虛熱"):
        return (("虛證", 1.2), ("熱證", 1.2))
    if short in ("實寒",) or raw in ("實證寒證", "實寒"):
        return (("實證", 1.2), ("寒證", 1.2))
    if short in ("虛寒",) or raw in ("虛證寒證", "虛寒"):
        return (("虛證", 1.2), ("寒證", 1.2))
    if "濕熱" in raw or short == "濕熱":
        return (("實證", 1.0), ("熱證", 1.1))
    if "寒濕" in raw or short == "寒濕":
        return (("實證", 1.0), ("寒證", 1.1))
    if "濕" in raw:
        return (("實證", 0.9),)
    return ()


def build_preliminary_organ_baseline(
    *,
    conditions: list[str] | tuple[str, ...] | None = None,
    symptoms: str = "",
    discomfort: str = "",
    female: bool = False,
    age: Any = None,
    height_cm: Any = None,
    weight_kg: Any = None,
    pulse: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Phase 1 — special diseases + today feeling/discomfort + age/BMI (+ pulse).

    Builds preliminary organ patterns/score priors *before* face/tongue/coat Lab refine.
    Does not invent final scores for unshot organs; priors cap/pull when photos exist.
    """
    profile_ctx = assess_profile_tcm_context(
        age=age,
        female=female,
        height_cm=height_cm,
        weight_kg=weight_kg,
        conditions=conditions,
    )
    evidence = empty_evidence()
    text_notes = apply_text(evidence, f"{symptoms} {discomfort}", include_uterus=female)
    pattern_scores, pattern_notes = score_spleen_stomach_symptoms(f"{symptoms} {discomfort}")
    apply_pattern_scores_to_evidence(evidence, pattern_scores)
    text_notes = list(text_notes) + list(pattern_notes)

    # Seed menopause / BMI / disease soft patterns into evidence axes.
    soft = dict(profile_ctx.get("soft_patterns") or {})
    for organ, label in soft.items():
        if not female and organ == "uterus":
            continue
        for axis, weight in _soft_label_to_evidence_axes(str(label)):
            add(evidence, organ, axis, float(weight))

    # Mild disease without a soft sticker: light vacuity pull (affected, not cold/heat invent).
    for organ in disease_affected_organs(conditions):
        if organ in soft:
            continue
        if not female and organ == "uterus":
            continue
        add(evidence, organ, "虛證", 0.7)

    pulse_notes = apply_pulse(evidence, pulse)
    prelim_scores, prelim_patterns, prelim_overlays = finalize(
        evidence, include_uterus=female
    )

    ceilings = dict(profile_ctx.get("ceilings") or {})
    priors: dict[str, int] = {}
    for key, _name, score_key, pattern_key in ORGAN_META:
        if not female and key == "uterus":
            continue
        label = str(prelim_patterns.get(pattern_key) or "待觀察")
        raw = int(prelim_scores.get(score_key) or PRELIM_BASELINE_SCORE)
        # Watch / empty → neutral adult prior; keep stronger symptom-driven lows.
        if label in ("待觀察", "健康", "未定", ""):
            prior = PRELIM_BASELINE_SCORE
        else:
            prior = raw
        if key in ceilings:
            # Soft/disease stickers set pattern; numeric prior is the mild ceiling.
            prior = int(ceilings[key])
            soft_hint = soft.get(key)
            if soft_hint and label in ("待觀察", "健康", "未定", ""):
                prelim_patterns[pattern_key] = soft_hint
                ov = overlay_from_pattern_label(soft_hint)
                prelim_overlays[key] = ov
        priors[score_key] = max(1, min(10, int(prior)))

    return {
        "profile_ctx": profile_ctx,
        "evidence": evidence,
        "scores": priors,
        "patterns": prelim_patterns,
        "overlays": prelim_overlays,
        "text_notes": text_notes,
        "pulse_notes": pulse_notes,
        "pattern_scores": pattern_scores,
        "ceilings": ceilings,
    }


def refine_patterns_with_color_modalities(
    prelim_patterns: dict[str, str],
    prelim_overlays: dict[str, str | None],
    *,
    face_patterns: dict[str, str] | None,
    body_patterns: dict[str, str] | None,
    coat_patterns: dict[str, str] | None,
    face_scores: dict[str, int] | None,
    body_scores: dict[str, int] | None,
    coat_scores: dict[str, int] | None,
    female: bool = False,
) -> dict[str, Any]:
    """Phase 2 — face/tongue/coat Lab criteria refine healthy vs 實熱/實寒/虛熱/虛寒.

    Extreme Lab (modality score ≤4) → color cold/heat wins.
    Healthy Lab (≥8) → 健康 (clears soft prelim stickers).
    Mid-band → keep preliminary soft pattern or 待觀察.
    """
    patterns = dict(prelim_patterns)
    overlays = dict(prelim_overlays)
    refined: list[str] = []
    color_sources = (
        (face_scores, face_patterns or {}),
        (body_scores, body_patterns or {}),
        (coat_scores, coat_patterns or {}),
    )
    for key, _name, score_key, pattern_key in ORGAN_META:
        if not female and key == "uterus":
            continue
        ranked: list[tuple[int, str]] = []
        for src_scores, src_patterns in color_sources:
            if not src_scores or score_key not in src_scores:
                continue
            label = str(src_patterns.get(key) or "").strip()
            ranked.append((int(src_scores[score_key]), label))
        if not ranked:
            continue
        worst_score, worst_label = min(ranked, key=lambda item: item[0])
        best_score = max(s for s, _ in ranked)
        if worst_score <= PATTERN_SCORE_MAX and worst_label and worst_label not in (
            "健康",
            "待觀察",
            "未定",
            "",
        ):
            patterns[pattern_key] = worst_label
            overlays[key] = overlay_from_pattern_label(worst_label)
            refined.append(key)
        elif best_score >= HEALTHY_SCORE_MIN or (
            worst_score >= HEALTHY_SCORE_MIN
        ):
            patterns[pattern_key] = "健康"
            overlays[key] = None
            refined.append(key)
        elif worst_score > PATTERN_SCORE_MAX:
            # Mid Lab: do not invent 四證 from color; keep prelim or watch.
            prior = str(patterns.get(pattern_key) or "").strip()
            if prior in ("", "健康") or prior in ("未定",):
                patterns[pattern_key] = "待觀察"
                overlays[key] = None
            # else keep preliminary soft 實熱/虛寒 etc.
            refined.append(key)
    return {
        "patterns": patterns,
        "overlays": overlays,
        "refined_organs": refined,
    }


def apply_healthy_proximity_boost(
    scores: dict[str, int] | None,
    proximity: dict[str, Any] | None,
    *,
    source_maps: dict[str, dict[str, int] | None] | None = None,
    pathologic_organs: set[str] | None = None,
    blocked_organs: set[str] | None = None,
    conditions: list[str] | tuple[str, ...] | None = None,
    profile_ctx: dict[str, Any] | None = None,
) -> tuple[dict[str, int], dict[str, Any]]:
    """Lift existing organ scores when modalities lean near-healthy.

    Never invents scores for organs with no sources. Real pathology stays low when
    modalities do not lean near-healthy. Mild special diseases + menopause age band
    + BMI fatty-liver risk cap related organs so a near-healthy 壯年／更年期 is
    not painted all-9 / childlike healthy.

    ``blocked_organs`` (e.g. dual-modality hits) always skip the lift — even when
    overall near_healthy — so proximity cannot keep those composites high.
    """
    disease_caps = mild_disease_organ_ceilings(conditions)
    profile_caps = dict((profile_ctx or {}).get("profile_ceilings") or {})
    # Prefer pre-merged ceilings from assess_profile_tcm_context when present.
    merged = dict((profile_ctx or {}).get("ceilings") or {})
    disease_caps = _merge_organ_ceilings(disease_caps, profile_caps, merged)
    blocked = set(blocked_organs or ())
    meta: dict[str, Any] = {
        "applied": False,
        "lean_ratio": 0.0,
        "blend": HEALTHY_PROXIMITY_BLEND,
        "target": HEALTHY_PROXIMITY_TARGET,
        "soft_floor": HEALTHY_PROXIMITY_SOFT_FLOOR,
        "disease_ceilings": dict(disease_caps),
        "profile_context": {
            k: (profile_ctx or {}).get(k)
            for k in (
                "age",
                "female",
                "bmi",
                "menopause_band",
                "fatty_liver_risk",
                "fatty_liver_high",
                "fatty_liver_severe",
                "fatty_liver_tier",
                "reasons",
            )
        }
        if profile_ctx
        else None,
        "boosted": [],
        "capped_disease": [],
        "skipped_pathology": [],
        "skipped_dual_hit": [],
    }
    if not scores:
        return {}, meta
    lean_ratio = float((proximity or {}).get("lean_ratio") or 0.0)
    near_healthy = bool((proximity or {}).get("near_healthy"))
    meta["lean_ratio"] = round(lean_ratio, 3)
    meta["near_healthy"] = near_healthy
    if lean_ratio < 0.34 and not disease_caps:
        # Less than roughly one healthy vote of three — leave scores unchanged.
        return {k: int(v) for k, v in scores.items()}, meta

    blend = HEALTHY_PROXIMITY_BLEND * max(lean_ratio, 0.0)
    soft_floor = (
        HEALTHY_PROXIMITY_SOFT_FLOOR
        if lean_ratio >= (2.0 / 3.0)
        else None
    )
    out: dict[str, int] = {}
    boosted: list[str] = []
    capped: list[str] = []
    skipped: list[str] = []
    skipped_dual: list[str] = []
    for score_key, value in scores.items():
        if value is None:
            continue
        organ_key = SCORE_KEY_TO_ORGAN.get(score_key, "")
        curr = int(value)
        if organ_key and organ_key in blocked:
            out[score_key] = curr
            skipped_dual.append(score_key)
            continue
        if _organ_has_pathology_guard(
            score_key,
            organ_key,
            source_maps,
            pathologic_organs,
            near_healthy=near_healthy,
        ):
            out[score_key] = curr
            skipped.append(score_key)
            continue

        ceiling = disease_caps.get(organ_key) if near_healthy else None
        if ceiling is not None:
            # Mild disease: blend toward the ceiling (may pull down from over-boost).
            pulled = curr + (float(ceiling) - curr) * max(blend, 0.55)
            nxt = max(1, min(10, int(round(pulled))))
            # Hard cap so proximity never leaves disease organs looking fully healthy.
            nxt = min(nxt, int(ceiling))
            # Keep a quiet floor unless raw was already below it.
            if curr >= QUIET_HEALTH_FLOOR:
                nxt = max(nxt, QUIET_HEALTH_FLOOR)
            out[score_key] = nxt
            if nxt != curr:
                capped.append(score_key)
            continue

        if lean_ratio < 0.34:
            out[score_key] = curr
            continue
        lifted = curr + (HEALTHY_PROXIMITY_TARGET - curr) * blend
        if soft_floor is not None:
            lifted = max(lifted, float(soft_floor))
        # Unaffected organs: never lower; clamp 1–10.
        nxt = max(curr, max(1, min(10, int(round(lifted)))))
        out[score_key] = nxt
        if nxt > curr:
            boosted.append(score_key)
    meta["applied"] = bool(boosted or capped)
    meta["boosted"] = boosted
    meta["capped_disease"] = capped
    meta["skipped_pathology"] = skipped
    meta["skipped_dual_hit"] = skipped_dual
    meta["soft_floor_used"] = soft_floor
    return out, meta


def delta_e_ref_health_score(
    delta_e: float,
    ref: float = DELTA_E_REF,
    spec: float = NORMAL_DELTA_E,
    severe_gate: bool = False,
    tendency: float = TENDENCY_DELTA_E,
) -> int:
    """Three bands from ΔE vs camera-gamut / tissue normal.

    Face default: 8–10 when ΔE ≤ 8; 5–7 when 8 < ΔE ≤ 15; 1–4 when ΔE > 15.
    Cold/heat stickers (實寒／實熱／虛寒／虛熱) only in the extreme band.
    Without severe_gate the extreme band floors at QUIET_HEALTH_FLOOR so stickers
    can still apply on extreme ΔE while gated low scores need disease/wording.
    Tongue callers may still pass older ref/spec; tendency cut then falls back to
    ~0.65·ref when tendency ≤ spec.
    """
    delta = max(0.0, float(delta_e))
    ref_v = max(float(ref), 1e-6)
    if spec <= 0:
        return 10
    if delta <= spec:
        return clamp(10 - 2 * delta / spec)
    cut = float(tendency) if float(tendency) > float(spec) else SEVERE_DELTA_E_FRAC * ref_v
    if delta <= cut:
        span = max(cut - spec, 1e-6)
        # Face mid band maps to 7→5; legacy tongue mid maps 7→4 via wider span.
        mid_floor = 5.0 if float(tendency) > float(spec) else 4.0
        outside = min(1.0, (delta - spec) / span)
        return clamp(7 - (7 - mid_floor) * outside)
    # Extreme band: 4 at cut → 1 at cut+10 (or ref).
    extreme_span = max(10.0, ref_v - cut)
    outside = min(1.0, (delta - cut) / extreme_span)
    score = clamp(4 - 3 * outside)
    if not severe_gate:
        return max(score, QUIET_HEALTH_FLOOR)
    return score


def apply_relative_color_scores(
    blocks: list[dict[str, Any]],
    tiny: float = COLOR_DELTA_TINY,
    ref: float = DELTA_E_REF,
    mode: str = "ref",
    severe_gate: bool = False,
) -> dict[str, Any]:
    """1–10 health from ΔE vs teaching normal (ref) or min-max across blocks."""
    deltas = [float(block.get("delta_e") or 0) for block in blocks]
    d_min = min(deltas) if deltas else 0.0
    d_max = max(deltas) if deltas else 0.0
    for block in blocks:
        delta = float(block.get("delta_e") or 0)
        if mode == "minmax":
            block["health_score"] = relative_delta_health_score(delta, d_min, d_max, tiny)
        else:
            block["health_score"] = delta_e_ref_health_score(
                delta, ref, severe_gate=severe_gate
            )
    return {
        "formula": (
            "規格內（ΔE≤8）10→8；傾向帶（≤15）7→5 待觀察無寒熱貼圖；"
            "ΔE>15 → 4→1 才掛實寒／實熱／虛寒／虛熱；嚴重門關閉時地板 4；1 分須四模態同意。"
            if mode != "minmax"
            else "score=round(10-9*(ΔE-d_min)/(d_max-d_min)) clamp 1–10；近基準→10，最大ΔE→1。"
        ),
        "mode": mode,
        "ref": ref,
        "severe_gate": bool(severe_gate),
        "d_min": round(d_min, 3),
        "d_max": round(d_max, 3),
        "tiny": tiny,
        "n_blocks": len(blocks),
        "organ_scores": organ_scores_from_color_blocks(blocks),
        "organ_patterns": organ_patterns_from_color_blocks(blocks),
        "blocks": [
            {
                "label": block.get("label"),
                "organs": block.get("organs") or [],
                "delta_e": block.get("delta_e"),
                "health_score": block.get("health_score"),
                "class_label": block.get("class_label"),
                "api_pattern": block.get("api_pattern"),
            }
            for block in blocks
        ],
    }


def nearest_color_class(
    stats: dict[str, float],
    classes: tuple[dict[str, Any], ...] | None = None,
) -> dict[str, Any]:
    catalog = classes or FACE_COLOR_CLASSES
    best = catalog[0]
    best_d = lab_cie76(stats, best["centroid"])
    for spec in catalog[1:]:
        dist = lab_cie76(stats, spec["centroid"])
        if dist < best_d:
            best = spec
            best_d = dist
    return {**best, "centroid_delta_e": round(best_d, 2)}


def nearest_face_class(stats: dict[str, float]) -> dict[str, Any]:
    return nearest_color_class(stats, FACE_COLOR_CLASSES)


def _tissue_catalog(tissue: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (normal_lab, class_tuple) for face / lip / sclera gamuts."""
    kind = (tissue or "face").lower()
    if kind == "lip":
        return LIP_NORMAL_LAB, LIP_COLOR_CLASSES
    if kind == "sclera":
        return SCLERA_NORMAL_LAB, SCLERA_COLOR_CLASSES
    return FACE_NORMAL_LAB, FACE_COLOR_CLASSES


def make_face_block(
    label: str,
    stats: dict[str, float],
    organs: list[str] | tuple[str, ...],
    severe_gate: bool = False,
    tissue: str = "face",
    ref_lab: dict[str, Any] | None = None,
    base_lab: dict[str, float] | None = None,
    cell_id: int | None = None,
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normal, classes = _tissue_catalog(tissue)
    # Health ΔE stays vs tissue/camera normal (global gamut). Class may use Base_Lab.
    gamut_ref = ref_lab or normal
    delta = round(lab_cie76(stats, gamut_ref), 2)
    health = delta_e_ref_health_score(delta, DELTA_E_REF, severe_gate=severe_gate)
    normal_ids = {"normal", "lip_normal", "sclera_normal"}
    signed = None
    if tissue == "face" and base_lab is not None:
        signed = classify_signed_face_lab(
            stats,
            base_lab,
            cell_id=cell_id,
            kind="face",
            thresholds=thresholds,
        )
        class_id = str(signed.get("class_id") or "normal")
        bias = str(signed.get("bias") or "接近基本色")
        look = str(signed.get("meaning") or bias)
        api_from_signed = str(signed.get("api_pattern") or "健康")
        overlay_from_signed = signed.get("overlay")
        patterns_from_signed = signed.get("patterns") or ()
        centroid_de = round(lab_cie76(stats, base_lab), 2)
        class_label = bias
    else:
        hit = nearest_color_class(stats, classes)
        class_id = hit["id"]
        bias = hit["bias"]
        look = hit["look"]
        api_from_signed = hit["api_pattern"]
        overlay_from_signed = hit["overlay"]
        patterns_from_signed = hit["patterns"]
        centroid_de = hit["centroid_delta_e"]
        class_label = hit["label"]
    is_normal = class_id in normal_ids or bias in ("接近基本色", "正常")
    apply_pattern = health <= PATTERN_SCORE_MAX and not is_normal
    if is_normal or health >= HEALTHY_SCORE_MIN:
        api_pattern = "健康"
    elif health > PATTERN_SCORE_MAX:
        api_pattern = "待觀察"
    else:
        api_pattern = api_from_signed
    overlay = overlay_from_signed if apply_pattern else None
    return {
        "label": label,
        "organs": list(organs or []),
        "delta_e": delta,
        "class_id": class_id,
        "class_label": class_label,
        "bias": bias,
        "api_pattern": api_pattern,
        "overlay": overlay,
        "patterns": patterns_from_signed if overlay else (),
        "look": look,
        "centroid_delta_e": centroid_de,
        "tissue": tissue,
        "health_score": health,
        "physical_shadow": bool((signed or {}).get("physical_shadow")),
    }


def tongue_coating_ratio(seg: dict[str, Any]) -> float:
    body_n = float((seg.get("body_stats") or {}).get("pixel_count") or 0)
    coat_n = float((seg.get("coat_stats") or {}).get("pixel_count") or 0)
    return coat_n / max(1.0, body_n + coat_n)


def classify_tongue_bianzheng(
    body: dict[str, float],
    coat: dict[str, float],
    coating_ratio: float,
    surface: dict[str, float] | None = None,
    severe_gate: bool = False,
) -> dict[str, Any]:
    """Three core logics: 實熱/虛熱 by coat vs peel; 實寒/虛寒 by L*; 濕 primarily coat."""
    body = body or {}
    coat = coat or {}
    coat_n = float(coat.get("pixel_count") or 0)
    body_de = lab_cie76(body, TONGUE_BODY_NORMAL)
    if coat_n >= TONGUE_LAB_THRESHOLDS["min_mask_pixels"]:
        coat_de = lab_cie76(coat, TONGUE_COAT_NORMAL)
    elif coating_ratio < TONGUE_MIRROR_COAT_MAX:
        coat_de = 8.0 + 12.0 * max(0.0, (TONGUE_MIRROR_COAT_MAX - coating_ratio) / TONGUE_MIRROR_COAT_MAX)
    else:
        coat_de = lab_cie76(coat, TONGUE_COAT_NORMAL)
    da_b = float(body.get("a_star") or 0) - TONGUE_BODY_NORMAL["a_star"]
    dL_b = float(body.get("L") or 0) - TONGUE_BODY_NORMAL["L"]
    db_c = float(coat.get("b_star") or 0) - TONGUE_COAT_NORMAL["b_star"]
    dL_c = float(coat.get("L") or 0) - TONGUE_COAT_NORMAL["L"]
    heat = float(body.get("a_star") or 0) >= TONGUE_LAB_THRESHOLDS["body_heat_a_min"]
    # Wider ischemic bar: mild phone a* drift must not mint 虛寒／實寒.
    ischemic = da_b <= -8.0
    mirror = coating_ratio < TONGUE_MIRROR_COAT_MAX
    yellow_thick = db_c >= 10.0 and dL_c <= -2.0
    pale_bright = dL_b >= 7.0
    dark_stasis = dL_b <= -8.0
    damp_coat = dL_c <= -10.0 and db_c >= 14.0
    greasy = False
    if surface:
        greasy = surface.get("energy", 0) >= 0.35 and surface.get("highlight", 1) <= 0.03
    label = "正常"
    reason = "近淡紅舌、薄白苔"
    if heat and mirror:
        label, reason = "虛熱", "少苔／鏡面 → 陰虛火旺"
    elif heat and yellow_thick:
        label, reason = "實熱", "厚黃苔 → 邪熱熾盛"
    elif ischemic and pale_bright:
        label, reason = "虛寒", "淡白晄白 → 陽虛血虛"
    elif ischemic and dark_stasis:
        label, reason = "實寒", "青紫 → 寒邪凝滯"
    elif damp_coat and body_de <= 6.0:
        label, reason = "濕症", "厚膩苔 → 痰濕／濕熱"
        if greasy:
            reason += "；膩苔"
    elif heat and coating_ratio < 0.28:
        label, reason = "虛熱", "舌質偏紅、苔偏少"
    elif heat:
        label, reason = "實熱", "舌質偏紅"
    # Dropped former mild paths (ischemic + tiny positive dL / bare ischemic):
    # those minted 虛寒／實寒 on near-healthy phone Lab drift. Keep only large
    # pale_bright / dark_stasis hits above.
    elif damp_coat or (db_c >= 14 and greasy):
        label, reason = "濕症", "苔厚膩偏黃"
    meta = TONGUE_CLASS_META[label]
    body_health = delta_e_ref_health_score(body_de, DELTA_E_REF, severe_gate=severe_gate)
    coat_health = delta_e_ref_health_score(
        coat_de, TONGUE_COAT_DELTA_E_REF, severe_gate=severe_gate
    )
    # Judgment-first: near-normal bianzheng must not keep 1–3 from teaching-centroid ΔE
    # (phone Lab offsets often show large ΔE while looking clinically normal).
    # Soft to mid-high (7), not full healthy 8–10 — leaves room for mild-disease ceilings.
    if label == "正常":
        body_health = max(body_health, NEAR_NORMAL_MODALITY_FLOOR)
        coat_health = max(coat_health, NEAR_NORMAL_MODALITY_FLOOR)
    worst_health = min(body_health, coat_health)
    if label == "正常" or worst_health >= HEALTHY_SCORE_MIN:
        api_pattern = "健康"
        overlay = None
    elif worst_health > PATTERN_SCORE_MAX:
        # Mid band: watch only — no 實寒／實熱／虛寒／虛熱 stickers.
        api_pattern = "待觀察"
        overlay = None
    else:
        api_pattern = meta["api_pattern"]
        overlay = meta["overlay"]
    return {
        "label": label,
        "bias": meta["bias"],
        "meaning": reason,
        "api_pattern": api_pattern,
        "overlay": overlay,
        "patterns": meta["patterns"] if overlay else (),
        "targets": meta["targets"],
        "body_delta_e": round(body_de, 2),
        "coat_delta_e": round(coat_de, 2),
        "body_health": body_health,
        "coat_health": coat_health,
        "coating_ratio": round(coating_ratio, 3),
        "coating_ratio_def": TONGUE_COATING_RATIO_DEF,
        "discriminators": {
            "heat_body_da": round(da_b, 1),
            "mirror_coat": mirror,
            "yellow_thick_coat": yellow_thick,
            "ischemic_low_a": ischemic,
            "vacuity_cold_high_L": pale_bright,
            "excess_cold_low_L": dark_stasis,
            "damp_coat_low_L_high_b": damp_coat,
            "greasy_texture": greasy,
        },
    }


def crop_box(image: Image.Image, left: float, top: float, right: float, bottom: float) -> Image.Image:
    width, height = image.size
    box = (
        int(width * left),
        int(height * top),
        int(width * right),
        int(height * bottom),
    )
    return image.crop(box)


def _thumbnail_rgb(image: Image.Image, max_side: int = 160) -> Image.Image:
    work = image.convert("RGB")
    work.thumbnail((max_side, max_side))
    return work


def sample_pixels(image: Image.Image, max_side: int = 160) -> list[tuple[int, int, int]]:
    return list(_thumbnail_rgb(image, max_side).getdata())


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def rgb_to_lab_pixels(image: Image.Image, max_side: int = 160) -> list[tuple[float, float, float]]:
    """Pillow LAB: 8-bit L maps to L* 0–100; a/b 128 is CIELAB 0."""
    lab = _thumbnail_rgb(image, max_side).convert("LAB")
    return [(L * 100.0 / 255.0, a - 128.0, b - 128.0) for L, a, b in lab.getdata()]


def rgb_to_hsv_pixel(r: int, g: int, b: int) -> tuple[float, float, float]:
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mx = max(rf, gf, bf)
    mn = min(rf, gf, bf)
    diff = mx - mn
    if diff == 0:
        hue = 0.0
    elif mx == rf:
        hue = (60 * ((gf - bf) / diff) + 360) % 360
    elif mx == gf:
        hue = (60 * ((bf - rf) / diff) + 120) % 360
    else:
        hue = (60 * ((rf - gf) / diff) + 240) % 360
    sat = 0.0 if mx == 0 else diff / mx
    return hue, sat, mx


def is_skin_hsv(h: float, s: float, v: float) -> bool:
    """Demo skin: warm hues, skip dark hair and pale walls."""
    hue_ok = h <= 50 or h >= 350
    return hue_ok and 0.12 <= s <= 0.78 and 0.20 <= v <= 0.98


def is_tongue_hsv(h: float, s: float, v: float) -> bool:
    """Demo tongue body (pink/red) plus pale/yellow coat; drop lips-adjacent dark and room."""
    pink = (h <= 28 or h >= 330) and s >= 0.16 and v >= 0.22
    coat = (h <= 70 or h >= 320) and 0.04 <= s <= 0.55 and v >= 0.42
    return v >= 0.18 and (pink or coat)


def _largest_blob_box(mask: bytearray, width: int, height: int) -> tuple[int, int, int, int, int] | None:
    visited = bytearray(width * height)
    best_count = 0
    best: tuple[int, int, int, int, int] | None = None
    for start_y in range(height):
        row = start_y * width
        for start_x in range(width):
            idx = row + start_x
            if not mask[idx] or visited[idx]:
                continue
            stack = [idx]
            visited[idx] = 1
            count = 0
            min_x = max_x = start_x
            min_y = max_y = start_y
            while stack:
                cur = stack.pop()
                cy, cx = divmod(cur, width)
                count += 1
                if cx < min_x:
                    min_x = cx
                elif cx > max_x:
                    max_x = cx
                if cy < min_y:
                    min_y = cy
                elif cy > max_y:
                    max_y = cy
                if cx > 0:
                    left = cur - 1
                    if mask[left] and not visited[left]:
                        visited[left] = 1
                        stack.append(left)
                if cx + 1 < width:
                    right = cur + 1
                    if mask[right] and not visited[right]:
                        visited[right] = 1
                        stack.append(right)
                if cy > 0:
                    up = cur - width
                    if mask[up] and not visited[up]:
                        visited[up] = 1
                        stack.append(up)
                if cy + 1 < height:
                    down = cur + width
                    if mask[down] and not visited[down]:
                        visited[down] = 1
                        stack.append(down)
            if count > best_count:
                best_count = count
                best = (min_x, min_y, max_x + 1, max_y + 1, count)
    return best


def _build_mask(small: Image.Image, shot_type: str) -> bytearray:
    width, height = small.size
    mask = bytearray(width * height)
    checker = is_tongue_hsv if shot_type == "tongue" else is_skin_hsv
    for i, (r, g, b) in enumerate(small.getdata()):
        h, s, v = rgb_to_hsv_pixel(r, g, b)
        if checker(h, s, v):
            mask[i] = 1
    return mask


def _refine_box(
    x0: int, y0: int, x1: int, y1: int, width: int, height: int, shot_type: str
) -> tuple[int, int, int, int]:
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)
    if shot_type == "tongue":
        pad_x = max(1, int(bw * 0.04))
        pad_y = max(1, int(bh * 0.04))
        x0 = max(0, x0 - pad_x)
        y0 = max(0, y0 - pad_y)
        x1 = min(width, x1 + pad_x)
        y1 = min(height, y1 + pad_y)
        return x0, y0, x1, y1
    # Face: hairline–chin, inside the ears (inset the skin blob).
    x0 += int(bw * 0.08)
    x1 -= int(bw * 0.08)
    y0 += int(bh * 0.04)
    y1 -= int(bh * 0.10)
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)
    face_h = int(bw * 1.32)
    if bh > face_h:
        y1 = y0 + face_h
    x0 = max(0, min(x0, width - 2))
    y0 = max(0, min(y0, height - 2))
    x1 = max(x0 + 2, min(x1, width))
    y1 = max(y0 + 2, min(y1, height))
    return x0, y0, x1, y1


def _median_rgb(pixels: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    if not pixels:
        return (200, 176, 160)
    rs = sorted(p[0] for p in pixels)
    gs = sorted(p[1] for p in pixels)
    bs = sorted(p[2] for p in pixels)
    mid = len(pixels) // 2
    return rs[mid], gs[mid], bs[mid]


def _encode_preview_png(image: Image.Image) -> str:
    buf = BytesIO()
    image.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def isolate_subject(image: Image.Image, shot_type: str) -> tuple[Image.Image, dict[str, Any]]:
    """HSV largest-blob crop. Face ≈ hairline–chin / inner-ear; tongue ≈ tongue body only."""
    rgb = image.convert("RGB")
    full_w, full_h = rgb.size
    max_side = 180
    scale = min(1.0, max_side / max(full_w, full_h))
    small_w = max(1, int(full_w * scale))
    small_h = max(1, int(full_h * scale))
    small = rgb.resize((small_w, small_h), Image.Resampling.BILINEAR)
    mask = _build_mask(small, shot_type)
    blob = _largest_blob_box(mask, small_w, small_h)
    min_area = small_w * small_h * (0.05 if shot_type == "tongue" else 0.08)
    if blob is None or blob[4] < min_area:
        preview = rgb.copy()
        return preview, {
            "method": "passthrough",
            "reason": "blob_too_small",
            "box": [0.0, 0.0, 1.0, 1.0],
            "preview": _encode_preview_png(preview),
        }

    sx0, sy0, sx1, sy1, _count = blob
    sx0, sy0, sx1, sy1 = _refine_box(sx0, sy0, sx1, sy1, small_w, small_h, shot_type)
    inv = 1.0 / scale if scale else 1.0
    x0 = max(0, int(sx0 * inv))
    y0 = max(0, int(sy0 * inv))
    x1 = min(full_w, int(sx1 * inv))
    y1 = min(full_h, int(sy1 * inv))
    if x1 - x0 < 8 or y1 - y0 < 8:
        preview = rgb.copy()
        return preview, {
            "method": "passthrough",
            "reason": "box_too_small",
            "box": [0.0, 0.0, 1.0, 1.0],
            "preview": _encode_preview_png(preview),
        }

    cropped = rgb.crop((x0, y0, x1, y1))
    mask_img = Image.new("L", (small_w, small_h), 0)
    mask_img.putdata([255 if v else 0 for v in mask])
    mask_full = mask_img.resize((full_w, full_h), Image.Resampling.NEAREST).crop((x0, y0, x1, y1))
    fg_pixels = [pix for pix, alpha in zip(cropped.getdata(), mask_full.getdata()) if alpha]
    fill = _median_rgb(fg_pixels)
    out_rgb = Image.composite(cropped, Image.new("RGB", cropped.size, fill), mask_full)
    rgba = Image.new("RGBA", cropped.size, (0, 0, 0, 0))
    rgba.paste(cropped.convert("RGBA"), mask=mask_full)
    return out_rgb, {
        "method": "hsv_blob",
        "shot_type": shot_type,
        "box": [
            round(x0 / full_w, 4),
            round(y0 / full_h, 4),
            round(x1 / full_w, 4),
            round(y1 / full_h, 4),
        ],
        "preview": _encode_preview_png(rgba),
    }


def _empty_region_stats() -> dict[str, float]:
    return {
        "h": 0,
        "s": 0,
        "v": 0,
        "r": 0,
        "g": 0,
        "b": 0,
        "red_ratio": 0,
        "yellow_ratio": 0,
        "green_ratio": 0,
        "purple_ratio": 0,
        "white_ratio": 0,
        "pale_ratio": 0,
        "dark_ratio": 0,
        "gray_ratio": 0,
        "L": 0,
        "a_star": 0,
        "b_star": 0,
        "L_median": 0,
        "a_median": 0,
        "b_median": 0,
        "pixel_count": 0,
    }


def _stats_from_rgb_lab(
    rgb_pixels: list[tuple[int, int, int]],
    lab_pixels: list[tuple[float, float, float]],
) -> dict[str, float]:
    if not rgb_pixels:
        return _empty_region_stats()

    hues, sats, vals = [], [], []
    red = yellow = green = purple = white = pale = dark = gray = 0
    rs = gs = bs = 0
    for r, g, b in rgb_pixels:
        h, s, v = rgb_to_hsv_pixel(r, g, b)
        hues.append(h)
        sats.append(s)
        vals.append(v)
        rs += r
        gs += g
        bs += b
        is_red = (h <= 18 or h >= 345) and s >= 0.28 and v >= 0.28
        is_yellow = 28 <= h <= 70 and s >= 0.25 and v >= 0.35
        is_green = 80 <= h <= 160 and s >= 0.18 and v >= 0.18
        is_purple = 250 <= h <= 310 and s >= 0.18
        is_white = s <= 0.18 and v >= 0.72
        is_pale = s <= 0.22 and 0.55 <= v <= 0.88
        is_dark = v <= 0.28
        is_gray = s <= 0.28 and 0.12 <= v <= 0.45
        red += int(is_red)
        yellow += int(is_yellow)
        green += int(is_green)
        purple += int(is_purple)
        white += int(is_white)
        pale += int(is_pale)
        dark += int(is_dark)
        gray += int(is_gray)

    l_vals = [item[0] for item in lab_pixels]
    a_vals = [item[1] for item in lab_pixels]
    b_vals = [item[2] for item in lab_pixels]
    n = float(len(rgb_pixels))
    return {
        "h": sum(hues) / n,
        "s": sum(sats) / n,
        "v": sum(vals) / n,
        "r": rs / n,
        "g": gs / n,
        "b": bs / n,
        "red_ratio": red / n,
        "yellow_ratio": yellow / n,
        "green_ratio": green / n,
        "purple_ratio": purple / n,
        "white_ratio": white / n,
        "pale_ratio": pale / n,
        "dark_ratio": dark / n,
        "gray_ratio": gray / n,
        "L": sum(l_vals) / n,
        "a_star": sum(a_vals) / n,
        "b_star": sum(b_vals) / n,
        "L_median": _median(l_vals),
        "a_median": _median(a_vals),
        "b_median": _median(b_vals),
        "pixel_count": float(len(rgb_pixels)),
    }


def region_stats(image: Image.Image) -> dict[str, float]:
    work = _thumbnail_rgb(image)
    rgb = list(work.getdata())
    if not rgb:
        return _empty_region_stats()
    lab = rgb_to_lab_pixels(work, max_side=max(work.size))
    return _stats_from_rgb_lab(rgb, lab)


def dominant_color_hex(image: Image.Image) -> str:
    pixels = sample_pixels(image, max_side=80)
    quantized = [((r // 16) * 16, (g // 16) * 16, (b // 16) * 16) for r, g, b in pixels]
    (r, g, b), _ = Counter(quantized).most_common(1)[0]
    return f"#{r:02x}{g:02x}{b:02x}"


def hsv_label(stats: dict[str, float]) -> str:
    if stats.get("green_ratio", 0) > 0.14:
        return "氣色偏綠（寒象傾向）"
    if stats["white_ratio"] > 0.28:
        return "苔白偏厚／氣色偏白"
    if stats["yellow_ratio"] > 0.22:
        return "面色或舌苔偏黃（萎黃傾向）"
    if stats["purple_ratio"] > 0.12:
        return "青紫傾向（瘀象）"
    if stats["red_ratio"] > 0.22:
        return "偏紅（熱象／舌質紅）"
    if stats["pale_ratio"] > 0.3:
        return "偏淡白（血虛傾向）"
    if stats["dark_ratio"] > 0.18:
        return "偏暗（寒或腎虛傾向）"
    return "顏色接近中性"


# 4 rows × 3 columns. Row 4 visual order is 10 | 12 lips (center) | 11.
# Cells 4 and 6 are the eyes. Cell 12 lips use the redder pixels only.
# Judgment (not the yellow guides): cell 5 upper half is 心. The lower half of
# today's cell 5 joins the original cell 8. That taller center-column rectangle
# splits into equal upper/lower halves, and each half into left/middle/right.
_FACE_ROW = 1.0 / 4.0
_FACE_CELL5_TOP = 1 * _FACE_ROW
_FACE_CELL5_BOTTOM = 2 * _FACE_ROW
_FACE_CELL5_MID = (_FACE_CELL5_TOP + _FACE_CELL5_BOTTOM) / 2.0
_FACE_CELL8_BOTTOM = 3 * _FACE_ROW
_FACE_CELL8_MID = (_FACE_CELL5_MID + _FACE_CELL8_BOTTOM) / 2.0
_FACE_X_LEFT = 1.0 / 3.0
_FACE_X_RIGHT = 2.0 / 3.0
_FACE_X_STRIP = (_FACE_X_RIGHT - _FACE_X_LEFT) / 3.0
_FACE_X = (
    _FACE_X_LEFT,
    _FACE_X_LEFT + _FACE_X_STRIP,
    _FACE_X_LEFT + 2.0 * _FACE_X_STRIP,
    _FACE_X_RIGHT,
)


def _face_box(left: float, top: float, right: float, bottom: float) -> dict[str, float]:
    return {"left": left, "top": top, "right": right, "bottom": bottom}


def _center_strip(index: int, top: float, bottom: float) -> dict[str, float]:
    return _face_box(_FACE_X[index], top, _FACE_X[index + 1], bottom)


FACE_CELL5_UPPER_BOX = _face_box(_FACE_X_LEFT, _FACE_CELL5_TOP, _FACE_X_RIGHT, _FACE_CELL5_MID)
FACE_CELL8_BOX = _face_box(_FACE_X_LEFT, _FACE_CELL5_MID, _FACE_X_RIGHT, _FACE_CELL8_BOTTOM)
FACE_CELL8_ZONES = [
    {"id": "gallbladder_left", "part": "upper", "side": "left", "name": "膽左", "organs": "膽", "targets": ["gallbladder"], "box": _center_strip(0, _FACE_CELL5_MID, _FACE_CELL8_MID)},
    {"id": "liver", "part": "upper", "side": "middle", "name": "肝", "organs": "肝", "targets": ["liver"], "box": _center_strip(1, _FACE_CELL5_MID, _FACE_CELL8_MID)},
    {"id": "gallbladder_right", "part": "upper", "side": "right", "name": "膽右", "organs": "膽", "targets": ["gallbladder"], "box": _center_strip(2, _FACE_CELL5_MID, _FACE_CELL8_MID)},
    {"id": "stomach_left", "part": "lower", "side": "left", "name": "胃左", "organs": "胃", "targets": ["stomach"], "box": _center_strip(0, _FACE_CELL8_MID, _FACE_CELL8_BOTTOM)},
    {"id": "spleen", "part": "lower", "side": "middle", "name": "脾", "organs": "脾", "targets": ["spleen"], "box": _center_strip(1, _FACE_CELL8_MID, _FACE_CELL8_BOTTOM)},
    {"id": "stomach_right", "part": "lower", "side": "right", "name": "胃右", "organs": "胃", "targets": ["stomach"], "box": _center_strip(2, _FACE_CELL8_MID, _FACE_CELL8_BOTTOM)},
]
FACE_CELL_LAYOUT = [
    {"id": 1, "row": 0, "col": 0, "name": "左側面", "organs": "左臉", "targets": []},
    {"id": 2, "row": 0, "col": 1, "name": "額頭", "organs": "額頭／心／咽喉／肺", "targets": ["heart", "lung"]},
    {"id": 3, "row": 0, "col": 2, "name": "右側面", "organs": "右臉", "targets": []},
    {"id": 4, "row": 1, "col": 0, "name": "左眼", "organs": "白睛／肝膽／肺", "targets": ["liver", "lung", "gallbladder"], "kind": "eye", "side": "left"},
    {"id": 5, "row": 1, "col": 1, "name": "兩眼之間上半", "organs": "心", "targets": ["heart"], "box": FACE_CELL5_UPPER_BOX},
    {"id": 6, "row": 1, "col": 2, "name": "右眼", "organs": "白睛／肝膽／肺", "targets": ["liver", "lung", "gallbladder"], "kind": "eye", "side": "right"},
    {"id": 7, "row": 2, "col": 0, "name": "左頰", "organs": "顴／小腸／大腸", "targets": ["small_intestine", "large_intestine"], "kind": "cheek"},
    {"id": 8, "row": 2, "col": 1, "name": "含第5格下半", "organs": "肝／膽／脾／胃", "targets": ["liver", "gallbladder", "spleen", "stomach"], "kind": "nose", "box": FACE_CELL8_BOX},
    {"id": 9, "row": 2, "col": 2, "name": "右頰", "organs": "顴／小腸／大腸", "targets": ["small_intestine", "large_intestine"], "kind": "cheek"},
    {"id": 10, "row": 3, "col": 0, "name": "左下頜", "organs": "腎", "targets": ["kidney"]},
    {"id": 12, "row": 3, "col": 1, "name": "唇", "organs": "脾", "targets": ["spleen"], "kind": "lip"},
    {"id": 11, "row": 3, "col": 2, "name": "右下頜", "organs": "腎", "targets": ["kidney"]},
]
COMPLEXION_CELL_IDS = (1, 2, 3, 5, 7, 8, 9, 10, 11)
# Personal Lab baseline if no stored history: cells 1,2,3,5,7,8,9,10,12 (user spec; 11 is 下頜脾腎陽虛 probe, 4/6 eyes/side skipped).
FACE_LAB_BASELINE_IDS = (1, 2, 3, 5, 7, 8, 9, 10, 12)
COMPLEXION_EXCLUDED_IDS = (4, 6)
FACE_CELL_MAPPING = {
    "forehead_heart_fire": {"cell": 2, "name": "額頭", "note": "使用者「區塊3額頭心火」：本格以 cell 2 為額頭；cell 3 是右側面，不當作額頭"},
    "forehead_user_alt_block": 3,
    "cell5_upper_heart": {"cell": 5, "name": "兩眼之間上半", "organs": "心", "box": FACE_CELL5_UPPER_BOX, "note": "第5格上一半另判心；額頭第2格心火仍保留"},
    "cell8_enlarged": {"cell": 8, "name": "第8格", "box": FACE_CELL8_BOX, "note": "第5格下半加原本第8格，中欄不變"},
    "liver_upper_middle": next(zone for zone in FACE_CELL8_ZONES if zone["id"] == "liver"),
    "gallbladder_upper_sides": [zone for zone in FACE_CELL8_ZONES if zone["id"].startswith("gallbladder_")],
    "spleen_lower_middle": next(zone for zone in FACE_CELL8_ZONES if zone["id"] == "spleen"),
    "stomach_lower_sides": [zone for zone in FACE_CELL8_ZONES if zone["id"].startswith("stomach_")],
    "nose_tip_stomach_fire": {"cell": 8, "part": "lower", "sides": ["left", "right"], "name": "胃", "note": "第8格下半左右，不是兩頰"},
    "nose_wing_damp": {"cell": 8, "part": "lower", "side": "middle", "name": "脾", "note": "第8格下半中間"},
    "cheek_yin_vacuity": {"cells": [7, 9], "name": "兩頰"},
    "chin_yang_vacuity": {"cells": [10, 11], "name": "下頜"},
    "lips_cold_stasis": {"cell": 12, "name": "唇"},
    "left_eye": {"cell": 4, "name": "左眼"},
    "right_eye": {"cell": 6, "name": "右眼", "note": "第4、6格仍為眼；第5格上一半為心，肝在第8格上半中間"},
}
EYE_SUBREGION_MAP = {
    "sclera": {"name": "白睛", "organs": "肺／肝膽", "box": {"left": 0.16, "top": 0.34, "right": 0.84, "bottom": 0.68}},
    "outer_canthus": {"name": "外眥／白睛外環", "organs": "心", "left_eye_box": {"left": 0.0, "top": 0.28, "right": 0.28, "bottom": 0.72}, "right_eye_box": {"left": 0.72, "top": 0.28, "right": 1.0, "bottom": 0.72}},
    "inner_canthus": {"name": "內眥", "organs": "心", "left_eye_box": {"left": 0.72, "top": 0.28, "right": 1.0, "bottom": 0.72}, "right_eye_box": {"left": 0.0, "top": 0.28, "right": 0.28, "bottom": 0.72}},
    "upper_lid": {"name": "上瞼／眶緣", "organs": "脾胃", "box": {"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 0.26}},
    "lower_lid": {"name": "下瞼／眶緣", "organs": "脾胃", "box": {"left": 0.0, "top": 0.74, "right": 1.0, "bottom": 1.0}},
    "inner_lid_proxy": {"name": "瞼內（下瞼內1/3代理）", "organs": "脾", "left_eye_box": {"left": 0.62, "top": 0.74, "right": 1.0, "bottom": 1.0}, "right_eye_box": {"left": 0.0, "top": 0.74, "right": 0.38, "bottom": 1.0}},
}
# Signed Δ vs Base_Lab / tissue normal (wired into classify_face_lab live path).
FACE_LAB_THRESHOLDS = {
    "shi_re_dL": -8.0,
    # Widened: mild cheek/lip redness must not mint 實熱 for near-healthy adults.
    "shi_re_da": 7.5,
    "xu_re_dL_min": -1.0,
    "xu_re_da_min": 5.5,
    "xu_re_da_max": 9.0,
    "shi_han_dL": -10.0,
    "shi_han_db": -6.0,
    "shi_han_da": -6.0,
    "xu_han_dL": 5.0,
    "xu_han_da": -5.5,
    "xu_han_db": -3.0,
    "path_db": -6.0,
    "path_L_max": 62.0,
    "thresh_a_heat_adj": 0.0,
    "damp_dL": -2.5,
    "damp_db": 8.0,
    "damp_dS": -0.04,
    "damp_uneven": 6.0,
    "sclera_heat_da": 7.5,
    "sclera_red_s": 0.32,
    "bloodshot_min": 0.025,
    "bloodshot_max": 0.42,
    "sclera_damp_db": 5.0,
    "sclera_damp_dL": -2.5,
    "sclera_vacuity_dL": 8.0,
    "sclera_a_abs": 4.0,
    "sclera_b_abs": 5.0,
    "canthus_heat_da": 7.0,
    "canthus_heat_s": 0.35,
    "canthus_vacuity_da": -4.0,
    "canthus_vacuity_dL": 4.0,
    "canthus_a_low": 8.0,
    "lid_damp_db": 5.0,
    "lid_damp_dL": -2.5,
    "inner_lid_dL": 6.0,
    "inner_lid_da": -4.0,
    "inner_lid_a_low": 8.0,
    "eye_min_pixels": 8,
}
TEACHING_NOTE = "教學示範，非中醫診斷"
DAMP_OVERLAY = "mositure.png"
# Camera-gamut face normal (locked 2026-12-09). Offline ~80 faces: cold≈17% heat≈15%.
FACE_NORMAL_LAB = {
    "L": 70.0,
    "a_star": 7.5,
    "b_star": -8.0,
    "hex": "#C4A8B0",
    "look": "相機色域中性膚色（經驗中心）",
}
FACE_COLOR_CLASSES = (
    {
        "id": "normal",
        "label": "正常",
        "bias": "接近基本色",
        "api_pattern": "健康",
        "look": "相機色域中性膚色",
        "hex": "#C4A8B0",
        "centroid": {"L": 70.0, "a_star": 7.5, "b_star": -8.0},
        "delta_e_typical": (0.0, 8.0),
        "overlay": None,
        "patterns": (),
        "damp_family": None,
    },
    {
        "id": "damp_heat",
        "label": "濕熱",
        "bias": "濕熱",
        "api_pattern": "濕熱證",
        "look": "黃而鮮明如橘，油垢毛孔粗",
        "hex": "#C9A878",
        "centroid": {"L": 63.0, "a_star": 13.0, "b_star": 2.0},
        "delta_e_typical": (10.0, 16.0),
        "overlay": DAMP_OVERLAY,
        "patterns": (("實證", 1.5), ("熱證", 1.2)),
        "damp_family": "濕熱",
    },
    {
        "id": "phlegm_damp",
        "label": "寒濕",
        "bias": "寒濕",
        "api_pattern": "寒濕證",
        "look": "黃而晦暗或晄白虛浮",
        "hex": "#B0A090",
        "centroid": {"L": 64.0, "a_star": 6.0, "b_star": 1.0},
        "delta_e_typical": (9.0, 15.0),
        "overlay": DAMP_OVERLAY,
        "patterns": (("實證", 1.4), ("寒證", 1.2)),
        "damp_family": "寒濕",
    },
    {
        "id": "excess_heat",
        "label": "實熱",
        "bias": "實熱",
        "api_pattern": "實證熱證",
        "look": "全臉充血純紅熱",
        "hex": "#C87870",
        "centroid": {"L": 62.0, "a_star": 16.5, "b_star": -5.0},
        "delta_e_typical": (8.0, 15.0),
        "overlay": "strong-hot.png",
        "patterns": (("實證", 1.6), ("熱證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "vacuity_heat",
        "label": "虛熱",
        "bias": "虛熱",
        "api_pattern": "虛證熱證",
        "look": "底色白兩顴潮紅",
        "hex": "#D0A8B0",
        "centroid": {"L": 71.0, "a_star": 13.5, "b_star": -9.0},
        "delta_e_typical": (4.0, 8.0),
        "overlay": "weak-hot.png",
        "patterns": (("虛證", 1.6), ("熱證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "excess_cold",
        "label": "實寒",
        "bias": "實寒",
        "api_pattern": "實證寒證",
        "look": "青紫缺氧",
        "hex": "#8E8898",
        "centroid": {"L": 56.0, "a_star": 2.0, "b_star": -15.0},
        "delta_e_typical": (12.0, 20.0),
        "overlay": "strong-cold.png",
        "patterns": (("實證", 1.6), ("寒證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "vacuity_cold",
        "label": "虛寒",
        "bias": "虛寒",
        "api_pattern": "虛證寒證",
        "look": "死白無華",
        "hex": "#D8C8D0",
        "centroid": {"L": 78.0, "a_star": 2.5, "b_star": -11.0},
        "delta_e_typical": (10.0, 16.0),
        "overlay": "weak-cold.png",
        "patterns": (("虛證", 1.6), ("寒證", 1.8)),
        "damp_family": None,
    },
)
# Cell 12 lips — independent gamut (do not use FACE_NORMAL_LAB).
LIP_NORMAL_LAB = {
    "L": 55.0,
    "a_star": 18.0,
    "b_star": -3.0,
    "hex": "#B06878",
    "look": "唇部中性紅潤",
}
LIP_COLOR_CLASSES = (
    {
        "id": "lip_normal",
        "label": "唇正常",
        "bias": "接近基本色",
        "api_pattern": "健康",
        "look": "唇部中性紅潤",
        "hex": "#B06878",
        "centroid": {"L": 55.0, "a_star": 18.0, "b_star": -3.0},
        "delta_e_typical": (0.0, 6.5),
        "overlay": None,
        "patterns": (),
        "damp_family": None,
    },
    {
        "id": "lip_excess_heat",
        "label": "唇實熱",
        "bias": "實熱",
        "api_pattern": "實證熱證",
        "look": "唇紅絳",
        "hex": "#A04858",
        "centroid": {"L": 46.0, "a_star": 26.5, "b_star": -1.0},
        "delta_e_typical": (8.0, 15.0),
        "overlay": "strong-hot.png",
        "patterns": (("實證", 1.6), ("熱證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "lip_vacuity_heat",
        "label": "唇虛熱",
        "bias": "虛熱",
        "api_pattern": "虛證熱證",
        "look": "唇偏紅而干",
        "hex": "#C07080",
        "centroid": {"L": 56.0, "a_star": 24.5, "b_star": -4.0},
        "delta_e_typical": (4.0, 8.0),
        "overlay": "weak-hot.png",
        "patterns": (("虛證", 1.6), ("熱證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "lip_vacuity_cold",
        "label": "唇虛寒",
        "bias": "虛寒",
        "api_pattern": "虛證寒證",
        "look": "唇淡白",
        "hex": "#C898A0",
        "centroid": {"L": 63.0, "a_star": 10.5, "b_star": -5.0},
        "delta_e_typical": (10.0, 16.0),
        "overlay": "weak-cold.png",
        "patterns": (("虛證", 1.6), ("寒證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "lip_excess_cold",
        "label": "唇實寒",
        "bias": "實寒",
        "api_pattern": "實證寒證",
        "look": "唇青紫",
        "hex": "#886878",
        "centroid": {"L": 45.0, "a_star": 11.0, "b_star": -10.0},
        "delta_e_typical": (12.0, 20.0),
        "overlay": "strong-cold.png",
        "patterns": (("實證", 1.6), ("寒證", 1.8)),
        "damp_family": None,
    },
)
# Cells 4/6 sclera — bright pixels L*≥55 only.
SCLERA_NORMAL_LAB = {
    "L": 82.0,
    "a_star": 1.5,
    "b_star": -4.0,
    "hex": "#E8E4E8",
    "look": "白睛中性",
}
SCLERA_COLOR_CLASSES = (
    {
        "id": "sclera_normal",
        "label": "白睛正常",
        "bias": "接近基本色",
        "api_pattern": "健康",
        "look": "白睛中性",
        "hex": "#E8E4E8",
        "centroid": {"L": 82.0, "a_star": 1.5, "b_star": -4.0},
        "delta_e_typical": (0.0, 6.5),
        "overlay": None,
        "patterns": (),
        "damp_family": None,
    },
    {
        "id": "sclera_heat",
        "label": "白睛實熱",
        "bias": "實熱",
        "api_pattern": "實證熱證",
        "look": "白睛血絲偏紅",
        "hex": "#E0C8C8",
        "centroid": {"L": 76.0, "a_star": 9.5, "b_star": -2.0},
        "delta_e_typical": (8.0, 15.0),
        "overlay": "strong-hot.png",
        "patterns": (("實證", 1.6), ("熱證", 1.8)),
        "damp_family": None,
    },
    {
        "id": "sclera_damp_heat",
        "label": "白睛濕熱",
        "bias": "濕熱",
        "api_pattern": "濕熱證",
        "look": "白睛晦黃",
        "hex": "#E0D8B8",
        "centroid": {"L": 78.0, "a_star": 3.0, "b_star": 8.0},
        "delta_e_typical": (8.0, 14.0),
        "overlay": DAMP_OVERLAY,
        "patterns": (("實證", 1.5), ("熱證", 1.2)),
        "damp_family": "濕熱",
    },
    {
        "id": "sclera_vacuity_cold",
        "label": "白睛虛寒",
        "bias": "虛寒",
        "api_pattern": "虛證寒證",
        "look": "白睛淡青白",
        "hex": "#F0ECF0",
        "centroid": {"L": 85.0, "a_star": -0.5, "b_star": -6.0},
        "delta_e_typical": (10.0, 16.0),
        "overlay": "weak-cold.png",
        "patterns": (("虛證", 1.6), ("寒證", 1.6)),
        "damp_family": None,
    },
)
TONGUE_BODY_NORMAL = {"L": 53.0, "a_star": 23.0, "b_star": 12.0, "hex": "#C86868", "look": "淡紅舌，紅潤適中"}
TONGUE_COAT_NORMAL = {"L": 70.0, "a_star": 4.0, "b_star": 8.0, "hex": "#D2C8C2", "look": "薄白苔，半透明白"}
TONGUE_MIRROR_COAT_MAX = 0.20
TONGUE_COATING_RATIO_DEF = "coating_ratio = coat_pixels / (body_pixels + coat_pixels)；舌面有苔比例，不含裁切空白"
TONGUE_CLASS_META = {
    "正常": {
        "bias": "接近正常",
        "api_pattern": "健康",
        "overlay": None,
        "patterns": (),
        "targets": (),
    },
    "實熱": {
        "bias": "實熱",
        "api_pattern": "實證熱證",
        "overlay": "strong-hot.png",
        "patterns": (("實證", 1.6), ("熱證", 1.8)),
        "targets": ("stomach", "large_intestine", "heart"),
    },
    "虛熱": {
        "bias": "虛熱",
        "api_pattern": "虛證熱證",
        "overlay": "weak-hot.png",
        "patterns": (("虛證", 1.6), ("熱證", 1.8)),
        "targets": ("heart", "kidney", "stomach"),
    },
    "實寒": {
        "bias": "實寒",
        "api_pattern": "實證寒證",
        "overlay": "strong-cold.png",
        "patterns": (("實證", 1.6), ("寒證", 1.8)),
        "targets": ("heart", "kidney", "stomach"),
    },
    "虛寒": {
        "bias": "虛寒",
        "api_pattern": "虛證寒證",
        "overlay": "weak-cold.png",
        "patterns": (("虛證", 1.6), ("寒證", 1.8)),
        "targets": ("spleen", "kidney"),
    },
    "濕症": {
        "bias": "濕症",
        "api_pattern": "濕氣較重",
        "overlay": DAMP_OVERLAY,
        "patterns": (("實證", 1.5),),
        "targets": ("stomach",),
    },
}
# Shared face and lip color table.
SYNDROME_RANGES = (
    {
        "meaning": "實熱",
        "look": "鮮紅、深紅、乾焦",
        "r": (160, 220),
        "g": (20, 50),
        "b": (20, 50),
        "example": "#B82323",
        "overlay": "strong-hot.png",
        "targets": ["large_intestine", "stomach"],
        "patterns": (("實證", 1.6), ("熱證", 1.8)),
    },
    {
        "meaning": "實寒",
        "look": "青紫、暗黑、滯暗",
        "r": (80, 130),
        "g": (40, 80),
        "b": (70, 110),
        "example": "#6A425A",
        "overlay": "strong-cold.png",
        "targets": ["heart", "lung"],
        "patterns": (("實證", 1.6), ("寒證", 1.8)),
    },
    {
        "meaning": "虛熱",
        "look": "嫩紅、顴紅唇赤、少津",
        "r": (220, 255),
        "g": (90, 140),
        "b": (110, 150),
        "example": "#E87D8E",
        "overlay": "weak-hot.png",
        "targets": ["spleen"],
        "patterns": (("虛證", 1.6), ("熱證", 1.8)),
    },
    {
        "meaning": "虛寒",
        "look": "淡白、無血色、多液",
        "r": (210, 240),
        "g": (170, 200),
        "b": (170, 200),
        "example": "#E3B5B5",
        "overlay": "weak-cold.png",
        "targets": ["spleen"],
        "patterns": (("虛證", 1.6), ("寒證", 1.8)),
    },
)


def hex_from_stats(stats: dict[str, float]) -> str:
    r = max(0, min(255, int(round(stats.get("r", 0)))))
    g = max(0, min(255, int(round(stats.get("g", 0)))))
    b = max(0, min(255, int(round(stats.get("b", 0)))))
    return f"#{r:02x}{g:02x}{b:02x}"


def compact_hsv(stats: dict[str, float]) -> dict[str, float]:
    return {
        "hue": round(stats["h"], 1),
        "saturation": round(stats["s"], 3),
        "value": round(stats["v"], 3),
        "red_ratio": round(stats.get("red_ratio", 0), 3),
        "yellow_ratio": round(stats.get("yellow_ratio", 0), 3),
        "green_ratio": round(stats.get("green_ratio", 0), 3),
        "white_ratio": round(stats.get("white_ratio", 0), 3),
        "pale_ratio": round(stats.get("pale_ratio", 0), 3),
        "dark_ratio": round(stats.get("dark_ratio", 0), 3),
        "gray_ratio": round(stats.get("gray_ratio", 0), 3),
        "purple_ratio": round(stats.get("purple_ratio", 0), 3),
        "r": round(stats.get("r", 0), 1),
        "g": round(stats.get("g", 0), 1),
        "b": round(stats.get("b", 0), 1),
    }


def compact_lab(stats: dict[str, float]) -> dict[str, float]:
    return {
        "L": round(stats.get("L", 0), 1),
        "a": round(stats.get("a_star", 0), 1),
        "b": round(stats.get("b_star", 0), 1),
        "L_median": round(stats.get("L_median", stats.get("L", 0)), 1),
        "a_median": round(stats.get("a_median", stats.get("a_star", 0)), 1),
        "b_median": round(stats.get("b_median", stats.get("b_star", 0)), 1),
    }


def format_lab(stats: dict[str, float]) -> str:
    lab = compact_lab(stats)
    return f"L{lab['L']:.0f} a{lab['a']:+.0f} b{lab['b']:+.0f}"


def average_stats(items: list[dict[str, float]]) -> dict[str, float]:
    if not items:
        return region_stats(Image.new("RGB", (1, 1), (200, 180, 170)))
    keys = (
        "h",
        "s",
        "v",
        "r",
        "g",
        "b",
        "red_ratio",
        "yellow_ratio",
        "green_ratio",
        "purple_ratio",
        "white_ratio",
        "pale_ratio",
        "dark_ratio",
        "gray_ratio",
        "L",
        "a_star",
        "b_star",
        "L_median",
        "a_median",
        "b_median",
        "pixel_count",
    )
    n = float(len(items))
    return {key: sum(item.get(key, 0) for item in items) / n for key in keys}


# Face color photo vs the yellow guides. One cell is 1/4 of the analysis frame.
# Web captureFaceFrame and Android FaceFrame.cropVisibleZoom already move the
# face up by 1/4 of a cell and scale it to 0.9 before upload. crop_cell splits
# that image; do not shift or scale it again.
FACE_COLOR_SHIFT_CELLS = 0.25
FACE_COLOR_SCALE = 0.9


def face_cell_box(spec: dict[str, Any]) -> dict[str, float]:
    """Judgment rectangle. Cells 5 and 8 carry their own boxes; the other cells stay on the 4×3 grid."""
    custom = spec.get("box")
    if custom:
        return dict(custom)
    row, col = spec["row"], spec["col"]
    return _face_box(col / 3.0, row / 4.0, (col + 1) / 3.0, (row + 1) / 4.0)


def crop_cell(image: Image.Image, row: int, col: int, half: str | None = None) -> Image.Image:
    """One cell of the 4×3 face grid. Rows are equal quarters of the uploaded face photo.

    That photo already has the face 1/4 cell higher than the yellow guides, at 0.9×.
    Cells 5 and 8 judgment crops use face_cell_box / FACE_CELL8_ZONES instead of this grid.
    """
    left, right = col / 3.0, (col + 1) / 3.0
    top, bottom = row / 4.0, (row + 1) / 4.0
    if half == "upper":
        bottom = (row + 0.5) / 4.0
    elif half == "lower":
        top = (row + 0.5) / 4.0
    return crop_box(image, left, top, right, bottom)


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _color_scores(cell: dict[str, float], base: dict[str, float]) -> dict[str, float]:
    dr = cell["r"] - base["r"]
    dg = cell["g"] - base["g"]
    db = cell["b"] - base["b"]
    return {
        "red": dr - max(dg, db),
        "yellow": min(dr, dg) - db,
        "black": -((dr + dg + db) / 3.0),
        "white": (dr + dg + db) / 3.0,
    }


def compare_to_base(cell: dict[str, float], base: dict[str, float], kind: str) -> dict[str, Any]:
    """Difference from the baseline complexion. Eyes only flag red or yellow."""
    scores = _color_scores(cell, base)
    if kind == "eye":
        if scores["red"] >= 12 and scores["red"] >= scores["yellow"]:
            return {
                "bias": "較紅",
                "meaning": "肝實熱",
                "overlay": "strong-hot.png",
                "patterns": (("實證", 1.6), ("熱證", 1.8)),
                "score": scores["red"],
            }
        if scores["yellow"] >= 12:
            return {
                "bias": "較黃",
                "meaning": "濕氣較重",
                "overlay": DAMP_OVERLAY,
                "patterns": (("實證", 1.4),),
                "score": scores["yellow"],
            }
        return {
            "bias": "白／黑",
            "meaning": "眼色以白與黑為主",
            "overlay": None,
            "patterns": (),
            "score": 0.0,
        }

    choices = (
        ("較紅", "實熱", "strong-hot.png", (("實證", 1.6), ("熱證", 1.8)), scores["red"]),
        ("較黃", "濕氣較重", DAMP_OVERLAY, (("實證", 1.4),), scores["yellow"]),
        ("較黑", "實寒", "strong-cold.png", (("實證", 1.6), ("寒證", 1.8)), scores["black"]),
        ("較白", "虛寒", "weak-cold.png", (("虛證", 1.6), ("寒證", 1.8)), scores["white"]),
    )
    bias, meaning, overlay, patterns, score = max(choices, key=lambda item: item[4])
    if score < 12:
        return {
            "bias": "接近基本色",
            "meaning": "未見明顯色差",
            "overlay": None,
            "patterns": (),
            "score": score,
        }
    return {"bias": bias, "meaning": meaning, "overlay": overlay, "patterns": patterns, "score": score}


def reddish_lip_rgb(image: Image.Image) -> tuple[tuple[int, int, int], dict[str, float]]:
    """Cell 12's redder pixels are the lips; fall back to the whole cell."""
    work = image.convert("RGB")
    rgb_pixels = list(work.getdata())
    lab_pixels = rgb_to_lab_pixels(work, max_side=max(work.size) or 1)
    picked_rgb: list[tuple[int, int, int]] = []
    picked_lab: list[tuple[float, float, float]] = []
    for pix, lab in zip(rgb_pixels, lab_pixels):
        if pix[0] >= 90 and pix[0] >= pix[1] + 12 and pix[0] >= pix[2] + 12:
            picked_rgb.append(pix)
            picked_lab.append(lab)
    if len(picked_rgb) < 12:
        stats = region_stats(image)
        return (int(stats["r"]), int(stats["g"]), int(stats["b"])), stats
    stats = _stats_from_rgb_lab(picked_rgb, picked_lab)
    return (int(round(stats["r"])), int(round(stats["g"])), int(round(stats["b"]))), stats


def _range_gap(value: int, low: int, high: int) -> int:
    if value < low:
        return low - value
    if value > high:
        return value - high
    return 0


def match_lip_color(rgb: tuple[int, int, int], slack: int = 24) -> dict[str, Any]:
    """Match lip RGB to the 實熱／實寒／虛熱／虛寒 ranges. Inside a range wins."""
    inside = []
    nearest = None
    nearest_gap = 10**9
    for spec in SYNDROME_RANGES:
        gap = (
            _range_gap(rgb[0], *spec["r"])
            + _range_gap(rgb[1], *spec["g"])
            + _range_gap(rgb[2], *spec["b"])
        )
        example = _hex_to_rgb(spec["example"])
        dist = sum((channel - ref) ** 2 for channel, ref in zip(rgb, example)) ** 0.5
        if gap == 0:
            inside.append((dist, spec))
        if gap < nearest_gap or (gap == nearest_gap and nearest and dist < nearest[0]):
            nearest_gap = gap
            nearest = (dist, spec)
    if inside:
        _dist, spec = min(inside, key=lambda item: item[0])
        matched = True
        gap = 0
    else:
        _dist, spec = nearest
        matched = nearest_gap <= slack
        gap = nearest_gap
    if not matched:
        return {
            "bias": "未入色域",
            "meaning": "未落入實熱、實寒、虛熱、虛寒色域",
            "overlay": None,
            "patterns": (),
            "targets": [],
            "score": 0.0,
            "reference": spec["example"],
            "distance": gap,
            "look": spec["look"],
        }
    return {
        "bias": spec["meaning"],
        "meaning": f"{spec['meaning']}（{spec['look']}）",
        "overlay": spec["overlay"],
        "patterns": spec["patterns"],
        "targets": spec["targets"],
        "score": max(1.0, 80.0 - gap),
        "reference": spec["example"],
        "distance": gap,
        "look": spec["look"],
    }


def rgb_to_ycrcb(r: float, g: float, b: float) -> tuple[float, float, float]:
    """BT.601 YCbCr. Y carries skin depth; Cr/Cb stay comparable across skin tones."""
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    return y, cb, cr


def _chroma(cr: float, cb: float) -> float:
    return ((cr - 128) ** 2 + (cb - 128) ** 2) ** 0.5


def _ycrcb_reading(
    bias: str,
    meaning: str,
    overlay: str | None,
    patterns: tuple[tuple[str, float], ...],
    score: float,
    cr: float,
    cb: float,
    d_cr: float,
    d_cb: float,
    targets: list[str] | None = None,
) -> dict[str, Any]:
    reading = {
        "bias": bias,
        "meaning": meaning,
        "overlay": overlay,
        "patterns": patterns,
        "score": score,
        "reference": None,
        "source": "YCrCb",
        "cr": round(cr, 1),
        "cb": round(cb, 1),
        "d_cr": round(d_cr, 1),
        "d_cb": round(d_cb, 1),
    }
    if targets is not None:
        reading["targets"] = targets
    return reading


def classify_face_color(stats: dict[str, float], base: dict[str, float], kind: str) -> dict[str, Any]:
    """Cross-race face reading: compare Cr/Cb with this face's own baseline."""
    y, cb, cr = rgb_to_ycrcb(stats["r"], stats["g"], stats["b"])
    _by, base_cb, base_cr = rgb_to_ycrcb(base["r"], base["g"], base["b"])
    d_cr = cr - base_cr
    d_cb = cb - base_cb
    chroma = _chroma(cr, cb)
    base_chroma = _chroma(base_cr, base_cb)
    yellow = _color_scores(stats, base)["yellow"]

    heat = d_cr >= 12 and d_cb <= -6
    cold = d_cb >= 8 and d_cr <= 3
    empty = chroma <= 14 or (base_chroma >= 18 and chroma <= base_chroma - 12 and d_cr < 0 and d_cb > -4)
    # 虛熱 is a zygomatic spike against the rest of this face, even when the spike is strong.
    # 實熱 is a whole-face Cr surge, caught by the baseline when every cell moves together.
    cheek_heat = kind == "cheek" and d_cr >= 6 and d_cb < 4

    if kind == "eye":
        if heat or (d_cr >= 12 and d_cr >= d_cb):
            return _ycrcb_reading("實熱", "肝實熱", "strong-hot.png", (("實證", 1.6), ("熱證", 1.8)), d_cr, cr, cb, d_cr, d_cb)
        if cheek_heat or (6 <= d_cr < 12 and d_cb > -6):
            return _ycrcb_reading("虛熱", "肝虛熱", "weak-hot.png", (("虛證", 1.6), ("熱證", 1.8)), d_cr, cr, cb, d_cr, d_cb)
        if yellow >= 12:
            return _ycrcb_reading("較黃", "濕氣較重", DAMP_OVERLAY, (("實證", 1.4),), yellow, cr, cb, d_cr, d_cb)
        return _ycrcb_reading("白／黑", "眼色以白與黑為主", None, (), 0.0, cr, cb, d_cr, d_cb)

    if heat:
        meaning = "實熱"
        targets = None
        if kind == "lip":
            meaning = "腸胃實熱"
            targets = ["large_intestine", "stomach"]
        return _ycrcb_reading("實熱", meaning, "strong-hot.png", (("實證", 1.6), ("熱證", 1.8)), d_cr - d_cb, cr, cb, d_cr, d_cb, targets)
    if cold:
        meaning = "實寒"
        targets = ["heart", "lung"] if kind == "lip" else None
        return _ycrcb_reading("實寒", meaning, "strong-cold.png", (("實證", 1.6), ("寒證", 1.8)), d_cb - d_cr, cr, cb, d_cr, d_cb, targets)
    if empty:
        meaning = "虛寒（血色不足）"
        targets = ["spleen"] if kind == "lip" else None
        return _ycrcb_reading("虛寒", meaning, "weak-cold.png", (("虛證", 1.6), ("寒證", 1.8)), base_chroma - chroma, cr, cb, d_cr, d_cb, targets)
    if cheek_heat or (kind == "lip" and 6 <= d_cr < 12 and d_cb > -6):
        meaning = "虛熱（顴部）" if kind == "cheek" else "虛熱"
        targets = ["spleen"] if kind == "lip" else None
        return _ycrcb_reading("虛熱", meaning, "weak-hot.png", (("虛證", 1.6), ("熱證", 1.8)), d_cr, cr, cb, d_cr, d_cb, targets)
    if yellow >= 14:
        return _ycrcb_reading("較黃", "濕氣較重", DAMP_OVERLAY, (("實證", 1.4),), yellow, cr, cb, d_cr, d_cb)
    return _ycrcb_reading("接近基本色", "未見明顯偏色", None, (), 0.0, cr, cb, d_cr, d_cb)


def baseline_ycrcb_pattern(base: dict[str, float]) -> dict[str, Any] | None:
    """Whole-face pattern from the baseline itself, so a uniformly flushed face still counts."""
    _y, cb, cr = rgb_to_ycrcb(base["r"], base["g"], base["b"])
    chroma = _chroma(cr, cb)
    if cr >= 165 and cb <= 112:
        return _ycrcb_reading(
            "實熱",
            "全臉實熱（Cr 異常高、Cb 低，不論膚色深淺）",
            "strong-hot.png",
            (("實證", 1.8), ("熱證", 2.0)),
            cr - cb,
            cr,
            cb,
            0.0,
            0.0,
            ["large_intestine", "spleen"],
        )
    if cb >= YCRCB_SHI_HAN_CB_MIN and cr <= YCRCB_SHI_HAN_CR_MAX:
        return _ycrcb_reading(
            "實寒",
            "全臉實寒（Cb 明顯上升且 Cr 被抑制，面色青紫或暗沉）",
            "strong-cold.png",
            (("實證", 1.8), ("寒證", 2.0)),
            cb - cr,
            cr,
            cb,
            0.0,
            0.0,
            ["heart", "lung"],
        )
    if chroma <= 14:
        return _ycrcb_reading(
            "虛寒",
            "全臉虛寒（Cr 與 Cb 同時接近中性，血色不足）",
            "weak-cold.png",
            (("虛證", 1.8), ("寒證", 2.0)),
            14 - chroma,
            cr,
            cb,
            0.0,
            0.0,
            ["lung", "spleen"],
        )
    return None


def _std(values: list[float]) -> float:
    if not values:
        return 0.0
    mean = sum(values) / len(values)
    return (sum((value - mean) ** 2 for value in values) / len(values)) ** 0.5


def lab_uneven_score(image: Image.Image) -> float:
    width, height = image.size
    if width < 4 or height < 4:
        return 0.0
    parts = []
    for row in range(2):
        for col in range(2):
            crop = image.crop(
                (
                    int(col * width / 2),
                    int(row * height / 2),
                    int((col + 1) * width / 2),
                    int((row + 1) * height / 2),
                )
            )
            parts.append(region_stats(crop))
    return _std([p["L"] for p in parts]) + _std([p["b_star"] for p in parts]) + 40.0 * _std([p["s"] for p in parts])


def stats_from_personal_lab(personal: dict[str, Any]) -> dict[str, float]:
    stats = _empty_region_stats()
    stats["L"] = float(personal.get("L") or 0)
    stats["a_star"] = float(personal.get("a") if personal.get("a") is not None else personal.get("a_star") or 0)
    stats["b_star"] = float(personal.get("b") if personal.get("b") is not None else personal.get("b_star") or 0)
    sat = personal.get("S")
    if sat is None:
        sat = personal.get("s") or 0.0
    stats["s"] = float(sat)
    stats["L_median"] = stats["L"]
    stats["a_median"] = stats["a_star"]
    stats["b_median"] = stats["b_star"]
    return stats


def _lab_delta(cell: dict[str, float], base: dict[str, float]) -> dict[str, float]:
    return {
        "dL": cell.get("L", 0) - base.get("L", 0),
        "da": cell.get("a_star", 0) - base.get("a_star", 0),
        "db": cell.get("b_star", 0) - base.get("b_star", 0),
        "dS": cell.get("s", 0) - base.get("s", 0),
    }


def compute_intra_base_lab(stats_by_id: dict[int, dict[str, float]]) -> tuple[dict[str, float], str]:
    """Phase-2 Base_Lab: 0.70 forehead (cell 2) + 0.15 each zygoma (7/9).

    If |ΔL*| forehead vs zygoma median > BASE_LAB_UNEVEN_DL → forehead-only.
    High-a* zygoma spikes are dropped before mixing so 陰虛潮紅 does not pull Base hot.
    """
    forehead = stats_by_id.get(2)
    zygomas = [stats_by_id[i] for i in (7, 9) if i in stats_by_id]
    if forehead is None and not zygomas:
        fallback = average_stats([stats_by_id[i] for i in FACE_LAB_BASELINE_IDS if i in stats_by_id])
        return fallback, "intra_face_mean_fallback"
    if forehead is None:
        return average_stats(zygomas), "zygoma_only"
    if not zygomas:
        return dict(forehead), "forehead_only"

    def _drop_flush(items: list[dict[str, float]]) -> list[dict[str, float]]:
        if len(items) < 2:
            return items
        a_vals = sorted(float(s.get("a_star") or 0) for s in items)
        med = a_vals[len(a_vals) // 2]
        kept = [s for s in items if float(s.get("a_star") or 0) <= med + 4.0]
        return kept or items

    zygomas = _drop_flush(zygomas)
    zygoma_mean = average_stats(zygomas)
    f_l = float(forehead.get("L") or 0)
    z_l = float(zygoma_mean.get("L") or 0)
    if abs(f_l - z_l) > BASE_LAB_UNEVEN_DL:
        return dict(forehead), "forehead_only_fallback"

    keys = set(forehead) | set(zygoma_mean)
    mixed: dict[str, float] = {}
    w_f = BASE_LAB_FOREHEAD_WEIGHT
    w_z = BASE_LAB_ZYGOMA_WEIGHT * 2.0  # two cheeks already averaged
    w_sum = w_f + w_z
    for key in keys:
        try:
            fv = float(forehead.get(key) or 0)
            zv = float(zygoma_mean.get(key) or 0)
        except (TypeError, ValueError):
            continue
        mixed[key] = (w_f * fv + w_z * zv) / w_sum
    return mixed, "forehead_0.7_zygoma_0.15x2"


def is_physical_shadow(
    stats: dict[str, float],
    base: dict[str, float],
    cell_id: int | None = None,
) -> bool:
    """Side/chin cells with low L* but flat chroma → lighting, not 寒熱."""
    if cell_id is not None and cell_id not in SHADOW_CELL_IDS:
        return False
    d = _lab_delta(stats, base)
    return (
        d["dL"] <= SHADOW_DL_MAX
        and abs(d["da"]) < SHADOW_DA_ABS
        and abs(d["db"]) < SHADOW_DB_ABS
    )


def classify_signed_face_lab(
    stats: dict[str, float],
    base: dict[str, float],
    *,
    cell_id: int | None = None,
    kind: str = "face",
    uneven: float = 0.0,
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Primary cold/heat via signed ΔL*/Δa*/Δb* vs Base_Lab (not undirected ΔE)."""
    t = thresholds or FACE_LAB_THRESHOLDS
    # Online heat adj lands on shi_re_da / xu_re_da_min via apply_threshold_adjustments.
    heat_da = float(t["shi_re_da"]) + float(t.get("thresh_a_heat_adj") or 0.0)
    d = _lab_delta(stats, base)
    dL, da, db, dS = d["dL"], d["da"], d["db"], d["dS"]
    shadow = is_physical_shadow(stats, base, cell_id)
    L_abs = float(stats.get("L") or 0)

    damp = dL <= t["damp_dL"] and db >= t["damp_db"] and (dS <= t["damp_dS"] or uneven >= t["damp_uneven"])
    # Δb* pathology only when below personal base AND absolute L* low (晦暗); whole-face
    # cool b* alone is treated as illuminant shift, not cold disease.
    path_blue = db <= float(t.get("path_db", -6.0)) and L_abs <= float(t.get("path_L_max", 62.0))
    shi_re = da >= heat_da and dL <= t["shi_re_dL"] + 4.0
    xu_re = float(t["xu_re_da_min"]) <= da < float(t.get("xu_re_da_max", 99)) and dL >= t["xu_re_dL_min"]
    shi_han = (not shadow) and da <= t["shi_han_da"] and (dL <= t["shi_han_dL"] or path_blue)
    xu_han = (not shadow) and da <= t["xu_han_da"] and dL >= t["xu_han_dL"]

    def pack(
        bias: str,
        meaning: str,
        overlay: str | None,
        patterns: tuple[tuple[str, float], ...],
        score: float,
        class_id: str,
        api_pattern: str,
        targets: list[str] | None = None,
    ) -> dict[str, Any]:
        reading = {
            "bias": bias,
            "meaning": meaning,
            "overlay": overlay,
            "patterns": patterns,
            "score": score,
            "reference": "base_lab",
            "source": "CIELAB_signed",
            "class_id": class_id,
            "api_pattern": api_pattern,
            "physical_shadow": shadow,
            "dL": round(dL, 1),
            "da": round(da, 1),
            "db": round(db, 1),
            "dS": round(dS, 3),
            "uneven": round(uneven, 1),
        }
        if targets is not None:
            reading["targets"] = targets
        return reading

    if shadow and abs(da) < SHADOW_DA_ABS:
        return pack("接近基本色", "物理陰影（不判寒熱）", None, (), 0.0, "normal", "健康")
    if kind == "lip":
        # Lips use independent gamut; signed rules only as secondary hint.
        hit = nearest_color_class(stats, LIP_COLOR_CLASSES)
        delta = lab_cie76(stats, LIP_NORMAL_LAB)
        health = delta_e_ref_health_score(delta, DELTA_E_REF)
        apply = health <= PATTERN_SCORE_MAX and hit["id"] != "lip_normal"
        return pack(
            hit["bias"],
            str(hit.get("look") or hit["bias"]),
            hit["overlay"] if apply else None,
            hit["patterns"] if apply else (),
            delta,
            hit["id"],
            "健康" if hit["id"] == "lip_normal" or health >= HEALTHY_SCORE_MIN else (
                "待觀察" if health > PATTERN_SCORE_MAX else hit["api_pattern"]
            ),
        )
    if damp:
        return pack("濕熱" if da >= 3 else "寒濕", "濕氣較重", DAMP_OVERLAY, (("實證", 1.4),), abs(db), "damp_heat" if da >= 3 else "phlegm_damp", "濕熱證" if da >= 3 else "寒濕證")
    if shi_re:
        return pack("實熱", "相對基線偏紅偏熱", "strong-hot.png", (("實證", 1.6), ("熱證", 1.8)), da, "excess_heat", "實證熱證")
    if xu_re:
        return pack("虛熱", "相對基線潮紅", "weak-hot.png", (("虛證", 1.6), ("熱證", 1.8)), da, "vacuity_heat", "虛證熱證")
    if shi_han:
        return pack("實寒", "相對基線青暗", "strong-cold.png", (("實證", 1.6), ("寒證", 1.8)), abs(da) + abs(min(db, 0)), "excess_cold", "實證寒證")
    if xu_han:
        return pack("虛寒", "相對基線淡白", "weak-cold.png", (("虛證", 1.6), ("寒證", 1.8)), abs(da) + max(dL, 0), "vacuity_cold", "虛證寒證")
    # Fallback: nearest camera-gamut class vs FACE_NORMAL, but mid scores → 待觀察.
    hit = nearest_face_class(stats)
    delta = lab_cie76(stats, FACE_NORMAL_LAB)
    health = delta_e_ref_health_score(delta, DELTA_E_REF)
    apply = health <= PATTERN_SCORE_MAX and hit["id"] != "normal"
    api = (
        "健康" if hit["id"] == "normal" or health >= HEALTHY_SCORE_MIN
        else "待觀察" if health > PATTERN_SCORE_MAX
        else hit["api_pattern"]
    )
    return pack(
        hit["bias"] if apply or hit["id"] == "normal" else "接近基本色",
        str(hit.get("look") or hit["bias"]),
        hit["overlay"] if apply else None,
        hit["patterns"] if apply else (),
        delta,
        hit["id"],
        api,
    )


def classify_face_lab(
    stats: dict[str, float],
    base: dict[str, float],
    kind: str,
    uneven: float = 0.0,
    thresholds: dict[str, Any] | None = None,
    cell_id: int | None = None,
) -> dict[str, Any]:
    """CIELAB classify: signed Δ vs Base_Lab on skin; eyes keep dedicated path."""
    t = thresholds or FACE_LAB_THRESHOLDS
    if kind == "eye":
        d = _lab_delta(stats, base)
        dL, da, db, dS = d["dL"], d["da"], d["db"], d["dS"]
        heat_da = float(t["shi_re_da"]) + float(t.get("thresh_a_heat_adj") or 0.0)
        damp = dL <= t["damp_dL"] and db >= t["damp_db"]
        if da >= heat_da:
            return {
                "bias": "實熱",
                "meaning": "肝實熱",
                "overlay": "strong-hot.png",
                "patterns": (("實證", 1.6), ("熱證", 1.8)),
                "score": da,
                "reference": "base_lab",
                "source": "CIELAB_signed",
                "dL": round(dL, 1),
                "da": round(da, 1),
                "db": round(db, 1),
                "dS": round(dS, 3),
                "uneven": round(uneven, 1),
            }
        if damp:
            return {
                "bias": "濕氣",
                "meaning": "濕氣較重",
                "overlay": DAMP_OVERLAY,
                "patterns": (("實證", 1.4),),
                "score": db,
                "reference": "base_lab",
                "source": "CIELAB_signed",
                "dL": round(dL, 1),
                "da": round(da, 1),
                "db": round(db, 1),
                "dS": round(dS, 3),
                "uneven": round(uneven, 1),
            }
        return {
            "bias": "白／黑",
            "meaning": "眼色以白與黑為主",
            "overlay": None,
            "patterns": (),
            "score": 0.0,
            "reference": "base_lab",
            "source": "CIELAB_signed",
            "dL": round(dL, 1),
            "da": round(da, 1),
            "db": round(db, 1),
            "dS": round(dS, 3),
            "uneven": round(uneven, 1),
        }
    return classify_signed_face_lab(
        stats,
        base,
        cell_id=cell_id,
        kind=kind,
        uneven=uneven,
        thresholds=thresholds,
    )


def _eye_box(spec: dict[str, Any], side: str) -> dict[str, float]:
    if "box" in spec:
        return spec["box"]
    key = "left_eye_box" if side == "left" else "right_eye_box"
    return spec[key]


def _sclera_filtered_stats(image: Image.Image) -> tuple[dict[str, float], list[float], float, float]:
    """Average only bright sclera pixels (L* ≥ SCLERA_BRIGHT_L_MIN); drop pupil/iris/lash."""
    work = _thumbnail_rgb(image, 100)
    rgb = list(work.getdata())
    lab = rgb_to_lab_pixels(work, max_side=max(work.size) or 1)
    picked_rgb: list[tuple[int, int, int]] = []
    picked_lab: list[tuple[float, float, float]] = []
    red_sats: list[float] = []
    for pix, lab_px in zip(rgb, lab):
        light, a_star, _b_star = lab_px
        _h, sat, val = rgb_to_hsv_pixel(*pix)
        if light >= SCLERA_BRIGHT_L_MIN and val >= 0.32:
            picked_rgb.append(pix)
            picked_lab.append(lab_px)
            hue, sat, _v = rgb_to_hsv_pixel(*pix)
            if (hue <= 18 or hue >= 345) and sat >= FACE_LAB_THRESHOLDS["sclera_red_s"]:
                red_sats.append(sat)
    if len(picked_rgb) < FACE_LAB_THRESHOLDS["eye_min_pixels"]:
        stats = region_stats(image)
        return stats, [stats.get("a_star", 0)], 0.0, stats.get("s", 0)
    stats = _stats_from_rgb_lab(picked_rgb, picked_lab)
    a_vals = [item[1] for item in picked_lab]
    a_med = _median(a_vals)
    extra = FACE_LAB_THRESHOLDS["sclera_heat_da"]
    peaks = 0
    for pix, lab_px in zip(picked_rgb, picked_lab):
        hue, sat, _v = rgb_to_hsv_pixel(*pix)
        red = (hue <= 18 or hue >= 345) and sat >= FACE_LAB_THRESHOLDS["sclera_red_s"]
        if lab_px[1] >= a_med + extra or red:
            peaks += 1
    ratio = peaks / float(len(picked_lab))
    red_s = sum(red_sats) / len(red_sats) if red_sats else 0.0
    return stats, a_vals, ratio, red_s


def _subregion_pack(
    key: str,
    spec: dict[str, Any],
    stats: dict[str, float],
    reading: dict[str, Any],
    box: dict[str, float],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    item = {
        "id": key,
        "name": spec["name"],
        "organs": spec["organs"],
        "box": box,
        "hex": hex_from_stats(stats),
        "hsv": compact_hsv(stats),
        "lab": compact_lab(stats),
        "lab_text": format_lab(stats),
        "S": round(stats.get("s", 0), 3),
        "pixel_count": int(stats.get("pixel_count", 0)),
        "bias": reading.get("bias"),
        "meaning": reading.get("meaning"),
        "overlay": reading.get("overlay"),
        "dL": reading.get("dL"),
        "da": reading.get("da"),
        "db": reading.get("db"),
        "dS": reading.get("dS"),
        "uncertain": False,
    }
    if extra:
        item.update(extra)
    return item


def analyze_eye_subregions(
    crop: Image.Image,
    base: dict[str, float],
    side: str,
    cell_id: int,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Sclera / canthus / lids vs face baseline. Teaching demo."""
    t = FACE_LAB_THRESHOLDS
    notes: list[str] = []
    subregions: list[dict[str, Any]] = []
    best = {
        "bias": "白／黑",
        "meaning": "眼色以白與黑為主",
        "overlay": None,
        "patterns": (),
        "score": 0.0,
        "targets": [],
        "dL": 0,
        "da": 0,
        "db": 0,
        "dS": 0,
    }

    def consider(reading: dict[str, Any]) -> None:
        nonlocal best
        if (reading.get("score") or 0) > (best.get("score") or 0) and reading.get("overlay"):
            best = reading

    def delta_reading(
        stats: dict[str, float],
        bias: str,
        meaning: str,
        overlay: str | None,
        patterns: tuple[tuple[str, float], ...],
        score: float,
        targets: list[str],
    ) -> dict[str, Any]:
        d = _lab_delta(stats, base)
        return {
            "bias": bias,
            "meaning": meaning,
            "overlay": overlay,
            "patterns": patterns,
            "score": score,
            "targets": targets,
            "dL": round(d["dL"], 1),
            "da": round(d["da"], 1),
            "db": round(d["db"], 1),
            "dS": round(d["dS"], 3),
            "source": "CIELAB",
        }

    sclera_spec = EYE_SUBREGION_MAP["sclera"]
    sclera_box = _eye_box(sclera_spec, side)
    sclera_crop = crop_box(crop, sclera_box["left"], sclera_box["top"], sclera_box["right"], sclera_box["bottom"])
    sclera_stats, _a_vals, bloodshot, red_s = _sclera_filtered_stats(sclera_crop)
    d = _lab_delta(sclera_stats, SCLERA_NORMAL_LAB)
    linear = t["bloodshot_min"] <= bloodshot <= t["bloodshot_max"]
    red_hsv = red_s >= t["sclera_red_s"]
    sclera_hit = nearest_color_class(sclera_stats, SCLERA_COLOR_CLASSES)
    sclera_de = lab_cie76(sclera_stats, SCLERA_NORMAL_LAB)
    sclera_health = delta_e_ref_health_score(sclera_de, DELTA_E_REF)
    # Independent sclera gamut first; bloodshot ratio can still force heat.
    if ((sclera_hit["id"] == "sclera_heat") or ((d["da"] >= t["sclera_heat_da"] or red_hsv) and linear)) and sclera_health <= PATTERN_SCORE_MAX:
        sclera_read = delta_reading(
            sclera_stats,
            "實熱",
            "白睛血絲 → 肺實熱",
            "strong-hot.png",
            (("實證", 1.6), ("熱證", 1.8)),
            d["da"] + bloodshot * 10,
            ["lung"],
        )
    elif sclera_hit["id"] == "sclera_damp_heat" and sclera_health <= PATTERN_SCORE_MAX:
        sclera_read = delta_reading(
            sclera_stats,
            "濕氣",
            "白睛晦黃 → 肝膽脾胃濕",
            DAMP_OVERLAY,
            (("實證", 1.5),),
            max(abs(d["db"]), sclera_de),
            ["liver", "gallbladder", "spleen"],
        )
    elif sclera_hit["id"] == "sclera_vacuity_cold" and sclera_health <= PATTERN_SCORE_MAX:
        sclera_read = delta_reading(
            sclera_stats,
            "虛寒",
            "白睛淡青白 → 肺虛寒",
            "weak-cold.png",
            (("虛證", 1.6), ("寒證", 1.6)),
            sclera_de,
            ["lung"],
        )
    else:
        sclera_read = delta_reading(sclera_stats, "白／黑", "白睛未見明顯紅黃偏色", None, (), 0.0, [])
    sclera_read["class_id"] = sclera_hit["id"]
    sclera_read["delta_e"] = round(sclera_de, 2)
    sclera_read["health_score"] = sclera_health
    subregions.append(
        _subregion_pack(
            "sclera",
            sclera_spec,
            sclera_stats,
            sclera_read,
            sclera_box,
            {
                "bloodshot_ratio": round(bloodshot, 3),
                "red_S": round(red_s, 3),
                "linear_red": linear,
                "sclera_class": sclera_hit["id"],
                "bright_L_min": SCLERA_BRIGHT_L_MIN,
            },
        )
    )
    consider(sclera_read)
    if sclera_read.get("overlay"):
        notes.append(f"第{cell_id}格白睛 → {sclera_read['meaning']}（{TEACHING_NOTE}）")

    for key in ("outer_canthus", "inner_canthus"):
        spec = EYE_SUBREGION_MAP[key]
        box = _eye_box(spec, side)
        part = crop_box(crop, box["left"], box["top"], box["right"], box["bottom"])
        stats = region_stats(part)
        d = _lab_delta(stats, base)
        sat = stats.get("s", 0)
        if d["da"] >= t["canthus_heat_da"] and sat >= t["canthus_heat_s"]:
            reading = delta_reading(
                stats,
                "實熱",
                "眼眥偏紅 → 心實熱",
                "strong-hot.png",
                (("實證", 1.4), ("熱證", 1.8)),
                d["da"],
                ["heart"],
            )
        elif d["da"] <= t["canthus_vacuity_da"] and d["dL"] >= t["canthus_vacuity_dL"] and stats.get("a_star", 0) <= t["canthus_a_low"]:
            reading = delta_reading(
                stats,
                "虛寒",
                "眼眥淡白 → 心虛寒",
                "weak-cold.png",
                (("虛證", 1.6), ("寒證", 1.4)),
                d["dL"],
                ["heart"],
            )
        else:
            reading = delta_reading(stats, "中性", "眼眥未見明顯紅白偏色", None, (), 0.0, [])
        extra = {"ring": key == "outer_canthus"}
        subregions.append(_subregion_pack(key, spec, stats, reading, box, extra))
        consider(reading)
        if reading.get("overlay"):
            notes.append(f"第{cell_id}格{spec['name']} → {reading['meaning']}（{TEACHING_NOTE}）")

    for key in ("upper_lid", "lower_lid"):
        spec = EYE_SUBREGION_MAP[key]
        box = _eye_box(spec, side)
        part = crop_box(crop, box["left"], box["top"], box["right"], box["bottom"])
        stats = region_stats(part)
        d = _lab_delta(stats, base)
        if d["db"] >= t["lid_damp_db"] and d["dL"] <= t["lid_damp_dL"]:
            reading = delta_reading(
                stats,
                "濕氣",
                f"{spec['name']}晦黃黏滯 → 脾胃濕",
                DAMP_OVERLAY,
                (("實證", 1.5),),
                d["db"] - d["dL"],
                ["spleen"],
            )
        else:
            reading = delta_reading(stats, "中性", f"{spec['name']}未見晦黃", None, (), 0.0, [])
        subregions.append(_subregion_pack(key, spec, stats, reading, box))
        consider(reading)
        if reading.get("overlay"):
            notes.append(f"第{cell_id}格{spec['name']} → {reading['meaning']}（{TEACHING_NOTE}）")

    proxy_spec = EYE_SUBREGION_MAP["inner_lid_proxy"]
    proxy_box = _eye_box(proxy_spec, side)
    proxy_crop = crop_box(crop, proxy_box["left"], proxy_box["top"], proxy_box["right"], proxy_box["bottom"])
    proxy_stats = region_stats(proxy_crop)
    d = _lab_delta(proxy_stats, base)
    sclera_L = sclera_stats.get("L", 0)
    looks_like_sclera = abs(proxy_stats.get("L", 0) - sclera_L) <= 4 and abs(proxy_stats.get("a_star", 0) - sclera_stats.get("a_star", 0)) <= 3
    too_few = proxy_stats.get("pixel_count", 0) < t["eye_min_pixels"]
    uncertain = too_few or looks_like_sclera
    if uncertain:
        reading = delta_reading(
            proxy_stats,
            "不確定",
            "瞼內未清楚入鏡，以下瞼內側三分之一代理（不確定）",
            None,
            (),
            0.0,
            [],
        )
    elif d["dL"] >= t["inner_lid_dL"] and d["da"] <= t["inner_lid_da"] and proxy_stats.get("a_star", 0) <= t["inner_lid_a_low"]:
        reading = delta_reading(
            proxy_stats,
            "虛寒",
            "瞼內淡白無血色 → 脾虛寒",
            "weak-cold.png",
            (("虛證", 1.8), ("寒證", 1.4)),
            d["dL"],
            ["spleen"],
        )
    else:
        reading = delta_reading(proxy_stats, "中性", "瞼內未見枯白", None, (), 0.0, [])
    subregions.append(
        _subregion_pack("inner_lid_proxy", proxy_spec, proxy_stats, reading, proxy_box, {"uncertain": uncertain, "proxy": True})
    )
    consider(reading)
    if reading.get("overlay"):
        notes.append(f"第{cell_id}格瞼內代理 → {reading['meaning']}（{TEACHING_NOTE}）")
    elif uncertain:
        notes.append(f"第{cell_id}格瞼內未清楚入鏡，已用下瞼內側代理（不確定）（{TEACHING_NOTE}）")

    return subregions, best, notes


def _lab_shift(stats: dict[str, float], base: dict[str, float]) -> tuple[float, float, float]:
    sample_l, sample_a, sample_b = _lab_channels(stats)
    base_l, base_a, base_b = _lab_channels(base)
    return sample_l - base_l, sample_a - base_a, sample_b - base_b


def _face_green(stats: dict[str, float], base: dict[str, float]) -> bool:
    _dl, da, _db = _lab_shift(stats, base)
    return da <= -4 or stats.get("green_ratio", 0) >= 0.10 or stats.get("purple_ratio", 0) >= 0.12


def _face_dark(stats: dict[str, float], base: dict[str, float]) -> bool:
    dl, _da, _db = _lab_shift(stats, base)
    return dl <= -8 or stats.get("dark_ratio", 0) >= 0.20


def _face_pale(stats: dict[str, float], base: dict[str, float]) -> bool:
    dl, da, _db = _lab_shift(stats, base)
    return dl >= 8 and da <= -3


def _face_wan(stats: dict[str, float], base: dict[str, float]) -> bool:
    """蒼白之外的暗淡：血色與飽和下降，但還沒暗到發烏。"""
    dl, da, db = _lab_shift(stats, base)
    return -6 < dl < 8 and da <= -4 and db <= -3 and stats.get("s", 1) <= max(0.08, base.get("s", 0.25) - 0.06)


def _face_dusky(stats: dict[str, float], base: dict[str, float]) -> bool:
    dl, da, db = _lab_shift(stats, base)
    return dl <= -8 and da <= -3 and db <= -4


def _melasma_patch(stats: dict[str, float], base: dict[str, float]) -> bool:
    """黃褐斑：比周圍臉更黃褐，不是整片潮紅。"""
    dl, da, db = _lab_shift(stats, base)
    return db >= 4 and dl <= 1 and da < 5


def _uterus_block(label: str, api_pattern: str, overlay: str, strength: float, note: str) -> dict[str, Any]:
    # ΔE 6–18 stays outside the healthy 8–10 band (so stickers can still show for 1–7).
    delta = round(6 + 12 * max(0.0, min(1.0, strength)), 2)
    return {
        "label": label,
        "organs": ["uterus"],
        "delta_e": delta,
        "class_label": api_pattern,
        "api_pattern": api_pattern,
        "overlay": overlay,
        "note": note,
    }


def uterus_face_blocks(
    stats_by_id: dict[int, dict[str, float]],
    nose_lower: dict[str, float] | None,
    complexion: dict[str, float],
    female: bool,
) -> list[dict[str, Any]]:
    """Female face colors that map onto 子宮. A photo cannot confirm fibroids or repeated acne."""
    if not female or not complexion:
        return []
    blocks: list[dict[str, Any]] = []
    normal = FACE_NORMAL_LAB
    # Cheeks, jaw, chin, and the nose are the regions being judged, so they stay out of this reference.
    reference_stats = [
        stats_by_id[cell_id]
        for cell_id in (1, 2, 3, 5)
        if cell_id in stats_by_id
    ]
    local_base = average_stats(reference_stats) if reference_stats else complexion
    if _face_green(complexion, normal) or _face_dark(complexion, normal) or _face_dusky(complexion, normal):
        dl, da, _db = _lab_shift(complexion, normal)
        strength = max(abs(dl) / 18, abs(min(da, 0)) / 10, complexion.get("dark_ratio", 0))
        blocks.append(
            _uterus_block(
                "face-uterus-shi-han",
                "實證寒證",
                "strong-cold.png",
                strength,
                "面色發青、發烏或暗沉 → 子宮實寒",
            )
        )
    elif _face_pale(complexion, normal) or _face_wan(complexion, normal):
        dl, da, _db = _lab_shift(complexion, normal)
        strength = max(abs(dl) / 16, abs(min(da, 0)) / 10)
        blocks.append(
            _uterus_block(
                "face-uterus-pale",
                "虛證寒證",
                "weak-cold.png",
                strength,
                "面色蒼白或暗淡 → 子宮虛寒（教學對應血色不足，不能由照片判斷肌瘤、肌腺症或內膜異位）",
            )
        )
    else:
        chin = stats_by_id.get(12)
        if chin and nose_lower:
            def local_off(stats: dict[str, float]) -> bool:
                dl, da, _db = _lab_shift(stats, local_base)
                dark = dl <= -6 or stats.get("dark_ratio", 0) >= 0.16
                green = da <= -3 or stats.get("green_ratio", 0) >= 0.08 or stats.get("purple_ratio", 0) >= 0.10
                pale = dl >= 6 and da <= -2
                return dark or green or pale

            if local_off(chin) and local_off(nose_lower):
                dl, da, _db = _lab_shift(chin, local_base)
                strength = max(abs(dl) / 14, abs(da) / 10, chin.get("dark_ratio", 0))
                blocks.append(
                    _uterus_block(
                        "face-uterus-chin",
                        "虛證寒證",
                        "weak-cold.png",
                        strength,
                        "下巴第12格與人中（第8格下）偏暗、發青或發白 → 子宮虛寒",
                    )
                )
    melasma_ids = [
        cell_id
        for cell_id in (7, 9, 10, 11)
        if cell_id in stats_by_id and _melasma_patch(stats_by_id[cell_id], local_base)
    ]
    if len(melasma_ids) >= 2 and (7 in melasma_ids or 9 in melasma_ids):
        blocks.append(
            _uterus_block(
                "face-uterus-melasma",
                "虛證熱證",
                "weak-hot.png",
                0.45 + 0.15 * (len(melasma_ids) - 2),
                f"第{'、'.join(str(cell_id) for cell_id in melasma_ids)}格黃褐斑 → 子宮虛熱（教學對應雌激素波動，非檢驗數值）",
            )
        )
    return blocks


def analyze_face_grid(
    image: Image.Image,
    personal_lab: dict[str, Any] | None = None,
    female: bool = False,
    severe_gate: bool = False,
    online_calib: dict[str, Any] | None = None,
    device_key: str | None = None,
    micro_cct_k: float | int | None = None,
) -> tuple[dict[str, Any], list[str], dict[str, str | None]]:
    from .color_calib_online import apply_threshold_adjustments
    from .color_temp_capture import apply_lab_offset_to_stats, resolve_lab_offset

    face_thresh = apply_threshold_adjustments(
        FACE_LAB_THRESHOLDS, online_calib, modality="face"
    )
    findings: list[str] = []
    cells: list[dict[str, Any]] = []
    flags: list[dict[str, Any]] = []
    stats_by_id: dict[int, dict[str, float]] = {}
    crops: dict[int, Image.Image] = {}
    face_offset = resolve_lab_offset(
        device_key=device_key,
        camera_kind="phone" if (device_key or "").lower().startswith("android:") else None,
        modality="face",
        cct_k=micro_cct_k,
    )

    for spec in FACE_CELL_LAYOUT:
        box = face_cell_box(spec)
        crop = crop_box(image, box["left"], box["top"], box["right"], box["bottom"])
        crops[spec["id"]] = crop
        stats_by_id[spec["id"]] = apply_lab_offset_to_stats(region_stats(crop), face_offset)

    intra_stats = average_stats([stats_by_id[i] for i in FACE_LAB_BASELINE_IDS if i in stats_by_id])
    complexion_stats = average_stats([stats_by_id[i] for i in COMPLEXION_CELL_IDS if i in stats_by_id])
    cheek_base = average_stats(
        [stats_by_id[i] for i in COMPLEXION_CELL_IDS if i not in (7, 9) and i in stats_by_id]
    )
    weighted_base, weighted_source = compute_intra_base_lab(stats_by_id)
    if personal_lab and personal_lab.get("L") is not None:
        lab_base = stats_from_personal_lab(personal_lab)
        base_source = "personal_stored"
    else:
        lab_base = weighted_base or intra_stats
        base_source = weighted_source
    base_hex = hex_from_stats(complexion_stats)
    # Internal measurement blob kept off user-facing interpretation (swatch hex may still exist in payload).
    c_text = f"臉色基準（{TEACHING_NOTE}）"

    best_overlay: dict[str, tuple[float, str, tuple[tuple[str, float], ...]]] = {}
    face_blocks: list[dict[str, Any]] = []

    def remember(targets: list[str], reading: dict[str, Any]) -> None:
        overlay = reading.get("overlay")
        if not overlay:
            return
        for organ in targets:
            previous = best_overlay.get(organ)
            if previous is None or reading["score"] > previous[0]:
                best_overlay[organ] = (reading["score"], overlay, reading["patterns"])

    def read_cell(
        stats: dict[str, float],
        base: dict[str, float],
        kind: str,
        crop: Image.Image,
        cell_id: int | None = None,
    ) -> dict[str, Any]:
        ycrcb_kind = "face" if kind == "nose" else kind
        ycrcb_base = cheek_base if ycrcb_kind == "cheek" else complexion_stats
        reading = classify_face_color(stats, ycrcb_base, ycrcb_kind)
        lab = classify_face_lab(
            stats,
            base,
            kind,
            lab_uneven_score(crop),
            thresholds=face_thresh,
            cell_id=cell_id,
        )
        # Prefer signed Lab bias when it carries an overlay / clear class; keep YCrCb otherwise.
        if lab.get("overlay") or lab.get("class_id") not in (None, "normal", "lip_normal"):
            for key in ("bias", "meaning", "overlay", "patterns", "score", "targets", "api_pattern", "class_id"):
                if key in lab and lab.get(key) is not None:
                    reading[key] = lab[key]
            reading["source"] = lab.get("source") or reading.get("source")
        reading["dL"] = lab.get("dL")
        reading["da"] = lab.get("da")
        reading["db"] = lab.get("db")
        reading["dS"] = lab.get("dS")
        reading["uneven"] = lab.get("uneven")
        reading["physical_shadow"] = lab.get("physical_shadow")
        if reading.get("physical_shadow"):
            reading["overlay"] = None
            reading["patterns"] = ()
            reading["bias"] = "接近基本色"
            reading["meaning"] = "物理陰影（不判寒熱）"
        return reading

    lip_color = None
    nose_lower_stats: dict[str, float] | None = None
    for spec in FACE_CELL_LAYOUT:
        cell_id = spec["id"]
        kind = spec.get("kind") or "face"
        split = None
        subregions = None
        if kind == "lip":
            _rgb, stats = reddish_lip_rgb(crops[cell_id])
            stats_by_id[cell_id] = stats
            reading = read_cell(stats, lab_base, "lip", crops[cell_id], cell_id=cell_id)
            if reading["bias"] == "實熱":
                reading["meaning"] = "腸胃實熱"
                reading["targets"] = ["large_intestine", "stomach"]
            elif reading["bias"] == "實寒":
                reading["meaning"] = "心和肺實寒"
                reading["targets"] = ["heart", "lung"]
            elif reading["bias"] == "虛熱":
                reading["targets"] = ["spleen"]
            elif reading["bias"] == "虛寒":
                reading["targets"] = ["spleen"]
            lip_color = f"唇{reading['meaning']}"
            targets = reading.get("targets") or (spec["targets"] if reading.get("overlay") else [])
            lip_organs = list(targets or spec["targets"] or ["spleen"])
            if "spleen" in lip_organs and "stomach" in lip_organs:
                drop = "spleen" if reading.get("bias") == "實熱" else "stomach"
                lip_organs = [organ for organ in lip_organs if organ != drop]
            face_blocks.append(
                make_face_block(
                    f"face-{cell_id}",
                    stats,
                    lip_organs,
                    severe_gate=severe_gate,
                    tissue="lip",
                    cell_id=cell_id,
                    thresholds=face_thresh,
                )
            )
        elif kind == "nose":
            # 人中 for the existing uterus rule stays on the original cell-8 lower half.
            nose_lower_stats = region_stats(crop_cell(image, spec["row"], spec["col"], "lower"))
            stats = stats_by_id[cell_id]
            split = []
            reading = {
                "bias": "接近基本色",
                "meaning": "未見明顯色差",
                "overlay": None,
                "patterns": (),
                "score": 0.0,
                "cr": None,
                "cb": None,
                "d_cr": None,
                "d_cb": None,
            }
            for zone in FACE_CELL8_ZONES:
                zbox = zone["box"]
                zcrop = crop_box(image, zbox["left"], zbox["top"], zbox["right"], zbox["bottom"])
                zstats = region_stats(zcrop)
                zread = read_cell(zstats, lab_base, "face", zcrop, cell_id=cell_id)
                zone_targets = list(zone["targets"])
                if zone_targets == ["stomach"] and zread["bias"] == "實熱":
                    zread["meaning"] = "第8格下半左右實熱 → 胃"
                elif zone_targets == ["spleen"] and zread["bias"] == "濕氣":
                    zread["meaning"] = "第8格下半中間濕氣 → 脾"
                elif zone_targets == ["liver"] and zread["bias"] == "實熱":
                    zread["meaning"] = "第8格上半中間實熱 → 肝"
                elif zone_targets == ["gallbladder"] and zread["bias"] == "實熱":
                    zread["meaning"] = "第8格上半左右實熱 → 膽"
                zread["targets"] = zone_targets
                remember(zone_targets, zread)
                block_label = f"face-{cell_id}-{zone['id']}"
                face_blocks.append(
                    make_face_block(
                        block_label,
                        zstats,
                        zone_targets,
                        severe_gate=severe_gate,
                        base_lab=lab_base,
                        cell_id=cell_id,
                        thresholds=face_thresh,
                    )
                )
                split.append(
                    {
                        "id": zone["id"],
                        "part": zone["part"],
                        "side": zone["side"],
                        "name": zone["name"],
                        "organs": zone["organs"],
                        "box": dict(zbox),
                        "block_label": block_label,
                        "hex": hex_from_stats(zstats),
                        "lab": compact_lab(zstats),
                        "bias": zread["bias"],
                        "meaning": zread["meaning"],
                        "overlay": zread.get("overlay"),
                    }
                )
                if (zread.get("score") or 0) >= (reading.get("score") or 0):
                    reading = zread
            band_name = {"upper": "上", "lower": "下"}
            side_name = {"left": "左", "middle": "中", "right": "右"}
            reading = dict(reading)
            reading["meaning"] = "；".join(
                f"{band_name.get(part['part'], '')}{side_name.get(part['side'], '')}{part['organs']}{part['bias']}"
                for part in split
            )
            reading["targets"] = []
            targets = []
        elif kind == "eye" and spec.get("side") in ("left", "right"):
            stats = stats_by_id[cell_id]
            subregions, reading, eye_notes = analyze_eye_subregions(crops[cell_id], lab_base, spec["side"], cell_id)
            findings.extend(eye_notes)
            targets = list(reading.get("targets") or [])
            for part in subregions:
                overlay = part.get("overlay")
                if not overlay:
                    continue
                organ_names = {"肺": "lung", "肝": "liver", "膽": "gallbladder", "脾": "spleen", "胃": "stomach", "心": "heart"}
                organs = []
                for token in part["organs"].replace("／", "、").split("、"):
                    for zh, key in organ_names.items():
                        if zh in token and key not in organs:
                            organs.append(key)
                if "spleen" in organs and "stomach" in organs:
                    organs = [organ for organ in organs if organ != "stomach"]
                fake = {
                    "overlay": overlay,
                    "patterns": (("熱證", 1.4),) if part["bias"] == "實熱" else (("虛證", 1.4), ("寒證", 1.2)) if part["bias"] == "虛寒" else (("實證", 1.4),),
                    "score": abs(part.get("da") or part.get("db") or part.get("dL") or 4),
                }
                if part["bias"] == "濕氣":
                    fake["overlay"] = DAMP_OVERLAY
                    fake["patterns"] = (("實證", 1.5),)
                remember(organs, fake)
                if not part.get("uncertain") and part.get("id") == "sclera":
                    sclera_lab = part.get("lab") or {}
                    # Normalize compact lab {L,a,b} into a_star/b_star for classifiers.
                    sclera_stats = {
                        "L": float(sclera_lab.get("L") or 0),
                        "a_star": float(sclera_lab.get("a") if sclera_lab.get("a") is not None else sclera_lab.get("a_star") or 0),
                        "b_star": float(sclera_lab.get("b") if sclera_lab.get("b") is not None else sclera_lab.get("b_star") or 0),
                        "s": float((part.get("hsv") or {}).get("saturation") or 0),
                    }
                    face_blocks.append(
                        make_face_block(
                            f"face-{cell_id}-{part.get('id')}",
                            sclera_stats,
                            organs,
                            severe_gate=severe_gate,
                            tissue="sclera",
                            cell_id=cell_id,
                            thresholds=face_thresh,
                        )
                    )
                elif not part.get("uncertain"):
                    face_blocks.append(
                        {
                            "label": f"face-{cell_id}-{part.get('id')}",
                            "organs": organs,
                            "delta_e": round(lab_cie76(part.get("lab") or {}, lab_base), 2),
                            "class_label": part.get("bias"),
                            "api_pattern": part.get("bias"),
                        }
                    )
        else:
            stats = stats_by_id[cell_id]
            base = cheek_base if kind == "cheek" else lab_base
            reading = read_cell(stats, base, kind, crops[cell_id], cell_id=cell_id)
            face_blocks.append(
                make_face_block(
                    f"face-{cell_id}",
                    stats,
                    spec["targets"] or [],
                    severe_gate=severe_gate,
                    base_lab=lab_base,
                    cell_id=cell_id,
                    thresholds=face_thresh,
                )
            )
            if cell_id == 2 and reading["bias"] == "實熱":
                reading["meaning"] = "額頭實熱 → 心火（區塊對應第2格；使用者所稱區塊3為本格右側面）"
                reading["targets"] = ["heart"]
            elif cell_id == 5 and reading["bias"] == "實熱":
                reading["meaning"] = "第5格上半實熱 → 心"
                reading["targets"] = ["heart"]
            elif cell_id == 5 and reading.get("overlay"):
                reading["targets"] = ["heart"]
            targets = reading.get("targets") or (spec["targets"] if reading.get("overlay") else [])

        lab_stats = stats_by_id[cell_id]
        meaning_clean = strip_color_measurement_prose(str(reading.get("meaning") or ""))
        interpretation = (
            f"第{cell_id}格{spec['name']}（{spec['organs']}）"
            f" → {meaning_clean or reading.get('bias') or ''}（{TEACHING_NOTE}）"
        )
        if meaning_clean not in ("未見明顯色差", "未見明顯偏色", "眼色以白與黑為主", ""):
            findings.append(interpretation)
        remember(targets, reading)
        cells.append(
            {
                "id": cell_id,
                "row": spec["row"],
                "col": spec["col"],
                "name": spec["name"],
                "organs": spec["organs"],
                "hex": hex_from_stats(lab_stats),
                "hsv": compact_hsv(lab_stats),
                "lab": compact_lab(lab_stats),
                "lab_text": format_lab(lab_stats),
                "bias": reading["bias"],
                "meaning": reading["meaning"],
                "reading": f"{reading['bias']} → {reading['meaning']}",
                "interpretation": interpretation,
                "overlay": reading.get("overlay"),
                "dL": reading.get("dL"),
                "da": reading.get("da"),
                "db": reading.get("db"),
                "dS": reading.get("dS"),
                "physical_shadow": bool(reading.get("physical_shadow")),
                "box": face_cell_box(spec),
                "split": split,
                "subregions": subregions if kind == "eye" and spec.get("side") else None,
            }
        )

    by_id = {cell["id"]: cell for cell in cells}
    for block in uterus_face_blocks(stats_by_id, nose_lower_stats, complexion_stats, female):
        face_blocks.append(block)
        findings.append(f"{block['note']}（{TEACHING_NOTE}）")
        pattern_name = "實寒" if block["api_pattern"] == "實證寒證" else "虛熱" if block["api_pattern"] == "虛證熱證" else "虛寒"
        evidence_kind = ("虛證", "熱證") if pattern_name == "虛熱" else ("實證", "寒證") if pattern_name == "實寒" else ("虛證", "寒證")
        flags.append(
            {
                "id": block["label"],
                "cells": [7, 9, 10, 11] if pattern_name == "虛熱" else [8, 12],
                "pattern": pattern_name,
                "text": block["note"],
            }
        )
        remember(
            ["uterus"],
            {
                "overlay": block["overlay"],
                "patterns": ((evidence_kind[0], 1.6), (evidence_kind[1], 1.6)),
                "score": float(block["delta_e"]),
            },
        )
    color_health = apply_relative_color_scores(face_blocks, severe_gate=severe_gate)
    score_by_label = {block["label"]: block for block in face_blocks}

    def attach_face_health(cell: dict[str, Any]) -> None:
        whole = score_by_label.get(f"face-{cell['id']}")
        if whole:
            cell["delta_e"] = whole["delta_e"]
            cell["health_score"] = whole["health_score"]
            cell["class_label"] = whole.get("class_label")
            cell["api_pattern"] = whole.get("api_pattern")
        for part in cell.get("split") or []:
            item = score_by_label.get(part.get("block_label") or "") or score_by_label.get(
                f"face-{cell['id']}-{part.get('id') or part.get('part')}"
            )
            if item:
                part["delta_e"] = item["delta_e"]
                part["health_score"] = item["health_score"]
                part["class_label"] = item.get("class_label")
        for part in cell.get("subregions") or []:
            item = score_by_label.get(f"face-{cell['id']}-{part.get('id')}")
            if item:
                part["delta_e"] = item["delta_e"]
                part["health_score"] = item["health_score"]
        extras = [
            part.get("health_score")
            for part in (cell.get("split") or []) + (cell.get("subregions") or [])
            if part.get("health_score") is not None
        ]
        if cell.get("health_score") is None and extras:
            cell["health_score"] = min(extras)

    for cell in cells:
        attach_face_health(cell)

    def bias_of(cell_id: int, half: str | None = None) -> str:
        cell = by_id.get(cell_id) or {}
        if half and cell.get("split"):
            for part in cell["split"]:
                if part["part"] == half:
                    return part.get("bias") or ""
        return cell.get("bias") or ""

    def zone_bias(zone_id: str) -> str:
        for part in (by_id.get(8) or {}).get("split") or []:
            if part.get("id") == zone_id:
                return part.get("bias") or ""
        return ""

    if zone_bias("stomach_left") == "實熱" or zone_bias("stomach_right") == "實熱":
        flags.append({"id": "stomach_fire", "cells": [8], "part": "lower", "sides": ["left", "right"], "pattern": "實熱", "text": "第8格下半左右實熱 → 胃"})
        remember(["stomach"], {"overlay": "strong-hot.png", "patterns": (("實證", 1.6), ("熱證", 2.0)), "score": 9.0})
        findings.append(f"第8格下半左右實熱 → 胃（{TEACHING_NOTE}）")
    if bias_of(2) == "實熱":
        flags.append({"id": "heart_fire_forehead", "cells": [2], "pattern": "實熱", "text": "額頭（第2格）實熱 → 心火"})
        remember(["heart"], {"overlay": "strong-hot.png", "patterns": (("實證", 1.6), ("熱證", 2.0)), "score": 9.0})
        findings.append(f"額頭（第2格，非第3格右臉）實熱 → 心火（{TEACHING_NOTE}）")
    if bias_of(7) == "虛熱" and bias_of(9) == "虛熱":
        flags.append({"id": "liver_kidney_yin", "cells": [7, 9], "pattern": "虛熱", "text": "兩頰嫩紅 → 肝腎陰虛"})
        remember(["liver", "kidney"], {"overlay": "weak-hot.png", "patterns": (("虛證", 1.8), ("熱證", 1.6)), "score": 8.0})
        findings.append(f"第7、9格兩頰孤立嫩紅 → 肝腎陰虛（{TEACHING_NOTE}）")
    if bias_of(12) == "實寒" or sum(1 for cid in (1, 2, 3, 7, 8, 9, 10, 11, 12) if bias_of(cid) == "實寒") >= 4:
        flags.append({"id": "cold_stasis", "cells": [12], "pattern": "實寒", "text": "唇或滿面青黑 → 寒凝"})
        remember(["heart", "kidney"], {"overlay": "strong-cold.png", "patterns": (("實證", 1.6), ("寒證", 1.8)), "score": 8.0})
        findings.append(f"唇或滿面青黑實寒 → 寒凝（{TEACHING_NOTE}）")
    if bias_of(10) == "虛寒" and bias_of(11) == "虛寒":
        flags.append({"id": "spleen_kidney_yang", "cells": [10, 11], "pattern": "虛寒", "text": "下頜枯白 → 脾腎陽虛"})
        remember(["spleen", "kidney"], {"overlay": "weak-cold.png", "patterns": (("虛證", 1.8), ("寒證", 1.6)), "score": 8.0})
        findings.append(f"第10、11格下頜枯白 → 脾腎陽虛（{TEACHING_NOTE}）")
    damp_names = ("濕氣", "濕熱", "寒濕")
    if zone_bias("spleen") in damp_names and bias_of(7) in damp_names and bias_of(9) in damp_names:
        flags.append({"id": "spleen_damp", "cells": [7, 8, 9], "part": "lower", "side": "middle", "pattern": "濕氣", "text": "第8格下半中間與兩頰晦黃低飽和 → 脾"})
        remember(["spleen"], {"overlay": DAMP_OVERLAY, "patterns": (("實證", 1.8),), "score": 9.0})
        findings.append(f"第8格下半中間（脾）與第7、9格晦黃低S → 脾（{TEACHING_NOTE}）")

    def sub_bias(cell_id: int, sub_id: str) -> str:
        for part in (by_id.get(cell_id) or {}).get("subregions") or []:
            if part.get("id") == sub_id:
                return part.get("bias") or ""
        return ""

    if any(sub_bias(cid, "sclera") == "實熱" for cid in (4, 6)):
        flags.append({"id": "eye_lung_heat", "cells": [4, 6], "subregion": "sclera", "pattern": "實熱", "text": "白睛血絲 → 肺實熱"})
    if any(sub_bias(cid, "sclera") == "濕氣" for cid in (4, 6)):
        flags.append({"id": "eye_damp_yellow", "cells": [4, 6], "subregion": "sclera", "pattern": "濕氣", "text": "白睛晦黃 → 肝膽脾胃濕"})
    if any(sub_bias(cid, "sclera") == "虛寒" for cid in (4, 6)):
        flags.append({"id": "eye_lung_vacuity", "cells": [4, 6], "subregion": "sclera", "pattern": "虛寒", "text": "白睛淡青白 → 肺虛寒"})
    if any(sub_bias(cid, "outer_canthus") == "實熱" or sub_bias(cid, "inner_canthus") == "實熱" for cid in (4, 6)):
        flags.append({"id": "canthus_heart_heat", "cells": [4, 6], "subregion": "outer_canthus", "pattern": "實熱", "text": "眼眥紅 → 心實熱"})
    if any(sub_bias(cid, "outer_canthus") == "虛寒" or sub_bias(cid, "inner_canthus") == "虛寒" for cid in (4, 6)):
        flags.append({"id": "canthus_heart_vacuity", "cells": [4, 6], "subregion": "outer_canthus", "pattern": "虛寒", "text": "眼眥淡白 → 心虛寒"})
    if any(sub_bias(cid, "upper_lid") == "濕氣" or sub_bias(cid, "lower_lid") == "濕氣" for cid in (4, 6)):
        flags.append({"id": "lid_spleen_damp", "cells": [4, 6], "subregion": "lower_lid", "pattern": "濕氣", "text": "眼瞼眶緣晦黃 → 脾胃濕"})
    if any(sub_bias(cid, "inner_lid_proxy") == "虛寒" for cid in (4, 6)):
        flags.append({"id": "inner_lid_spleen_vacuity", "cells": [4, 6], "subregion": "inner_lid_proxy", "pattern": "虛寒", "text": "瞼內淡白 → 脾虛寒"})

    overall = baseline_ycrcb_pattern(complexion_stats)
    # Limit whole-face cold → all organs: require local contrast vs face baseline,
    # or tongue/symptom consensus is handled later in analyze_session.
    if overall and overall.get("bias") in ("實寒", "虛寒"):
        local_cold = [
            cell
            for cell in cells
            if cell.get("bias") in ("實寒", "虛寒") and not cell.get("physical_shadow")
        ]
        contrasted = []
        for cell in local_cold:
            try:
                da = abs(float(cell.get("da") or 0))
                db = abs(float(cell.get("db") or 0))
            except (TypeError, ValueError):
                da = db = 0.0
            if da >= 3.0 or db >= 4.0:
                contrasted.append(cell)
        if len(contrasted) < 2:
            # Keep gate for diffusion control, but never surface threshold jargon to users.
            overall = {
                "bias": "基本色",
                "overlay": None,
                "meaning": "未見明顯偏色",
                "suppressed": True,
                "raw_bias": overall.get("bias"),
                "gate": "local_contrast",
            }
        else:
            # Local contrast present: keep baseline targets only (no all-organ spray).
            remember(list(overall.get("targets") or []), overall)
    elif overall:
        remember(overall.get("targets") or [], overall)
    else:
        overall = {"bias": "基本色", "overlay": None, "meaning": "未見全臉色偏"}

    user_face_meaning = face_user_interpretation(overall, flags, cells, best_overlay)
    overall["meaning"] = user_face_meaning
    if user_face_meaning and user_face_meaning not in _FACE_EMPTY_MEANINGS:
        findings.append(f"臉：{user_face_meaning}（{TEACHING_NOTE}）")
    elif overall.get("suppressed"):
        findings.append(f"臉：未見明顯偏色（{TEACHING_NOTE}）")

    organ_overlays = {organ: filename for organ, (_score, filename, _patterns) in best_overlay.items()}
    marks = [
        {"organ": organ, "pattern": name, "weight": weight}
        for organ, (_score, _filename, patterns) in best_overlay.items()
        for name, weight in patterns
    ]
    colors = {
        "face_color": "基本色",
        "lip_color": strip_color_measurement_prose(lip_color) if lip_color else lip_color,
        "tongue_body_color": None,
        "tongue_coat_color": None,
    }
    measurements = [
        {
            "cell_id": cell["id"],
            "part": "whole",
            "name": cell["name"],
            "organs": cell["organs"],
            "hex": cell["hex"],
            "hsv": cell["hsv"],
            "lab": cell.get("lab"),
            "bias": cell["bias"],
            "meaning": cell.get("meaning"),
            "reading": cell.get("reading"),
            "delta_e": cell.get("delta_e"),
            "health_score": cell.get("health_score"),
        }
        for cell in cells
    ]
    complexion_hsv = compact_hsv(intra_stats)
    complexion_lab = compact_lab(intra_stats)
    measurements.append(
        {
            "cell_id": 0,
            "part": "complexion",
            "name": "基本色",
            "organs": "1,2,3,5,7,8,9,10,11",
            "hex": base_hex,
            "hsv": complexion_hsv,
            "lab": complexion_lab,
            "bias": "基本色",
            "meaning": "臉色基準",
            "reading": c_text,
        }
    )
    face_grid = {
        "rows": 4,
        "cols": 3,
        "layout": "4x3",
        "numbering": "row4 visual 10 | 12 lips | 11",
        "regions": {
            "cell5_upper": FACE_CELL5_UPPER_BOX,
            "cell8": FACE_CELL8_BOX,
            "zones": [
                {
                    "id": zone["id"],
                    "organs": zone["organs"],
                    "part": zone["part"],
                    "side": zone["side"],
                    "box": zone["box"],
                }
                for zone in FACE_CELL8_ZONES
            ],
        },
        "cell_mapping": FACE_CELL_MAPPING,
        "cells": cells,
        "measurements": measurements,
        "marks": marks,
        "flags": flags,
        "organ_overlays": organ_overlays,
        "complexion": {
            "hex": base_hex,
            "hsv": complexion_hsv,
            "lab": complexion_lab,
            "S": round(intra_stats.get("s", 0), 3),
            "baseline_lab": compact_lab(lab_base),
            "bias": overall.get("bias") if overall.get("overlay") else "基本色",
            "pattern": overall.get("bias") if overall.get("overlay") else "基本色",
            "interpretation": strip_color_measurement_prose(
                str(overall.get("meaning") or user_face_meaning or "")
            ),
            "organ_summary": user_face_meaning,
            # Unfiltered face organ brief for detail / empty-bias summary fallback.
            "organ_brief": user_face_meaning,
            "included_cells": list(COMPLEXION_CELL_IDS),
            "excluded_cells": list(COMPLEXION_EXCLUDED_IDS),
            "baseline_source": base_source,
            "teaching_normal": {**FACE_NORMAL_LAB, "classes": [
                {"id": spec["id"], "label": spec["label"], "hex": spec["hex"], "centroid": spec["centroid"]}
                for spec in FACE_COLOR_CLASSES
            ]},
            "thresholds": face_thresh,
        },
        "color_health": color_health,
        "disclaimer": TEACHING_NOTE,
        "online_calib": {
            "thresh_applied": bool(face_thresh.get("_online_applied")),
            "n": int((online_calib or {}).get("n") or 0),
        },
    }
    face_grid = sanitize_user_prose_tree(face_grid)
    findings = [strip_color_measurement_prose(str(item)) for item in findings]
    colors = {
        key: strip_color_measurement_prose(str(val)) if isinstance(val, str) else val
        for key, val in colors.items()
    }
    return face_grid, findings, colors


# Photo orientation: tongue tip toward BOTTOM (lips), root toward TOP.
# User listed 上中下左右 (5). The 6th layer is whole-tongue coating overlay,
# not a sixth spatial tile (中 is not split into 中上/中下).
# Equal height 0.28. 左右 share 中. 上 spans the outer edges of 左右.
# The stack is shifted up by half a cell (0.14) from 上's previous top 0.22.
TONGUE_ZONE_LAYOUT = [
    {"id": "top", "label": "上", "organs": "腎", "anatomy": "舌根", "left": 0.02, "top": 0.08, "right": 0.98, "bottom": 0.36},
    {"id": "center", "label": "中", "organs": "脾胃", "anatomy": "舌中", "left": 0.28, "top": 0.36, "right": 0.72, "bottom": 0.64},
    {"id": "bottom", "label": "下", "organs": "心肺", "anatomy": "舌尖", "left": 0.22, "top": 0.64, "right": 0.78, "bottom": 0.92},
    {"id": "left", "label": "左", "organs": "肝膽", "anatomy": "舌左邊", "left": 0.02, "top": 0.36, "right": 0.28, "bottom": 0.64},
    {"id": "right", "label": "右", "organs": "肝膽", "anatomy": "舌右邊", "left": 0.72, "top": 0.36, "right": 0.98, "bottom": 0.64},
]
TONGUE_COAT_BOX = {"left": 0.24, "top": 0.16, "right": 0.76, "bottom": 0.74}
TONGUE_SIXTH_NOTE = "使用者列上中下左右五塊；第六層為全舌舌苔疊加（非再切一塊空間）。中區不拆中上／中下。"
TONGUE_TIP_HEAT_FLAG = "心肺區偏紅，提示心火偏旺"
TONGUE_ZONE_TARGETS = {
    "top": ("kidney",),
    "center": ("spleen",),
    "bottom": ("heart", "lung"),
    "left": ("liver", "gallbladder"),
    "right": ("liver", "gallbladder"),
}
# Intra-image relative Lab/HSV teaching thresholds (CIELAB units unless noted).
TONGUE_LAB_THRESHOLDS = {
    "baseline": "whole_tongue_median_Lab; tip also vs mid-zone; center coat vs non-center peers",
    "tip_heat_da_vs_center": 4.0,
    "tip_heat_da_vs_baseline": 3.0,
    "tip_speckle_da_vs_tip_median": 8.0,
    "tip_speckle_min_ratio": 0.02,
    "tip_speckle_max_ratio": 0.22,
    "tip_vacuity_dL_vs_baseline": 8.0,
    "tip_vacuity_da_vs_baseline": -4.0,
    "center_cold_abs_b": 8.0,
    "center_cold_db_vs_peer": 1.5,
    "center_cold_dL_vs_peer": 4.0,
    "center_cold_s_max": 0.22,
    "center_heat_db_vs_peer": 6.0,
    "center_scorch_dL_vs_peer": -5.0,
    "body_red_da": 4.0,
    # Normal tongue pink is #FFB6C1 (a*~28) through #F2B2B7 (a*~25) and #E88B95 (a*~37).
    # 偏紅 starts past that flesh-red end, so a red hue alone is not heat.
    "body_heat_a_min": 41.0,
    "body_heat_red_ratio": 0.45,
    "body_pale_da": -4.0,
    "body_stasis_db": -6.0,
    "coat_yellow_db": 5.0,
    "delta_a_tip_minus_center": 4.0,
    "side_heat_da_vs_center": 4.0,
    "side_purple_db_vs_center": -3.5,
    "side_pale_da_vs_center": -4.0,
    "side_thin_aspect": 0.52,
    "root_peel_coat_max": 0.18,
    "root_peel_coat_gap": 0.20,
    "root_yin_da": 8.0,
    "root_yin_a_min": 40.0,
    "root_yin_dL_gap": 8.0,
    "root_thick_coat_min": 0.55,
    "root_yang_coat_s_max": 0.28,
    "root_yang_coat_b_max": 16.0,
    "root_yang_dL_vs_center": 6.0,
    "root_yang_da_vs_center": -4.0,
    "coat_yellow_b": 18.0,
    "coat_scorch_b": 28.0,
    "coat_yellow_L_low": 58.0,
    "coat_yellow_L_high": 78.0,
    "coat_white_b": 10.0,
    "coat_white_L": 72.0,
    "coat_mirror_a": 28.0,
    "coat_mirror_ratio_max": 0.12,
    "coat_thick_energy": 0.35,
    "coat_smooth_energy": 0.55,
    "coat_crack_contrast": 9.0,
    "coat_greasy_highlight_max": 0.03,
    "coat_slip_highlight_min": 0.04,
    "coat_mirror_highlight_min": 0.03,
    "seg_white_s_rel": 0.85,
    "seg_white_s_cap": 0.20,
    "seg_yellow_db": 6.0,
    "seg_yellow_dL_floor": -8.0,
    "seg_body_da": 6.0,
    "seg_body_s_min": 0.28,
    "morph_kernel": 3,
    "min_mask_pixels": 8,
}


def _channel_pack(stats: dict[str, float]) -> dict[str, Any]:
    hsv = compact_hsv(stats)
    return {
        "hex": hex_from_stats(stats),
        "hsv": hsv,
        "lab": compact_lab(stats),
        "S": hsv["saturation"],
        "pixel_count": int(stats.get("pixel_count", 0)),
    }


def tongue_body_reading(stats: dict[str, float]) -> tuple[str, str]:
    a_star = float(stats.get("a_star") or 0)
    past_flesh = a_star >= TONGUE_LAB_THRESHOLDS["body_heat_a_min"]
    if past_flesh and stats["red_ratio"] > TONGUE_LAB_THRESHOLDS["body_heat_red_ratio"]:
        return "偏紅", "實熱證"
    if stats["white_ratio"] > 0.22 or stats["pale_ratio"] > 0.28:
        return "偏白", "虛寒證"
    return "中性", "舌質未見明顯紅白偏色"


def tongue_coat_reading(stats: dict[str, float]) -> tuple[str, str]:
    grayish = stats.get("gray_ratio", 0) + stats.get("dark_ratio", 0)
    if grayish > 0.16 and stats["v"] < 0.48:
        return "黑灰苔", "實寒證"
    if stats["yellow_ratio"] > 0.16:
        return "黃苔", "實熱"
    if stats["white_ratio"] < 0.12:
        return "白苔很少", "胃虛"
    return "苔色中性", "未見黃／黑灰／少白苔"


def tongue_body_from_lab(stats: dict[str, float], baseline: dict[str, float]) -> tuple[str, str]:
    if stats.get("pixel_count", 0) < TONGUE_LAB_THRESHOLDS["min_mask_pixels"]:
        return tongue_body_reading(stats) if stats.get("pixel_count", 0) else ("中性", "舌質像素不足")
    da = stats["a_star"] - baseline["a_star"]
    db = stats["b_star"] - baseline["b_star"]
    dL = stats["L"] - baseline["L"]
    if db <= TONGUE_LAB_THRESHOLDS["body_stasis_db"] and da >= 1.0:
        return "偏青紫", "血瘀傾向"
    if da >= TONGUE_LAB_THRESHOLDS["body_red_da"] and stats["a_star"] >= TONGUE_LAB_THRESHOLDS["body_heat_a_min"]:
        return "偏紅", "實熱證"
    if da <= TONGUE_LAB_THRESHOLDS["body_pale_da"] and dL >= 3.0:
        return "偏白", "虛寒證"
    return tongue_body_reading(stats)


def tongue_coat_from_lab(stats: dict[str, float], peer: dict[str, float]) -> tuple[str, str]:
    hsv_bias, hsv_meaning = tongue_coat_reading(stats)
    if hsv_bias == "黑灰苔":
        return hsv_bias, hsv_meaning
    if stats.get("pixel_count", 0) >= TONGUE_LAB_THRESHOLDS["min_mask_pixels"]:
        db = stats["b_star"] - peer["b_star"]
        dL = stats["L"] - peer["L"]
        if db >= TONGUE_LAB_THRESHOLDS["center_heat_db_vs_peer"] and dL <= TONGUE_LAB_THRESHOLDS["center_scorch_dL_vs_peer"]:
            return "焦黃苔", "熱盛傷津"
        if db >= TONGUE_LAB_THRESHOLDS["coat_yellow_db"]:
            return "黃苔", "實熱"
    return hsv_bias, hsv_meaning


def tongue_surface_metrics(seg: dict[str, Any]) -> dict[str, float]:
    """LAB plus texture. Energy is GLCM uniformity (thick or smooth); contrast is cracks; highlights are sheen."""
    rgb = seg["rgb"]
    lab = seg["lab"]
    width, height = seg["width"], seg["height"]
    total = max(1, width * height)
    bins = 8
    hist = [[0] * bins for _ in range(bins)]
    pairs = 0
    contrast_sum = 0.0
    highlight_n = 0
    light = [px[0] for px in lab]

    def level(value: float) -> int:
        return min(bins - 1, max(0, int(value / 100.0 * bins)))

    for y in range(height):
        row = y * width
        for x in range(width):
            i = row + x
            lv = light[i]
            neigh: list[float] = []
            if x + 1 < width:
                rv = light[i + 1]
                contrast_sum += abs(lv - rv)
                pairs += 1
                hist[level(lv)][level(rv)] += 1
                neigh.append(rv)
            if y + 1 < height:
                dv = light[i + width]
                contrast_sum += abs(lv - dv)
                pairs += 1
                hist[level(lv)][level(dv)] += 1
                neigh.append(dv)
            if x > 0:
                neigh.append(light[i - 1])
            if y > 0:
                neigh.append(light[i - width])
            if not neigh:
                continue
            local = sum(neigh) / len(neigh)
            _h, sat, _v = rgb_to_hsv_pixel(*rgb[i])
            if lv >= local + 8 and lv >= 68 and sat <= 0.28:
                highlight_n += 1
    energy = 0.0
    if pairs:
        for row_hist in hist:
            for count in row_hist:
                share = count / pairs
                energy += share * share
    coat = seg["coat_stats"]
    body = seg["body_stats"]
    whole = seg["all_stats"]
    body_n = float(body.get("pixel_count") or 0)
    coat_n = float(coat.get("pixel_count") or 0)
    return {
        "coat_ratio": coat.get("pixel_count", 0) / total,
        "coating_ratio": coat_n / max(1.0, body_n + coat_n),
        "coat_L": coat.get("L", 0.0),
        "coat_a": coat.get("a_star", 0.0),
        "coat_b": coat.get("b_star", 0.0),
        "coat_s": coat.get("s", 0.0),
        "body_L": body.get("L", 0.0),
        "body_a": body.get("a_star", 0.0),
        "all_L": whole.get("L", 0.0),
        "all_b": whole.get("b_star", 0.0),
        "energy": energy,
        "contrast": contrast_sum / pairs if pairs else 0.0,
        "highlight": highlight_n / total,
    }


def classify_tongue_coat_appearance(metrics: dict[str, float]) -> dict[str, Any] | None:
    """Four coat appearances from LAB color plus thickness, cracks, and sheen."""
    t = TONGUE_LAB_THRESHOLDS
    coat_ratio = metrics["coat_ratio"]
    coating_ratio = metrics.get("coating_ratio", coat_ratio)
    energy = metrics["energy"]
    contrast = metrics["contrast"]
    highlight = metrics["highlight"]
    # A coat that fills the frame has no pink body to segment against, so use the whole surface.
    covered = coating_ratio >= TONGUE_MIRROR_COAT_MAX or coat_ratio >= 0.15
    color_L = metrics["coat_L"] if covered else metrics["all_L"]
    color_b = metrics["coat_b"] if covered else metrics["all_b"]
    mirror = coating_ratio < TONGUE_MIRROR_COAT_MAX and (
        metrics["body_a"] >= t["coat_mirror_a"]
        or energy >= t["coat_smooth_energy"]
        or highlight >= t["coat_mirror_highlight_min"]
        or coating_ratio <= 0.05
    )
    if mirror:
        return {
            "bias": "光剝無苔",
            "meaning": "胃陰枯竭、全身大虛",
            "overlay": "weak-hot.png",
            "patterns": (("虛證", 2.0), ("熱證", 1.4)),
            "targets": ("stomach",),
            "score": 9.0,
        }
    yellow_dry = (
        color_b >= t["coat_scorch_b"]
        and color_L <= t["coat_yellow_L_low"]
        and contrast >= t["coat_crack_contrast"]
        and highlight <= t["coat_greasy_highlight_max"]
    )
    if yellow_dry:
        return {
            "bias": "黃燥裂苔",
            "meaning": "實熱亢盛、熱極傷津",
            "overlay": "strong-hot.png",
            "patterns": (("熱證", 2.2), ("實證", 1.8)),
            "targets": ("stomach", "large_intestine"),
            "score": 9.0,
        }
    yellow_greasy = (
        color_b >= t["coat_yellow_b"]
        and t["coat_yellow_L_low"] < color_L <= t["coat_yellow_L_high"]
        and energy >= t["coat_thick_energy"]
        and contrast < t["coat_crack_contrast"]
        and highlight <= t["coat_greasy_highlight_max"]
    )
    if yellow_greasy:
        return {
            "bias": "黃厚膩苔",
            "meaning": "胃腸濕熱、積食化火",
            "overlay": "strong-hot.png",
            "patterns": (("熱證", 2.0), ("實證", 1.6)),
            "damp": True,
            "targets": ("stomach", "large_intestine"),
            "score": 9.0,
        }
    white_slip = (
        abs(color_b) <= t["coat_white_b"]
        and color_L >= t["coat_white_L"]
        and energy >= t["coat_thick_energy"]
        and highlight >= t["coat_slip_highlight_min"]
        and metrics["body_a"] < t["coat_mirror_a"]
    )
    if white_slip:
        return {
            "bias": "白厚滑苔",
            "meaning": "胃虛寒、寒濕內停",
            "overlay": "weak-cold.png",
            "patterns": (("虛證", 1.8), ("寒證", 2.0)),
            "targets": ("stomach",),
            "score": 9.0,
        }
    return None


def _coat_feature_text(metrics: dict[str, float]) -> str:
    """Clinical coat look only — no L*a*b* / texture teaching numbers for users."""
    covered = metrics["coat_ratio"] >= 0.15
    if not covered:
        return "苔偏少"
    return "苔象已察"


def _speckle_ratio(a_vals: list[float], extra: float) -> float:
    if not a_vals:
        return 0.0
    med = _median(a_vals)
    return sum(1 for value in a_vals if value >= med + extra) / float(len(a_vals))


def _morph_open_close(mask_img: Image.Image, kernel: int) -> Image.Image:
    opened = mask_img.filter(ImageFilter.MinFilter(kernel)).filter(ImageFilter.MaxFilter(kernel))
    return opened.filter(ImageFilter.MaxFilter(kernel)).filter(ImageFilter.MinFilter(kernel))


def _box_xy(spec: dict[str, float], width: int, height: int) -> tuple[int, int, int, int]:
    x0 = max(0, int(spec["left"] * width))
    y0 = max(0, int(spec["top"] * height))
    x1 = min(width, max(x0 + 1, int(spec["right"] * width)))
    y1 = min(height, max(y0 + 1, int(spec["bottom"] * height)))
    return x0, y0, x1, y1


def _gather_masked(
    rgb: list[tuple[int, int, int]],
    lab: list[tuple[float, float, float]],
    coat_mask: list[int],
    width: int,
    height: int,
    spec: dict[str, float],
    want_coat: bool | None,
) -> tuple[dict[str, float], list[float]]:
    x0, y0, x1, y1 = _box_xy(spec, width, height)
    picked_rgb: list[tuple[int, int, int]] = []
    picked_lab: list[tuple[float, float, float]] = []
    a_vals: list[float] = []
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            idx = row + x
            is_coat = coat_mask[idx] >= 128
            if want_coat is None or is_coat is want_coat:
                picked_rgb.append(rgb[idx])
                picked_lab.append(lab[idx])
                a_vals.append(lab[idx][1])
    return _stats_from_rgb_lab(picked_rgb, picked_lab), a_vals


def segment_tongue_body_coat(image: Image.Image) -> dict[str, Any]:
    """ML-free coat vs body split: S + b* + L* thresholds, then 3×3 open/close."""
    work = _thumbnail_rgb(image, 160)
    width, height = work.size
    rgb = list(work.getdata())
    lab = [(L * 100.0 / 255.0, a - 128.0, bch - 128.0) for L, a, bch in work.convert("LAB").getdata()]
    hsvs = [rgb_to_hsv_pixel(*pixel) for pixel in rgb]
    s_med = _median([item[1] for item in hsvs])
    l_med = _median([item[0] for item in lab])
    a_med = _median([item[1] for item in lab])
    b_med = _median([item[2] for item in lab])
    s_white = max(TONGUE_LAB_THRESHOLDS["seg_white_s_cap"], s_med * TONGUE_LAB_THRESHOLDS["seg_white_s_rel"])
    raw = []
    for (_h, sat, _v), (light, a_star, b_star) in zip(hsvs, lab):
        white = sat <= s_white and light >= l_med
        yellow = (b_star - b_med) >= TONGUE_LAB_THRESHOLDS["seg_yellow_db"] and light >= l_med + TONGUE_LAB_THRESHOLDS["seg_yellow_dL_floor"]
        strong_body = (a_star - a_med) >= TONGUE_LAB_THRESHOLDS["seg_body_da"] and sat >= TONGUE_LAB_THRESHOLDS["seg_body_s_min"]
        raw.append(255 if (white or yellow) and not strong_body else 0)
    coat_img = Image.new("L", (width, height))
    coat_img.putdata(raw)
    if sum(1 for value in raw if value) >= TONGUE_LAB_THRESHOLDS["min_mask_pixels"]:
        coat_img = _morph_open_close(coat_img, int(TONGUE_LAB_THRESHOLDS["morph_kernel"]))
    coat_mask = list(coat_img.getdata())
    body_stats, _ = _gather_masked(rgb, lab, coat_mask, width, height, {"left": 0, "top": 0, "right": 1, "bottom": 1}, False)
    coat_stats, _ = _gather_masked(rgb, lab, coat_mask, width, height, {"left": 0, "top": 0, "right": 1, "bottom": 1}, True)
    all_stats = _stats_from_rgb_lab(rgb, lab)
    total = max(1, width * height)
    body_n = float(body_stats.get("pixel_count") or 0)
    coat_n = float(coat_stats.get("pixel_count") or 0)
    return {
        "width": width,
        "height": height,
        "rgb": rgb,
        "lab": lab,
        "coat_mask": coat_mask,
        "body_stats": body_stats,
        "coat_stats": coat_stats,
        "all_stats": all_stats,
        "body_ratio": round(body_n / total, 3),
        "coat_ratio": round(coat_n / total, 3),
        "coating_ratio": round(coat_n / max(1.0, body_n + coat_n), 3),
        "coating_ratio_def": TONGUE_COATING_RATIO_DEF,
        "s_median": round(s_med, 3),
        "L_median": round(l_med, 1),
        "a_median": round(a_med, 1),
        "b_median": round(b_med, 1),
        "method": "hsv_lab_S_b_L_threshold_then_morph_open_close",
    }


def _lab_baseline(stats: dict[str, float]) -> dict[str, float]:
    return {
        "L": stats.get("L_median", stats.get("L", 0)),
        "a_star": stats.get("a_median", stats.get("a_star", 0)),
        "b_star": stats.get("b_median", stats.get("b_star", 0)),
        "s": stats.get("s", 0),
    }


def _uterus_stasis_spot_ratio(seg: dict[str, Any], spec: dict[str, float]) -> float:
    """Share of upper-zone tongue-body pixels that are darker and bluer, or darker and redder, than the zone median."""
    x0, y0, x1, y1 = _box_xy(spec, seg["width"], seg["height"])
    labs: list[tuple[float, float, float]] = []
    width = seg["width"]
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            idx = row + x
            if seg["coat_mask"][idx] >= 128:
                continue
            labs.append(seg["lab"][idx])
    if len(labs) < 12:
        return 0.0
    med_l = _median([pixel[0] for pixel in labs])
    med_a = _median([pixel[1] for pixel in labs])
    med_b = _median([pixel[2] for pixel in labs])
    spots = 0
    for light, a_star, b_star in labs:
        dark_purple = light <= med_l - 8 and b_star <= med_b - 5
        dark_red = light <= med_l - 10 and a_star >= med_a + 6
        if dark_purple or dark_red:
            spots += 1
    return spots / float(len(labs))


def _uterus_tongue_block(
    label: str,
    source: str,
    api_pattern: str,
    overlay: str,
    patterns: tuple[tuple[str, float], ...],
    strength: float,
    note: str,
) -> dict[str, Any]:
    delta = round(6 + 12 * max(0.15, min(1.0, strength)), 2)
    return {
        "label": label,
        "source": source,
        "organs": ["uterus"],
        "delta_e": delta,
        "class_label": api_pattern,
        "api_pattern": api_pattern,
        "overlay": overlay,
        "patterns": patterns,
        "note": note,
    }


def uterus_tongue_blocks(
    top: dict[str, Any],
    center_body: dict[str, float],
    other_coat_ratio: float,
    spot_ratio: float,
    female: bool,
) -> list[dict[str, Any]]:
    """Upper tongue zone only. A photo cannot confirm pelvic disease."""
    if not female or not top:
        return []
    normal = TONGUE_BODY_NORMAL
    body = top["raw_body"] if top.get("raw_body_count", 0) >= TONGUE_LAB_THRESHOLDS["min_mask_pixels"] else {}
    coat = top["raw_coat"] if top.get("raw_coat_count", 0) >= TONGUE_LAB_THRESHOLDS["min_mask_pixels"] else None
    all_n = max(1.0, float((top.get("all") or {}).get("pixel_count") or 1))
    coat_ratio = float(top.get("raw_coat_count") or 0) / all_n
    scant = coat_ratio <= TONGUE_LAB_THRESHOLDS["root_peel_coat_max"] or (
        coat_ratio <= 0.22 and other_coat_ratio >= coat_ratio + TONGUE_LAB_THRESHOLDS["root_peel_coat_gap"]
    )
    blocks: list[dict[str, Any]] = []
    body_ready = float(body.get("pixel_count") or 0) >= TONGUE_LAB_THRESHOLDS["min_mask_pixels"]
    body_pattern = ""
    if body_ready:
        a_star = float(body.get("a_star") or 0)
        b_star = float(body.get("b_star") or 0)
        light = float(body.get("L") or 0)
        da_center = a_star - float(center_body.get("a_star") or a_star)
        purple = (
            b_star <= normal["b_star"] - 7
            or float(body.get("purple_ratio") or 0) >= 0.10
            or (b_star - float(center_body.get("b_star") or b_star) <= -6 and b_star <= 8)
        )
        dark_red = (a_star >= 26 and light <= 40) or (
            float(body.get("dark_ratio") or 0) >= 0.15 and a_star >= 22 and light <= 46
        )
        spots = 0.02 <= spot_ratio <= 0.35
        bright_red = a_star >= 36 and light >= 48 and b_star >= 8
        deep_red = a_star >= 42 and light >= 40 and b_star >= 6
        pale = a_star <= 16 or (a_star <= 18 and light >= 62) or (
            da_center <= -6 and a_star <= 18 and light >= float(center_body.get("L") or light)
        )
        if purple or dark_red or spots:
            kind = "瘀斑瘀點" if spots and not (purple or dark_red) else "暗紅、青紫或瘀斑瘀點"
            blocks.append(
                _uterus_tongue_block(
                    "tongue-uterus-stasis",
                    "body",
                    "實證寒證",
                    "strong-cold.png",
                    (("實證", 1.6), ("寒證", 1.6)),
                    max(spot_ratio * 4, (40 - light) / 20, (normal["b_star"] - b_star) / 12),
                    f"上區舌質{kind} → 子宮血瘀，計為實寒",
                )
            )
            body_pattern = "實寒"
        elif (bright_red or deep_red or a_star >= 34) and scant:
            blocks.append(
                _uterus_tongue_block(
                    "tongue-uterus-yin-heat",
                    "body",
                    "虛證熱證",
                    "weak-hot.png",
                    (("虛證", 1.6), ("熱證", 1.6)),
                    (a_star - normal["a_star"]) / 18,
                    "上區舌紅而少苔或無苔 → 子宮虛熱",
                )
            )
            body_pattern = "虛熱"
        elif bright_red or deep_red:
            blocks.append(
                _uterus_tongue_block(
                    "tongue-uterus-excess-heat",
                    "body",
                    "實證熱證",
                    "strong-hot.png",
                    (("實證", 1.6), ("熱證", 1.6)),
                    (a_star - normal["a_star"]) / 18,
                    "上區舌質鮮紅或深紅 → 子宮實熱",
                )
            )
            body_pattern = "實熱"
        elif pale:
            blocks.append(
                _uterus_tongue_block(
                    "tongue-uterus-pale",
                    "body",
                    "虛證寒證",
                    "weak-cold.png",
                    (("虛證", 1.6), ("寒證", 1.6)),
                    (normal["a_star"] - a_star) / 14,
                    "上區舌質淡白、無血色 → 子宮虛寒",
                )
            )
            body_pattern = "虛寒"
    if coat is not None and coat_ratio >= 0.45:
        coat_b = float(coat.get("b_star") or 0)
        coat_l = float(coat.get("L") or 0)
        coat_s = float(coat.get("s") or 1)
        if coat_b >= TONGUE_LAB_THRESHOLDS["coat_yellow_b"] and 55 <= coat_l <= 82:
            blocks.append(
                _uterus_tongue_block(
                    "tongue-uterus-damp-heat",
                    "coat",
                    "濕熱證",
                    DAMP_OVERLAY,
                    (("實證", 1.5),),
                    (coat_b - TONGUE_COAT_NORMAL["b_star"]) / 16,
                    "上區黃膩苔 → 子宮濕熱（教學對應濕熱蘊結；不能由照片判斷盆腔炎、子宮內膜炎或多囊性卵巢症候群）",
                )
            )
        elif coat_l >= TONGUE_LAB_THRESHOLDS["coat_white_L"] and coat_b <= 14 and coat_s <= 0.32:
            blocks.append(
                _uterus_tongue_block(
                    "tongue-uterus-damp-cold",
                    "coat",
                    "寒濕證",
                    DAMP_OVERLAY,
                    (("實證", 1.5),),
                    coat_ratio,
                    "上區白膩苔 → 子宮寒濕（寒濕阻滯）",
                )
            )
    elif scant and body_pattern not in ("虛熱", "虛寒"):
        blocks.append(
            _uterus_tongue_block(
                "tongue-uterus-yin-blood",
                "coat",
                "虛證熱證" if body_ready and float(body.get("a_star") or 0) >= 28 else "虛證寒證",
                "weak-hot.png" if body_ready and float(body.get("a_star") or 0) >= 28 else "weak-cold.png",
                (("虛證", 1.8), ("熱證", 1.4)) if body_ready and float(body.get("a_star") or 0) >= 28 else (("虛證", 1.8), ("寒證", 1.4)),
                0.55 + max(0.0, 0.22 - coat_ratio),
                "上區少苔、剝落苔或無苔 → 子宮陰血極度虧虛",
            )
        )
    return blocks


def analyze_tongue_grid(
    image: Image.Image,
    female: bool = False,
    severe_gate: bool = False,
    online_calib: dict[str, Any] | None = None,
    device_key: str | None = None,
    micro_cct_k: float | int | None = None,
) -> tuple[dict[str, Any], list[str], dict[str, str | None]]:
    from .color_calib_online import apply_threshold_adjustments
    from .color_temp_capture import apply_lab_offset_to_stats, resolve_lab_offset

    findings: list[str] = []
    marks: list[dict[str, Any]] = []
    best_overlay: dict[str, tuple[float, str, tuple[tuple[str, float], ...]]] = {}
    thresh = apply_threshold_adjustments(
        TONGUE_LAB_THRESHOLDS, online_calib, modality="tongue"
    )
    cam_kind = "phone" if (device_key or "").lower().startswith("android:") else None
    tongue_offset = resolve_lab_offset(
        device_key=device_key, camera_kind=cam_kind, modality="tongue", cct_k=micro_cct_k
    )
    coat_offset = resolve_lab_offset(
        device_key=device_key, camera_kind=cam_kind, modality="coating", cct_k=micro_cct_k
    )
    seg = segment_tongue_body_coat(image)
    if isinstance(seg.get("body_stats"), dict):
        seg["body_stats"] = apply_lab_offset_to_stats(seg["body_stats"], tongue_offset)
    if isinstance(seg.get("coat_stats"), dict):
        seg["coat_stats"] = apply_lab_offset_to_stats(seg["coat_stats"], coat_offset)
    if isinstance(seg.get("all_stats"), dict):
        seg["all_stats"] = apply_lab_offset_to_stats(seg["all_stats"], tongue_offset)
    baseline = _lab_baseline(seg["all_stats"])
    coating_ratio = float(seg.get("coating_ratio") or tongue_coating_ratio(seg))

    def remember(
        targets: tuple[str, ...],
        overlay: str | None,
        patterns: tuple[tuple[str, float], ...],
        score: float,
        source: str = "body",
    ) -> None:
        for name, weight in patterns:
            for organ in targets:
                marks.append({"organ": organ, "pattern": name, "weight": weight, "source": source})
        if not overlay:
            return
        for organ in targets:
            previous = best_overlay.get(organ)
            if previous is None or score > previous[0]:
                best_overlay[organ] = (score, overlay, patterns)

    def zone_layers(spec: dict[str, Any]) -> dict[str, Any]:
        all_stats, all_a = _gather_masked(seg["rgb"], seg["lab"], seg["coat_mask"], seg["width"], seg["height"], spec, None)
        body_stats, body_a = _gather_masked(seg["rgb"], seg["lab"], seg["coat_mask"], seg["width"], seg["height"], spec, False)
        coat_stats, _coat_a = _gather_masked(seg["rgb"], seg["lab"], seg["coat_mask"], seg["width"], seg["height"], spec, True)
        raw_body_count = body_stats.get("pixel_count", 0)
        raw_coat_count = coat_stats.get("pixel_count", 0)
        raw_body = body_stats
        raw_coat = coat_stats
        if raw_body_count < thresh["min_mask_pixels"]:
            body_stats, body_a = all_stats, all_a
        if raw_coat_count < thresh["min_mask_pixels"]:
            coat_stats = all_stats
        return {
            "all": all_stats,
            "body": body_stats,
            "coat": coat_stats,
            "body_a": body_a,
            "raw_body": raw_body,
            "raw_coat": raw_coat,
            "raw_body_count": raw_body_count,
            "raw_coat_count": raw_coat_count,
        }

    packed: dict[str, dict[str, Any]] = {spec["id"]: zone_layers(spec) for spec in TONGUE_ZONE_LAYOUT}
    body_blocks: list[dict[str, Any]] = []
    coat_blocks: list[dict[str, Any]] = []
    peer_coats = [packed[zid]["coat"] for zid in ("top", "left", "right", "bottom") if zid in packed]
    peer = average_stats(peer_coats) if peer_coats else seg["all_stats"]
    center_coat = packed["center"]["coat"]
    tip_body = packed["bottom"]["body"]
    center_body = packed["center"]["body"]
    if center_body.get("pixel_count", 0) < thresh["min_mask_pixels"]:
        center_body = packed["center"]["all"]
    if tip_body.get("pixel_count", 0) < thresh["min_mask_pixels"]:
        tip_body = packed["bottom"]["all"]
    delta_a = round(tip_body["a_star"] - center_body["a_star"], 2)
    tip_heat_flag = delta_a >= thresh["delta_a_tip_minus_center"]
    speckle = _speckle_ratio(packed["bottom"]["body_a"], thresh["tip_speckle_da_vs_tip_median"])
    tongue_aspect = image.width / max(1, image.height)
    thin_tongue = tongue_aspect <= thresh["side_thin_aspect"]
    side_flags: list[str] = []
    root_flags: list[str] = []

    zones: list[dict[str, Any]] = []
    for spec in TONGUE_ZONE_LAYOUT:
        layers = packed[spec["id"]]
        body_stats = layers["body"]
        coat_stats = layers["coat"]
        bias, meaning = tongue_body_from_lab(body_stats, baseline)
        interpretation = f"{spec['label']}（{spec['organs']}）舌質{bias} → {meaning}"
        zone_findings: list[str] = []

        if spec["id"] == "bottom":
            da_center = tip_body["a_star"] - center_body["a_star"]
            da_base = tip_body["a_star"] - baseline["a_star"]
            dL_base = tip_body["L"] - baseline["L"]
            vacuity = dL_base >= thresh["tip_vacuity_dL_vs_baseline"] and da_base <= thresh["tip_vacuity_da_vs_baseline"]
            heat = da_center >= thresh["tip_heat_da_vs_center"] and da_base >= thresh["tip_heat_da_vs_baseline"]
            dots = thresh["tip_speckle_min_ratio"] <= speckle <= thresh["tip_speckle_max_ratio"]
            if heat:
                bias, meaning = "偏紅", "心火盛（實熱）"
                extra = "，點刺" if dots else ""
                interpretation = f"舌尖偏紅{extra} → 心火盛（實熱）"
                zone_findings.append(interpretation)
                remember(("heart",), "strong-hot.png", (("熱證", 2.2), ("實證", 1.6)), 8.0)
                remember(("lung",), "strong-hot.png", (("熱證", 1.2),), 5.0)
                if dots:
                    remember(("heart",), "strong-hot.png", (("熱證", 0.8),), 3.0)
            elif vacuity:
                bias, meaning = "淡白無血色", "心肺氣虛（虛寒）"
                interpretation = "舌尖淡白無血色 → 心肺氣虛（虛寒）"
                zone_findings.append(interpretation)
                remember(("heart", "lung"), "weak-cold.png", (("虛證", 2.0), ("寒證", 1.6)), 8.0)
        elif spec["id"] == "center":
            db_peer = center_coat["b_star"] - peer["b_star"]
            dL_peer = center_coat["L"] - peer["L"]
            s_center = center_coat["s"]
            heat_coat = db_peer >= thresh["center_heat_db_vs_peer"]
            cold_coat = (
                abs(center_coat["b_star"]) <= thresh["center_cold_abs_b"]
                and db_peer <= thresh["center_cold_db_vs_peer"]
                and dL_peer >= thresh["center_cold_dL_vs_peer"]
                and s_center <= thresh["center_cold_s_max"]
            )
            if heat_coat:
                scorch = dL_peer <= thresh["center_scorch_dL_vs_peer"]
                bias = "焦黃苔" if scorch else "黃苔"
                meaning = "胃腸實熱／濕熱（熱盛傷津）" if scorch else "胃腸實熱／濕熱"
                interpretation = f"舌中{bias} → {meaning}"
                zone_findings.append(interpretation)
                remember(("stomach", "large_intestine"), "strong-hot.png", (("熱證", 2.0), ("實證", 1.6)), 8.0, "coat")
                remember(("gallbladder",), "strong-hot.png", (("熱證", 1.3),), 4.0, "coat")
                if not scorch:
                    remember(("stomach",), DAMP_OVERLAY, (("熱證", 1.4), ("實證", 1.2)), 9.0, "coat")
            elif cold_coat:
                bias, meaning = "白厚苔", "胃虛寒（寒濕）"
                interpretation = "舌中白厚苔 → 胃虛寒（寒濕）"
                zone_findings.append(interpretation)
                remember(("stomach",), "weak-cold.png", (("虛證", 1.8), ("寒證", 2.0)), 8.0, "coat")
            else:
                coat_bias, coat_meaning = tongue_coat_from_lab(center_coat, peer)
                if coat_bias != "苔色中性":
                    bias, meaning = coat_bias, coat_meaning
                    interpretation = (
                        f"中（脾胃／舌中）主要觀察舌苔 {coat_bias} → {coat_meaning}（{TEACHING_NOTE}）"
                    )
                    zone_findings.append(interpretation)
        elif spec["id"] == "top":
            root_n = max(1.0, layers["all"].get("pixel_count", 1))
            root_coat_ratio = layers["raw_coat_count"] / root_n
            other_ratios = []
            coated_parts = []
            for zid in ("center", "left", "right", "bottom"):
                other_n = max(1.0, packed[zid]["all"].get("pixel_count", 1))
                other_ratios.append(packed[zid]["raw_coat_count"] / other_n)
                if packed[zid]["raw_coat_count"] >= thresh["min_mask_pixels"]:
                    coated_parts.append(packed[zid]["raw_coat"])
            other_coat = sum(other_ratios) / len(other_ratios)
            coated = average_stats(coated_parts) if coated_parts else None
            exposed = layers["raw_body"] if layers["raw_body_count"] >= thresh["min_mask_pixels"] else body_stats
            peeled = (
                root_coat_ratio <= thresh["root_peel_coat_max"]
                and coated is not None
                and other_coat >= root_coat_ratio + thresh["root_peel_coat_gap"]
            )
            da_coat = (exposed["a_star"] - coated["a_star"]) if coated is not None else 0.0
            dL_gap = abs(exposed["L"] - coated["L"]) if coated is not None else 0.0
            coat_visible = layers["raw_coat"] if layers["raw_coat_count"] >= thresh["min_mask_pixels"] else None
            thick_white = False
            if coat_visible is not None and root_coat_ratio >= thresh["root_thick_coat_min"]:
                dL_coat = coat_visible["L"] - center_body["L"]
                da_pale = body_stats["a_star"] - center_body["a_star"]
                thick_white = (
                    dL_coat >= thresh["root_yang_dL_vs_center"]
                    and coat_visible["s"] <= thresh["root_yang_coat_s_max"]
                    and coat_visible["b_star"] <= thresh["root_yang_coat_b_max"]
                    and da_pale <= thresh["root_yang_da_vs_center"]
                    and body_stats["L"] >= center_body["L"] + 3.0
                )
            if (
                peeled
                and exposed["a_star"] >= thresh["root_yin_a_min"]
                and da_coat >= thresh["root_yin_da"]
                and dL_gap >= thresh["root_yin_dL_gap"]
            ):
                bias, meaning = "剝苔", "腎陰虛（虛熱）"
                interpretation = "舌根剝苔 → 腎陰虛（虛熱）"
                zone_findings.append(interpretation)
                root_flags.append(interpretation)
                remember(("kidney",), "weak-hot.png", (("虛證", 1.8), ("熱證", 2.0)), 8.0)
            elif thick_white and coat_visible is not None:
                bias, meaning = "白厚苔", "命門火衰（腎陽虛）"
                interpretation = "舌根白厚苔、舌質偏淡嫩 → 命門火衰（腎陽虛）"
                zone_findings.append(interpretation)
                root_flags.append(interpretation)
                remember(("kidney",), "weak-cold.png", (("虛證", 1.8), ("寒證", 2.0)), 8.0, "coat")
            else:
                bias, meaning = "接近周圍", "舌根未見剝苔或厚白苔"
                interpretation = "舌根未見剝苔或厚白苔"
        elif spec["id"] in ("left", "right"):
            da_center = body_stats["a_star"] - center_body["a_star"]
            db_center = body_stats["b_star"] - center_body["b_star"]
            purple = db_center <= thresh["side_purple_db_vs_center"]
            side_name = "左" if spec["id"] == "left" else "右"
            if da_center >= thresh["side_heat_da_vs_center"]:
                if purple:
                    bias, meaning = "邊紅暗紫", "肝膽濕熱（氣鬱化火）"
                    interpretation = "舌邊紅暗紫 → 肝膽濕熱、氣鬱化火"
                    remember(("liver", "gallbladder"), "strong-hot.png", (("熱證", 2.0), ("實證", 1.6)), 8.0)
                    remember(("liver", "gallbladder"), DAMP_OVERLAY, (("熱證", 1.2), ("實證", 1.0)), 6.0)
                else:
                    bias, meaning = "邊紅", "肝火旺"
                    interpretation = "舌邊偏紅 → 肝火旺"
                    remember(("liver", "gallbladder"), "strong-hot.png", (("熱證", 2.0), ("實證", 1.5)), 8.0)
                zone_findings.append(interpretation)
                side_flags.append(interpretation)
            elif da_center <= thresh["side_pale_da_vs_center"]:
                thin_note = "，並見舌體瘦小" if thin_tongue else ""
                bias, meaning = "邊淡白", "肝血虛" + ("（舌體瘦小）" if thin_tongue else "")
                interpretation = f"舌邊淡白{thin_note} → 肝血虛"
                zone_findings.append(interpretation)
                side_flags.append(interpretation)
                remember(("liver",), "weak-cold.png", (("虛證", 1.8),), 7.0)
            elif bias == "偏青紫":
                zone_findings.append(interpretation)
                remember(("liver", "gallbladder"), "strong-cold.png", (("實證", 1.8),), 6.0)
        else:
            if bias == "偏青紫":
                zone_findings.append(interpretation)
                remember(TONGUE_ZONE_TARGETS[spec["id"]], "strong-cold.png", (("實證", 1.8),), 6.0)
            elif bias == "偏紅":
                zone_findings.append(interpretation)
                remember(TONGUE_ZONE_TARGETS[spec["id"]], "strong-hot.png", (("熱證", 1.5), ("實證", 1.2)), 5.0)
            elif bias == "偏白":
                zone_findings.append(interpretation)
                remember(TONGUE_ZONE_TARGETS[spec["id"]], "weak-cold.png", (("虛證", 1.4), ("寒證", 1.5)), 5.0)

        findings.extend(zone_findings)
        zone_organs = list(TONGUE_ZONE_TARGETS.get(spec["id"]) or organs_from_zh(spec["organs"]))
        if spec["id"] == "center":
            body_organs = ["spleen"]
            coat_organs = ["stomach"]
        else:
            body_organs = zone_organs
            coat_organs = zone_organs
        body_blocks.append(
            {
                "label": spec["id"],
                "organs": body_organs,
                "delta_e": round(lab_cie76(body_stats, TONGUE_BODY_NORMAL), 2),
            }
        )
        zone_coat_n = float(coat_stats.get("pixel_count") or 0)
        if zone_coat_n < thresh["min_mask_pixels"] and coating_ratio < TONGUE_MIRROR_COAT_MAX:
            coat_delta = 8.0 + 12.0 * max(0.0, (TONGUE_MIRROR_COAT_MAX - coating_ratio) / TONGUE_MIRROR_COAT_MAX)
        else:
            coat_delta = lab_cie76(coat_stats, TONGUE_COAT_NORMAL)
        coat_blocks.append(
            {
                "label": spec["id"],
                "organs": coat_organs,
                "delta_e": round(coat_delta, 2),
            }
        )
        total_px = max(1.0, layers["all"].get("pixel_count", 1))
        zones.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "organs": spec["organs"],
                "anatomy": spec["anatomy"],
                "left": spec["left"],
                "top": spec["top"],
                "right": spec["right"],
                "bottom": spec["bottom"],
                "hex": hex_from_stats(body_stats),
                "hsv": compact_hsv(body_stats),
                "lab": compact_lab(body_stats),
                "lab_text": format_lab(body_stats),
                "body": _channel_pack(body_stats),
                "coat": _channel_pack(coat_stats),
                "body_ratio": round(body_stats.get("pixel_count", 0) / total_px, 3),
                "coat_ratio": round(coat_stats.get("pixel_count", 0) / total_px, 3),
                "bias": bias,
                "meaning": meaning,
                "reading": f"{bias} → {meaning}",
                "interpretation": interpretation,
            }
        )

    if tip_heat_flag:
        flag_text = (
            f"{TONGUE_TIP_HEAT_FLAG}（Δa* 舌尖−舌中 = {delta_a:+.1f}，門檻 {thresh['delta_a_tip_minus_center']}）（{TEACHING_NOTE}）"
        )
        findings.append(flag_text)
        remember(("heart",), "strong-hot.png", (("熱證", 1.4),), 4.0)

    coat_box_stats, _ = _gather_masked(
        seg["rgb"], seg["lab"], seg["coat_mask"], seg["width"], seg["height"], TONGUE_COAT_BOX, True
    )
    if coat_box_stats.get("pixel_count", 0) < thresh["min_mask_pixels"]:
        coat_box_stats = seg["coat_stats"] if seg["coat_stats"].get("pixel_count", 0) else packed["center"]["all"]
    coat_box_stats = apply_lab_offset_to_stats(coat_box_stats, coat_offset)
    surface = tongue_surface_metrics(seg)
    appearance = classify_tongue_coat_appearance(surface)
    if appearance:
        coat_bias, coat_meaning = appearance["bias"], appearance["meaning"]
        coat_text = f"{coat_bias} → {coat_meaning}"
        remember(appearance["targets"], appearance["overlay"], appearance["patterns"], appearance["score"], "coat")
        if appearance.get("damp"):
            remember(("stomach",), DAMP_OVERLAY, (("熱證", 1.4), ("實證", 1.2)), 7.0, "coat")
    else:
        coat_bias, coat_meaning = tongue_coat_from_lab(coat_box_stats, peer)
        coat_text = f"舌苔{coat_bias} → {coat_meaning}"
        if coat_bias == "黑灰苔":
            remember(("kidney",), "strong-cold.png", (("寒證", 1.8), ("實證", 1.4)), 6.0, "coat")
        elif coat_bias in ("黃苔", "焦黃苔"):
            remember(("stomach",), "strong-hot.png", (("熱證", 1.5),), 5.0, "coat")
        elif coat_bias == "白苔很少":
            remember(("stomach",), "weak-cold.png", (("虛證", 1.8),), 5.0, "coat")
    findings.append(coat_text)

    body_all = seg["body_stats"] if seg["body_stats"].get("pixel_count", 0) else average_stats([packed[z]["body"] for z in packed])
    body_bias, body_meaning = tongue_body_from_lab(body_all, baseline)
    colors = {
        "face_color": None,
        "lip_color": None,
        "tongue_body_color": f"{body_bias}／{body_meaning}",
        "tongue_coat_color": f"{coat_bias}／{coat_meaning}",
    }
    center_cell = next(cell for cell in zones if cell["id"] == "center")
    coating = {
        "id": "coating",
        "label": "舌苔",
        "organs": "胃／膽／大腸",
        "layer": 6,
        "hex": hex_from_stats(coat_box_stats),
        "hsv": compact_hsv(coat_box_stats),
        "lab": compact_lab(coat_box_stats),
        "lab_text": format_lab(coat_box_stats),
        "S": round(coat_box_stats.get("s", 0), 3),
        "pixel_count": int(coat_box_stats.get("pixel_count", 0)),
        "bias": coat_bias,
        "meaning": coat_meaning,
        "reading": f"{coat_bias} → {coat_meaning}",
        "interpretation": coat_text,
        "texture": {
            "energy": round(surface["energy"], 3),
            "contrast": round(surface["contrast"], 2),
            "highlight": round(surface["highlight"], 3),
        },
        "box": TONGUE_COAT_BOX,
    }
    coat_blocks.append(
        {
            "label": "coating",
            "organs": ["stomach", "gallbladder", "large_intestine"],
            "delta_e": round(lab_cie76(coat_box_stats, TONGUE_COAT_NORMAL), 2),
        }
    )
    bianzheng = classify_tongue_bianzheng(
        body_all, coat_box_stats, coating_ratio, surface, severe_gate=severe_gate
    )
    for block in body_blocks + coat_blocks:
        block["class_label"] = bianzheng.get("label")
        block["api_pattern"] = bianzheng.get("api_pattern")
    top_spec = next(spec for spec in TONGUE_ZONE_LAYOUT if spec["id"] == "top")
    other_coat_ratios = []
    for zone_id in ("center", "left", "right", "bottom"):
        zone_n = max(1.0, float(packed[zone_id]["all"].get("pixel_count") or 1))
        other_coat_ratios.append(float(packed[zone_id]["raw_coat_count"] or 0) / zone_n)
    other_coat_ratio = sum(other_coat_ratios) / len(other_coat_ratios)
    for block in uterus_tongue_blocks(
        packed["top"],
        center_body,
        other_coat_ratio,
        _uterus_stasis_spot_ratio(seg, top_spec),
        female,
    ):
        target = body_blocks if block["source"] == "body" else coat_blocks
        target.append(block)
        findings.append(f"{block['note']}（{TEACHING_NOTE}）")
        remember(("uterus",), block["overlay"], block["patterns"], float(block["delta_e"]), block["source"])
    colors["tongue_body_color"] = f"{bianzheng['bias']}／{bianzheng['meaning']}"
    remember(
        bianzheng.get("targets") or (),
        bianzheng.get("overlay"),
        bianzheng.get("patterns") or (),
        float(20 - min(bianzheng["body_health"], bianzheng["coat_health"])),
        "coat" if bianzheng["label"] in ("濕症", "實熱") else "body",
    )
    # When bianzheng is near-normal, don't let teaching-centroid ΔE + mild-disease
    # severe_gate invent 1–3 organ scores (cowin.parts 562: 接近正常 but body hs=1).
    tongue_gate = False if bianzheng.get("label") == "正常" else severe_gate
    body_color_health = apply_relative_color_scores(
        body_blocks, ref=DELTA_E_REF, severe_gate=tongue_gate
    )
    coat_color_health = apply_relative_color_scores(
        coat_blocks, ref=TONGUE_COAT_DELTA_E_REF, severe_gate=tongue_gate
    )
    if bianzheng.get("label") == "正常" or bianzheng.get("api_pattern") == "健康":
        for block in body_blocks + coat_blocks:
            # Uterus specialty blocks keep their own pathology; skip those.
            if "uterus" in (block.get("organs") or []):
                continue
            block["health_score"] = max(
                int(block.get("health_score") or 0), NEAR_NORMAL_MODALITY_FLOOR
            )
            # Keep api healthy so stickers stay off; numeric floor is mid-high only.
            block["api_pattern"] = "健康"
            block["class_label"] = "正常"
        body_color_health["organ_scores"] = organ_scores_from_color_blocks(body_blocks)
        body_color_health["organ_patterns"] = organ_patterns_from_color_blocks(body_blocks)
        coat_color_health["organ_scores"] = organ_scores_from_color_blocks(coat_blocks)
        coat_color_health["organ_patterns"] = organ_patterns_from_color_blocks(coat_blocks)
    body_by_label = {block["label"]: block for block in body_blocks}
    coat_by_label = {block["label"]: block for block in coat_blocks}
    for zone in zones:
        body_hit = body_by_label.get(zone["id"])
        coat_hit = coat_by_label.get(zone["id"])
        if body_hit:
            zone["delta_e"] = body_hit["delta_e"]
            zone["health_score"] = body_hit["health_score"]
            zone["body"]["delta_e"] = body_hit["delta_e"]
            zone["body"]["health_score"] = body_hit["health_score"]
        if coat_hit:
            zone["coat_delta_e"] = coat_hit["delta_e"]
            zone["coat_health_score"] = coat_hit["health_score"]
            zone["coat"]["delta_e"] = coat_hit["delta_e"]
            zone["coat"]["health_score"] = coat_hit["health_score"]
    coat_hit = coat_by_label.get("coating")
    if coat_hit:
        coating["delta_e"] = coat_hit["delta_e"]
        coating["health_score"] = coat_hit["health_score"]
    measurements = []
    for zone in zones:
        measurements.append(
            {
                "zone_id": zone["id"],
                "part": "body",
                "label": zone["label"],
                "organs": zone["organs"],
                "hex": zone["hex"],
                "hsv": zone["hsv"],
                "lab": zone["lab"],
                "bias": zone["bias"],
                "meaning": zone["meaning"],
                "reading": zone["reading"],
                "delta_e": zone.get("delta_e"),
                "health_score": zone.get("health_score"),
            }
        )
        measurements.append(
            {
                "zone_id": zone["id"],
                "part": "coat",
                "label": zone["label"],
                "organs": zone["organs"],
                "hex": zone["coat"]["hex"],
                "hsv": zone["coat"]["hsv"],
                "lab": zone["coat"]["lab"],
                "S": zone["coat"]["S"],
                "delta_e": zone.get("coat_delta_e"),
                "health_score": zone.get("coat_health_score"),
            }
        )
    measurements.append(
        {
            "zone_id": "coating",
            "part": "coating",
            "label": "舌苔",
            "organs": "胃／膽／大腸",
            "hex": coating["hex"],
            "hsv": coating["hsv"],
            "lab": coating["lab"],
            "S": coating["S"],
            "bias": coat_bias,
            "meaning": coat_meaning,
            "reading": coating["reading"],
            "delta_e": coating.get("delta_e"),
            "health_score": coating.get("health_score"),
        }
    )
    organ_overlays = {organ: filename for organ, (_score, filename, _patterns) in best_overlay.items()}
    tongue_grid = {
        "zones": 5,
        "sixth": "coating_overlay",
        "sixth_note": TONGUE_SIXTH_NOTE,
        "orientation": "tip_at_bottom_root_at_top",
        "layout": TONGUE_ZONE_LAYOUT,
        "cells": zones,
        "coating": coating,
        "measurements": measurements,
        "marks": marks,
        "organ_overlays": organ_overlays,
        "body": {
            "hex": hex_from_stats(body_all),
            "hsv": compact_hsv(body_all),
            "lab": compact_lab(body_all),
            "bias": body_bias,
            "meaning": body_meaning,
            "pixel_count": int(body_all.get("pixel_count", 0)),
        },
        "segmentation": {
            "method": seg["method"],
            "body_ratio": seg["body_ratio"],
            "coat_ratio": seg["coat_ratio"],
            "body": _channel_pack(seg["body_stats"]),
            "coat": _channel_pack(seg["coat_stats"]),
            "s_median": seg["s_median"],
            "L_median": seg["L_median"],
            "a_median": seg["a_median"],
            "b_median": seg["b_median"],
        },
        "center_coat": {
            "L": center_cell["coat"]["lab"]["L"],
            "a": center_cell["coat"]["lab"]["a"],
            "b": center_cell["coat"]["lab"]["b"],
            "S": center_cell["coat"]["S"],
            "pixel_count": center_cell["coat"]["pixel_count"],
        },
        "delta_a_tip_minus_center": delta_a,
        "delta_a_threshold": thresh["delta_a_tip_minus_center"],
        "tip_heat_flag": tip_heat_flag,
        "tip_heat_flag_text": TONGUE_TIP_HEAT_FLAG if tip_heat_flag else None,
        "liver_side_flags": side_flags,
        "liver_side_flag_text": " ".join(side_flags) if side_flags else None,
        "root_flags": root_flags,
        "root_flag_text": " ".join(root_flags) if root_flags else None,
        "tongue_aspect": round(tongue_aspect, 3),
        "tongue_thin": thin_tongue,
        "tip_speckle_ratio": round(speckle, 3),
        "baseline": compact_lab(seg["all_stats"]),
        "thresholds": thresh,
        "body_color_health": body_color_health,
        "coat_color_health": coat_color_health,
        "bianzheng": bianzheng,
        "teaching_normal": {"body": TONGUE_BODY_NORMAL, "coat": TONGUE_COAT_NORMAL},
        "coating_ratio": coating_ratio,
        "coating_ratio_def": TONGUE_COATING_RATIO_DEF,
        "disclaimer": TEACHING_NOTE,
    }
    tongue_grid = sanitize_user_prose_tree(tongue_grid)
    findings = [strip_color_measurement_prose(str(item)) for item in findings]
    colors = {
        key: strip_color_measurement_prose(str(val)) if isinstance(val, str) else val
        for key, val in colors.items()
    }
    return tongue_grid, findings, colors


# Ambient CCT is a global illuminant, not a per-organ white balance.
# Kim et al. (2002) Planckian locus: CCT -> xy -> XYZ (Y=1).
# Bradford (sharpened von Kries) then maps that white onto D65.
DEFAULT_COLOR_TEMPERATURE_K = 4200
MIN_COLOR_TEMPERATURE_K = 2000
MAX_COLOR_TEMPERATURE_K = 8000
# Legacy discrete presets (Android UI); continuous Kelvin is preferred from the web client.
COLOR_TEMPERATURE_CHOICES = (2700, 4200, 6500)
_D65_XYZ = (0.95047, 1.0, 1.08883)
_BRADFORD = (
    (0.8951, 0.2664, -0.1614),
    (-0.7502, 1.7135, 0.0367),
    (0.0389, -0.0685, 1.0296),
)
_RGB_TO_XYZ = (
    (0.4124564, 0.3575761, 0.1804375),
    (0.2126729, 0.7151522, 0.0721750),
    (0.0193339, 0.1191920, 0.9503041),
)
_XYZ_TO_RGB = (
    (3.2404542, -1.5371385, -0.4985314),
    (-0.9692660, 1.8760108, 0.0415560),
    (0.0556434, -0.2040259, 1.0572252),
)


def _mat_vec(matrix: tuple[tuple[float, float, float], ...], vector: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        matrix[0][0] * vector[0] + matrix[0][1] * vector[1] + matrix[0][2] * vector[2],
        matrix[1][0] * vector[0] + matrix[1][1] * vector[1] + matrix[1][2] * vector[2],
        matrix[2][0] * vector[0] + matrix[2][1] * vector[1] + matrix[2][2] * vector[2],
    )


def _mat_mul(
    left: tuple[tuple[float, float, float], ...],
    right: tuple[tuple[float, float, float], ...],
) -> tuple[tuple[float, float, float], ...]:
    return tuple(
        tuple(
            left[row][0] * right[0][col] + left[row][1] * right[1][col] + left[row][2] * right[2][col]
            for col in range(3)
        )
        for row in range(3)
    )


def _mat_inv(matrix: tuple[tuple[float, float, float], ...]) -> tuple[tuple[float, float, float], ...]:
    a, b, c = matrix[0]
    d, e, f = matrix[1]
    g, h, i = matrix[2]
    aa = e * i - f * h
    bb = f * g - d * i
    cc = d * h - e * g
    dd = c * h - b * i
    ee = a * i - c * g
    ff = b * g - a * h
    gg = b * f - c * e
    hh = c * d - a * f
    ii = a * e - b * d
    det = a * aa + b * bb + c * cc
    return (
        (aa / det, dd / det, gg / det),
        (bb / det, ee / det, hh / det),
        (cc / det, ff / det, ii / det),
    )


_BRADFORD_INV = _mat_inv(_BRADFORD)
_SRGB_TO_LINEAR = tuple(
    (channel / 255.0) / 12.92
    if (channel / 255.0) <= 0.04045
    else ((channel / 255.0 + 0.055) / 1.055) ** 2.4
    for channel in range(256)
)


def normalize_color_temperature_k(value: int | float | str | None) -> int:
    """Clamp ambient CCT to 2000–8000K. Missing/invalid/auto values stay at 4200K."""
    if value is None or value == "":
        return DEFAULT_COLOR_TEMPERATURE_K
    text = str(value).strip().lower()
    if text in {"auto", "detect", "camera"}:
        return DEFAULT_COLOR_TEMPERATURE_K
    try:
        kelvin = int(round(float(text)))
    except (TypeError, ValueError):
        return DEFAULT_COLOR_TEMPERATURE_K
    return max(MIN_COLOR_TEMPERATURE_K, min(MAX_COLOR_TEMPERATURE_K, kelvin))


def _wants_auto_color_temperature(value: int | float | str | None) -> bool:
    if value is None or value == "":
        return True
    text = str(value).strip().lower()
    return text in {"auto", "detect", "camera"}


def xy_to_correlated_color_temperature(x: float, y: float) -> float:
    """McCamy (1992) approximation of CCT from CIE xy."""
    denom = 0.1858 - y
    if abs(denom) < 1e-9:
        return float(DEFAULT_COLOR_TEMPERATURE_K)
    n = (x - 0.3320) / denom
    return 449.0 * n**3 + 3525.0 * n**2 + 6823.3 * n + 5520.33


def estimate_color_temperature_k(image: Image.Image) -> int:
    """Estimate ambient CCT from near-neutral / border pixels (gray-world → McCamy).

    Skips very dark, clipped, and highly saturated pixels so yellow tongue frames
    and strong skin chroma bias the estimate less. Falls back to 4200K if too few samples.
    """
    source = image.convert("RGB")
    width, height = source.size
    max_side = 160
    largest = max(width, height)
    if largest > max_side:
        scale = max_side / float(largest)
        source = source.resize(
            (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
            Image.Resampling.BILINEAR,
        )
        width, height = source.size
    pixels = source.load()
    border = max(1, min(width, height) // 12)
    sum_r = sum_g = sum_b = 0.0
    count = 0
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            peak = max(r, g, b)
            low = min(r, g, b)
            if peak < 40 or peak > 250:
                continue
            saturation = 0.0 if peak <= 0 else (peak - low) / float(peak)
            on_border = x < border or y < border or x >= width - border or y >= height - border
            if on_border:
                if saturation > 0.55:
                    continue
            elif saturation > 0.22:
                continue
            sum_r += _SRGB_TO_LINEAR[r]
            sum_g += _SRGB_TO_LINEAR[g]
            sum_b += _SRGB_TO_LINEAR[b]
            count += 1
    if count < 24:
        return DEFAULT_COLOR_TEMPERATURE_K
    mean = (sum_r / count, sum_g / count, sum_b / count)
    xyz = _mat_vec(_RGB_TO_XYZ, mean)
    total = xyz[0] + xyz[1] + xyz[2]
    if total <= 1e-9 or xyz[1] <= 1e-9:
        return DEFAULT_COLOR_TEMPERATURE_K
    x = xyz[0] / total
    y = xyz[1] / total
    return normalize_color_temperature_k(xy_to_correlated_color_temperature(x, y))


def planckian_xy(cct: float) -> tuple[float, float]:
    """CIE xy on the Planckian locus (Kim et al. 2002)."""
    temperature = float(cct)
    if temperature < 4000.0:
        x = (
            -0.2661239e9 / temperature**3
            - 0.2343589e6 / temperature**2
            + 0.8776956e3 / temperature
            + 0.179910
        )
        y = -1.1063814 * x**3 - 1.34811020 * x**2 + 2.18555832 * x - 0.20219683
    else:
        x = (
            -3.0258469e9 / temperature**3
            + 2.1070379e6 / temperature**2
            + 0.2226347e3 / temperature
            + 0.240390
        )
        y = -0.9549476 * x**3 - 1.37418593 * x**2 + 2.09137015 * x - 0.16748867
    return x, y


def _xy_y_to_xyz(x: float, y: float) -> tuple[float, float, float]:
    return (x / y, 1.0, (1.0 - x - y) / y)


def _bradford_xyz_matrix(
    source_xyz: tuple[float, float, float],
    dest_xyz: tuple[float, float, float],
) -> tuple[tuple[float, float, float], ...]:
    source_cone = _mat_vec(_BRADFORD, source_xyz)
    dest_cone = _mat_vec(_BRADFORD, dest_xyz)
    scaled = tuple(
        tuple((dest_cone[row] / source_cone[row]) * _BRADFORD[row][col] for col in range(3))
        for row in range(3)
    )
    return _mat_mul(_BRADFORD_INV, scaled)


def _rgb_adapt_matrix(cct: int | float) -> tuple[tuple[float, float, float], ...]:
    x, y = planckian_xy(cct)
    adapt = _bradford_xyz_matrix(_xy_y_to_xyz(x, y), _D65_XYZ)
    return _mat_mul(_XYZ_TO_RGB, _mat_mul(adapt, _RGB_TO_XYZ))


_RGB_ADAPT_MATRIX: dict[int, tuple[tuple[float, float, float], ...]] = {
    choice: _rgb_adapt_matrix(choice) for choice in COLOR_TEMPERATURE_CHOICES
}


def _linear_to_srgb_channel(channel: float) -> int:
    if channel <= 0.0:
        return 0
    if channel >= 1.0:
        return 255
    if channel <= 0.0031308:
        encoded = 12.92 * channel
    else:
        encoded = 1.055 * (channel ** (1.0 / 2.4)) - 0.055
    return max(0, min(255, int(round(encoded * 255.0))))


def _adapt_rgb_pixel(
    r: int,
    g: int,
    b: int,
    matrix: tuple[tuple[float, float, float], ...],
) -> tuple[int, int, int]:
    linear_r = _SRGB_TO_LINEAR[r]
    linear_g = _SRGB_TO_LINEAR[g]
    linear_b = _SRGB_TO_LINEAR[b]
    out_r = matrix[0][0] * linear_r + matrix[0][1] * linear_g + matrix[0][2] * linear_b
    out_g = matrix[1][0] * linear_r + matrix[1][1] * linear_g + matrix[1][2] * linear_b
    out_b = matrix[2][0] * linear_r + matrix[2][1] * linear_g + matrix[2][2] * linear_b
    return (
        _linear_to_srgb_channel(out_r),
        _linear_to_srgb_channel(out_g),
        _linear_to_srgb_channel(out_b),
    )


def adapt_rgb_image(image: Image.Image, color_temperature_k: int | float | str | None) -> Image.Image:
    """Remove one shared illuminant cast. Local differences, including a yellower coat, stay."""
    cct = normalize_color_temperature_k(color_temperature_k)
    matrix = _RGB_ADAPT_MATRIX.get(cct)
    if matrix is None:
        matrix = _rgb_adapt_matrix(cct)
        _RGB_ADAPT_MATRIX[cct] = matrix
    source = image.convert("RGB")
    adapted = [_adapt_rgb_pixel(r, g, b, matrix) for r, g, b in source.getdata()]
    out = Image.new("RGB", source.size)
    out.putdata(adapted)
    return out


# Relative scene luminance (linear CIE Y) after CCT adapt; normalize toward this before color scoring.
TARGET_RELATIVE_BRIGHTNESS = 0.42
MIN_BRIGHTNESS_GAIN = 0.55
MAX_BRIGHTNESS_GAIN = 1.85
MAX_DAILY_SCORE_STEP = 2


def _sample_linear_rgb_means(image: Image.Image) -> tuple[float, float, float, int]:
    """Mean linear RGB from border / low-saturation mid-tones (same bias rules as CCT)."""
    source = image.convert("RGB")
    width, height = source.size
    max_side = 160
    largest = max(width, height)
    if largest > max_side:
        scale = max_side / float(largest)
        source = source.resize(
            (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
            Image.Resampling.BILINEAR,
        )
        width, height = source.size
    pixels = source.load()
    border = max(1, min(width, height) // 12)
    sum_r = sum_g = sum_b = 0.0
    count = 0
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            peak = max(r, g, b)
            low = min(r, g, b)
            if peak < 25 or peak > 252:
                continue
            saturation = 0.0 if peak <= 0 else (peak - low) / float(peak)
            on_border = x < border or y < border or x >= width - border or y >= height - border
            if on_border:
                if saturation > 0.55:
                    continue
            elif saturation > 0.28:
                continue
            sum_r += _SRGB_TO_LINEAR[r]
            sum_g += _SRGB_TO_LINEAR[g]
            sum_b += _SRGB_TO_LINEAR[b]
            count += 1
    return sum_r, sum_g, sum_b, count


def estimate_relative_brightness(image: Image.Image) -> float:
    """Scene brightness as mean linear CIE Y from near-neutral samples (0–1-ish)."""
    sum_r, sum_g, sum_b, count = _sample_linear_rgb_means(image)
    if count < 24:
        # Fallback: whole-frame mean Y
        source = image.convert("RGB").resize((64, 64), Image.Resampling.BILINEAR)
        total = 0.0
        n = 0
        for r, g, b in source.getdata():
            total += (
                0.2126729 * _SRGB_TO_LINEAR[r]
                + 0.7151522 * _SRGB_TO_LINEAR[g]
                + 0.0721750 * _SRGB_TO_LINEAR[b]
            )
            n += 1
        return total / max(1, n)
    mean = (sum_r / count, sum_g / count, sum_b / count)
    return 0.2126729 * mean[0] + 0.7151522 * mean[1] + 0.0721750 * mean[2]


def brightness_gain_to_target(
    brightness: float,
    target: float = TARGET_RELATIVE_BRIGHTNESS,
) -> float:
    if brightness is None or brightness <= 1e-5:
        return 1.0
    gain = float(target) / float(brightness)
    return max(MIN_BRIGHTNESS_GAIN, min(MAX_BRIGHTNESS_GAIN, gain))


def adapt_brightness_image(image: Image.Image, gain: float) -> Image.Image:
    """Scale linear RGB by one exposure gain (shared for face / tongue / coat)."""
    factor = float(gain)
    if abs(factor - 1.0) < 0.02:
        return image.convert("RGB")
    source = image.convert("RGB")
    out_pixels = []
    for r, g, b in source.getdata():
        out_pixels.append(
            (
                _linear_to_srgb_channel(_SRGB_TO_LINEAR[r] * factor),
                _linear_to_srgb_channel(_SRGB_TO_LINEAR[g] * factor),
                _linear_to_srgb_channel(_SRGB_TO_LINEAR[b] * factor),
            )
        )
    out = Image.new("RGB", source.size)
    out.putdata(out_pixels)
    return out


def stabilize_organ_scores(
    scores: dict[str, int],
    prior_scores: dict[str, int] | None,
    lighting: dict[str, Any] | None,
    prior_lighting: dict[str, Any] | None,
    severe_gate: bool = False,
) -> tuple[dict[str, int], dict[str, Any]]:
    """Limit day-to-day organ score swings; pull harder toward prior when lighting changed a lot.

    Without severe_gate, never leave a score below QUIET_HEALTH_FLOOR (prior 1s must not
    re-open the 1–3 band for quiet cohorts).
    """
    meta = {
        "applied": False,
        "max_step": MAX_DAILY_SCORE_STEP,
        "light_shift": 0.0,
        "prior_blend": 0.0,
        "severe_gate": bool(severe_gate),
        "quiet_floor": QUIET_HEALTH_FLOOR,
    }
    if not prior_scores:
        return {
            key: clamp_organ_health_score(value, severe_gate=severe_gate)
            for key, value in scores.items()
        }, meta
    lighting = lighting or {}
    prior_lighting = prior_lighting or {}
    try:
        cct = float(lighting.get("color_temperature_k") or DEFAULT_COLOR_TEMPERATURE_K)
        prior_cct = float(prior_lighting.get("color_temperature_k") or cct)
    except (TypeError, ValueError):
        cct = float(DEFAULT_COLOR_TEMPERATURE_K)
        prior_cct = cct
    try:
        bright = float(lighting.get("brightness") or TARGET_RELATIVE_BRIGHTNESS)
        prior_bright = float(prior_lighting.get("brightness") or bright)
    except (TypeError, ValueError):
        bright = TARGET_RELATIVE_BRIGHTNESS
        prior_bright = bright
    cct_shift = min(1.0, abs(cct - prior_cct) / 1500.0)
    bright_shift = min(1.0, abs(bright - prior_bright) / 0.22)
    light_shift = max(cct_shift, bright_shift) * 0.55 + min(cct_shift, bright_shift) * 0.45
    max_step = MAX_DAILY_SCORE_STEP if light_shift < 0.4 else 1
    prior_blend = min(0.55, 0.15 + 0.5 * light_shift)
    meta.update({"applied": True, "max_step": max_step, "light_shift": round(light_shift, 3), "prior_blend": round(prior_blend, 3)})
    out: dict[str, int] = {}
    for key, value in scores.items():
        curr = int(value)
        if key not in prior_scores or prior_scores.get(key) is None:
            out[key] = clamp_organ_health_score(curr, severe_gate=severe_gate)
            continue
        prev = int(prior_scores[key])
        delta = curr - prev
        capped = max(-max_step, min(max_step, delta))
        stepped = prev + capped
        blended = (1.0 - prior_blend) * stepped + prior_blend * prev
        out[key] = clamp_organ_health_score(blended, severe_gate=severe_gate)
    return out, meta


def frame_tongue_image(image: Image.Image) -> tuple[Image.Image, dict[str, Any]]:
    """Client already cropped the yellow frame: teeth line → bottom arc, full width.

    Keep that rectangle. Zone fractions are of this image, so the grid matches the frame.
    """
    rgb = image.convert("RGB")
    return rgb, {
        "method": "yellow_frame",
        "box": [0.0, 0.0, 1.0, 1.0],
        "preview": _encode_preview_png(rgb),
    }


def inspect_image(
    image_bytes: bytes,
    shot_type: str,
    personal_lab: dict[str, Any] | None = None,
    female: bool = False,
    color_temperature_k: int | float | str | None = None,
    severe_gate: bool = False,
    confounders: str | None = None,
    lighting_calib: dict[str, Any] | None = None,
    device_key: str | None = None,
    online_calib: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from .color_calib_online import apply_lighting_compensation
    from .lighting_calib import compensate_lighting

    raw_image = Image.open(BytesIO(image_bytes)).convert("RGB")
    # Additive stool / urine path: text notes only, no preview persistence.
    if shot_type in ("stool", "urine"):
        from .stool_urine import analyze_stool_image, analyze_urine_image

        if shot_type == "stool":
            return analyze_stool_image(
                raw_image,
                color_temperature_k=color_temperature_k,
                confounders=confounders,
                severe_gate=severe_gate,
                lighting_calib=lighting_calib,
                device_key=device_key,
                online_calib=online_calib,
            )
        return analyze_urine_image(
            raw_image,
            color_temperature_k=color_temperature_k,
            confounders=confounders,
            severe_gate=severe_gate,
            lighting_calib=lighting_calib,
            device_key=device_key,
            online_calib=online_calib,
        )
    if shot_type == "tongue":
        image, crop_info = frame_tongue_image(raw_image)
    else:
        # Uploaded JPEG already moved the face up by 1/4 of a cell and scaled it
        # to 0.9. Cells sample that image (after the existing background crop).
        image, crop_info = isolate_subject(raw_image, shot_type)
        crop_info = dict(crop_info)
        crop_info["color_shift_cells"] = FACE_COLOR_SHIFT_CELLS
        crop_info["color_scale"] = FACE_COLOR_SCALE
    # Auto CCT + exposure from the analysis frame, then device-learned compensation.
    auto_cct = _wants_auto_color_temperature(color_temperature_k)
    if auto_cct:
        raw_cct = float(estimate_color_temperature_k(image))
    else:
        raw_cct = float(normalize_color_temperature_k(color_temperature_k))
    raw_brightness = float(estimate_relative_brightness(image))
    raw_gain = float(brightness_gain_to_target(raw_brightness))
    cct, _blended_bright, brightness_gain, calib_meta = compensate_lighting(
        raw_cct,
        raw_brightness,
        raw_gain,
        lighting_calib,
        device_key,
    )
    cct, _blended_bright, brightness_gain, online_meta = apply_lighting_compensation(
        cct, _blended_bright, float(brightness_gain), online_calib
    )
    calib_meta = {**(calib_meta or {}), "online": online_meta}
    cct = int(round(normalize_color_temperature_k(cct)))
    image = adapt_rgb_image(image, cct)
    brightness = estimate_relative_brightness(image)
    # Prefer compensated gain; fall back to fresh estimate if calibration missing.
    if brightness_gain is None:
        brightness_gain = brightness_gain_to_target(brightness)
    image = adapt_brightness_image(image, float(brightness_gain))
    brightness_after = estimate_relative_brightness(image)
    dominant = dominant_color_hex(image)
    overall = region_stats(image)
    findings: list[str] = []
    colors = {
        "face_color": None,
        "lip_color": None,
        "tongue_body_color": None,
        "tongue_coat_color": None,
    }

    face_grid = None
    tongue_grid = None
    if shot_type == "tongue":
        tongue_grid, grid_findings, colors = analyze_tongue_grid(
            image,
            female=female,
            severe_gate=severe_gate,
            online_calib=online_calib,
            device_key=device_key,
            micro_cct_k=cct,
        )
        findings.extend(grid_findings)
    else:
        face_grid, grid_findings, colors = analyze_face_grid(
            image,
            personal_lab=personal_lab,
            female=female,
            severe_gate=severe_gate,
            online_calib=online_calib,
            device_key=device_key,
            micro_cct_k=cct,
        )
        findings.extend(grid_findings)

    if not findings:
        findings.append("未見明顯偏色，相對基本色健康分接近 10")

    complexion = (face_grid or {}).get("complexion")
    tongue_body = (tongue_grid or {}).get("body")
    coating = (tongue_grid or {}).get("coating")
    if tongue_grid:
        color_label = f"舌質{tongue_body.get('bias')} → {tongue_body.get('meaning')}；{coating.get('bias')} → {coating.get('meaning')}"
        hsv_out = (tongue_body or {}).get("hsv") or compact_hsv(overall)
        dominant_out = (tongue_body or {}).get("hex") or dominant
    else:
        color_label = (complexion or {}).get("interpretation") or hsv_label(overall)
        hsv_out = (complexion or {}).get("hsv") or {
            "hue": round(overall["h"], 1),
            "saturation": round(overall["s"], 3),
            "value": round(overall["v"], 3),
        }
        dominant_out = (complexion or {}).get("hex") or dominant
    return {
        "shot_type": shot_type,
        "dominant_color": dominant_out,
        "hsv": hsv_out,
        "color_label": color_label,
        "findings": findings,
        "region_colors": colors,
        "face_grid": face_grid,
        "tongue_grid": tongue_grid,
        "crop": crop_info,
        "preview": crop_info.get("preview"),
        "color_temperature_k": cct,
        "color_temperature_auto": auto_cct,
        "brightness": round(float(brightness), 4),
        "brightness_raw": round(float(raw_brightness), 4),
        "brightness_gain": round(float(brightness_gain), 4),
        "brightness_after": round(float(brightness_after), 4),
        "lighting_calib": calib_meta,
        "online_calib": online_calib,
        "cct_raw": round(float(raw_cct), 1),
    }


def analyze_session(
    images: list[tuple[str, bytes]],
    symptoms: str = "",
    discomfort: str = "",
    pulse: dict[str, Any] | None = None,
    personal_lab: dict[str, Any] | None = None,
    confirm_with_pulse: bool = False,
    female: bool = False,
    color_temperature_k: int | float | str | None = None,
    prior_session: dict[str, Any] | None = None,
    conditions: list[str] | tuple[str, ...] | None = None,
    allergies: list[str] | tuple[str, ...] | None = None,
    confounders: str | None = None,
    lighting_calib: dict[str, Any] | None = None,
    device_hint: str | None = None,
    user_id: str | None = None,
    age: int | float | None = None,
    height_cm: float | None = None,
    weight_kg: float | None = None,
) -> dict[str, Any]:
    from .color_calib_online import load_compensation
    from .lighting_calib import device_key_from_hint, learn_from_session, parse_calib_blob

    # Prefer camera auto-CCT per shot; ignore legacy discrete UI presets.
    cct_arg: int | float | str | None = "auto"
    if color_temperature_k is not None and not _wants_auto_color_temperature(color_temperature_k):
        # Allow continuous numeric overrides (e.g. tests); 2700/4200/6500 presets → auto.
        try:
            preset = int(round(float(str(color_temperature_k).strip())))
        except (TypeError, ValueError):
            preset = None
        if preset is not None and preset not in COLOR_TEMPERATURE_CHOICES:
            cct_arg = preset
    gate = severe_health_gate(conditions, symptoms, discomfort)
    device_key = device_key_from_hint(device_hint)
    calib_state = parse_calib_blob(lighting_calib)
    online_by_mod: dict[str, Any] = {}
    try:
        from .db import connect

        conn = connect()
        try:
            # Only load modalities present in this request (circle-only skips face/tongue DB).
            mods = {shot for shot, _raw in images} or {"face", "tongue", "stool", "urine"}
            for mod in mods:
                online_by_mod[mod] = load_compensation(
                    conn,
                    modality=mod,
                    user_id=user_id,
                    device_key=device_key,
                    conditions=conditions,
                    allergies=allergies,
                )
        finally:
            conn.close()
    except Exception:
        online_by_mod = {}
    color_reports = [
        inspect_image(
            raw,
            shot_type,
            personal_lab=personal_lab if shot_type == "face" else None,
            female=female,
            color_temperature_k=cct_arg,
            severe_gate=gate,
            confounders=confounders if shot_type in ("stool", "urine") else None,
            lighting_calib=calib_state,
            device_key=device_key,
            online_calib=online_by_mod.get(shot_type),
        )
        for shot_type, raw in images
    ]
    findings: list[str] = []
    stool_urine_findings: list[str] = []
    region_colors: dict[str, str | None] = {
        "face_color": None,
        "lip_color": None,
        "tongue_body_color": None,
        "tongue_coat_color": None,
    }
    dominant = None
    hsv = None
    color_label = "尚未拍照"
    face_grid = None
    tongue_grid = None
    face_preview = None
    tongue_preview = None
    crops: dict[str, Any] = {}
    stool_note = None
    urine_note = None
    face_findings: list[str] = []
    tongue_findings: list[str] = []
    shot_types_present = {r.get("shot_type") for r in color_reports if r.get("shot_type")}
    for report in color_reports:
        shot = report.get("shot_type")
        # Keep stool/urine text out of organ-score keyword mapping.
        if shot in ("stool", "urine"):
            stool_urine_findings.extend(report.get("findings") or [])
            if report.get("stool"):
                stool_note = report["stool"]
            if report.get("urine"):
                urine_note = report["urine"]
        elif shot == "face":
            face_findings.extend(report.get("findings") or [])
            findings.extend(report["findings"])
        elif shot == "tongue":
            tongue_findings.extend(report.get("findings") or [])
            findings.extend(report["findings"])
        else:
            findings.extend(report["findings"])
        for key, value in (report.get("region_colors") or {}).items():
            if value:
                region_colors[key] = value
        dominant = report.get("dominant_color")
        hsv = report.get("hsv")
        color_label = report.get("color_label") or color_label
        if report.get("face_grid"):
            face_grid = report["face_grid"]
        if report.get("tongue_grid"):
            tongue_grid = report["tongue_grid"]
        if report.get("crop") and shot:
            crops[shot] = {k: v for k, v in report["crop"].items() if k != "preview"}
        # Never persist stool/urine previews; face/tongue only.
        if shot == "face" and report.get("preview"):
            face_preview = report["preview"]
        if shot == "tongue" and report.get("preview"):
            tongue_preview = report["preview"]

    # Same calendar day: keep prior modalities until that modality is re-shot.
    prior = prior_session if isinstance(prior_session, dict) else {}
    same_day = bool(prior.get("same_day"))
    prior_day = prior.get("day_modalities") if isinstance(prior.get("day_modalities"), dict) else {}
    prior_su = prior.get("stool_urine") if isinstance(prior.get("stool_urine"), dict) else {}
    if same_day:
        if face_grid is None and isinstance(prior.get("face_grid"), dict):
            face_grid = prior["face_grid"]
            prior_face = prior_day.get("face") if isinstance(prior_day.get("face"), dict) else {}
            face_findings = list(prior_face.get("findings") or [])
            findings.extend(face_findings)
            for key, value in (prior.get("region_colors") or {}).items():
                if key in ("face_color", "lip_color") and value and not region_colors.get(key):
                    region_colors[key] = value
            if prior_face.get("color_label") and color_label == "尚未拍照":
                color_label = str(prior_face["color_label"])
        if tongue_grid is None and isinstance(prior.get("tongue_grid"), dict):
            tongue_grid = prior["tongue_grid"]
            prior_tongue = prior_day.get("tongue") if isinstance(prior_day.get("tongue"), dict) else {}
            tongue_findings = list(prior_tongue.get("findings") or [])
            findings.extend(tongue_findings)
            for key, value in (prior.get("region_colors") or {}).items():
                if key in ("tongue_body_color", "tongue_coat_color") and value and not region_colors.get(key):
                    region_colors[key] = value
            if prior_tongue.get("color_label"):
                color_label = (
                    f"{color_label}／{prior_tongue['color_label']}"
                    if color_label and color_label != "尚未拍照"
                    else str(prior_tongue["color_label"])
                )
        # Carry the other modality only. Re-shot modality keeps the fresh report note/findings.
        def _prior_circle_note(kind: str) -> dict[str, Any] | None:
            raw = prior_su.get(kind) if isinstance(prior_su.get(kind), dict) else None
            if isinstance(raw, dict) and raw:
                return raw
            block = prior_day.get(kind) if isinstance(prior_day.get(kind), dict) else None
            note = block.get("note") if isinstance(block, dict) else None
            return note if isinstance(note, dict) else None

        if "stool" not in shot_types_present:
            prior_stool = _prior_circle_note("stool")
            if isinstance(prior_stool, dict):
                stool_note = prior_stool
                prior_stool_findings = prior_su.get("findings") or []
                stool_bits = [
                    t for t in prior_stool_findings
                    if str(t).startswith("大便") or "大便" in str(t)[:8]
                ]
                if not stool_bits and isinstance(prior_day.get("stool"), dict):
                    stool_bits = list(prior_day["stool"].get("findings") or [])
                stool_urine_findings = list(stool_bits) + list(stool_urine_findings)
        if "urine" not in shot_types_present:
            prior_urine = _prior_circle_note("urine")
            if isinstance(prior_urine, dict):
                urine_note = prior_urine
                prior_urine_findings = prior_su.get("findings") or []
                urine_bits = [
                    t for t in prior_urine_findings
                    if str(t).startswith("尿尿") or "尿尿" in str(t)[:8]
                ]
                if not urine_bits and isinstance(prior_day.get("urine"), dict):
                    urine_bits = list(prior_day["urine"].get("findings") or [])
                stool_urine_findings = list(stool_urine_findings) + list(urine_bits)
    # ------------------------------------------------------------------
    # Phase 1 — special diseases + today feeling/discomfort + age + BMI
    # (+ pulse). Preliminary organ priors/patterns *before* Lab color.
    # ------------------------------------------------------------------
    prelim = build_preliminary_organ_baseline(
        conditions=conditions,
        symptoms=symptoms,
        discomfort=discomfort,
        female=female,
        age=age,
        height_cm=height_cm,
        weight_kg=weight_kg,
        pulse=pulse,
    )
    profile_ctx = prelim["profile_ctx"]
    text_notes = list(prelim["text_notes"] or [])
    pulse_notes = list(prelim["pulse_notes"] or [])
    pattern_scores = dict(prelim["pattern_scores"] or {})
    prelim_scores = dict(prelim["scores"] or {})
    patterns = dict(prelim["patterns"] or {})
    overlays = dict(prelim["overlays"] or {})
    evidence = prelim["evidence"]
    if (
        same_day
        and not pulse_notes
        and isinstance(prior_day.get("pulse"), dict)
        and isinstance(prior_day["pulse"].get("findings"), list)
    ):
        # Pulse payload was carried; restore prior pulse narrative if apply_pulse was quiet.
        pulse_notes = list(prior_day["pulse"]["findings"] or [])

    # Color marks only bookkeep spleen/stomach pattern_scores — not primary patterns.
    pattern_baseline = {
        organ: dict(evidence[organ])
        for organ in ("spleen", "stomach")
    }
    apply_color_findings(evidence, findings, include_uterus=female)
    for mark in (face_grid or {}).get("marks") or []:
        if not female and mark.get("organ") == "uterus":
            continue
        add(evidence, mark["organ"], mark["pattern"], mark["weight"])
    for mark in (tongue_grid or {}).get("marks") or []:
        if not female and mark.get("organ") == "uterus":
            continue
        add(evidence, mark["organ"], mark["pattern"], mark["weight"])
    for organ, name in (("spleen", "脾"), ("stomach", "胃")):
        for kind in pattern_kinds_gained(evidence[organ], pattern_baseline[organ]):
            pattern_scores[f"{name}{kind}"] += 1

    face_color = (face_grid or {}).get("color_health") or {}
    body_color = (tongue_grid or {}).get("body_color_health") or {}
    coat_color = (tongue_grid or {}).get("coat_color_health") or {}
    face_scores = face_color.get("organ_scores") if face_grid else None
    body_scores = body_color.get("organ_scores") if tongue_grid else None
    coat_scores = coat_color.get("organ_scores") if tongue_grid else None
    # Modality organ scores only when this session actually captured them with numerics.
    # Per-organ disease floors: unaffected organs stay ≥4 even when special disease opens
    # the global ΔE severe band. Score-1 consensus applied after compose.
    stool_scores = None
    urine_scores = None
    if isinstance(stool_note, dict):
        raw = stool_note.get("organ_scores")
        if isinstance(raw, dict) and raw:
            stool_scores = clamp_score_map_for_conditions(
                {k: v for k, v in raw.items() if v is not None},
                conditions,
                symptoms,
                discomfort,
            )
            if not stool_scores:
                stool_scores = None
    if isinstance(urine_note, dict):
        raw = urine_note.get("organ_scores")
        if isinstance(raw, dict) and raw:
            urine_scores = clamp_score_map_for_conditions(
                {k: v for k, v in raw.items() if v is not None},
                conditions,
                symptoms,
                discomfort,
            )
            if not urine_scores:
                urine_scores = None
    face_scores = clamp_score_map_for_conditions(
        face_scores, conditions, symptoms, discomfort
    )
    body_scores = clamp_score_map_for_conditions(
        body_scores, conditions, symptoms, discomfort
    )
    coat_scores = clamp_score_map_for_conditions(
        coat_scores, conditions, symptoms, discomfort
    )

    # ------------------------------------------------------------------
    # Phase 2 — face / tongue / coat Lab refine 健康 vs 實熱/實寒/虛熱/虛寒
    # ------------------------------------------------------------------
    face_patterns_raw = dict(face_color.get("organ_patterns") or {})
    body_patterns_raw = dict(body_color.get("organ_patterns") or {})
    coat_patterns_raw = dict(coat_color.get("organ_patterns") or {})
    color_refine = refine_patterns_with_color_modalities(
        patterns,
        overlays,
        face_patterns=face_patterns_raw,
        body_patterns=body_patterns_raw,
        coat_patterns=coat_patterns_raw,
        face_scores=face_scores,
        body_scores=body_scores,
        coat_scores=coat_scores,
        female=female,
    )
    patterns = color_refine["patterns"]
    overlays = color_refine["overlays"]
    for grid in (face_grid, tongue_grid):
        for organ, filename in ((grid or {}).get("organ_overlays") or {}).items():
            if not female and organ == "uterus":
                continue
            overlays[organ] = filename
            if filename == DAMP_OVERLAY:
                for key, _name, _score_key, pattern_key in ORGAN_META:
                    if not female and key == "uterus":
                        continue
                    if key == organ and patterns.get(pattern_key) in (
                        "待觀察",
                        "未定",
                        "健康",
                        None,
                        "",
                    ):
                        patterns[pattern_key] = "濕氣較重"

    # ------------------------------------------------------------------
    # Phase 3 — final numeric scores from modalities + proximity ceilings
    # ------------------------------------------------------------------
    source_maps = {
        "face": face_scores,
        "tongue_body": body_scores,
        "tongue_coat": coat_scores,
        "stool": stool_scores,
        "urine": urine_scores,
    }
    scores, breakdown = compose_organ_health(source_maps, include_uterus=female)
    scores = clamp_score_map_for_conditions(
        scores,
        conditions,
        symptoms,
        discomfort,
        source_maps=source_maps,
        apply_one_consensus=True,
    ) or {}
    used_sources = [key for key, value in source_maps.items() if value is not None]

    # Soft blend mid-band composites toward phase-1 priors (disease/age/BMI).
    for key, _name, score_key, _pattern_key in ORGAN_META:
        if not female and key == "uterus":
            continue
        if score_key not in scores or score_key not in prelim_scores:
            continue
        current = int(scores[score_key])
        prior = int(prelim_scores[score_key])
        if PATTERN_SCORE_MAX < current < HEALTHY_SCORE_MIN:
            blended = int(round(0.65 * current + 0.35 * prior))
            scores[score_key] = max(1, min(10, blended))

    # Aggregate lighting from this session's shots (mean CCT / brightness).
    ccts = [float(r["color_temperature_k"]) for r in color_reports if r.get("color_temperature_k") is not None]
    brights = [float(r["brightness"]) for r in color_reports if r.get("brightness") is not None]
    gains = [float(r["brightness_gain"]) for r in color_reports if r.get("brightness_gain") is not None]
    session_lighting = {
        "color_temperature_k": int(round(sum(ccts) / len(ccts))) if ccts else DEFAULT_COLOR_TEMPERATURE_K,
        "brightness": round(sum(brights) / len(brights), 4) if brights else None,
        "brightness_gain": round(sum(gains) / len(gains), 4) if gains else None,
        "per_shot": {
            r["shot_type"]: {
                "color_temperature_k": r.get("color_temperature_k"),
                "brightness": r.get("brightness"),
                "brightness_gain": r.get("brightness_gain"),
            }
            for r in color_reports
            if r.get("shot_type")
        },
    }
    prior_scores = (prior_session or {}).get("scores") if prior_session else None
    prior_lighting = (prior_session or {}).get("lighting") if prior_session else None
    scores, stabilize_meta = stabilize_organ_scores(
        scores, prior_scores, session_lighting, prior_lighting, severe_gate=gate
    )
    # Stabilize still uses the global gate; re-apply disease floors + score-1 consensus.
    scores = clamp_score_map_for_conditions(
        scores,
        conditions,
        symptoms,
        discomfort,
        source_maps=source_maps,
        apply_one_consensus=True,
    ) or {}

    # Near-healthy face / tongue / coat → lift composites (shared web+App scoring).
    face_patterns_for_boost = dict(face_patterns_raw)
    body_patterns_for_boost = dict(body_patterns_raw)
    coat_patterns_for_boost = dict(coat_patterns_raw)
    modality_indications = collect_modality_organ_indications(
        face_grid=face_grid,
        tongue_grid=tongue_grid,
        face_patterns=face_patterns_for_boost,
        body_patterns=body_patterns_for_boost,
        coat_patterns=coat_patterns_for_boost,
        face_findings=face_findings,
        tongue_findings=tongue_findings,
    )
    dual_hit = dual_modality_hit_organs(modality_indications)
    healthy_proximity = assess_healthy_proximity(
        face_grid=face_grid,
        tongue_grid=tongue_grid,
        face_scores=face_scores,
        body_scores=body_scores,
        coat_scores=coat_scores,
        face_patterns=face_patterns_for_boost,
        body_patterns=body_patterns_for_boost,
        coat_patterns=coat_patterns_for_boost,
    )
    pathologic_for_boost = pathologic_organs_from_patterns(
        face_patterns_for_boost,
        body_patterns_for_boost,
        coat_patterns_for_boost,
    )
    scores, healthy_boost_meta = apply_healthy_proximity_boost(
        scores,
        healthy_proximity,
        source_maps=source_maps,
        pathologic_organs=pathologic_for_boost,
        blocked_organs=dual_hit,
        conditions=conditions,
        profile_ctx=profile_ctx,
    )
    scores = clamp_score_map_for_conditions(
        scores,
        conditions,
        symptoms,
        discomfort,
        source_maps=source_maps,
        apply_one_consensus=True,
    ) or {}

    # Optional teaching bump (ORGAN_SCORE_BIAS=0 → no-op), then dual-hit drop wins.
    scores = apply_organ_score_bias(scores) or {}
    scores, dual_hit_meta = apply_dual_modality_organ_drop(scores, dual_hit)
    scores = clamp_score_map_for_conditions(
        scores,
        conditions,
        symptoms,
        discomfort,
        source_maps=source_maps,
        apply_one_consensus=True,
    ) or {}

    # Final pattern pass: healthy composite clears soft prelim; extreme Lab already set.
    for key, _name, score_key, pattern_key in ORGAN_META:
        if not female and key == "uterus":
            continue
        if score_key not in scores or scores.get(score_key) is None:
            continue
        if int(scores[score_key]) >= HEALTHY_SCORE_MIN:
            patterns[pattern_key] = "健康"
            overlays[key] = None

    stabilize_meta["disease_affected_organs"] = sorted(disease_affected_organs(conditions))
    stabilize_meta["symptom_severe"] = bool(severe_symptom_wording(symptoms, discomfort))
    stabilize_meta["healthy_proximity"] = healthy_proximity
    stabilize_meta["healthy_boost"] = healthy_boost_meta
    stabilize_meta["dual_modality_hit"] = {
        "indications": {k: sorted(v) for k, v in modality_indications.items()},
        "hit_organs": sorted(dual_hit),
        "drop": dual_hit_meta,
    }
    stabilize_meta["profile_tcm"] = profile_ctx
    stabilize_meta["organ_score_bias"] = ORGAN_SCORE_BIAS
    stabilize_meta["quiet_floor"] = QUIET_HEALTH_FLOOR
    stabilize_meta["healthy_score_min"] = HEALTHY_SCORE_MIN
    for key, info in breakdown.items():
        score_key = next((sk for k, _n, sk, _pk in ORGAN_META if k == key), None)
        if score_key and score_key in scores:
            info["composite"] = scores[score_key]
            info["stabilized"] = bool(stabilize_meta.get("applied"))

    # Learn device lighting habits (silent). Prefer raw CCT/brightness when present.
    raw_ccts = [float(r["cct_raw"]) for r in color_reports if r.get("cct_raw") is not None]
    raw_brights = [
        float(r.get("brightness_raw") if r.get("brightness_raw") is not None else r.get("brightness"))
        for r in color_reports
        if r.get("brightness_raw") is not None or r.get("brightness") is not None
    ]
    mean_delta = None
    if prior_scores:
        deltas: list[float] = []
        for key, value in scores.items():
            if key in prior_scores and prior_scores.get(key) is not None:
                deltas.append(float(value) - float(prior_scores[key]))
        if deltas:
            mean_delta = sum(deltas) / len(deltas)
    measured_cct = (
        sum(raw_ccts) / len(raw_ccts)
        if raw_ccts
        else float(session_lighting["color_temperature_k"])
    )
    measured_bright = (
        sum(raw_brights) / len(raw_brights)
        if raw_brights
        else float(session_lighting.get("brightness") or TARGET_RELATIVE_BRIGHTNESS)
    )
    updated_calib = learn_from_session(
        calib_state,
        device_key,
        measured_cct=measured_cct,
        measured_brightness=measured_bright,
        quiet=not gate,
        mean_score_delta=mean_delta,
    )
    session_lighting["device_key"] = device_key
    session_lighting["calib"] = {
        report["shot_type"]: report.get("lighting_calib")
        for report in color_reports
        if report.get("lighting_calib")
    }

    organ_health = serialize_organ_health(scores, breakdown, used_sources)
    organ_health["pattern_scores"] = pattern_scores
    organ_health["lighting"] = session_lighting
    organ_health["score_stabilize"] = stabilize_meta
    organ_health["healthy_proximity"] = healthy_proximity
    organ_health["healthy_boost"] = healthy_boost_meta
    organ_health["lighting_calib"] = updated_calib
    organ_health["device_key"] = device_key
    organ_health["pipeline"] = {
        "phase1_preliminary": {
            "scores": dict(prelim_scores),
            "patterns": dict(prelim["patterns"] or {}),
            "ceilings": dict(prelim.get("ceilings") or {}),
            "soft_patterns": dict((profile_ctx or {}).get("soft_patterns") or {}),
        },
        "phase2_color_refine": {
            "refined_organs": list(color_refine.get("refined_organs") or []),
            "patterns": dict(patterns),
        },
        "phase3_final": {
            "scores": dict(scores),
            "patterns": dict(patterns),
        },
    }
    # Text-only stool/urine notes (no image blobs) ride along existing composite JSON.
    if stool_note or urine_note or stool_urine_findings:
        organ_health["stool_urine"] = {
            "stool": stool_note,
            "urine": urine_note,
            "findings": list(stool_urine_findings),
        }

    # Persist today's modality snapshots so the next shot can update only one item.
    day_modalities: dict[str, Any] = {}
    if isinstance(prior_day, dict):
        day_modalities.update(prior_day)
    if face_grid is not None:
        day_modalities["face"] = {
            "color_label": next(
                (
                    r.get("color_label")
                    for r in color_reports
                    if r.get("shot_type") == "face" and r.get("color_label")
                ),
                (day_modalities.get("face") or {}).get("color_label")
                or (face_grid.get("complexion") or {}).get("organ_summary")
                or (face_grid.get("complexion") or {}).get("interpretation")
                or (face_grid.get("complexion") or {}).get("bias")
                or "臉色已測",
            ),
            "findings": list(face_findings)
            or list((day_modalities.get("face") or {}).get("findings") or []),
        }
    if tongue_grid is not None:
        day_modalities["tongue"] = {
            "color_label": next(
                (
                    r.get("color_label")
                    for r in color_reports
                    if r.get("shot_type") == "tongue" and r.get("color_label")
                ),
                (day_modalities.get("tongue") or {}).get("color_label") or "舌頭已測",
            ),
            "findings": list(tongue_findings)
            or list((day_modalities.get("tongue") or {}).get("findings") or []),
        }
    def _circle_findings(kind: str) -> list[str]:
        if kind == "stool":
            matched = [
                t for t in stool_urine_findings
                if str(t).startswith("大便") or "大便" in str(t)[:8]
            ]
        else:
            matched = [
                t for t in stool_urine_findings
                if str(t).startswith("尿尿") or "尿尿" in str(t)[:8]
            ]
        # Re-shot this session: never fall back to yesterday-of-today prior findings.
        if kind in shot_types_present:
            if matched:
                return matched
            note = stool_note if kind == "stool" else urine_note
            label = ""
            if isinstance(note, dict) and isinstance(note.get("class"), dict):
                label = str(note["class"].get("label") or "").strip()
            tag = "大便" if kind == "stool" else "尿尿"
            return [f"{tag}：{label or '已測'}"]
        return matched or list((day_modalities.get(kind) or {}).get("findings") or [])

    if stool_note is not None:
        day_modalities["stool"] = {
            "color_label": (stool_note.get("class") or {}).get("label")
            if isinstance(stool_note.get("class"), dict)
            else "大便已測",
            "findings": _circle_findings("stool"),
            "note": stool_note,
        }
    if urine_note is not None:
        day_modalities["urine"] = {
            "color_label": (urine_note.get("class") or {}).get("label")
            if isinstance(urine_note.get("class"), dict)
            else "尿尿已測",
            "findings": _circle_findings("urine"),
            "note": urine_note,
        }
    if pulse is not None or pulse_notes:
        day_modalities["pulse"] = {
            "present": True,
            "findings": list(pulse_notes)
            or list((day_modalities.get("pulse") or {}).get("findings") or []),
        }
    if day_modalities:
        organ_health["day_modalities"] = day_modalities
        # Prefer a stable multi-modality color label for UI.
        label_bits = []
        for key in ("face", "tongue", "stool", "urine"):
            block = day_modalities.get(key)
            if isinstance(block, dict) and block.get("color_label"):
                tag = {"face": "臉", "tongue": "舌", "stool": "大便", "urine": "尿尿"}[key]
                label_bits.append(f"{tag}：{block['color_label']}")
        if day_modalities.get("pulse"):
            label_bits.append("脈：已測")
        if label_bits:
            color_label = "／".join(label_bits)

    # Cross-check face × tongue body × coating; weigh 特殊疾病 + 今日感覺／不舒服.
    face_organ_patterns = dict(face_patterns_raw)
    body_organ_patterns = dict(body_patterns_raw)
    coat_organ_patterns = dict(coat_patterns_raw)
    consensus = apply_multi_source_organ_consensus(
        patterns,
        overlays,
        face_patterns=face_organ_patterns,
        body_patterns=body_organ_patterns,
        coat_patterns=coat_organ_patterns,
        conditions=conditions,
        symptoms=symptoms,
        discomfort=discomfort,
        female=female,
        scores=scores,
    )
    # Soft menopause / BMI patterns after consensus (do not override Lab extremes).
    soft_meta = apply_profile_soft_patterns(
        patterns,
        overlays,
        scores=scores,
        profile_ctx=profile_ctx,
        female=female,
    )
    organ_health["pipeline"]["phase3_final"]["patterns"] = dict(patterns)
    organ_health["pipeline"]["phase3_final"]["scores"] = dict(scores)
    organ_health["multi_source_consensus"] = {
        "organs": consensus.get("organs") or {},
        "symptom_leans": consensus.get("symptom_leans") or {},
        "global_symptom_family": consensus.get("global_symptom_family"),
    }
    organ_health["profile_tcm"] = profile_ctx
    organ_health["profile_soft_patterns"] = soft_meta

    # Refresh user-facing face / tongue lines so they reflect the comparison.
    if isinstance(face_grid, dict):
        complexion_block = face_grid.get("complexion")
        if not isinstance(complexion_block, dict):
            complexion_block = {}
            face_grid["complexion"] = complexion_block
        prior_face_summary = str(
            complexion_block.get("organ_summary")
            or complexion_block.get("interpretation")
            or ""
        ).strip()
        # Preserve unfiltered face organ brief across day merges / filtered summaries.
        face_brief = str(complexion_block.get("organ_brief") or "").strip()
        if not face_brief:
            seeded = _normalize_face_organ_brief(prior_face_summary)
            if seeded:
                face_brief = seeded
                complexion_block["organ_brief"] = seeded
        face_summary = build_cross_checked_face_summary(
            prior_face_summary,
            face_patterns=face_organ_patterns,
            body_patterns=body_organ_patterns,
            coat_patterns=coat_organ_patterns,
            consensus=consensus,
            region_colors=region_colors,
            face_organ_brief=face_brief,
        )
        complexion_block["organ_summary"] = face_summary
        complexion_block["interpretation"] = face_summary
        if day_modalities.get("face") and isinstance(day_modalities["face"], dict):
            day_modalities["face"]["color_label"] = face_summary
        for idx, item in enumerate(list(findings)):
            text = str(item or "")
            if text.startswith("臉：") or text.startswith("臉色："):
                findings[idx] = f"臉：{face_summary}"
                break

    body_line = str(region_colors.get("tongue_body_color") or "")
    coat_line = str(region_colors.get("tongue_coat_color") or "")
    if isinstance(tongue_grid, dict):
        body_obj = tongue_grid.get("body") if isinstance(tongue_grid.get("body"), dict) else {}
        coat_obj = tongue_grid.get("coating") if isinstance(tongue_grid.get("coating"), dict) else {}
        if not body_line and body_obj:
            body_line = f"{body_obj.get('bias') or ''}／{body_obj.get('meaning') or ''}".strip("／")
        if not coat_line and coat_obj:
            coat_line = f"{coat_obj.get('bias') or ''}／{coat_obj.get('meaning') or ''}".strip("／")
    new_body, new_coat = build_cross_checked_tongue_lines(
        body_text=body_line,
        coat_text=coat_line,
        face_patterns=face_organ_patterns,
        body_patterns=body_organ_patterns,
        coat_patterns=coat_organ_patterns,
        region_colors=region_colors,
    )
    if new_body:
        region_colors["tongue_body_color"] = new_body
    if new_coat:
        region_colors["tongue_coat_color"] = new_coat
    if (new_body or new_coat) and isinstance(day_modalities.get("tongue"), dict):
        bits = []
        if new_body:
            bits.append(
                new_body
                if str(new_body).startswith("舌")
                else f"舌質{new_body}"
            )
        if new_coat:
            bits.append(
                new_coat
                if str(new_coat).startswith("苔") or str(new_coat).startswith("舌")
                else f"舌苔{new_coat}"
            )
        day_modalities["tongue"]["color_label"] = "；".join(bits)
    if day_modalities:
        label_bits = []
        for key in ("face", "tongue", "stool", "urine"):
            block = day_modalities.get(key)
            if isinstance(block, dict) and block.get("color_label"):
                tag = {"face": "臉", "tongue": "舌", "stool": "大便", "urine": "尿尿"}[key]
                label_bits.append(f"{tag}：{block['color_label']}")
        if day_modalities.get("pulse"):
            label_bits.append("脈：已測")
        if label_bits:
            color_label = "／".join(label_bits)
            organ_health["day_modalities"] = day_modalities

    consensus_notes = list(consensus.get("notes") or [])
    all_findings = findings + stool_urine_findings + text_notes + pulse_notes + consensus_notes
    if not female:
        all_findings = [item for item in all_findings if "子宮" not in str(item)]
    if not all_findings:
        all_findings = ["資料不足：尚未有可判分來源的臟腑不記分，請依各格提示拍攝"]

    result = {
        "dominant_color": dominant,
        "hsv": hsv,
        "color_label": color_label,
        "region_colors": region_colors,
        "findings": all_findings,
        "scores": scores,
        "pattern_scores": pattern_scores,
        "organ_health": organ_health,
        "patterns": patterns,
        "overlays": overlays,
        "face_grid": face_grid,
        "tongue_grid": tongue_grid,
        "complexion": (face_grid or {}).get("complexion"),
        "face_preview": face_preview,
        "tongue_preview": tongue_preview,
        "stool": stool_note,
        "urine": urine_note,
        "crop": crops,
        "color_temperature_k": session_lighting["color_temperature_k"],
        "color_temperature_auto": True,
        "color_temperatures": {
            report["shot_type"]: report.get("color_temperature_k")
            for report in color_reports
            if report.get("shot_type")
        },
        "brightness": session_lighting.get("brightness"),
        "brightness_gain": session_lighting.get("brightness_gain"),
        "lighting": session_lighting,
        "score_stabilize": stabilize_meta,
        "device_key": device_key,
        "lighting_calib_json": updated_calib,
        "calib_reports": [
            {k: v for k, v in report.items() if k != "preview"}
            for report in color_reports
        ],
        "online_calib": online_by_mod,
        "disclaimer": "此為教學示範用色彩／臟腑對應邏輯，不能取代醫師診斷。CNN 醫學模型可於蒐集標註照片後再訓練。",
    }
    if not female:
        omit_uterus_judgment(result)
    return result
