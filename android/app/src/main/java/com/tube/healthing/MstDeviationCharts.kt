package com.tube.healthing

import android.graphics.Color
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import com.github.mikephil.charting.charts.BarChart
import com.github.mikephil.charting.components.XAxis
import com.github.mikephil.charting.data.BarData
import com.github.mikephil.charting.data.BarDataSet
import com.github.mikephil.charting.data.BarEntry
import com.github.mikephil.charting.formatter.IndexAxisValueFormatter
import org.json.JSONObject

/** Designer-only MST 符合／不符合 bar charts (same aggregates as tip web). */
object MstDeviationCharts {
    fun paint(
        chart: BarChart,
        title: String,
        series: JSONObject?,
        emptyView: TextView?,
    ) {
        chart.description.isEnabled = false
        chart.setDrawGridBackground(false)
        chart.axisRight.isEnabled = false
        chart.setFitBars(true)
        chart.setScaleEnabled(false)
        chart.setPinchZoom(false)
        chart.legend.isEnabled = false
        chart.setNoDataText("尚無資料")
        chart.setDrawValueAboveBar(true)

        val labels = ArrayList<String>()
        val entries = ArrayList<BarEntry>()
        if (series != null) {
            val keys = series.keys()
            var x = 0
            while (keys.hasNext()) {
                val key = keys.next()
                val count = series.optDouble(key, 0.0).toFloat()
                if (count <= 0f) continue
                labels.add(key)
                entries.add(BarEntry(x.toFloat(), count))
                x++
            }
        }
        if (labels.isEmpty()) {
            chart.clear()
            chart.invalidate()
            emptyView?.visibility = View.VISIBLE
            return
        }
        emptyView?.visibility = View.GONE
        val set = BarDataSet(entries, title).apply {
            color = Color.argb(140, 46, 125, 90)
            valueTextSize = 9f
            setDrawValues(true)
        }
        chart.data = BarData(set).apply { barWidth = 0.6f }
        chart.xAxis.apply {
            position = XAxis.XAxisPosition.BOTTOM
            granularity = 1f
            setDrawGridLines(false)
            labelRotationAngle = -45f
            valueFormatter = IndexAxisValueFormatter(labels)
            labelCount = labels.size
            textSize = 8f
        }
        chart.axisLeft.apply {
            axisMinimum = 0f
            granularity = 1f
            setDrawGridLines(true)
        }
        chart.invalidate()
    }

    fun seriesFor(payload: JSONObject?, mst: Int, bucket: String): JSONObject? {
        val mstBlock = payload?.optJSONObject("mst")?.optJSONObject(mst.toString()) ?: return null
        return mstBlock.optJSONObject(bucket)
    }

    fun bindTabs(
        tabs: LinearLayout,
        selected: Int,
        onSelect: (Int) -> Unit,
    ) {
        tabs.removeAllViews()
        for (mst in 1..10) {
            val btn = TextView(tabs.context).apply {
                text = "MST$mst"
                setPadding(24, 16, 24, 16)
                textSize = 12f
                setTextColor(if (mst == selected) Color.WHITE else Color.parseColor("#1A2A24"))
                setBackgroundColor(
                    if (mst == selected) Color.parseColor("#2E7D5A") else Color.parseColor("#E8F5EE"),
                )
                setOnClickListener { onSelect(mst) }
            }
            val lp = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            ).apply { marginEnd = 12 }
            tabs.addView(btn, lp)
        }
    }
}
