package com.tube.healthing

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PointF
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject

data class OrganSpot(val key: String, val name: String, val x: Float, val y: Float, val femaleOnly: Boolean = false)

data class OrganScoreMeta(
    val key: String,
    val name: String,
    val scoreKey: String,
    val patternKey: String,
    val femaleOnly: Boolean = false,
)

val ORGAN_SPOTS = listOf(
    OrganSpot("lung", "肺", 0.44f, 0.315f),
    OrganSpot("lung", "肺", 0.56f, 0.315f),
    OrganSpot("heart", "心", 0.535f, 0.355f),
    OrganSpot("liver", "肝", 0.44f, 0.415f),
    OrganSpot("gallbladder", "膽", 0.415f, 0.445f),
    OrganSpot("spleen", "脾", 0.565f, 0.435f),
    OrganSpot("stomach", "胃", 0.60f, 0.48f),
    OrganSpot("large_intestine", "大腸", 0.38f, 0.52f),
    OrganSpot("large_intestine", "大腸", 0.62f, 0.52f),
    OrganSpot("small_intestine", "小腸", 0.50f, 0.54f),
    OrganSpot("kidney", "腎", 0.44f, 0.61f),
    OrganSpot("kidney", "腎", 0.56f, 0.61f),
    OrganSpot("bladder", "膀胱", 0.50f, 0.645f),
    OrganSpot("uterus", "子宮", 0.50f, 0.625f, femaleOnly = true),
)

/** Same organ order as web score cards (measured-only averages from server). */
val ORGAN_SCORE_META = listOf(
    OrganScoreMeta("heart", "心", "heart_score", "heart_pattern"),
    OrganScoreMeta("liver", "肝", "liver_score", "liver_pattern"),
    OrganScoreMeta("spleen", "脾", "spleen_score", "spleen_pattern"),
    OrganScoreMeta("stomach", "胃", "stomach_score", "stomach_pattern"),
    OrganScoreMeta("lung", "肺", "lung_score", "lung_pattern"),
    OrganScoreMeta("kidney", "腎", "kidney_score", "kidney_pattern"),
    OrganScoreMeta("gallbladder", "膽", "gallbladder_score", "gallbladder_pattern"),
    OrganScoreMeta("large_intestine", "大腸", "large_intestine_score", "large_intestine_pattern"),
    OrganScoreMeta("small_intestine", "小腸", "small_intestine_score", "small_intestine_pattern"),
    OrganScoreMeta("bladder", "膀胱", "bladder_score", "bladder_pattern"),
    OrganScoreMeta("uterus", "子宮", "uterus_score", "uterus_pattern", femaleOnly = true),
)

val SYNDROME_LEGEND = listOf(
    "strong-hot.png" to "legendStrongHot",
    "strong-cold.png" to "legendStrongCold",
    "weak-hot.png" to "legendWeakHot",
    "weak-cold.png" to "legendWeakCold",
    "mositure.png" to "legendMoisture",
)

private val SYNDROME_STICKERS = setOf(
    "strong-hot.png",
    "strong-cold.png",
    "weak-hot.png",
    "weak-cold.png",
    "mositure.png",
)

private val MEDIA_ALIASES = mapOf(
    "moisture.png" to "mositure.png",
    "week-hot.png" to "weak-hot.png",
    "week-cold.png" to "weak-cold.png",
)

/** Alpha for the four syndrome stickers. Null hides 8–10, which count as healthy. */
fun syndromeStickerAlpha(file: String, score: Int?): Float? {
    if (file !in SYNDROME_STICKERS) return 1f
    val n = score ?: return 1f
    if (n >= 8) return null
    val transparency = when (n.coerceIn(1, 7)) {
        1 -> 0f
        2 -> 0.2f
        3 -> 0.4f
        4 -> 0.5f
        5 -> 0.6f
        6 -> 0.7f
        else -> 0.8f
    }
    return 1f - transparency
}

/**
 * Decode a media PNG: bundled `assets/media/` first (always works offline),
 * then `$baseUrl/media/` when the server is configured — same paths as the website.
 */
fun decodeMediaBitmap(
    context: Context,
    name: String,
    mediaUrl: (String) -> String,
    client: OkHttpClient
): Bitmap? {
    val wanted = MEDIA_ALIASES[name] ?: name
    for (candidate in listOf(wanted, name).distinct()) {
        try {
            context.assets.open("media/$candidate").use { stream ->
                BitmapFactory.decodeStream(stream)?.let { return it }
            }
        } catch (_: Exception) {
        }
    }
    for (candidate in listOf(wanted, name).distinct()) {
        try {
            val url = mediaUrl(candidate)
            if (!url.startsWith("http://") && !url.startsWith("https://")) continue
            val req = Request.Builder().url(url).build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val bytes = resp.body?.bytes() ?: return@use
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.let { return it }
            }
        } catch (_: Exception) {
        }
    }
    return null
}

/** Leader lines from side callouts to organ anchors. */
private class OrganLeaderView(context: Context) : View(context) {
    data class Segment(val from: PointF, val to: PointF)

    var segments: List<Segment> = emptyList()
        set(value) {
            field = value
            invalidate()
        }

    private val linePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#546E7A")
        strokeWidth = TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP, 1.2f, resources.displayMetrics
        )
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val arrowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#546E7A")
        style = Paint.Style.FILL
    }

    override fun onDraw(canvas: Canvas) {
        val arrowLen = TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP, 7f, resources.displayMetrics
        )
        segments.forEach { seg ->
            canvas.drawLine(seg.from.x, seg.from.y, seg.to.x, seg.to.y, linePaint)
            val dx = seg.to.x - seg.from.x
            val dy = seg.to.y - seg.from.y
            val len = kotlin.math.hypot(dx.toDouble(), dy.toDouble()).toFloat()
            if (len < 1f) return@forEach
            val ux = dx / len
            val uy = dy / len
            val px = -uy
            val py = ux
            val path = Path()
            path.moveTo(seg.to.x, seg.to.y)
            path.lineTo(
                seg.to.x - ux * arrowLen + px * arrowLen * 0.45f,
                seg.to.y - uy * arrowLen + py * arrowLen * 0.45f
            )
            path.lineTo(
                seg.to.x - ux * arrowLen - px * arrowLen * 0.45f,
                seg.to.y - uy * arrowLen - py * arrowLen * 0.45f
            )
            path.close()
            canvas.drawPath(path, arrowPaint)
        }
    }
}

