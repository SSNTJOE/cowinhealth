package com.tube.healthing

import java.util.Locale
import kotlin.math.floor

/** Taiwan HPA adult BMI cutoffs, matching app/static/common.js. */
object Bmi {
    private const val HEALTHY_BMI_MIN = 18.5
    private const val HEALTHY_BMI_MAX = 24.0
    private const val HEALTHY_BMI_MAX_DISPLAY = 23.9

    private data class RefLabels(
        val ref: String,
        val suggested: String,
        val join: String,
        val open: String,
        val close: String,
    )

    private val categoryLabels = mapOf(
        "zh" to mapOf(
            "under" to "過輕",
            "healthy" to "健康體重",
            "over" to "過重",
            "mild" to "輕度肥胖",
            "moderate" to "中度肥胖",
            "severe" to "重度肥胖",
        ),
        "en" to mapOf(
            "under" to "Underweight",
            "healthy" to "Healthy weight",
            "over" to "Overweight",
            "mild" to "Mild obesity",
            "moderate" to "Moderate obesity",
            "severe" to "Severe obesity",
        ),
        "ja" to mapOf(
            "under" to "低体重",
            "healthy" to "健康体重",
            "over" to "過体重",
            "mild" to "軽度肥満",
            "moderate" to "中等度肥満",
            "severe" to "高度肥満",
        ),
        "ko" to mapOf(
            "under" to "저체중",
            "healthy" to "건강 체중",
            "over" to "과체중",
            "mild" to "경도 비만",
            "moderate" to "중등도 비만",
            "severe" to "고도 비만",
        ),
    )

    private val refLabels = mapOf(
        "zh" to RefLabels("參考：", "建議體重", "，", "（", "）"),
        "en" to RefLabels("Ref: ", "suggested weight", ", ", " (", ")"),
        "ja" to RefLabels("参考：", "推奨体重", "、", "（", "）"),
        "ko" to RefLabels("참고: ", "권장 체중", ", ", "（", "）"),
    )

    fun parsePositiveNumber(value: String?): Double? {
        val n = value?.trim()?.toDoubleOrNull() ?: return null
        return if (n.isFinite() && n > 0.0) n else null
    }

    fun compute(heightCm: String?, weightKg: String?): Double? {
        val height = parsePositiveNumber(heightCm) ?: return null
        val weight = parsePositiveNumber(weightKg) ?: return null
        val meters = height / 100.0
        if (meters <= 0.0) return null
        return weight / (meters * meters)
    }

    private fun normalizeLang(lang: String?): String = when (lang?.trim()?.lowercase(Locale.US)) {
        "en", "english" -> "en"
        "ja", "jp" -> "ja"
        "ko", "kr" -> "ko"
        else -> "zh"
    }

    private fun categoryKey(bmi: Double?): String {
        if (bmi == null || !bmi.isFinite()) return ""
        return when {
            bmi < 18.5 -> "under"
            bmi < 24.0 -> "healthy"
            bmi < 27.0 -> "over"
            bmi < 30.0 -> "mild"
            bmi < 35.0 -> "moderate"
            else -> "severe"
        }
    }

    fun categoryTw(bmi: Double?): String = categoryLabel(bmi, "zh")

    fun categoryLabel(bmi: Double?, lang: String? = "zh"): String {
        val key = categoryKey(bmi)
        if (key.isEmpty()) return ""
        val code = normalizeLang(lang)
        return categoryLabels[code]?.get(key)
            ?: categoryLabels["zh"]?.get(key)
            ?: ""
    }

    fun healthyWeightRangeKg(heightCm: String?): Pair<Double, Double>? {
        val height = parsePositiveNumber(heightCm) ?: return null
        val h2 = (height * height) / 10000.0
        val minKg = jsRound(HEALTHY_BMI_MIN * h2 * 10.0) / 10.0
        val exclusiveKg = HEALTHY_BMI_MAX * h2
        val maxKg = jsRound((floor(exclusiveKg * 10.0 + 1e-8) / 10.0 - 0.1) * 10.0) / 10.0
        if (!(minKg > 0.0) || !(maxKg >= minKg)) return null
        return minKg to maxKg
    }

    fun formatHealthyReference(heightCm: String?, lang: String? = "zh"): String {
        val range = healthyWeightRangeKg(heightCm) ?: return ""
        val labels = refLabels[normalizeLang(lang)] ?: refLabels.getValue("zh")
        return labels.ref +
            "BMI " +
            oneDecimal(HEALTHY_BMI_MIN) +
            "–" +
            oneDecimal(HEALTHY_BMI_MAX_DISPLAY) +
            labels.join +
            labels.suggested +
            " " +
            oneDecimal(range.first) +
            "–" +
            oneDecimal(range.second) +
            " kg"
    }

    fun formatDisplay(heightCm: String?, weightKg: String?, lang: String? = "zh"): String {
        parsePositiveNumber(heightCm) ?: return ""
        val code = normalizeLang(lang)
        val labels = refLabels[code] ?: refLabels.getValue("zh")
        val ref = formatHealthyReference(heightCm, code)
        val bmi = compute(heightCm, weightKg) ?: return ref
        val line = "BMI " + oneDecimal(bmi) + labels.open + categoryLabel(bmi, code) + labels.close
        return if (ref.isNotEmpty()) line + "　" + ref else line
    }

    /** Top-left organ-map overlay: current weight + healthy-range target weight. */
    fun formatOrganMapOverlay(
        heightCm: String?,
        weightKg: String?,
        weightLabel: String,
        targetLabel: String,
    ): String {
        val weight = parsePositiveNumber(weightKg)
        val weightText = if (weight != null) "${oneDecimal(weight)} kg" else "—"
        val range = healthyWeightRangeKg(heightCm)
        val targetText = if (range != null) {
            "${oneDecimal(range.first)}–${oneDecimal(range.second)} kg"
        } else {
            "—"
        }
        return "$weightLabel $weightText\n$targetLabel $targetText"
    }

    /** Match JavaScript Math.round for positive values (half toward +Infinity). */
    private fun jsRound(value: Double): Double = floor(value + 0.5)

    private fun oneDecimal(value: Double): String = String.format(Locale.US, "%.1f", value)
}
