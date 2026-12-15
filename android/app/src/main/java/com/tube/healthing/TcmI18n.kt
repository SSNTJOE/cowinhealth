package com.tube.healthing

/**
 * Shared TCM / exam / diet token maps (canonical zh → en/ja/ko).
 * Mirrors app/tcm_i18n.py and web TCM_I18N in common.js.
 */
object TcmI18n {
    private val bias: Map<String, Map<String, String>> = mapOf(
        "實熱" to mapOf("en" to "Excess heat", "ja" to "実熱", "ko" to "실열"),
        "虛熱" to mapOf("en" to "Deficiency heat", "ja" to "虚熱", "ko" to "허열"),
        "實寒" to mapOf("en" to "Excess cold", "ja" to "実寒", "ko" to "실한"),
        "虛寒" to mapOf("en" to "Deficiency cold", "ja" to "虚寒", "ko" to "허한"),
        "濕氣" to mapOf("en" to "Dampness", "ja" to "湿気", "ko" to "습기"),
        "濕熱" to mapOf("en" to "Damp-heat", "ja" to "湿熱", "ko" to "습열"),
        "寒濕" to mapOf("en" to "Cold-damp", "ja" to "寒湿", "ko" to "한습"),
        "血瘀" to mapOf("en" to "Blood stasis", "ja" to "血瘀", "ko" to "혈어"),
        "偏紅" to mapOf("en" to "Reddish", "ja" to "やや赤い", "ko" to "다소 붉음"),
        "偏白" to mapOf("en" to "Pale", "ja" to "やや白い", "ko" to "다소 창백"),
        "偏青紫" to mapOf("en" to "Bluish-purple", "ja" to "青紫寄り", "ko" to "청자색"),
        "淡白無血色" to mapOf("en" to "Pale, bloodless", "ja" to "淡白で血色なし", "ko" to "담백·혈색 없음"),
        "黃苔" to mapOf("en" to "Yellow coating", "ja" to "黄苔", "ko" to "황태"),
        "焦黃苔" to mapOf("en" to "Scorched yellow coat", "ja" to "焦黄苔", "ko" to "초황태"),
        "白厚苔" to mapOf("en" to "Thick white coat", "ja" to "白厚苔", "ko" to "백후태"),
        "剝苔" to mapOf("en" to "Peeled coating", "ja" to "剥苔", "ko" to "박태"),
        "邊紅" to mapOf("en" to "Red edges", "ja" to "辺が赤い", "ko" to "가장자리 붉음"),
        "邊紅暗紫" to mapOf("en" to "Dark-purple edges", "ja" to "辺が紅暗紫", "ko" to "가장자리 홍암자"),
        "邊淡白" to mapOf("en" to "Pale edges", "ja" to "辺が淡白", "ko" to "가장자리 담백"),
        "需留意" to mapOf("en" to "Needs attention", "ja" to "要注意", "ko" to "주의 필요"),
        "正常" to mapOf("en" to "Normal", "ja" to "正常", "ko" to "정상"),
        "已測" to mapOf("en" to "Checked", "ja" to "測定済", "ko" to "측정됨"),
        "健康" to mapOf("en" to "Healthy", "ja" to "健康", "ko" to "건강"),
        "待觀察" to mapOf("en" to "Watch", "ja" to "経過観察", "ko" to "관찰 필요"),
        "實證熱證" to mapOf("en" to "Excess heat", "ja" to "実証熱証", "ko" to "실증 열증"),
        "實證寒證" to mapOf("en" to "Excess cold", "ja" to "実証寒証", "ko" to "실증 한증"),
        "虛證熱證" to mapOf("en" to "Deficiency heat", "ja" to "虚証熱証", "ko" to "허증 열증"),
        "虛證寒證" to mapOf("en" to "Deficiency cold", "ja" to "虚証寒証", "ko" to "허증 한증"),
        "濕氣較重" to mapOf("en" to "Dampness", "ja" to "湿が強い", "ko" to "습이 무거움"),
        "基本色" to mapOf("en" to "Baseline", "ja" to "基準色", "ko" to "기준색"),
        "鮮紅" to mapOf("en" to "Bright red", "ja" to "鮮紅", "ko" to "선홍"),
        "深紅" to mapOf("en" to "Deep red", "ja" to "深紅", "ko" to "심홍"),
        "青紫" to mapOf("en" to "Bluish-purple", "ja" to "青紫", "ko" to "청자색"),
        "淡白晄白" to mapOf("en" to "Pale / bright-white", "ja" to "淡白晄白", "ko" to "담백·晄백"),
        "苔色中性" to mapOf("en" to "Neutral coating color", "ja" to "苔色中性", "ko" to "태색 중성"),
        "黑灰苔" to mapOf("en" to "Dark-gray coating", "ja" to "黒灰苔", "ko" to "흑회태"),
        "白苔很少" to mapOf("en" to "Very little white coat", "ja" to "白苔が少ない", "ko" to "백태 거의 없음"),
        "少白苔" to mapOf("en" to "Scant white coat", "ja" to "少白苔", "ko" to "소백태"),
        "未見黃" to mapOf("en" to "No yellow", "ja" to "黄なし", "ko" to "황태 없음"),
        "中性" to mapOf("en" to "Neutral", "ja" to "中性", "ko" to "중성"),
    )

