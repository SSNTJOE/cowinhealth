# -*- coding: utf-8 -*-
"""HIRE-121: patch shared TCM i18n tables (py / js / kt)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PHRASE_ADD = {
    "臉色簡結": {"en": "Face summary", "ja": "顔色要約", "ko": "안색 요약"},
    "五臟六腑簡結": {"en": "Organ summary", "ja": "五臓六腑要約", "ko": "오장육부 요약"},
    "接近正常": {"en": "Near normal", "ja": "正常に近い", "ko": "정상에 가까움"},
    "近淡紅舌、薄白苔": {
        "en": "Near pale-red tongue, thin white coating",
        "ja": "淡紅舌・薄白苔に近い",
        "ko": "담홍설·박백태에 가까움",
    },
    "近淡紅舌": {"en": "Near pale-red tongue", "ja": "淡紅舌に近い", "ko": "담홍설에 가까움"},
    "近淡紅": {"en": "Near pale-red", "ja": "淡紅に近い", "ko": "담홍에 가까움"},
    "淡紅舌": {"en": "Pale-red tongue", "ja": "淡紅舌", "ko": "담홍설"},
    "薄白苔": {"en": "Thin white coating", "ja": "薄白苔", "ko": "박백태"},
    "紅潤適中": {"en": "Healthy rosy tone", "ja": "紅潤適中", "ko": "홍윤 적중"},
    "半透明白": {"en": "Translucent white", "ja": "半透明の白", "ko": "반투명 백색"},
    "上區少苔、剝落苔或無苔 → 子宮陰血極度虧虛": {
        "en": "Upper-zone scant, peeled, or absent coating → severe uterine yin-blood deficiency",
        "ja": "上区の少苔・剥落苔または無苔 → 子宮の陰血が極度に虧虚",
        "ko": "상구 소태·박락태 또는 무태 → 자궁 음혈 극도 허손",
    },
    "上區舌紅而少苔或無苔 → 子宮虛熱": {
        "en": "Upper-zone red tongue with scant or no coating → uterine deficiency heat",
        "ja": "上区の舌紅で少苔または無苔 → 子宮虚熱",
        "ko": "상구 설홍·소태 또는 무태 → 자궁 허열",
    },
    "上區舌質鮮紅或深紅 → 子宮實熱": {
        "en": "Upper-zone bright- or deep-red tongue body → uterine excess heat",
        "ja": "上区の舌質が鮮紅または深紅 → 子宮実熱",
        "ko": "상구 설질 선홍 또는 심홍 → 자궁 실열",
    },
    "上區舌質淡白、無血色 → 子宮虛寒": {
        "en": "Upper-zone pale, bloodless tongue body → uterine deficiency cold",
        "ja": "上区の舌質が淡白・血色なし → 子宮虚寒",
        "ko": "상구 설질 담백·혈색 없음 → 자궁 허한",
    },
    "上區白膩苔 → 子宮寒濕（寒濕阻滯）": {
        "en": "Upper-zone thick greasy white coating → uterine cold-damp (cold-damp obstruction)",
        "ja": "上区の白膩苔 → 子宮寒湿（寒湿阻滞）",
        "ko": "상구 백니태 → 자궁 한습(한습 저체)",
    },
    "淡黃色／帶油光（近似）": {
        "en": "Pale yellow / oily sheen (approx.)",
        "ja": "淡黄／油光（近似）",
        "ko": "연노랑／유광(근사)",
    },
    "淡／鵝黃色（近似）": {
        "en": "Pale / goose-yellow (approx.)",
        "ja": "淡／ガチョウ黄（近似）",
        "ko": "옅은／거위 노랑(근사)",
    },
    "淡黃色／帶油光": {
        "en": "Pale yellow / oily sheen",
        "ja": "淡黄／油光",
        "ko": "연노랑／유광",
    },
    "淡／鵝黃色": {
        "en": "Pale / goose-yellow",
        "ja": "淡／ガチョウ黄",
        "ko": "옅은／거위 노랑",
    },
    "透明無色": {"en": "Clear / colorless", "ja": "透明無色", "ko": "투명 무색"},
    "深黃色（脫水）": {"en": "Deep yellow (dehydration)", "ja": "濃い黄色（脱水）", "ko": "진한 노랑(탈수)"},
    "濃茶／可樂色": {"en": "Dark tea / cola", "ja": "濃い茶／コーラ色", "ko": "진한 차／콜라색"},
    "膽紅素橘褐": {"en": "Bilirubin orange-brown", "ja": "ビリルビン橙褐", "ko": "빌리루빈 주황갈"},
    "紅色／粉紅色（血尿）": {"en": "Red / pink (hematuria)", "ja": "赤／ピンク（血尿）", "ko": "빨강／분홍(혈뇨)"},
    "乳白色／混濁": {"en": "Milky / cloudy", "ja": "乳白色／混濁", "ko": "유백색／혼탁"},
    "黑色／瀝青色": {"en": "Black / tarry", "ja": "黒／タール色", "ko": "검정／타르색"},
    "灰白色／陶土色": {"en": "Clay / gray-white", "ja": "灰白／陶土色", "ko": "회백／점토색"},
    "鮮紅色／暗紅色": {"en": "Bright / dark red", "ja": "鮮赤／暗赤", "ko": "선홍／암홍"},
    "墨綠色／深綠色": {"en": "Dark / deep green", "ja": "深緑／濃緑", "ko": "진녹／짙은 초록"},
    "黃褐色／金黃色": {"en": "Yellow-brown / golden", "ja": "黄褐／金色", "ko": "황갈／금황"},
    "黃褐色／金黃色（近似）": {
        "en": "Yellow-brown / golden (approx.)",
        "ja": "黄褐／金色（近似）",
        "ko": "황갈／금황(근사)",
    },
    "黑色／瀝青色（近似）": {
        "en": "Black / tarry (approx.)",
        "ja": "黒／タール色（近似）",
        "ko": "검정／타르색(근사)",
    },
    "灰白色／陶土色（近似）": {
        "en": "Clay / gray-white (approx.)",
        "ja": "灰白／陶土色（近似）",
        "ko": "회백／점토색(근사)",
    },
    "鮮紅色／暗紅色（近似）": {
        "en": "Bright / dark red (approx.)",
        "ja": "鮮赤／暗赤（近似）",
        "ko": "선홍／암홍(근사)",
    },
    "墨綠色／深綠色（近似）": {
        "en": "Dark / deep green (approx.)",
        "ja": "深緑／濃緑（近似）",
        "ko": "진녹／짙은 초록(근사)",
    },
    "接近判定標準": {"en": "near teaching standard", "ja": "判定標準に近い", "ko": "판정 표준에 가까움"},
    "偏離教學色盤": {"en": "off teaching palette", "ja": "教材パレットから外れる", "ko": "교육 색판에서 벗어남"},
}

BIAS_ADD = {
    "近似": {"en": "approx.", "ja": "近似", "ko": "근사"},
    "接近": {"en": "Near", "ja": "近い", "ko": "가까움"},
    "淡紅": {"en": "Pale-red", "ja": "淡紅", "ko": "담홍"},
    "少苔": {"en": "Scant coating", "ja": "少苔", "ko": "소태"},
    "無苔": {"en": "No coating", "ja": "無苔", "ko": "무태"},
    "剝落苔": {"en": "Peeled coating", "ja": "剥落苔", "ko": "박락태"},
    "無法對照": {"en": "No match", "ja": "照合不可", "ko": "대조 불가"},
}

PREFIX_ADD = {
    "大腸": {"en": "Large intestine", "ja": "大腸", "ko": "대장"},
    "小腸": {"en": "Small intestine", "ja": "小腸", "ko": "소장"},
    "腸胃": {"en": "Intestine–stomach", "ja": "腸胃", "ko": "장위"},
    "脾胃": {"en": "Spleen–stomach", "ja": "脾胃", "ko": "비위"},
    "肝膽": {"en": "Liver–gallbladder", "ja": "肝胆", "ko": "간담"},
    "心肺": {"en": "Heart–lung", "ja": "心肺", "ko": "심폐"},
    "脾腎": {"en": "Spleen–kidney", "ja": "脾腎", "ko": "비신"},
    "肝腎": {"en": "Liver–kidney", "ja": "肝腎", "ko": "간신"},
    "膀胱": {"en": "Bladder", "ja": "膀胱", "ko": "방광"},
    "子宮": {"en": "Uterus", "ja": "子宮", "ko": "자궁"},
    "命門": {"en": "Mingmen", "ja": "命門", "ko": "명문"},
    "心": {"en": "Heart", "ja": "心", "ko": "심"},
    "肝": {"en": "Liver", "ja": "肝", "ko": "간"},
    "脾": {"en": "Spleen", "ja": "脾", "ko": "비"},
    "肺": {"en": "Lung", "ja": "肺", "ko": "폐"},
    "腎": {"en": "Kidney", "ja": "腎", "ko": "신"},
    "膽": {"en": "Gallbladder", "ja": "胆", "ko": "담"},
    "胃": {"en": "Stomach", "ja": "胃", "ko": "위"},
    "腸": {"en": "Intestine", "ja": "腸", "ko": "장"},
}


def py_entry(zh: str, maps: dict[str, str]) -> str:
    return f'    "{zh}": {{"en": "{maps["en"]}", "ja": "{maps["ja"]}", "ko": "{maps["ko"]}"}},\n'


def js_entry(zh: str, maps: dict[str, str]) -> str:
    return f'    "{zh}": {{ en: "{maps["en"]}", ja: "{maps["ja"]}", ko: "{maps["ko"]}" }},\n'


def kt_entry(zh: str, maps: dict[str, str]) -> str:
    return (
        f'        "{zh}" to mapOf('
        f'"en" to "{maps["en"]}", '
        f'"ja" to "{maps["ja"]}", '
        f'"ko" to "{maps["ko"]}"'
        f"),\n"
    )


def insert_after(text: str, anchor: str, block: str) -> str:
    if anchor not in text:
        raise SystemExit(f"anchor missing: {anchor[:80]!r}")
    return text.replace(anchor, anchor + block, 1)


def insert_before(text: str, anchor: str, block: str) -> str:
    if anchor not in text:
        raise SystemExit(f"anchor missing: {anchor[:80]!r}")
    return text.replace(anchor, block + anchor, 1)


def patch_py() -> None:
    path = ROOT / "app" / "tcm_i18n.py"
    text = path.read_text(encoding="utf-8")
    text = insert_before(
        text,
        '    "請拍攝以便判讀": {\n',
        "".join(py_entry(k, v) for k, v in PHRASE_ADD.items()),
    )
    text = insert_after(
        text,
        '    "中性": {"en": "Neutral", "ja": "中性", "ko": "중성"},\n',
        "".join(py_entry(k, v) for k, v in BIAS_ADD.items()),
    )
    pref_anchor = '    "教學示範，非診斷。": {\n        "en": "Teaching demo, not a diagnosis.",\n'
    idx = text.rfind(pref_anchor)
    if idx < 0:
        raise SystemExit("py prefix anchor missing")
    block = "".join(py_entry(k, v) for k, v in PREFIX_ADD.items())
    text = text[:idx] + block + text[idx:]
    path.write_text(text, encoding="utf-8")
    print("patched", path)


def patch_js() -> None:
    path = ROOT / "app" / "static" / "common.js"
    text = path.read_text(encoding="utf-8")
    text = insert_before(
        text,
        '    "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。": {\n',
        "".join(js_entry(k, v) for k, v in PHRASE_ADD.items()),
    )
    text = insert_after(
        text,
        '    "中性": { en: "Neutral", ja: "中性", ko: "중성" },\n',
        "".join(js_entry(k, v) for k, v in BIAS_ADD.items()),
    )
    pref_anchor = (
        '    "教學示範，非診斷。": { en: "Teaching demo, not a diagnosis.", '
        'ja: "教材デモであり診断ではありません。", ko: "교육 시연이며 진단이 아닙니다." },\n  },\n};'
    )
    idx = text.rfind(pref_anchor)
    if idx < 0:
        raise SystemExit("js prefix anchor missing")
    block = "".join(js_entry(k, v) for k, v in PREFIX_ADD.items())
    text = text[:idx] + block + text[idx:]
    path.write_text(text, encoding="utf-8")
    print("patched", path)


def patch_kt() -> None:
    path = ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "tube" / "healthing" / "TcmI18n.kt"
    text = path.read_text(encoding="utf-8")
    text = insert_before(
        text,
        '        "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。" to mapOf(\n',
        "".join(kt_entry(k, v) for k, v in PHRASE_ADD.items()),
    )
    text = insert_after(
        text,
        '        "中性" to mapOf("en" to "Neutral", "ja" to "中性", "ko" to "중성"),\n',
        "".join(kt_entry(k, v) for k, v in BIAS_ADD.items()),
    )
    pref_anchor = (
        '        "教學示範，非診斷。" to mapOf('
        '"en" to "Teaching demo, not a diagnosis.", '
        '"ja" to "教材デモであり診断ではありません。", '
        '"ko" to "교육 시연이며 진단이 아닙니다."),\n    )'
    )
    idx = text.rfind(pref_anchor)
    if idx < 0:
        raise SystemExit("kt prefix anchor missing")
    block = "".join(kt_entry(k, v) for k, v in PREFIX_ADD.items())
    text = text[:idx] + block + text[idx:]
    path.write_text(text, encoding="utf-8")
    print("patched", path)


def main() -> None:
    patch_py()
    patch_js()
    patch_kt()
    print("ok", len(PHRASE_ADD), len(BIAS_ADD), len(PREFIX_ADD))


if __name__ == "__main__":
    main()
