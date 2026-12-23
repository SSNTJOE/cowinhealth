"""Shared TCM / exam / diet label maps for zh → en/ja/ko UI display.

Canonical stored values stay Traditional Chinese (scoring, MySQL, allergies).
UI lang ≠ zh: replace known tokens when rendering short conclusions and prefixes.
"""

from __future__ import annotations

import re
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
    "鮮紅": {"en": "Bright red", "ja": "鮮紅", "ko": "선홍"},
    "深紅": {"en": "Deep red", "ja": "深紅", "ko": "심홍"},
    "青紫": {"en": "Bluish-purple", "ja": "青紫", "ko": "청자색"},
    "淡白晄白": {"en": "Pale / bright-white", "ja": "淡白晄白", "ko": "담백·晄백"},
    "苔色中性": {"en": "Neutral coating color", "ja": "苔色中性", "ko": "태색 중성"},
    "黑灰苔": {"en": "Dark-gray coating", "ja": "黒灰苔", "ko": "흑회태"},
    "白苔很少": {"en": "Very little white coat", "ja": "白苔が少ない", "ko": "백태 거의 없음"},
    "少白苔": {"en": "Scant white coat", "ja": "少白苔", "ko": "소백태"},
    "未見黃": {"en": "No yellow", "ja": "黄なし", "ko": "황태 없음"},
    "中性": {"en": "Neutral", "ja": "中性", "ko": "중성"},
    "近似": {"en": "approx.", "ja": "近似", "ko": "근사"},
    "膩苔": {"en": "Greasy coating", "ja": "膩苔", "ko": "니태"},
    "接近": {"en": "Near", "ja": "近い", "ko": "가까움"},
    "淡紅": {"en": "Pale-red", "ja": "淡紅", "ko": "담홍"},
    "少苔": {"en": "Scant coating", "ja": "少苔", "ko": "소태"},
    "無苔": {"en": "No coating", "ja": "無苔", "ko": "무태"},
    "剝落苔": {"en": "Peeled coating", "ja": "剥落苔", "ko": "박락태"},
    "無法對照": {"en": "No match", "ja": "照合不可", "ko": "대조 불가"},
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
    "腸胃實熱": {"en": "GI excess heat", "ja": "腸胃実熱", "ko": "장위 실열"},
    "胃腸濕熱": {"en": "GI damp-heat", "ja": "胃腸湿熱", "ko": "위장 습열"},
    "腎寒濕": {"en": "Kidney cold-damp", "ja": "腎の寒湿", "ko": "신 한습"},
    "心肺實寒": {"en": "Heart–lung excess cold", "ja": "心肺実寒", "ko": "심폐 실한"},
    "脾胃濕": {"en": "Spleen–stomach damp", "ja": "脾胃の湿", "ko": "비위 습"},
    "肝膽脾胃濕": {"en": "Liver–gallbladder–spleen–stomach damp", "ja": "肝胆脾胃の湿", "ko": "간담비위 습"},
    "熱盛傷津": {"en": "Heat damaging fluids", "ja": "熱盛傷津", "ko": "열성상진"},
    "胃虛寒": {"en": "Stomach deficiency cold", "ja": "胃虚寒", "ko": "위 허한"},
    "脾腎陽虛": {"en": "Spleen–kidney yang deficiency", "ja": "脾腎陽虚", "ko": "비신양허"},
    "肝實熱": {"en": "Liver excess heat", "ja": "肝実熱", "ko": "간 실열"},
    "肺實熱": {"en": "Lung excess heat", "ja": "肺実熱", "ko": "폐 실열"},
    "肺虛寒": {"en": "Lung deficiency cold", "ja": "肺虚寒", "ko": "폐 허한"},
    "心實熱": {"en": "Heart excess heat", "ja": "心実熱", "ko": "심 실열"},
    "心虛寒": {"en": "Heart deficiency cold", "ja": "心虚寒", "ko": "심 허한"},
    "脾虛寒": {"en": "Spleen deficiency cold", "ja": "脾虚寒", "ko": "비 허한"},
    "全臉實寒": {"en": "Whole-face excess cold", "ja": "全顔の実寒", "ko": "전면 실한"},
    "全臉實熱": {"en": "Whole-face excess heat", "ja": "全顔の実熱", "ko": "전면 실열"},
    "全臉虛寒": {"en": "Whole-face deficiency cold", "ja": "全顔の虚寒", "ko": "전면 허한"},
    "全臉虛熱": {"en": "Whole-face deficiency heat", "ja": "全顔の虚熱", "ko": "전면 허열"},
    "血瘀傾向": {"en": "Blood-stasis tendency", "ja": "血瘀傾向", "ko": "혈어 경향"},
    "寒邪凝滯": {"en": "Cold pathogen stagnation", "ja": "寒邪凝滞", "ko": "한사 응체"},
    "陽虛血虛": {"en": "Yang and blood deficiency", "ja": "陽虚血虚", "ko": "양허·혈허"},
    "實熱證": {"en": "Excess-heat pattern", "ja": "実熱証", "ko": "실열증"},
    "實寒證": {"en": "Excess-cold pattern", "ja": "実寒証", "ko": "실한증"},
    "虛熱證": {"en": "Deficiency-heat pattern", "ja": "虚熱証", "ko": "허열증"},
    "虛寒證": {"en": "Deficiency-cold pattern", "ja": "虚寒証", "ko": "허한증"},
    "未見黃／黑灰／少白苔": {
        "en": "No yellow / dark-gray / scant white coat",
        "ja": "黄／黒灰／少白苔なし",
        "ko": "황·흑회·소백태 없음",
    },
    "舌質偏青紫": {"en": "Tongue body bluish-purple", "ja": "舌質が青紫寄り", "ko": "설질 청자색"},
    "舌質偏紅": {"en": "Tongue body reddish", "ja": "舌質がやや赤い", "ko": "설질 다소 붉음"},
    "舌質偏白": {"en": "Tongue body pale", "ja": "舌質がやや白い", "ko": "설질 다소 창백"},
    "舌質偏淡嫩": {"en": "Tongue body pale and tender", "ja": "舌質が淡嫩", "ko": "설질 담연"},
    "未見明顯偏色": {"en": "No clear color bias", "ja": "明らかな偏色なし", "ko": "뚜렷한 편색 없음"},
    "未見全臉色偏": {"en": "No whole-face color bias", "ja": "全顔の偏色なし", "ko": "전면 편색 없음"},
    "未見明顯色差": {"en": "No clear color difference", "ja": "明らかな色差なし", "ko": "뚜렷한 색차 없음"},
    "接近基本色": {"en": "Near baseline color", "ja": "基準色に近い", "ko": "기준색에 가까움"},
    "面舌相符": {
        "en": "face and tongue agree",
        "ja": "面舌一致",
        "ko": "면·설 일치",
    },
    "面舌與今日感覺相符": {
        "en": "face, tongue, and today’s symptoms agree",
        "ja": "面舌と今日の体調が一致",
        "ko": "면·설과 오늘 컨디션 일치",
    },
    "面舌與特殊疾病／今日感覺相符": {
        "en": "face, tongue, conditions, and today’s symptoms agree",
        "ja": "面舌と特殊疾患／今日の体調が一致",
        "ko": "면·설과 특수질환／오늘 컨디션 일치",
    },
    "面舌相符，並參考特殊疾病": {
        "en": "face and tongue agree; special conditions noted",
        "ja": "面舌一致（特殊疾患も参考）",
        "ko": "면·설 일치(특수질환 참고)",
    },
    "與臉色相符": {
        "en": "agrees with complexion",
        "ja": "顔色と一致",
        "ko": "안색과 일치",
    },
    "與臉色不一致，暫待觀察": {
        "en": "differs from complexion; watch for now",
        "ja": "顔色と不一致、経過観察",
        "ko": "안색과 불일치, 관찰",
    },
    "暫待觀察": {"en": "watch for now", "ja": "経過観察", "ko": "관찰"},
    "臉色偏熱": {"en": "Complexion leans heat", "ja": "顔色が熱寄り", "ko": "안색 열 경향"},
    "臉色偏寒": {"en": "Complexion leans cold", "ja": "顔色が寒寄り", "ko": "안색 한 경향"},
    "臉色偏濕熱": {"en": "Complexion leans damp-heat", "ja": "顔色が湿熱寄り", "ko": "안색 습열 경향"},
    "臉色偏寒濕": {"en": "Complexion leans cold-damp", "ja": "顔色が寒湿寄り", "ko": "안색 한습 경향"},
    "舌象偏熱": {"en": "Tongue leans heat", "ja": "舌象が熱寄り", "ko": "설상 열 경향"},
    "舌象偏寒": {"en": "Tongue leans cold", "ja": "舌象が寒寄り", "ko": "설상 한 경향"},
    "舌象偏濕熱": {"en": "Tongue leans damp-heat", "ja": "舌象が湿熱寄り", "ko": "설상 습열 경향"},
    "舌象偏寒濕": {"en": "Tongue leans cold-damp", "ja": "舌象が寒湿寄り", "ko": "설상 한습 경향"},
    "未見明顯偏色（面舌相符）": {
        "en": "No clear color bias (face and tongue agree)",
        "ja": "明らかな偏色なし（面舌一致）",
        "ko": "뚜렷한 편색 없음(면·설 일치)",
    },
    "尚待面舌互參": {
        "en": "awaiting face–tongue cross-check",
        "ja": "面舌の相互参照待ち",
        "ko": "면·설 상호 대조 대기",
    },
    "色象與今日感覺不一致，暫待觀察": {
        "en": "Color reading differs from today’s symptoms; watch for now",
        "ja": "色象と今日の体調が不一致、経過観察",
        "ko": "색상과 오늘 컨디션 불일치, 관찰",
    },
    "臉色與舌象不一致，暫待觀察": {
        "en": "Complexion and tongue disagree; watch for now",
        "ja": "顔色と舌象が不一致、経過観察",
        "ko": "안색과 설상 불일치, 관찰",
    },
    "面舌不一致，依今日感覺暫從": {
        "en": "Face–tongue disagree; follow today’s symptoms toward",
        "ja": "面舌不一致、今日の体調に従い",
        "ko": "면·설 불일치, 오늘 컨디션에 따라",
    },
    "面舌不一致，參考特殊疾病與今日感覺暫從": {
        "en": "Face–tongue disagree; follow conditions and today’s symptoms toward",
        "ja": "面舌不一致、特殊疾患と今日の体調に従い",
        "ko": "면·설 불일치, 특수질환·오늘 컨디션에 따라",
    },
    "與特殊疾病相符": {
        "en": "agrees with special conditions",
        "ja": "特殊疾患と一致",
        "ko": "특수질환과 일치",
    },
    "與今日感覺相符": {
        "en": "agrees with today’s symptoms",
        "ja": "今日の体調と一致",
        "ko": "오늘 컨디션과 일치",
    },
    "建議參考": {"en": "Suggested recipes", "ja": "参考レシピ", "ko": "참고 레시피"},
    "教學參考非診斷。": {
        "en": "Teaching reference, not a diagnosis.",
        "ja": "教材参考であり診断ではありません。",
        "ko": "교육 참고이며 진단이 아닙니다.",
    },
    "教學參考非診斷": {
        "en": "Teaching reference, not a diagnosis",
        "ja": "教材参考であり診断ではありません",
        "ko": "교육 참고이며 진단이 아닙니다",
    },
    "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。": {
        "en": "Below is today’s cumulative session (retakes on the same day update only that item). Teaching demo, not a diagnosis.",
        "ja": "以下は本日の累積検査です（同日内の撮り直しはその項目のみ更新）。教材デモであり診断ではありません。",
        "ko": "아래는 오늘 누적 검사입니다(같은 날 재촬영은 해당 항목만 갱신). 교육 시연이며 진단이 아닙니다.",
    },
    "請拍攝臉／舌／大便以便判讀": {
        "en": "Photograph face / tongue / stool for reading",
        "ja": "顔／舌／便を撮影して判定してください",
        "ko": "얼굴／혀／대변을 촬영해 판독하세요",
    },
    "請拍攝臉／舌／尿尿以便判讀": {
        "en": "Photograph face / tongue / urine for reading",
        "ja": "顔／舌／尿を撮影して判定してください",
        "ko": "얼굴／혀／소변을 촬영해 판독하세요",
    },
    "請拍攝臉／舌以便判讀": {
        "en": "Photograph face / tongue for reading",
        "ja": "顔／舌を撮影して判定してください",
        "ko": "얼굴／혀를 촬영해 판독하세요",
    },
    "請拍攝尿尿以便判讀": {
        "en": "Photograph urine for reading",
        "ja": "尿を撮影して判定してください",
        "ko": "소변을 촬영해 판독하세요",
    },
    "簡結": {"en": "summary", "ja": "要約", "ko": "요약"},
    "口乾": {"en": "Dry mouth", "ja": "口渇", "ko": "구건"},
    "燥熱": {"en": "Dry heat", "ja": "燥熱", "ko": "조열"},
    "寒濕阻滯": {"en": "Cold-damp obstruction", "ja": "寒湿阻滞", "ko": "한습 저체"},
    "阻滯": {"en": "obstruction", "ja": "阻滞", "ko": "저체"},
    "白膩苔": {"en": "Thick greasy white coating", "ja": "白膩苔", "ko": "백니태"},
    "黃膩苔": {"en": "Thick greasy yellow coating", "ja": "黄膩苔", "ko": "황니태"},
    "上區白膩苔": {"en": "Upper-zone thick greasy white coating", "ja": "上区の白膩苔", "ko": "상구 백니태"},
    "上區黃膩苔": {"en": "Upper-zone thick greasy yellow coating", "ja": "上区の黄膩苔", "ko": "상구 황니태"},
    "教學示範": {"en": "Teaching demo", "ja": "教材デモ", "ko": "교육 시연"},
    "臉色簡結": {"en": "Face summary", "ja": "顔色要約", "ko": "안색 요약"},
    "五臟六腑簡結": {"en": "Organ summary", "ja": "五臓六腑要約", "ko": "오장육부 요약"},
    "接近正常": {"en": "Near normal", "ja": "正常に近い", "ko": "정상에 가까움"},
    "近淡紅舌、薄白苔": {"en": "Near pale-red tongue, thin white coating", "ja": "淡紅舌・薄白苔に近い", "ko": "담홍설·박백태에 가까움"},
    "近淡紅舌": {"en": "Near pale-red tongue", "ja": "淡紅舌に近い", "ko": "담홍설에 가까움"},
    "近淡紅": {"en": "Near pale-red", "ja": "淡紅に近い", "ko": "담홍에 가까움"},
    "淡紅舌": {"en": "Pale-red tongue", "ja": "淡紅舌", "ko": "담홍설"},
    "薄白苔": {"en": "Thin white coating", "ja": "薄白苔", "ko": "박백태"},
    "紅潤適中": {"en": "Healthy rosy tone", "ja": "紅潤適中", "ko": "홍윤 적중"},
    "半透明白": {"en": "Translucent white", "ja": "半透明の白", "ko": "반투명 백색"},
    "上區少苔、剝落苔或無苔 → 子宮陰血極度虧虛": {"en": "Upper-zone scant, peeled, or absent coating → severe uterine yin-blood deficiency", "ja": "上区の少苔・剥落苔または無苔 → 子宮の陰血が極度に虧虚", "ko": "상구 소태·박락태 또는 무태 → 자궁 음혈 극도 허손"},
    "上區舌紅而少苔或無苔 → 子宮虛熱": {"en": "Upper-zone red tongue with scant or no coating → uterine deficiency heat", "ja": "上区の舌紅で少苔または無苔 → 子宮虚熱", "ko": "상구 설홍·소태 또는 무태 → 자궁 허열"},
    "上區舌質鮮紅或深紅 → 子宮實熱": {"en": "Upper-zone bright- or deep-red tongue body → uterine excess heat", "ja": "上区の舌質が鮮紅または深紅 → 子宮実熱", "ko": "상구 설질 선홍 또는 심홍 → 자궁 실열"},
    "上區舌質淡白、無血色 → 子宮虛寒": {"en": "Upper-zone pale, bloodless tongue body → uterine deficiency cold", "ja": "上区の舌質が淡白・血色なし → 子宮虚寒", "ko": "상구 설질 담백·혈색 없음 → 자궁 허한"},
    "上區白膩苔 → 子宮寒濕（寒濕阻滯）": {"en": "Upper-zone thick greasy white coating → uterine cold-damp (cold-damp obstruction)", "ja": "上区の白膩苔 → 子宮寒湿（寒湿阻滞）", "ko": "상구 백니태 → 자궁 한습(한습 저체)"},
    "淡黃色／帶油光（近似）": {"en": "Pale yellow / oily sheen (approx.)", "ja": "淡黄／油光（近似）", "ko": "연노랑／유광(근사)"},
    "淡／鵝黃色（近似）": {"en": "Pale / goose-yellow (approx.)", "ja": "淡／ガチョウ黄（近似）", "ko": "옅은／거위 노랑(근사)"},
    "淡黃色／帶油光": {"en": "Pale yellow / oily sheen", "ja": "淡黄／油光", "ko": "연노랑／유광"},
    "大便外觀帶油光：胰臟／膽囊／小腸（教學示範，非診斷）": {"en": "Stool looks oily: pancreas / gallbladder / small intestine (teaching demo, not a diagnosis)", "ja": "便の外観に油光あり：膵臓／胆嚢／小腸（教材デモ、診断ではありません）", "ko": "대변 겉모습이 유광: 췌장／담낭／소장(교육 시연, 진단 아님)"},
    "淡／鵝黃色": {"en": "Pale / goose-yellow", "ja": "淡／ガチョウ黄", "ko": "옅은／거위 노랑"},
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
    "黃褐色／金黃色（近似）": {"en": "Yellow-brown / golden (approx.)", "ja": "黄褐／金色（近似）", "ko": "황갈／금황(근사)"},
    "黑色／瀝青色（近似）": {"en": "Black / tarry (approx.)", "ja": "黒／タール色（近似）", "ko": "검정／타르색(근사)"},
    "灰白色／陶土色（近似）": {"en": "Clay / gray-white (approx.)", "ja": "灰白／陶土色（近似）", "ko": "회백／점토색(근사)"},
    "鮮紅色／暗紅色（近似）": {"en": "Bright / dark red (approx.)", "ja": "鮮赤／暗赤（近似）", "ko": "선홍／암홍(근사)"},
    "墨綠色／深綠色（近似）": {"en": "Dark / deep green (approx.)", "ja": "深緑／濃緑（近似）", "ko": "진녹／짙은 초록(근사)"},
    "接近判定標準": {"en": "near teaching standard", "ja": "判定標準に近い", "ko": "판정 표준에 가까움"},
    "偏離教學色盤": {"en": "off teaching palette", "ja": "教材パレットから外れる", "ko": "교육 색판에서 벗어남"},
    "請拍攝以便判讀": {
        "en": "Photograph to enable reading",
        "ja": "撮影して判定してください",
        "ko": "촬영해 판독하세요",
    },
}

