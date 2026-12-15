package com.tube.healthing

/**
 * Urine / stool judgment string maps (canonical zh → en/ja/ko).
 * Kept separate from [TcmI18n] so face/tongue token work (HIRE-121) can edit that table alone.
 */
object StoolUrineI18n {
    private val tokens: Map<String, Map<String, String>> = mapOf(
        "尿尿" to mapOf("en" to "Urine", "ja" to "尿", "ko" to "소변"),
        "大便" to mapOf("en" to "Stool", "ja" to "便", "ko" to "대변"),
        "需留意" to mapOf("en" to "Needs attention", "ja" to "要注意", "ko" to "주의 필요"),
        "正常" to mapOf("en" to "Normal", "ja" to "正常", "ko" to "정상"),
        "無法對照" to mapOf("en" to "No match", "ja" to "照合不可", "ko" to "대조 불가"),
        "分析中…" to mapOf("en" to "analyzing…", "ja" to "分析中…", "ko" to "분석 중…"),
        "分析中" to mapOf("en" to "analyzing", "ja" to "分析中", "ko" to "분석 중"),
        "未分類" to mapOf("en" to "Unclassified", "ja" to "未分類", "ko" to "미분류"),
        "近似" to mapOf("en" to "approx.", "ja" to "近似", "ko" to "근사"),
        "透明無色" to mapOf("en" to "Clear / colorless", "ja" to "透明無色", "ko" to "투명 무색"),
        "淡／鵝黃色" to mapOf("en" to "Pale / goose-yellow", "ja" to "淡／ガチョウ黄", "ko" to "옅은／거위 노랑"),
        "深黃色（脫水）" to mapOf(
            "en" to "Deep yellow (dehydration)",
            "ja" to "濃い黄色（脱水）",
            "ko" to "진한 노랑(탈수)",
        ),
        "濃茶／可樂色" to mapOf("en" to "Dark tea / cola", "ja" to "濃い茶／コーラ色", "ko" to "진한 차／콜라색"),
        "膽紅素橘褐" to mapOf("en" to "Bilirubin orange-brown", "ja" to "ビリルビン橙褐", "ko" to "빌리루빈 주황갈"),
        "紅色／粉紅色（血尿）" to mapOf(
            "en" to "Red / pink (hematuria)",
            "ja" to "赤／ピンク（血尿）",
            "ko" to "빨강／분홍(혈뇨)",
        ),
        "乳白色／混濁" to mapOf("en" to "Milky / cloudy", "ja" to "乳白色／混濁", "ko" to "유백색／혼탁"),
        "黑色／瀝青色" to mapOf("en" to "Black / tarry", "ja" to "黒／タール色", "ko" to "검정／타르색"),
        "灰白色／陶土色" to mapOf("en" to "Clay / gray-white", "ja" to "灰白／陶土色", "ko" to "회백／점토색"),
        "鮮紅色／暗紅色" to mapOf("en" to "Bright / dark red", "ja" to "鮮赤／暗赤", "ko" to "선홍／암홍"),
        "墨綠色／深綠色" to mapOf("en" to "Dark / deep green", "ja" to "深緑／濃緑", "ko" to "진녹／짙은 초록"),
        "黃褐色／金黃色" to mapOf("en" to "Yellow-brown / golden", "ja" to "黄褐／金色", "ko" to "황갈／금황"),
        "淡黃色／帶油光" to mapOf("en" to "Pale yellow / oily sheen", "ja" to "淡黄／油光", "ko" to "연노랑／유광"),
        "接近判定標準" to mapOf(
            "en" to "near teaching standard",
            "ja" to "判定標準に近い",
            "ko" to "판정 표준에 가까움",
        ),
        "偏離教學色盤" to mapOf(
            "en" to "off teaching palette",
            "ja" to "教材パレットから外れる",
            "ko" to "교육 색판에서 벗어남",
        ),
        "可能染色" to mapOf("en" to "possible staining", "ja" to "染色の可能性", "ko" to "염색 가능"),
        "尚無色調判斷" to mapOf(
            "en" to "no color judgment yet",
            "ja" to "色調判定なし",
            "ko" to "색조 판정 없음",
        ),
        "分析失敗／逾時，請重拍" to mapOf(
            "en" to "analysis failed/timed out — retake",
            "ja" to "分析失敗／タイムアウト、再撮影してください",
            "ko" to "분석 실패/시간 초과 — 다시 촬영",
        ),
        "細密泡沫" to mapOf("en" to "fine dense foam", "ja" to "細密な泡", "ko" to "미세 밀집 거품"),
        "粗疏泡沫" to mapOf("en" to "coarse sparse foam", "ja" to "粗い泡", "ko" to "거친 성긴 거품"),
        "混合泡沫" to mapOf("en" to "mixed foam", "ja" to "混合泡", "ko" to "혼합 거품"),
        "泡沫持續警覺" to mapOf(
            "en" to "persistent foam alert",
            "ja" to "泡の持続注意",
            "ko" to "거품 지속 주의",
        ),
        "油光／淡脂線索" to mapOf(
            "en" to "oily / pale-fat cue",
            "ja" to "油光／淡脂の手がかり",
            "ko" to "유광／옅은 지방 단서",
        ),
        "尿尿色診（教學參考，非診斷）" to mapOf(
            "en" to "Urine color (teaching reference, not a diagnosis)",
            "ja" to "尿色診（教材参考、診断ではありません）",
            "ko" to "소변 색진(교육 참고, 진단 아님)",
        ),
        "大便色診（教學參考，非診斷）" to mapOf(
            "en" to "Stool color (teaching reference, not a diagnosis)",
            "ja" to "便色診（教材参考、診断ではありません）",
            "ko" to "대변 색진(교육 참고, 진단 아님)",
        ),
        "染色較可能" to mapOf("en" to "staining more likely", "ja" to "染色の可能性が高い", "ko" to "염색 가능성 큼"),
        "水液偏粉紅" to mapOf("en" to "pinkish liquid", "ja" to "水液がピンク寄り", "ko" to "수액이 분홍 경향"),
        "偏油亮" to mapOf("en" to "glossy / oily", "ja" to "油光寄り", "ko" to "유광 경향"),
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
        for ((zh, maps) in tokens.entries.sortedByDescending { it.key.length }) {
            val loc = maps[code] ?: continue
            if (s.contains(zh)) s = s.replace(zh, loc)
        }
        return s
    }
}