private data class OrganLabelPlan(
    val key: String,
    val text: String,
    val spots: List<OrganSpot>,
    val ax: Float,
    val ay: Float,
)

private data class SideLabelSlot(
    val plan: OrganLabelPlan,
    val heightPx: Float,
    var yPx: Float,
)

private fun packSideLabelYsPx(
    items: MutableList<SideLabelSlot>,
    mapH: Float,
    gapPx: Float,
) {
    if (items.isEmpty() || mapH <= 1f) return
    items.sortBy { it.plan.ay }
    val minY = 8f
    val maxY = mapH - 8f
    var prevBottom = -Float.MAX_VALUE
    for (i in items.indices) {
        val h = items[i].heightPx.coerceAtLeast(16f)
        var y = (items[i].plan.ay * mapH).coerceIn(minY + h / 2f, maxY - h / 2f)
        if (y - h / 2f < prevBottom + gapPx) {
            y = prevBottom + gapPx + h / 2f
        }
        items[i].yPx = y
        prevBottom = y + h / 2f
    }
    var overflow = prevBottom + 4f - mapH
    if (overflow > 0f) {
        for (i in items.lastIndex downTo 0) {
            if (overflow <= 0f) break
            val h = items[i].heightPx.coerceAtLeast(16f)
            val minCenter = minY + h / 2f
            val shift = minOf(overflow, maxOf(0f, items[i].yPx - minCenter))
            items[i].yPx -= shift
            overflow -= shift
        }
    }
    for (i in 1 until items.size) {
        val prev = items[i - 1]
        val cur = items[i]
        val need = prev.yPx + prev.heightPx / 2f + gapPx + cur.heightPx / 2f
        if (cur.yPx < need) cur.yPx = need
    }
}

fun applyBodyOverlays(
    container: FrameLayout,
    bodyView: ImageView,
    overlays: JSONObject?,
    scores: JSONObject?,
    female: Boolean,
    mediaUrl: (String) -> String,
    client: OkHttpClient,
    patterns: JSONObject? = null,
    lang: String = "zh",
) {
    fun clearPins() {
        val toRemove = mutableListOf<View>()
        for (i in 0 until container.childCount) {
            val child = container.getChildAt(i)
            // Keep the figure and top-left weight / target-weight labels.
            if (child !== bodyView && child.id != R.id.bodyWeightOverlay) toRemove.add(child)
        }
        toRemove.forEach { container.removeView(it) }
    }

    if (overlays == null) {
        bodyView.post { clearPins() }
        return
    }

    // Decode stickers off the UI thread, then place on UI thread (same overlay keys as web).
    data class DecodedSpot(val spot: OrganSpot, val bmp: Bitmap, val alpha: Float)
    val decoded = mutableListOf<DecodedSpot>()
    ORGAN_SPOTS.forEach { spot ->
        if (spot.femaleOnly && !female) return@forEach
        val file = overlays.optString(spot.key, "")
        if (file.isBlank() || file == "null") return@forEach
        val score = scores?.optInt(spot.key + "_score", -1) ?: -1
        val alpha = syndromeStickerAlpha(file, if (score < 0) null else score) ?: return@forEach
        val bmp = decodeMediaBitmap(container.context, file, mediaUrl, client) ?: return@forEach
        decoded.add(DecodedSpot(spot, bmp, alpha))
    }

    fun place() {
        val cw = container.width
        val w = bodyView.width
        val h = bodyView.height
        if (cw == 0 || w == 0 || h == 0) {
            bodyView.post { place() }
            return
        }
        clearPins()
        val ctx = container.context
        // Allow side callouts on figure margins (match web organ-side-labels).
        container.clipChildren = false
        container.clipToPadding = false
        val ox = bodyView.x
        val oy = bodyView.y
        val size = (w * 0.13f).toInt().coerceAtLeast(24)
        decoded.forEach { item ->
            val img = ImageView(ctx)
            img.setImageBitmap(item.bmp)
            img.adjustViewBounds = true
            img.alpha = item.alpha
            img.setBackgroundColor(Color.TRANSPARENT)
            val lp = FrameLayout.LayoutParams(size, size)
            img.x = ox + w * item.spot.x - size / 2f
            img.y = oy + h * item.spot.y - size / 2f
            container.addView(img, lp)
        }
        container.findViewById<View>(R.id.bodyWeightOverlay)?.bringToFront()

        // Callouts are independent of stickers: healthy / 待觀察 clear overlays, but
        // judgment text (心 · 實熱 / 心 · 健康) must still appear on the map.
        val spotsByKey = linkedMapOf<String, MutableList<OrganSpot>>()
        ORGAN_SPOTS.forEach { spot ->
            if (spot.femaleOnly && !female) return@forEach
            spotsByKey.getOrPut(spot.key) { mutableListOf() }.add(spot)
        }
        val plans = mutableListOf<OrganLabelPlan>()
        ORGAN_SCORE_META.forEach { meta ->
            if (meta.femaleOnly && !female) return@forEach
            val spots = spotsByKey[meta.key] ?: return@forEach
            val rawPattern = patterns?.optString(meta.patternKey, "")?.trim().orEmpty()
            val score = scores?.optInt(meta.scoreKey, -1)?.takeIf { it in 1..10 }
            val patternLoc = patternDisplayLabel(score, rawPattern, lang)
            // Skip organs with neither a real score nor a judgment phrase.
            if (score == null && patternLoc.isBlank()) return@forEach
            val ax = spots.map { it.x }.average().toFloat()
            val ay = spots.map { it.y }.average().toFloat()
            val name = UiLang.organName(ctx, meta.key)
            val text = if (patternLoc.isNotBlank()) "$name · $patternLoc" else name
            plans.add(OrganLabelPlan(meta.key, text, spots, ax, ay))
        }
        if (plans.isEmpty()) return

        val sidePad = TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP, 4f, ctx.resources.displayMetrics
        )
        // Keep callouts near the body margins (~32% width), not in a wide gutter.
        val maxLabelW = (w * 0.32f).toInt()
            .coerceAtLeast(56)
            .coerceAtMost((w * 0.38f).toInt().coerceAtLeast(56))
        val gapPx = TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP, 6f, ctx.resources.displayMetrics
        )
        val mapH = h.toFloat().coerceAtLeast(1f)

        val left = mutableListOf<SideLabelSlot>()
        val right = mutableListOf<SideLabelSlot>()
        plans.forEach { plan ->
            val probe = TextView(ctx).apply {
                text = plan.text
                textSize = 10f
                setPadding(10, 4, 10, 4)
                maxWidth = maxLabelW
            }
            probe.measure(
                View.MeasureSpec.makeMeasureSpec(maxLabelW, View.MeasureSpec.AT_MOST),
                View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
            )
            val slot = SideLabelSlot(
                plan,
                probe.measuredHeight.toFloat().coerceAtLeast(16f),
                0f
            )
            if (plan.ax < 0.5f) left.add(slot) else right.add(slot)
        }
        packSideLabelYsPx(left, mapH, gapPx)
        packSideLabelYsPx(right, mapH, gapPx)

        val segments = mutableListOf<OrganLeaderView.Segment>()
        val pendingLabels = mutableListOf<TextView>()

        fun prepareSide(list: List<SideLabelSlot>, isLeft: Boolean) {
            list.forEach { slot ->
                val plan = slot.plan
                val label = TextView(ctx).apply {
                    text = plan.text
                    textSize = 10f
                    setTextColor(Color.parseColor("#212121"))
                    setBackgroundColor(Color.parseColor("#F0FFFDF8"))
                    setPadding(10, 4, 10, 4)
                    maxWidth = maxLabelW
                    elevation = 2f
                }
                label.measure(
                    View.MeasureSpec.makeMeasureSpec(maxLabelW, View.MeasureSpec.AT_MOST),
                    View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
                )
                val lw = label.measuredWidth
                val lh = label.measuredHeight
                val ly = (oy + slot.yPx - lh / 2f).coerceIn(
                    oy,
                    (oy + h - lh).coerceAtLeast(oy)
                )
                // Sit on the figure's left/right margin, not a distant outer gutter.
                label.x = if (isLeft) {
                    ox + sidePad
                } else {
                    ox + w - lw - sidePad
                }
                label.y = ly
                pendingLabels.add(label)
                val fromX = if (isLeft) label.x + lw else label.x
                val fromY = ly + lh / 2f
                val target = if (isLeft) {
                    plan.spots.minByOrNull { it.x } ?: plan.spots.first()
                } else {
                    plan.spots.maxByOrNull { it.x } ?: plan.spots.first()
                }
                segments.add(
                    OrganLeaderView.Segment(
                        PointF(fromX, fromY),
                        PointF(ox + w * target.x, oy + h * target.y)
                    )
                )
            }
        }
        prepareSide(left, true)
        prepareSide(right, false)

        val leaders = OrganLeaderView(ctx).apply { this.segments = segments }
        container.addView(
            leaders,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )
        pendingLabels.forEach { label ->
            container.addView(
                label,
                ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                )
            )
        }
        container.findViewById<View>(R.id.bodyWeightOverlay)?.bringToFront()
    }
    bodyView.post { place() }
}