    private val phrase: Map<String, Map<String, String>> = mapOf(
        "心火盛" to mapOf("en" to "Heart fire", "ja" to "心火旺", "ko" to "심화 왕성"),
        "心肺氣虛" to mapOf("en" to "Heart–lung qi deficiency", "ja" to "心肺気虚", "ko" to "심폐기허"),
        "肝火旺" to mapOf("en" to "Liver fire", "ja" to "肝火旺", "ko" to "간화 왕성"),
        "肝血虛" to mapOf("en" to "Liver blood deficiency", "ja" to "肝血虚", "ko" to "간혈허"),
        "肝膽濕熱" to mapOf("en" to "Liver–gallbladder damp-heat", "ja" to "肝胆湿熱", "ko" to "간담습열"),
        "氣鬱化火" to mapOf("en" to "Qi stagnation turning to fire", "ja" to "気鬱化火", "ko" to "기울화화"),
        "腎陰虛" to mapOf("en" to "Kidney yin deficiency", "ja" to "腎陰虚", "ko" to "신음허"),
        "腎陽虛" to mapOf("en" to "Kidney yang deficiency", "ja" to "腎陽虚", "ko" to "신양허"),
        "命門火衰" to mapOf("en" to "Mingmen fire decline", "ja" to "命門火衰", "ko" to "명문화쇠"),
        "胃腸實熱" to mapOf("en" to "GI excess heat", "ja" to "胃腸実熱", "ko" to "위장 실열"),
        "腸胃實熱" to mapOf("en" to "GI excess heat", "ja" to "腸胃実熱", "ko" to "장위 실열"),
        "胃腸濕熱" to mapOf("en" to "GI damp-heat", "ja" to "胃腸湿熱", "ko" to "위장 습열"),
        "腎寒濕" to mapOf("en" to "Kidney cold-damp", "ja" to "腎の寒湿", "ko" to "신 한습"),
        "心肺實寒" to mapOf("en" to "Heart–lung excess cold", "ja" to "心肺実寒", "ko" to "심폐 실한"),
        "脾胃濕" to mapOf("en" to "Spleen–stomach damp", "ja" to "脾胃の湿", "ko" to "비위 습"),
        "肝膽脾胃濕" to mapOf("en" to "Liver–gallbladder–spleen–stomach damp", "ja" to "肝胆脾胃の湿", "ko" to "간담비위 습"),
        "熱盛傷津" to mapOf("en" to "Heat damaging fluids", "ja" to "熱盛傷津", "ko" to "열성상진"),
        "胃虛寒" to mapOf("en" to "Stomach deficiency cold", "ja" to "胃虚寒", "ko" to "위 허한"),
        "脾腎陽虛" to mapOf("en" to "Spleen–kidney yang deficiency", "ja" to "脾腎陽虚", "ko" to "비신양허"),
        "肝實熱" to mapOf("en" to "Liver excess heat", "ja" to "肝実熱", "ko" to "간 실열"),
        "肺實熱" to mapOf("en" to "Lung excess heat", "ja" to "肺実熱", "ko" to "폐 실열"),
        "肺虛寒" to mapOf("en" to "Lung deficiency cold", "ja" to "肺虚寒", "ko" to "폐 허한"),
        "心實熱" to mapOf("en" to "Heart excess heat", "ja" to "心実熱", "ko" to "심 실열"),
        "心虛寒" to mapOf("en" to "Heart deficiency cold", "ja" to "心虚寒", "ko" to "심 허한"),
        "脾虛寒" to mapOf("en" to "Spleen deficiency cold", "ja" to "脾虚寒", "ko" to "비 허한"),
        "全臉實寒" to mapOf("en" to "Whole-face excess cold", "ja" to "全顔の実寒", "ko" to "전면 실한"),
        "全臉實熱" to mapOf("en" to "Whole-face excess heat", "ja" to "全顔の実熱", "ko" to "전면 실열"),
        "全臉虛寒" to mapOf("en" to "Whole-face deficiency cold", "ja" to "全顔の虚寒", "ko" to "전면 허한"),
        "全臉虛熱" to mapOf("en" to "Whole-face deficiency heat", "ja" to "全顔の虚熱", "ko" to "전면 허열"),
        "血瘀傾向" to mapOf("en" to "Blood-stasis tendency", "ja" to "血瘀傾向", "ko" to "혈어 경향"),
        "寒邪凝滯" to mapOf("en" to "Cold pathogen stagnation", "ja" to "寒邪凝滞", "ko" to "한사 응체"),
        "陽虛血虛" to mapOf("en" to "Yang and blood deficiency", "ja" to "陽虚血虚", "ko" to "양허·혈허"),
        "實熱證" to mapOf("en" to "Excess-heat pattern", "ja" to "実熱証", "ko" to "실열증"),
        "實寒證" to mapOf("en" to "Excess-cold pattern", "ja" to "実寒証", "ko" to "실한증"),
        "虛熱證" to mapOf("en" to "Deficiency-heat pattern", "ja" to "虚熱証", "ko" to "허열증"),
        "虛寒證" to mapOf("en" to "Deficiency-cold pattern", "ja" to "虚寒証", "ko" to "허한증"),
        "未見黃／黑灰／少白苔" to mapOf("en" to "No yellow / dark-gray / scant white coat", "ja" to "黄／黒灰／少白苔なし", "ko" to "황·흑회·소백태 없음"),
        "舌質偏青紫" to mapOf("en" to "Tongue body bluish-purple", "ja" to "舌質が青紫寄り", "ko" to "설질 청자색"),
        "舌質偏紅" to mapOf("en" to "Tongue body reddish", "ja" to "舌質がやや赤い", "ko" to "설질 다소 붉음"),
        "舌質偏白" to mapOf("en" to "Tongue body pale", "ja" to "舌質がやや白い", "ko" to "설질 다소 창백"),
        "舌質偏淡嫩" to mapOf("en" to "Tongue body pale and tender", "ja" to "舌質が淡嫩", "ko" to "설질 담연"),
        "未見明顯偏色" to mapOf("en" to "No clear color bias", "ja" to "明らかな偏色なし", "ko" to "뚜렷한 편색 없음"),
        "未見全臉色偏" to mapOf("en" to "No whole-face color bias", "ja" to "全顔の偏色なし", "ko" to "전면 편색 없음"),
        "未見明顯色差" to mapOf("en" to "No clear color difference", "ja" to "明らかな色差なし", "ko" to "뚜렷한 색차 없음"),
        "接近基本色" to mapOf("en" to "Near baseline color", "ja" to "基準色に近い", "ko" to "기준색에 가까움"),
        "建議參考" to mapOf("en" to "Suggested recipes", "ja" to "参考レシピ", "ko" to "참고 레시피"),
        "教學參考非診斷。" to mapOf("en" to "Teaching reference, not a diagnosis.", "ja" to "教材参考であり診断ではありません。", "ko" to "교육 참고이며 진단이 아닙니다."),
        "教學參考非診斷" to mapOf("en" to "Teaching reference, not a diagnosis", "ja" to "教材参考であり診断ではありません", "ko" to "교육 참고이며 진단이 아닙니다"),
        "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。" to mapOf(
            "en" to "Below is today’s cumulative session (retakes on the same day update only that item). Teaching demo, not a diagnosis.",
            "ja" to "以下は本日の累積検査です（同日内の撮り直しはその項目のみ更新）。教材デモであり診断ではありません。",
            "ko" to "아래는 오늘 누적 검사입니다(같은 날 재촬영은 해당 항목만 갱신). 교육 시연이며 진단이 아닙니다.",
        ),
    )

