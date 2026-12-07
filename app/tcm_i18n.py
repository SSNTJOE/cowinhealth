"""Shared TCM / exam / diet label maps for zh → en/ja/ko UI display.

Canonical stored values stay Traditional Chinese (scoring, MySQL, allergies).
UI lang ≠ zh: replace known tokens when rendering short conclusions and prefixes.
"""

from __future__ import annotations

from typing import Any

# Bias / pattern tokens that appear in face/tongue conclusions and organ stickers.
BIAS_I18N: dict[str, dict[str, str]] = {
    "實熱": {"en": "Excess heat", "ja": "実熱", "ko": "실열"},
    "虛熱": {"en": "Deficiency heat", "ja": "虚熱", "ko": "허열"},
    "實寒": {"en": "Excess cold", "ja": "実寒", "ko": "실한"},
    "虛寒": {"en": "Deficiency cold", "ja": "虚寒", "ko": "허한"},
    "濕氣": {"en": "Dampness", "ja": "湿気", "ko": "습기"},
    "濕熱": {"en": "Damp-heat", "ja": "湿熱", "ko": "습열"},
    "寒濕": {"en": "Cold-damp", "ja": "寒湿", "ko": "한습"},
    "血瘀": {"en": "Blood stasis", "ja": "血瘀", "ko": "혈어"},
    "偏紅": {"en": "Reddish", "ja": "やや赤い", "ko": "다소 붉음"},
    "偏白": {"en": "Pale", "ja": "やや白い", "ko": "다소 창백"},
    "偏青紫": {"en": "Bluish-purple", "ja": "青紫寄り", "ko": "청자색"},
    "淡白無血色": {"en": "Pale, bloodless", "ja": "淡白で血色なし", "ko": "담백·혈색 없음"},
    "黃苔": {"en": "Yellow coating", "ja": "黄苔", "ko": "황태"},
    "焦黃苔": {"en": "Scorched yellow coat", "ja": "焦黄苔", "ko": "초황태"},
    "白厚苔": {"en": "Thick white coat", "ja": "白厚苔", "ko": "백후태"},
    "剝苔": {"en": "Peeled coating", "ja": "剥苔", "ko": "박태"},
    "邊紅": {"en": "Red edges", "ja": "辺が赤い", "ko": "가장자리 붉음"},
    "邊紅暗紫": {"en": "Dark-purple edges", "ja": "辺が紅暗紫", "ko": "가장자리 홍암자"},
    "邊淡白": {"en": "Pale edges", "ja": "辺が淡白", "ko": "가장자리 담백"},
    "需留意": {"en": "Needs attention", "ja": "要注意", "ko": "주의 필요"},
    "正常": {"en": "Normal", "ja": "正常", "ko": "정상"},
    "已測": {"en": "Checked", "ja": "測定済", "ko": "측정됨"},
    "健康": {"en": "Healthy", "ja": "健康", "ko": "건강"},
    "待觀察": {"en": "Watch", "ja": "経過観察", "ko": "관찰 필요"},
    "實證熱證": {"en": "Excess heat", "ja": "実証熱証", "ko": "실증 열증"},
    "實證寒證": {"en": "Excess cold", "ja": "実証寒証", "ko": "실증 한증"},
    "虛證熱證": {"en": "Deficiency heat", "ja": "虚証熱証", "ko": "허증 열증"},
    "虛證寒證": {"en": "Deficiency cold", "ja": "虚証寒証", "ko": "허증 한증"},
    "濕氣較重": {"en": "Dampness", "ja": "湿が強い", "ko": "습이 무거움"},
    "基本色": {"en": "Baseline", "ja": "基準色", "ko": "기준색"},
}