/** Syndrome schematic legend (same five stickers as the website). */
fun bindSyndromeLegend(
    row: LinearLayout,
    mediaUrl: (String) -> String,
    client: OkHttpClient,
    labelOf: (String) -> String,
) {
    val ctx = row.context
    Thread {
        val items = SYNDROME_LEGEND.mapNotNull { (file, key) ->
            val bmp = decodeMediaBitmap(ctx, file, mediaUrl, client) ?: return@mapNotNull null
            Triple(bmp, labelOf(key), file)
        }
        row.post {
            row.removeAllViews()
            val pad = TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, 6f, ctx.resources.displayMetrics
            ).toInt()
            val icon = TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, 28f, ctx.resources.displayMetrics
            ).toInt()
            items.forEach { (bmp, label, _) ->
                val cell = LinearLayout(ctx).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(pad, pad / 2, pad, pad / 2)
                }
                val img = ImageView(ctx).apply {
                    setImageBitmap(bmp)
                    layoutParams = LinearLayout.LayoutParams(icon, icon)
                    adjustViewBounds = true
                }
                val tv = TextView(ctx).apply {
                    text = label
                    textSize = 12f
                    setPadding(pad / 2, 0, 0, 0)
                }
                cell.addView(img)
                cell.addView(tv)
                row.addView(cell)
            }
        }
    }.start()
}

fun patternDisplayLabel(score: Int?, pattern: String?, lang: String = "zh"): String {
    val n = score
    val zh = when {
        n == null -> pattern.orEmpty()
        n >= 8 -> "健康"
        n == 5 && (pattern.isNullOrBlank() || pattern == "未定") -> "待觀察"
        else -> pattern.orEmpty()
    }
    if (zh.isBlank()) return ""
    return TcmI18n.localize(zh, lang)
}

/** Default shoot prompts when server omits missing_source_prompts (offline / old records). */
fun defaultOrganShootPrompt(organKey: String): String = when (organKey) {
    "heart", "lung", "uterus" -> "請拍攝臉／舌以便判讀"
    "liver", "spleen", "stomach", "gallbladder", "large_intestine", "small_intestine" ->
        "請拍攝臉／舌／大便以便判讀"
    "kidney" -> "請拍攝臉／舌／尿尿以便判讀"
    "bladder" -> "請拍攝尿尿以便判讀"
    else -> "請拍攝以便判讀"
}

fun organShootPrompt(
    organKey: String,
    scoreKey: String,
    organHealth: JSONObject?,
): String {
    val prompts = organHealth?.optJSONObject("missing_source_prompts")
    if (prompts != null) {
        val byScore = prompts.optString(scoreKey).trim()
        if (byScore.isNotEmpty()) return byScore
        val byKey = prompts.optString(organKey).trim()
        if (byKey.isNotEmpty()) return byKey
    }
    val organs = organHealth?.optJSONObject("organs")
    val info = organs?.optJSONObject(organKey)
    val nested = info?.optString("shoot_prompt").orEmpty().trim()
    if (nested.isNotEmpty()) return nested
    return defaultOrganShootPrompt(organKey)
}