    private val prefix: Map<String, Map<String, String>> = mapOf(
        "臉色" to mapOf("en" to "Complexion", "ja" to "顔色", "ko" to "안색"),
        "臉" to mapOf("en" to "Face", "ja" to "顔", "ko" to "얼굴"),
        "唇" to mapOf("en" to "Lips", "ja" to "唇", "ko" to "입술"),
        "舌質" to mapOf("en" to "Tongue body", "ja" to "舌質", "ko" to "설질"),
        "舌苔" to mapOf("en" to "Tongue coat", "ja" to "舌苔", "ko" to "설태"),
        "舌" to mapOf("en" to "Tongue", "ja" to "舌", "ko" to "혀"),
        "脈" to mapOf("en" to "Pulse", "ja" to "脈", "ko" to "맥"),
        "大便" to mapOf("en" to "Stool", "ja" to "便", "ko" to "대변"),
        "尿尿" to mapOf("en" to "Urine", "ja" to "尿", "ko" to "소변"),
        "食療整理" to mapOf("en" to "Diet notes", "ja" to "食養生まとめ", "ko" to "식양생 정리"),
        "主要證型" to mapOf("en" to "Main patterns", "ja" to "主な証型", "ko" to "주요 증형"),
        "本場有測來源" to mapOf("en" to "Sources this session", "ja" to "今回の測定源", "ko" to "이번 측정 출처"),
        "教學示範，非診斷。" to mapOf("en" to "Teaching demo, not a diagnosis.", "ja" to "教材デモであり診断ではありません。", "ko" to "교육 시연이며 진단이 아닙니다."),
        "感覺：" to mapOf("en" to "Feeling: ", "ja" to "体調：", "ko" to "컨디션: "),
        "不舒服地方：" to mapOf("en" to "Discomfort: ", "ja" to "つらい箇所：", "ko" to "불편한 곳: "),
    )

    fun localize(text: String, lang: String): String {
        val code = when (lang.lowercase()) {
            "en", "english" -> "en"
            "ja", "jp" -> "ja"
            "ko", "kr" -> "ko"
            else -> "zh"
        }
        if (code == "zh" || text.isBlank()) return text
        var s = text
        for (table in listOf(phrase, bias, prefix)) {
            for ((zh, maps) in table.entries.sortedByDescending { it.key.length }) {
                val loc = maps[code] ?: continue
                if (s.contains(zh)) s = s.replace(zh, loc)
            }
        }
        return s
    }
}