PREFIX_I18N: dict[str, dict[str, str]] = {
    "臉色": {"en": "Complexion", "ja": "顔色", "ko": "안색"},
    "臉": {"en": "Face", "ja": "顔", "ko": "얼굴"},
    "唇": {"en": "Lips", "ja": "唇", "ko": "입술"},
    "舌質": {"en": "Tongue body", "ja": "舌質", "ko": "설질"},
    "舌苔": {"en": "Tongue coat", "ja": "舌苔", "ko": "설태"},
    "舌": {"en": "Tongue", "ja": "舌", "ko": "혀"},
    "脈": {"en": "Pulse", "ja": "脈", "ko": "맥"},
    "大便": {"en": "Stool", "ja": "便", "ko": "대변"},
    "尿尿": {"en": "Urine", "ja": "尿", "ko": "소변"},
    "食療整理": {"en": "Diet notes", "ja": "食養生まとめ", "ko": "식양생 정리"},
    "主要證型": {"en": "Main patterns", "ja": "主な証型", "ko": "주요 증형"},
    "本場有測來源": {"en": "Sources this session", "ja": "今回の測定源", "ko": "이번 측정 출처"},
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
    # Global longest-match across phrase/bias/prefix so PREFIX 舌 cannot
    # carve 淡紅舌 into 淡紅Tongue when the full phrase exists.
    entries: list[tuple[str, dict[str, str]]] = []
    for table in (PHRASE_I18N, BIAS_I18N, PREFIX_I18N):
        entries.extend(table.items())
    for zh, maps in sorted(entries, key=lambda kv: -len(kv[0])):
        loc = maps.get(code)
        if loc and zh in s:
            s = s.replace(zh, loc)
    if code in ("en", "ja", "ko"):
        s = (
            s.replace("：", ": ")
            .replace("；", "; ")
            .replace("、", ", ")
            .replace("／", " / ")
            .replace("（", " (")
            .replace("）", ")")
        )
        s = re.sub(r"[ \t]{2,}", " ", s).strip()
    return s


def maps_for_client() -> dict[str, Any]:
    """Payload for web/App shared maps (canonical zh keys)."""
    return {
        "bias": BIAS_I18N,
        "phrase": PHRASE_I18N,
        "prefix": PREFIX_I18N,
    }