/** Bind per-organ average scores (server averages measured modalities only). */
fun bindOrganScores(
    grid: GridLayout,
    scores: JSONObject?,
    patterns: JSONObject?,
    female: Boolean,
    organLabel: (String) -> String = { key ->
        ORGAN_SCORE_META.firstOrNull { it.key == key }?.name ?: key
    },
    organHealth: JSONObject? = null,
    lang: String = "zh",
) {
    grid.removeAllViews()
    val ctx = grid.context
    val uiLang = lang.ifBlank { AppLocale.currentUiLang(ctx) }
    ORGAN_SCORE_META.forEach { meta ->
        if (meta.femaleOnly && !female) return@forEach
        val score = when {
            scores == null -> null
            scores.has(meta.scoreKey) -> scores.optInt(meta.scoreKey, -1).takeIf { it in 1..10 }
            else -> null
        }
        val rawPattern = patterns?.optString(meta.patternKey).orEmpty()
        val pattern = patternDisplayLabel(score, rawPattern, uiLang)
        val cell = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(8, 8, 8, 8)
            setBackgroundColor(Color.parseColor("#F5F5F5"))
        }
        cell.addView(TextView(ctx).apply {
            text = organLabel(meta.key)
            textSize = 12f
            setTextColor(Color.parseColor("#616161"))
        })
        if (score == null) {
            cell.addView(TextView(ctx).apply {
                text = TcmI18n.localize(organShootPrompt(meta.key, meta.scoreKey, organHealth), uiLang)
                textSize = 12f
                setTypeface(typeface, android.graphics.Typeface.BOLD)
                setTextColor(Color.parseColor("#616161"))
            })
        } else {
            cell.addView(TextView(ctx).apply {
                text = score.toString()
                textSize = 18f
                setTypeface(typeface, android.graphics.Typeface.BOLD)
            })
            if (pattern.isNotBlank()) {
                cell.addView(TextView(ctx).apply {
                    text = pattern
                    textSize = 11f
                    setTextColor(Color.parseColor("#424242"))
                })
            }
        }
        val lp = GridLayout.LayoutParams().apply {
            width = 0
            height = ViewGroup.LayoutParams.WRAP_CONTENT
            columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f)
            setMargins(4, 4, 4, 4)
        }
        grid.addView(cell, lp)
    }
}

/**
 * Build a short session summary aligned with the website findings block.
 * Omits organ averages and main-pattern lists (those live on the body map / trend).
 */
@Suppress("UNUSED_PARAMETER")
fun buildSessionSummary(
    json: JSONObject,
    female: Boolean,
    headingIdle: String,
    sourceLabelOf: (String) -> String,
    organLabel: (String) -> String = { key ->
        ORGAN_SCORE_META.firstOrNull { it.key == key }?.name ?: key
    },
    organScoresHeading: String = "",
    lang: String = "zh",
    /** Designer-only MST 1–10 line for 今日檢測總結 (normal users: silent/store only). */
    showMst: Boolean = false,
): String {
    // organLabel / organScoresHeading kept for call-site compatibility; averages +
    // main patterns stay on the body map / trend (match website findings summary).
    val scores = json.optJSONObject("scores")
    val patterns = json.optJSONObject("patterns")
    val hasTongue = tongueFinalConclusions(json).isNotEmpty()
    val hasFace = faceFinalConclusions(json).isNotEmpty()
    val hasStool = StoolUrineJudge.noteForKind(json, "stool") != null ||
        StoolUrineJudge.findingLine(json, "stool") != null
    val hasUrine = StoolUrineJudge.noteForKind(json, "urine") != null ||
        StoolUrineJudge.findingLine(json, "urine") != null
    if (scores == null && patterns == null && json.optJSONArray("findings") == null &&
        !hasTongue && !hasFace && !hasStool && !hasUrine
    ) {
        return headingIdle
    }
    fun L(text: String): String = TcmI18n.localize(text, lang)

    val lines = mutableListOf<String>()
    lines.add(L("教學示範，非診斷。"))

    val health = json.optJSONObject("organ_health")
    val sourceKeys = health?.optJSONArray("source_keys")
    if (sourceKeys != null && sourceKeys.length() > 0) {
        val names = (0 until sourceKeys.length()).mapNotNull { i ->
            sourceLabelOf(sourceKeys.optString(i))
        }
        if (names.isNotEmpty()) {
            lines.add(L("本場有測來源：") + names.joinToString("、"))
        }
    }

    // Separate short stool / urine lines: normal vs notes of concern.
    // Same visibility for designer and normal accounts.
    for (kind in listOf("stool", "urine")) {
        if (StoolUrineJudge.noteForKind(json, kind) != null ||
            StoolUrineJudge.findingLine(json, kind) != null
        ) {
            lines.add(StoolUrineJudge.briefStatus(json, kind))
        }
    }

    // Face / tongue: short color conclusions only — no cell / Lab / zone prose.
    for (line in faceFinalConclusions(json)) {
        val clean = stripSummaryTipParens(line)
        if (clean.isNotBlank()) lines.add(L(clean))
    }
    for (line in tongueFinalConclusions(json)) {
        val clean = stripSummaryTipParens(line)
        if (clean.isNotBlank()) lines.add(L(clean))
    }

    // Designer-only MST row (camera MST still recorded for everyone in deviation storage).
    if (showMst) {
        val mst = json.optInt("mst", 0)
        if (mst in 1..10) {
            lines.add(L("MST：$mst"))
        }
    }

    // Do not show diet_advice prose (食療整理：建議參考：…教學參考非診斷。).
    // Diet/acupoint search links stay in MainActivity.bindAdvice.

    val findings = json.optJSONArray("findings")
    if (findings != null) {
        var shown = 0
        for (i in 0 until findings.length()) {
            if (shown >= 5) break
            var text = stripSummaryTipParens(findings.optString(i).trim())
            if (text.isBlank()) continue
            if (!female && text.contains("子宮")) continue
            text = rewriteOilyShineFinding(text) ?: continue
            if (text.isBlank()) continue
            // Between 教學示範非診斷 and 臟腑分數趨勢: hide face/tongue color-judgment detail.
            if (isFaceOrTongueColorDetail(text)) continue
            // Stool / urine already emitted as brief conclusions above.
            if (text.startsWith("大便") || text.startsWith("尿尿")) continue
            if (text.length > 80) text = text.take(80) + "…"
            lines.add("・$text")
            shown++
        }
    }
    return lines.joinToString("\n")
}

/**
 * Photo judgment bullets matching website `#findings` (same wording and order).
 * The App day box is not used for these completed statements.
 */
