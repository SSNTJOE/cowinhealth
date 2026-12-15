# -*- coding: utf-8 -*-
"""HIRE-121 follow-up: leftover Chinese + global longest-match localize."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXTRA_PHRASE = {
    "簡結": {"en": "summary", "ja": "要約", "ko": "요약"},
    "口乾": {"en": "Dry mouth", "ja": "口渇", "ko": "구건"},
    "燥熱": {"en": "Dry heat", "ja": "燥熱", "ko": "조열"},
    "寒濕阻滯": {"en": "Cold-damp obstruction", "ja": "寒湿阻滞", "ko": "한습 저체"},
    "阻滯": {"en": "obstruction", "ja": "阻滞", "ko": "저체"},
    "白膩苔": {"en": "Thick greasy white coating", "ja": "白膩苔", "ko": "백니태"},
    "黃膩苔": {"en": "Thick greasy yellow coating", "ja": "黄膩苔", "ko": "황니태"},
    "上區白膩苔": {
        "en": "Upper-zone thick greasy white coating",
        "ja": "上区の白膩苔",
        "ko": "상구 백니태",
    },
    "上區黃膩苔": {
        "en": "Upper-zone thick greasy yellow coating",
        "ja": "上区の黄膩苔",
        "ko": "상구 황니태",
    },
    "教學示範": {"en": "Teaching demo", "ja": "教材デモ", "ko": "교육 시연"},
}

EXTRA_BIAS = {
    "膩苔": {"en": "Greasy coating", "ja": "膩苔", "ko": "니태"},
}

LOCALIZE_PY = '''
def localize_token(text: str, lang: str | None) -> str:
    """Replace known TCM tokens/phrases in a short UI string for en/ja/ko."""
    code = normalize_lang(lang)
    if code == "zh" or not text:
        return text
    s = str(text)
    # Global longest-match across phrase/bias/prefix so PREFIX 舌 cannot
    # carve 淡紅舌 into 淡紅Tongue when the full phrase exists.
    entries: list[tuple[str, dict[str, str]]] = []
    for table in (PHRASE_I18N, BIAS_I18N, PREFIX_I18N):
        entries.extend(table.items())
    for zh, maps in sorted(entries, key=lambda kv: -len(kv[0])):
        loc = maps.get(code)
        if loc and zh in s:
            s = s.replace(zh, loc)
    if code == "en":
        s = (
            s.replace("：", ": ")
            .replace("；", "; ")
            .replace("、", ", ")
            .replace("／", " / ")
            .replace("（", " (")
            .replace("）", ")")
        )
        s = re.sub(r"[ \\t]{2,}", " ", s).strip()
    return s
'''.lstrip()

LOCALIZE_JS = '''
/** Localize short exam/diet TCM strings when UI lang ≠ zh. */
function localizeTcmText(text) {
  const lang = (typeof getUiLang === "function") ? getUiLang() : "zh";
  const code = normalizeUiLang(lang);
  if (code === "zh" || !text) return String(text || "");
  let s = String(text);
  const entries = [];
  [TCM_I18N.phrase, TCM_I18N.bias, TCM_I18N.prefix].forEach((table) => {
    Object.keys(table || {}).forEach((zh) => entries.push([zh, table[zh]]));
  });
  entries.sort((a, b) => b[0].length - a[0].length).forEach(([zh, maps]) => {
    const loc = maps && maps[code];
    if (loc && s.indexOf(zh) >= 0) s = s.split(zh).join(loc);
  });
  if (code === "en") {
    s = s
      .replace(/：/g, ": ")
      .replace(/；/g, "; ")
      .replace(/、/g, ", ")
      .replace(/／/g, " / ")
      .replace(/（/g, " (")
      .replace(/）/g, ")");
    s = s.replace(/[ \\t]{2,}/g, " ").trim();
  }
  return s;
}
'''.lstrip()

LOCALIZE_KT = '''
    fun localize(text: String, lang: String): String {
        val code = when (lang.lowercase()) {
            "en", "english" -> "en"
            "ja", "jp" -> "ja"
            "ko", "kr" -> "ko"
            else -> "zh"
        }
        if (code == "zh" || text.isBlank()) return text
        var s = text
        val entries = (phrase.entries + bias.entries + prefix.entries)
            .sortedByDescending { it.key.length }
        for ((zh, maps) in entries) {
            val loc = maps[code] ?: continue
            if (s.contains(zh)) s = s.replace(zh, loc)
        }
        if (code == "en") {
            s = s
                .replace("：", ": ")
                .replace("；", "; ")
                .replace("、", ", ")
                .replace("／", " / ")
                .replace("（", " (")
                .replace("）", ")")
            s = s.replace(Regex("""[ \\t]{2,}"""), " ").trim()
        }
        return s
    }
'''.rstrip() + "\n"


def py_entry(zh: str, maps: dict[str, str]) -> str:
    return f'    "{zh}": {{"en": "{maps["en"]}", "ja": "{maps["ja"]}", "ko": "{maps["ko"]}"}},\n'


def js_entry(zh: str, maps: dict[str, str]) -> str:
    return f'    "{zh}": {{ en: "{maps["en"]}", ja: "{maps["ja"]}", ko: "{maps["ko"]}" }},\n'


def kt_entry(zh: str, maps: dict[str, str]) -> str:
    return (
        f'        "{zh}" to mapOf('
        f'"en" to "{maps["en"]}", "ja" to "{maps["ja"]}", "ko" to "{maps["ko"]}"),\n'
    )


def insert_before(text: str, anchor: str, block: str) -> str:
    if anchor not in text:
        raise SystemExit(f"anchor missing: {anchor[:80]!r}")
    return text.replace(anchor, block + anchor, 1)


def patch_py() -> None:
    path = ROOT / "app" / "tcm_i18n.py"
    text = path.read_text(encoding="utf-8")
    if "口乾" not in text:
        text = insert_before(
            text,
            '    "臉色簡結":',
            "".join(py_entry(k, v) for k, v in EXTRA_PHRASE.items()),
        )
    if "膩苔" not in text.split("BIAS_I18N", 1)[-1].split("PHRASE_I18N", 1)[0]:
        text = insert_before(
            text,
            '    "接近": {"en": "Near"',
            "".join(py_entry(k, v) for k, v in EXTRA_BIAS.items()),
        )
    if "import re" not in text:
        text = text.replace(
            "from __future__ import annotations\n\nfrom typing import Any\n",
            "from __future__ import annotations\n\nimport re\nfrom typing import Any\n",
            1,
        )
    old = re.search(
        r"def localize_token\(text: str, lang: str \| None\) -> str:.*?return s\n",
        text,
        flags=re.S,
    )
    if not old:
        raise SystemExit("localize_token missing")
    text = text[: old.start()] + LOCALIZE_PY + text[old.end() :]
    path.write_text(text, encoding="utf-8")
    print("patched", path)


def patch_js() -> None:
    path = ROOT / "app" / "static" / "common.js"
    text = path.read_text(encoding="utf-8")
    if '"口乾"' not in text:
        text = insert_before(
            text,
            '    "臉色簡結":',
            "".join(js_entry(k, v) for k, v in EXTRA_PHRASE.items()),
        )
    if '"膩苔"' not in text:
        # after 中性 extras already; insert near 接近 if present else after 中性
        anchor = '    "接近": { en: "Near"'
        if anchor not in text:
            anchor = '    "近似": { en: "approx."'
        text = insert_before(
            text,
            anchor,
            "".join(js_entry(k, v) for k, v in EXTRA_BIAS.items()),
        )
    old = re.search(
        r"/\*\* Localize short exam/diet TCM strings when UI lang ≠ zh\. \*/\nfunction localizeTcmText\(text\) \{.*?\n\}\n",
        text,
        flags=re.S,
    )
    if not old:
        raise SystemExit("localizeTcmText missing")
    text = text[: old.start()] + LOCALIZE_JS + "\n" + text[old.end() :]
    path.write_text(text, encoding="utf-8")
    print("patched", path)


def patch_kt() -> None:
    path = (
        ROOT
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "tube"
        / "healthing"
        / "TcmI18n.kt"
    )
    text = path.read_text(encoding="utf-8")
    if '"口乾"' not in text:
        text = insert_before(
            text,
            '        "臉色簡結" to mapOf',
            "".join(kt_entry(k, v) for k, v in EXTRA_PHRASE.items()),
        )
    if '"膩苔"' not in text:
        text = insert_before(
            text,
            '        "接近" to mapOf("en" to "Near"',
            "".join(kt_entry(k, v) for k, v in EXTRA_BIAS.items()),
        )
    old = re.search(
        r"    fun localize\(text: String, lang: String\): String \{.*?\n    \}\n",
        text,
        flags=re.S,
    )
    if not old:
        raise SystemExit("kt localize missing")
    text = text[: old.start()] + LOCALIZE_KT + text[old.end() :]
    path.write_text(text, encoding="utf-8")
    print("patched", path)


def main() -> None:
    patch_py()
    patch_js()
    patch_kt()
    print("ok")


if __name__ == "__main__":
    main()
