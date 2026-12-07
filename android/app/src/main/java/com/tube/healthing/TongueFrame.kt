package com.tube.healthing

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.media.ExifInterface
import android.util.AttributeSet
import android.view.View
import java.io.ByteArrayOutputStream
import java.io.File
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Yellow tongue window, same fractions as the web stage.
 * Body (bottom of the U) stays at [LEFT]/[WIDTH]; the flat top edge
 * flares left/right by [TOP_WIDEN_FRAC] of that body width each side
 * (top width = body × 4/3). Preview is drawn at [PREVIEW_ZOOM] so the
 * tongue appears larger under the guide. Crop maps the on-screen yellow
 * bounds through that zoom back to the captured frame (FILL_CENTER),
 * from the teeth line to the bottom of the arc, mirrored like the front preview.
 */
object TongueFrame {
    /** Body (narrower bottom) left, as a fraction of the preview. */
    const val LEFT = 0.36f
    const val TOP = 0.22f
    /** Body (narrower bottom) width. */
    const val WIDTH = 0.28f
    const val HEIGHT = 0.52f
    /** Each side of the top edge extends by this fraction of [WIDTH]. */
    const val TOP_WIDEN_FRAC = 1f / 6f
    const val TEETH_Y = 12f / 160f
    const val PREVIEW_ZOOM = 2f

    /** Top-edge left after flaring ±[TOP_WIDEN_FRAC] × [WIDTH]. */
    fun topLeft(): Float = LEFT - WIDTH * TOP_WIDEN_FRAC

    /** Top-edge width (= body + 1/3). */
    fun topWidth(): Float = WIDTH * (1f + 2f * TOP_WIDEN_FRAC)

    fun cropFileToYellowFrame(file: File, viewW: Int, viewH: Int) {
        if (viewW < 2 || viewH < 2 || !file.isFile) return
        val decoded = BitmapFactory.decodeFile(file.absolutePath) ?: return
        val uprightBmp = upright(decoded, file)
        val mirrored = mirrorHorizontal(uprightBmp)
        val cropped = cropVisibleFrame(mirrored, viewW, viewH) ?: return
        val bytes = ByteArrayOutputStream()
        if (!cropped.compress(Bitmap.CompressFormat.JPEG, 92, bytes)) return
        file.writeBytes(bytes.toByteArray())
    }

    fun cropVisibleFrame(bitmap: Bitmap, viewW: Int, viewH: Int): Bitmap? {
        val bw = bitmap.width.toFloat()
        val bh = bitmap.height.toFloat()
        if (bw < 2f || bh < 2f || viewW < 2 || viewH < 2) return null
        val scale = max(viewW / bw, viewH / bh)
        if (scale <= 0f) return null
        val offX = (viewW - bw * scale) / 2f
        val offY = (viewH - bh * scale) / 2f
        // Overlay guide sits on the zoomed PreviewView; un-zoom to FILL_CENTER space.
        fun unzoom(v: Float, size: Float): Float {
            val c = size / 2f
            return c + (v - c) / PREVIEW_ZOOM
        }
        // Crop to the flared top bounds so the teeth line is fully inside.
        val guideLeft = topLeft()
        val guideRight = guideLeft + topWidth()
        val frameLeft = unzoom(viewW * guideLeft, viewW.toFloat())
        val frameTop = unzoom(viewH * TOP, viewH.toFloat())
        val frameRight = unzoom(viewW * guideRight, viewW.toFloat())
        val frameBottom = unzoom(viewH * (TOP + HEIGHT), viewH.toFloat())
        val teethY = unzoom(viewH * (TOP + HEIGHT * TEETH_Y), viewH.toFloat())
        val x0 = (((frameLeft - offX) / scale)).roundToInt().coerceIn(0, bitmap.width - 1)
        val y0 = (((teethY - offY) / scale)).roundToInt().coerceIn(0, bitmap.height - 1)
        val x1 = (((frameRight - offX) / scale)).roundToInt().coerceIn(x0 + 1, bitmap.width)
        val y1 = (((frameBottom - offY) / scale)).roundToInt().coerceIn(y0 + 1, bitmap.height)
        if (x1 <= x0 || y1 <= y0) return null
        return Bitmap.createBitmap(bitmap, x0, y0, x1 - x0, y1 - y0)
    }

    private fun mirrorHorizontal(bitmap: Bitmap): Bitmap {
        val matrix = Matrix().apply { postScale(-1f, 1f) }
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    private fun upright(bitmap: Bitmap, file: File): Bitmap {
        val orientation = ExifInterface(file.absolutePath).getAttributeInt(
            ExifInterface.TAG_ORIENTATION,
            ExifInterface.ORIENTATION_NORMAL
        )
        val matrix = Matrix()
        when (orientation) {
            ExifInterface.ORIENTATION_ROTATE_90 -> matrix.postRotate(90f)
            ExifInterface.ORIENTATION_ROTATE_180 -> matrix.postRotate(180f)
            ExifInterface.ORIENTATION_ROTATE_270 -> matrix.postRotate(270f)
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> matrix.postScale(-1f, 1f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> matrix.postScale(1f, -1f)
            ExifInterface.ORIENTATION_TRANSPOSE -> {
                matrix.postRotate(90f)
                matrix.postScale(-1f, 1f)
            }
            ExifInterface.ORIENTATION_TRANSVERSE -> {
                matrix.postRotate(270f)
                matrix.postScale(-1f, 1f)
            }
            else -> return bitmap
        }
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }
}

class TongueGuideView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : View(context, attrs) {
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = Color.rgb(255, 204, 0)
        strokeWidth = 3f * resources.displayMetrics.density
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }

    override fun onDraw(canvas: Canvas) {
        val bodyLeft = width * TongueFrame.LEFT
        val bodyW = width * TongueFrame.WIDTH
        val frameTop = height * TongueFrame.TOP
        val frameH = height * TongueFrame.HEIGHT
        val bodyRight = bodyLeft + bodyW
        val frameBottom = frameTop + frameH
        val widen = bodyW * TongueFrame.TOP_WIDEN_FRAC
        val topLeft = bodyLeft - widen
        val topRight = bodyRight + widen
        val topW = topRight - topLeft
        val topR = 8f * resources.displayMetrics.density
        val botRx = bodyW * 0.5f
        val botRy = frameH * 0.4f

        val path = Path()
        path.moveTo(topLeft + topR, frameTop)
        path.lineTo(topRight - topR, frameTop)
        path.quadTo(topRight, frameTop, topRight, frameTop + topR)
        path.lineTo(bodyRight, frameBottom - botRy)
        path.arcTo(
            RectF(bodyLeft, frameBottom - 2f * botRy, bodyRight, frameBottom),
            0f,
            180f,
            false
        )
        path.lineTo(topLeft, frameTop + topR)
        path.quadTo(topLeft, frameTop, topLeft + topR, frameTop)
        path.close()
        canvas.drawPath(path, stroke)

        val y = frameTop + frameH * TongueFrame.TEETH_Y
        canvas.drawLine(topLeft + topW * 0.06f, y, topLeft + topW * 0.94f, y, stroke)
    }
}