fun photoJudgmentLines(
    json: JSONObject,
    female: Boolean,
    showMst: Boolean = false,
): List<String> {
    val out = mutableListOf<String>()
    val seen = linkedSetOf<String>()
    fun push(raw: String) {
        var line = stripSummaryTipParens(raw.trim())
        if (line.isBlank()) return
        if (!female && line.contains("子宮")) {
            line = stripUterusOrganBits(line)
            if (line.isBlank() || line == "臉：" || line == "臉色：") return
        }
        line = rewriteOilyShineFinding(line) ?: return
        if (line.isBlank() || !seen.add(line)) return
        if (line.contains("分析失敗") || line.contains("尚無色調判斷") ||
            line.contains("請先登入") || line.contains("請重拍")
        ) {
            return
        }
        out.add(line)
    }
    faceFinalConclusions(json).forEach(::push)
    tongueFinalConclusions(json).forEach(::push)
    val stoolBrief = StoolUrineJudge.briefCircleLine(json, "stool")
    val urineBrief = StoolUrineJudge.briefCircleLine(json, "urine")
    if (stoolBrief.isNotBlank()) push(stoolBrief)
    if (urineBrief.isNotBlank()) push(urineBrief)

    val findings = json.optJSONArray("findings")
    if (findings != null) {
        for (i in 0 until findings.length()) {
            val s = findings.optString(i).trim()
            if (s.isBlank()) continue
            if (isLongTeachingDetailFinding(s)) continue
            if ((s.startsWith("大便") || s.startsWith("尿尿")) &&
                (stoolBrief.isNotBlank() || urineBrief.isNotBlank())
            ) {
                continue
            }
            push(s)
        }
    }
    if (showMst) {
        val mst = json.optInt("mst", 0)
        if (mst in 1..10) push("MST：$mst")
    }
    return out
}

/** Same long-teaching split as website isLongTeachingDetailFinding. */
fun isLongTeachingDetailFinding(text: String): Boolean {
    val s = text.trim()
    if (s.isBlank()) return false
    if (isFaceOrTongueColorDetail(s)) return true
    if (s.startsWith("大便色觀察")) return true
    if (s.startsWith("大便") && (s.contains("臟腑聯想") || s.contains("飲食／藥物") || s.contains("混淆"))) {
        return true
    }
    if (s.contains("火龍果") && (s.contains("染色") || s.contains("混淆"))) return true
    if (s.contains("取景限制") || s.contains("泡沫時序限制") || s.contains("泡沫：面積比") ||
        s.contains("GLCM") || s.contains("泡沫衰減")
    ) {
        return true
    }
    if (s.contains("Steatorrhea") || s.contains("帶油光教學") || s.contains("油光線索") ||
        s.contains("大便外觀帶油光") || s.contains("浮水／水面線")
    ) {
        return true
    }
    if (s.contains("紅色確認") || s.contains("綠色確認") || s.contains("灰白確認") ||
        s.contains("周圍水液") || s.contains("教育提醒") || s.contains("就醫參考")
    ) {
        return true
    }
    if (s == "教學示範，非診斷" || s == "教學示範，非中醫診斷") return true
    if (s.contains("教學示範") && s.length > 48) {
        if (Regex("""^(大便|尿尿)[：:]\s*(正常|需留意|無法對照)""").containsMatchIn(s) && s.length <= 56) {
            return false
        }
        return true
    }
    if (Regex("""^(尿尿|大便)[：:]""").containsMatchIn(s) && s.length > 56) return true
    return false
}

/**
 * Strip day-summary tip parentheticals (與臉色… / 與特殊疾病… / 面舌相符…).
 * Keeps the underlying judgment for 今日檢測總結 and matching short lines.
 */
fun stripSummaryTipParens(text: String): String {
    var s = text.trim()
    if (s.isEmpty()) return s
    val tip = Regex(
        """[（(]\s*(?:""" +
            """與臉色不一致\s*[，,]\s*暫[時待]觀察|""" +
            """與臉色相符|""" +
            """面舌相符(?:\s*[，,]\s*並參考特殊疾病)?|""" +
            """面舌與特殊疾病／今日感覺相符|""" +
            """面舌與今日感覺相符|""" +
            """與特殊疾病／今日感覺相符|""" +
            """與特殊疾病相符|""" +
            """與今日感覺相符""" +
            """)\s*[）)]"""
    )
    var prev: String? = null
    while (prev != s) {
        prev = s
        s = tip.replace(s, "")
    }
    return s.replace(Regex("""[ \t]{2,}"""), " ").trim(' ', '、', '，', ',')
}

/** Drop Lab / YCrCb measurement asides; keep TCM conclusion words. */
fun stripColorMeasurementProse(text: String): String {
    var s = text.trim()
    s = s.replace(Regex("""（[^）]*(?:Cr|Cb|Δ[CELab\*]|ΔE|L\*|a\*|b\*|YCrCb|CIELAB|教學|色澤|健康分|#(?:[0-9A-Fa-f]{6}))[^）]*）"""), "")
    s = s.replace(Regex("""\([^)]*(?:Cr|Cb|Δ[CELab\*]|ΔE|L\*|a\*|b\*|YCrCb|CIELAB|#(?:[0-9A-Fa-f]{6}))[^)]*\)"""), "")
    s = s.replace(Regex("""#[0-9A-Fa-f]{6}"""), "")
    s = s.replace(Regex("""\s*[Δ]?Cr\s*[-+]?\d+(\.\d+)?"""), "")
    s = s.replace(Regex("""\s*[Δ]?Cb\s*[-+]?\d+(\.\d+)?"""), "")
    s = s.replace(Regex("""[Δ]?L\*\s*[=:]?\s*[-+]?\d+(\.\d+)?"""), "")
    s = s.replace(Regex("""[Δ]?[ab]\*\s*[=:]?\s*[-+]?\d+(\.\d+)?"""), "")
    s = s.replace(Regex("""ΔE\*?/?\d*"""), "")
    s = s.replace("／a*", "")
    s = s.replace(Regex("""(?:L\*|a\*|b\*|YCrCb|CIELAB)"""), "")
    s = s.replace(Regex("""\s{2,}"""), " ").trim()
    return s.trim('，', ',', '／', '/', ' ', '→', '-')
}

/**
 * Face/tongue grid-cell teaching (第N格 / 第9、11格…).
 * Designer-only detail; never on normal-user judgment summary.
 */
fun isGridCellFinding(text: String): Boolean =
    Regex("""第\s*\d+(?:\s*[、，,]\s*\d+)*\s*格""").containsMatchIn(text)

/**
 * Face / tongue color-judgment *statements* (cells, Lab, zones, teaching blobs).
 * Short conclusions are emitted separately via faceFinalConclusions / tongueFinalConclusions.
 */