# Short clinical conclusions / organ phrases commonly shown in summaries.
PHRASE_I18N: dict[str, dict[str, str]] = {
    "心火盛": {"en": "Heart fire", "ja": "心火旺", "ko": "심화 왕성"},
    "心肺氣虛": {"en": "Heart–lung qi deficiency", "ja": "心肺気虚", "ko": "심폐기허"},
    "肝火旺": {"en": "Liver fire", "ja": "肝火旺", "ko": "간화 왕성"},
    "肝血虛": {"en": "Liver blood deficiency", "ja": "肝血虚", "ko": "간혈허"},
    "肝膽濕熱": {"en": "Liver–gallbladder damp-heat", "ja": "肝胆湿熱", "ko": "간담습열"},
    "氣鬱化火": {"en": "Qi stagnation turning to fire", "ja": "気鬱化火", "ko": "기울화화"},
    "腎陰虛": {"en": "Kidney yin deficiency", "ja": "腎陰虚", "ko": "신음허"},
    "腎陽虛": {"en": "Kidney yang deficiency", "ja": "腎陽虚", "ko": "신양허"},
    "命門火衰": {"en": "Mingmen fire decline", "ja": "命門火衰", "ko": "명문화쇠"},
    "胃腸實熱": {"en": "GI excess heat", "ja": "胃腸実熱", "ko": "위장 실열"},
    "胃腸濕熱": {"en": "GI damp-heat", "ja": "胃腸湿熱", "ko": "위장 습열"},
    "熱盛傷津": {"en": "Heat damaging fluids", "ja": "熱盛傷津", "ko": "열성상진"},
    "胃虛寒": {"en": "Stomach deficiency cold", "ja": "胃虚寒", "ko": "위 허한"},
    "脾腎陽虛": {"en": "Spleen–kidney yang deficiency", "ja": "脾腎陽虚", "ko": "비신양허"},
    "肝實熱": {"en": "Liver excess heat", "ja": "肝実熱", "ko": "간 실열"},
    "肺實熱": {"en": "Lung excess heat", "ja": "肺実熱", "ko": "폐 실열"},
    "肺虛寒": {"en": "Lung deficiency cold", "ja": "肺虚寒", "ko": "폐 허한"},
    "心實熱": {"en": "Heart excess heat", "ja": "心実熱", "ko": "심 실열"},
    "心虛寒": {"en": "Heart deficiency cold", "ja": "心虚寒", "ko": "심 허한"},
    "脾虛寒": {"en": "Spleen deficiency cold", "ja": "脾虚寒", "ko": "비 허한"},
    "鮮紅": {"en": "Bright red", "ja": "鮮紅", "ko": "선홍"},
    "深紅": {"en": "Deep red", "ja": "深紅", "ko": "심홍"},
}

PREFIX_I18N: dict[str, dict[str, str]] = {
    "臉色": {"en": "Complexion", "ja": "顔色", "ko": "안색"},
    "唇": {"en": "Lips", "ja": "唇", "ko": "입술"},
    "舌質": {"en": "Tongue body", "ja": "舌質", "ko": "설질"},
    "舌苔": {"en": "Tongue coat", "ja": "舌苔", "ko": "설태"},
    "舌": {"en": "Tongue", "ja": "舌", "ko": "혀"},
    "大便": {"en": "Stool", "ja": "便", "ko": "대변"},
    "尿尿": {"en": "Urine", "ja": "尿", "ko": "소변"},
    "食療整理": {"en": "Diet notes", "ja": "食養生まとめ", "ko": "식양생 정리"},
    "主要證型": {"en": "Main patterns", "ja": "主な証型", "ko": "주요 증형"},
    "本場有測來源": {"en": "Sources this session", "ja": "今回の測定源", "ko": "이번 측정 출처"},
    "教學示範，非診斷。": {
        "en": "Teaching demo, not a diagnosis.",
        "ja": "教材デモであり診断ではありません。",
        "ko": "교육 시연이며 진단이 아닙니다.",
    },
}


def normalize_lang(code: str | None) -> str:
    raw = (code or "zh").strip().lower().replace("_", "-")
    if raw.startswith("zh"):
        return "zh"
    if raw.startswith("ja"):
        return "ja"
    if raw.startswith("ko"):
        return "ko"
    if raw.startswith("en"):
        return "en"
    return "zh"


def localize_token(text: str, lang: str | None) -> str:
    """Replace known TCM tokens/phrases in a short UI string for en/ja/ko."""
    code = normalize_lang(lang)
    if code == "zh" or not text:
        return text
    s = str(text)
    # Longer phrases first so 肝膽濕熱 wins over 濕熱.
    for table in (PHRASE_I18N, BIAS_I18N, PREFIX_I18N):
        for zh, maps in sorted(table.items(), key=lambda kv: -len(kv[0])):
            loc = maps.get(code)
            if loc and zh in s:
                s = s.replace(zh, loc)
    return s


def maps_for_client() -> dict[str, Any]:
    """Payload for web/App shared maps (canonical zh keys)."""
    return {
        "bias": BIAS_I18N,
        "phrase": PHRASE_I18N,
        "prefix": PREFIX_I18N,
    }