fun isFaceOrTongueColorDetail(text: String): Boolean {
    if (text.isBlank()) return false
    if (text.startsWith("教學正常值") || text.contains("臉色分數") ||
        text.contains("ΔE*/20") || text.contains("8–10 健康") || text.contains("8-10 健康")
    ) {
        return true
    }
    if (isGridCellFinding(text)) return true
    if (text.contains("ΔCr") || text.contains("ΔCb") || text.contains("L*") ||
        text.contains("a*") || text.contains("b*") || text.contains("YCrCb")
    ) {
        return true
    }
    if (Regex("""\bCr\s*[-+]?\d""").containsMatchIn(text) ||
        Regex("""\bCb\s*[-+]?\d""").containsMatchIn(text)
    ) {
        return true
    }
    if (text.startsWith("面色") || text.startsWith("臉色") || text.startsWith("唇") ||
        text.startsWith("額頭") || text.contains("滿面") || text.contains("兩頰") ||
        text.contains("下頜") || text.contains("白睛") || text.contains("眼眥") ||
        text.contains("眼瞼") || text.contains("瞼內")
    ) {
        return true
    }
    if (text.contains("未見明顯偏色") || text.contains("未見全臉色偏") ||
        text.contains("未見明顯色差")
    ) {
        return true
    }
    if (isTongueRegionalFinding(text)) return true
    if (text.startsWith("舌質") || text.startsWith("舌苔") || text.startsWith("舌苔（") ||
        text.startsWith("黃苔") || text.startsWith("白苔") || text.startsWith("剝苔")
    ) {
        return true
    }
    if (text.contains("舌質") || text.contains("舌苔") ||
        (text.contains("舌") && text.contains("→"))
    ) {
        return true
    }
    return false
}

/** Regional tongue zone lines like 中（脾胃／舌中）… — hide on App UX. */
fun isTongueRegionalFinding(text: String): Boolean {
    if (text.isBlank()) return false
    val regionalMarkers = listOf(
        "（脾胃／舌中）", "（心肺／舌尖）", "（腎／舌根）",
        "（肝膽／舌邊）", "／舌中）", "／舌尖）", "／舌根）", "／舌邊）",
        "舌尖−舌中", "舌尖-舌中", "心肺區偏紅", "上區舌質",
        "上（腎", "中（脾胃", "下（心肺", "左（肝膽", "右（肝膽",
    )
    if (regionalMarkers.any { text.contains(it) }) return true
    // "上／中／下／左／右（…）舌質…" zone headers from analysis.py
    if (Regex("""^[上下中左右]（[^）]+）""").containsMatchIn(text)) return true
    return false
}

private fun isFaceGateJargon(text: String): Boolean {
    val s = text.trim()
    if (s.isBlank()) return false
    return listOf("門檻", "對比", "擴散", "訊號", "未達", "局部對比").any { s.contains(it) }
}

private val FACE_EMPTY_BIAS = setOf(
    "未見明顯偏色",
    "未見全臉色偏",
    "未見明顯色差",
    "接近基本色",
    "基本色",
    "臉色基準",
)

/** Normalize unfiltered face organ brief (肺實熱、腸胃實熱…). */
fun normalizeFaceOrganBrief(text: String): String {
    var brief = stripSummaryTipParens(text.trim())
    if (brief.startsWith("臉：") || brief.startsWith("臉色：")) {
        brief = brief.removePrefix("臉色：").removePrefix("臉：").trim()
    }
    if (brief.contains("臉色簡結")) {
        brief = brief.substringAfter("臉色簡結：").substringAfter("臉色簡結:").trim()
    }
    if (brief.isBlank() || brief in FACE_EMPTY_BIAS) return ""
    val organish = listOf(
        "實熱", "虛熱", "實寒", "虛寒", "寒濕", "濕熱", "濕氣", "陰虛", "陽虛", "血虛", "寒凝",
        "肺", "心", "肝", "膽", "脾", "胃", "腎", "腸", "膀胱", "子宮",
    ).any { brief.contains(it) }
    return if (organish) brief else ""
}

/**
 * When summary is only 未見明顯偏色, show the face organ list when available.
 * Tip tags stay stripped; primary 雷同 organ claims remain server-side.
 */
fun attachFaceOrganBriefWhenEmpty(core: String, briefSrc: String?): String {
    var cleaned = stripSummaryTipParens(core.trim()).ifBlank { "未見明顯偏色" }
    cleaned = cleaned.removePrefix("臉色：").removePrefix("臉：").trim().ifBlank { "未見明顯偏色" }
    if (cleaned.contains("臉色簡結") || cleaned.startsWith("未見明顯偏色")) {
        val unwrapped = normalizeFaceOrganBrief(cleaned)
        if (unwrapped.isNotBlank()) return unwrapped
        if (cleaned != "未見明顯偏色" && !cleaned.contains("臉色簡結")) return cleaned
        cleaned = "未見明顯偏色"
    }
    if (cleaned != "未見明顯偏色") return cleaned
    val brief = normalizeFaceOrganBrief(briefSrc.orEmpty())
    if (brief.isBlank()) return cleaned
    return brief
}

/** Drop 子宮 bits from a顿号-separated face organ list; keep the other organs. */
fun stripUterusOrganBits(text: String): String {
    var prefix = ""
    var body = text.trim()
    if (body.startsWith("臉：") || body.startsWith("臉色：")) {
        prefix = "臉："
        body = body.substringAfter("：").trim()
    }
    val bits = body.split('、', '，', ',')
        .map { it.trim() }
        .filter { it.isNotBlank() && !it.contains("子宮") }
    if (bits.isEmpty()) return ""
    return prefix + bits.joinToString("、")
}

/** Short empty-bias face summary, including older 「未見明顯偏色；臉色簡結：…」 lines. */
fun isShortFaceSummaryConclusion(text: String): Boolean {
    var s = text.trim()
    if (s.startsWith("臉：") || s.startsWith("臉色：")) {
        s = s.removePrefix("臉色：").removePrefix("臉：").trim()
    }
    if (s.isBlank() || isGridCellFinding(s) || isFaceGateJargon(s)) return false
    return (s == "未見明顯偏色" || s == "未見全臉色偏" || s.startsWith("未見明顯偏色")) &&
        s.length <= 80
}

private fun faceOrganBriefFromGrid(json: JSONObject): String {
    val complexion = json.optJSONObject("face_grid")?.optJSONObject("complexion")
        ?: json.optJSONObject("complexion")
    val fromField = normalizeFaceOrganBrief(complexion?.optString("organ_brief").orEmpty())
    if (fromField.isNotBlank()) return fromField
    val fromSummary = normalizeFaceOrganBrief(complexion?.optString("organ_summary").orEmpty())
    if (fromSummary.isNotBlank()) return fromSummary
    val faceGrid = json.optJSONObject("face_grid") ?: return ""
    val bits = linkedSetOf<String>()
    val flags = faceGrid.optJSONArray("flags")
    if (flags != null) {
        for (i in 0 until flags.length()) {
            val obj = flags.optJSONObject(i) ?: continue
            val text = obj.optString("text").orEmpty()
            val hit = normalizeFaceOrganBrief(text.substringAfter("→").ifBlank { text })
            if (hit.isNotBlank()) bits.add(hit)
            val pattern = obj.optString("pattern").orEmpty()
            val tail = text.substringAfter("→", "").replace(Regex("""（[^）]*）"""), "").trim()
            if (pattern.isNotBlank() && tail.isNotBlank() &&
                listOf("腸胃", "脾胃", "肝膽", "心肺", "脾腎", "肝腎", "肺", "心", "肝", "膽", "脾", "胃", "腎")
                    .any { tail == it || tail.startsWith(it) }
            ) {
                bits.add("$tail$pattern")
            }
        }
    }
    val cells = faceGrid.optJSONArray("cells")
    if (cells != null) {
        for (i in 0 until cells.length()) {
            val cell = cells.optJSONObject(i) ?: continue
            normalizeFaceOrganBrief(cell.optString("meaning")).takeIf { it.isNotBlank() }?.let(bits::add)
            normalizeFaceOrganBrief(cell.optString("interpretation")).takeIf { it.isNotBlank() }?.let(bits::add)
        }
    }
    return bits.take(6).joinToString("、")
}

/** Prefer organ summary (肺實熱、腸胃實熱…) over bare bias / gate jargon. */
private fun faceSummaryLabel(json: JSONObject): String {
    val faceGrid = json.optJSONObject("face_grid")
    val complexion = faceGrid?.optJSONObject("complexion")
        ?: json.optJSONObject("complexion")
    val organSummary = complexion?.optString("organ_summary")?.trim().orEmpty()
    val organBrief = faceOrganBriefFromGrid(json)
    val interp = stripColorMeasurementProse(
        complexion?.optString("interpretation")?.trim().orEmpty()
    )
    val bias = stripColorMeasurementProse(complexion?.optString("bias")?.trim().orEmpty())
    val dm = json.optJSONObject("organ_health")?.optJSONObject("day_modalities")
        ?: json.optJSONObject("day_modalities")
    val label = stripColorMeasurementProse(
        dm?.optJSONObject("face")?.optString("color_label")?.trim().orEmpty()
    )
    val candidates = listOf(organSummary, interp, label, bias)
        .map { it.trim() }
        .filter { it.isNotBlank() }
        .filter { !isFaceGateJargon(it) }
        // Keep short empty-bias summaries; they are the face conclusion, not cell detail.
        .filter { !isFaceOrTongueColorDetail(it) || isShortFaceSummaryConclusion(it) }
        .filter { it != "基本色" && it != "色差基準" && it != "臉色基準" }
    // Never fall back to grid-cell / teaching prose as the short face line.
    val hit = candidates.firstOrNull { candidate ->
        candidate == "未見明顯偏色" ||
            candidate == "未見全臉色偏" ||
            candidate.startsWith("未見明顯偏色") ||
            candidate == "臉色已測" ||
            candidate == "已測" ||
            candidate.length <= 64
    } ?: candidates.firstOrNull()
    return when {
        hit.isNullOrBlank() -> attachFaceOrganBriefWhenEmpty("", organBrief)
            .takeIf { it.isNotBlank() && it != "未見明顯偏色" }
            .orEmpty()
        hit == "臉色已測" || hit == "已測" -> "已測"
        else -> {
            val cleaned = stripSummaryTipParens(
                hit.removePrefix("臉色：").removePrefix("臉：").trim()
            )
            attachFaceOrganBriefWhenEmpty(cleaned, organBrief)
        }
    }
}

/** Short face color conclusion only (organ summary / bias / lip), no cell or Lab teaching prose. */
fun faceFinalConclusions(json: JSONObject): List<String> {
    val out = mutableListOf<String>()
    val summary = faceSummaryLabel(json)
    if (summary.isNotBlank()) {
        out.add(if (summary.startsWith("臉")) summary else "臉：$summary")
    }
    val lip = json.optJSONObject("region_colors")?.optString("lip_color")?.trim().orEmpty()
    if (lip.isNotBlank()) {
        val short = stripColorMeasurementProse(lip.removePrefix("唇").trim())
        if (short.isNotBlank() && !isFaceGateJargon(short)) out.add("唇：$short")
    }
    return out
}

/** Final tongue conclusions only (舌質 + 舌苔), from region_colors / day_modalities. */
fun tongueFinalConclusions(json: JSONObject): List<String> {
    val out = mutableListOf<String>()
    val colors = json.optJSONObject("region_colors")
    // Records API flattens colors onto the row; live /api/record nests region_colors.
    val bodyRaw = colors?.optString("tongue_body_color").orEmpty()
        .ifBlank { json.optString("tongue_body_color") }
    val coatRaw = colors?.optString("tongue_coat_color").orEmpty()
        .ifBlank { json.optString("tongue_coat_color") }
    val body = stripSummaryTipParens(stripColorMeasurementProse(bodyRaw))
    val coat = stripSummaryTipParens(stripColorMeasurementProse(coatRaw))
    if (body.isNotBlank()) out.add("舌質：$body")
    if (coat.isNotBlank()) out.add("舌苔：$coat")
    if (out.isNotEmpty()) return out

    // Fallback: day_modalities.tongue.color_label like "舌質偏紅 → …；黃苔 → …"
    val dm = json.optJSONObject("organ_health")?.optJSONObject("day_modalities")
        ?: json.optJSONObject("day_modalities")
    val label = dm?.optJSONObject("tongue")?.optString("color_label")?.trim().orEmpty()
    if (label.isBlank() || isTongueRegionalFinding(label)) return out
    if (label.contains("舌質") || label.contains("舌苔") || label.contains("→") || label.contains("苔")) {
        // Prefer 「；」 splits so 「近淡紅舌／薄白苔」does not steal the coat half.
        val parts = label.split("；", ";").map { it.trim() }.filter { it.isNotBlank() }
        if (parts.size >= 2) {
            val bodyPart = stripColorMeasurementProse(
                parts.firstOrNull { it.contains("舌質") || it.startsWith("舌") } ?: parts[0],
            )
            val coatPart = stripColorMeasurementProse(
                parts.firstOrNull {
                    it.contains("舌苔") || it.startsWith("苔") ||
                        (it.contains("苔") && !it.contains("舌質"))
                } ?: parts[1],
            )
            out.add(if (bodyPart.startsWith("舌質")) bodyPart else "舌質：$bodyPart")
            out.add(
                when {
                    coatPart.startsWith("舌苔") -> coatPart
                    coatPart.startsWith("苔") -> "舌苔：$coatPart"
                    else -> "舌苔：$coatPart"
                },
            )
        } else {
            val short = stripColorMeasurementProse(label)
            out.add(if (short.startsWith("舌")) short else "舌：$short")
        }
    }
    return out
}

fun sourceKeyLabel(key: String): String = when (key) {
    "face" -> "臉色"
    "tongue_body" -> "舌色"
    "tongue_coat" -> "舌苔"
    "stool" -> "大便"
    "urine" -> "尿尿"
    "pulse" -> "脈搏"
    else -> key
}

/**
 * Per-organ face judgment lines for App 「細部說明」 (match web findings-detail /
 * face flags / cell meanings). Short summary stays separate.
 */
fun faceOrganDetailLines(json: JSONObject, female: Boolean = true): List<String> {
    val out = mutableListOf<String>()
    val seen = linkedSetOf<String>()
    fun push(raw: String?) {
        var text = stripSummaryTipParens(stripColorMeasurementProse(raw.orEmpty().trim()))
        if (text.isBlank()) return
        if (!female && text.contains("子宮")) return
        if (isFaceGateJargon(text)) return
        if (text.length > 120) text = text.take(120) + "…"
        if (!seen.add(text)) return
        out.add(text)
    }
    val faceGrid = json.optJSONObject("face_grid") ?: return out
    val complexion = faceGrid.optJSONObject("complexion")
    val brief = normalizeFaceOrganBrief(
        complexion?.optString("organ_brief").orEmpty()
            .ifBlank { complexion?.optString("organ_summary").orEmpty() },
    )
    if (brief.isNotBlank()) push("五臟六腑簡結：$brief")
    val flags = faceGrid.optJSONArray("flags")
    if (flags != null) {
        for (i in 0 until flags.length()) {
            push(flags.optJSONObject(i)?.optString("text"))
        }
    }
    val cells = faceGrid.optJSONArray("cells")
    if (cells != null) {
        for (i in 0 until cells.length()) {
            val cell = cells.optJSONObject(i) ?: continue
            val id = cell.optInt("id", -1)
            val name = cell.optString("name").ifBlank { cell.optString("organs") }
            val meaning = stripColorMeasurementProse(
                cell.optString("interpretation").ifBlank {
                    cell.optString("meaning").ifBlank { cell.optString("reading") }
                },
            )
            if (meaning.isBlank() || meaning in FACE_EMPTY_BIAS) continue
            val prefix = if (id > 0) "第${id}格 ${name}".trim() else name
            push(if (prefix.isNotBlank()) "$prefix：$meaning" else meaning)
        }
    }
    val findings = json.optJSONArray("findings")
    if (findings != null && out.size < 2) {
        for (i in 0 until findings.length()) {
            val text = findings.optString(i).trim()
            if (text.startsWith("臉") || text.startsWith("面色") || text.startsWith("臉色") ||
                (text.contains("→") && listOf("肺", "心", "肝", "脾", "胃", "腎").any { text.contains(it) })
            ) {
                if (isFaceOrTongueColorDetail(text) || text.length > 24) push(text)
            }
        }
    }
    return out
}

/** Per-zone tongue / coat judgment lines for App 「細部說明」. */
fun tongueOrganDetailLines(json: JSONObject, female: Boolean = true): List<String> {
    val out = mutableListOf<String>()
    val seen = linkedSetOf<String>()
    fun push(raw: String?) {
        var text = stripSummaryTipParens(stripColorMeasurementProse(raw.orEmpty().trim()))
        if (text.isBlank()) return
        if (!female && text.contains("子宮")) return
        if (text.length > 120) text = text.take(120) + "…"
        if (!seen.add(text)) return
        out.add(text)
    }
    val tongueGrid = json.optJSONObject("tongue_grid")
    if (tongueGrid != null) {
        listOf(
            tongueGrid.optString("tip_heat_flag_text"),
            tongueGrid.optString("liver_side_flag_text"),
            tongueGrid.optString("root_flag_text"),
        ).forEach { push(it) }
        val cells = tongueGrid.optJSONArray("cells")
        if (cells != null) {
            for (i in 0 until cells.length()) {
                val cell = cells.optJSONObject(i) ?: continue
                val label = listOf(
                    cell.optString("label"),
                    cell.optString("organs"),
                ).filter { it.isNotBlank() }.joinToString(" ")
                val meaning = stripColorMeasurementProse(
                    cell.optString("interpretation").ifBlank {
                        cell.optString("reading").ifBlank { cell.optString("meaning") }
                    },
                )
                if (meaning.isBlank()) continue
                push(if (label.isNotBlank()) "$label：$meaning" else meaning)
            }
        }
        val coating = tongueGrid.optJSONObject("coating")
        if (coating != null) {
            val coatMeaning = stripColorMeasurementProse(
                coating.optString("interpretation").ifBlank {
                    coating.optString("reading").ifBlank {
                        listOf(coating.optString("bias"), coating.optString("meaning"))
                            .filter { it.isNotBlank() }.joinToString(" → ")
                    }
                },
            )
            if (coatMeaning.isNotBlank()) push("舌苔：$coatMeaning")
        }
    }
    val findings = json.optJSONArray("findings")
    if (findings != null) {
        for (i in 0 until findings.length()) {
            val text = findings.optString(i).trim()
            if (text.isBlank()) continue
            if (isTongueRegionalFinding(text) ||
                text.startsWith("舌質") || text.startsWith("舌苔") ||
                (text.contains("舌") && text.contains("→"))
            ) {
                push(text)
            }
        }
    }
    return out
}
