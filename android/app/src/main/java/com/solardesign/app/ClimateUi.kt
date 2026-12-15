package com.solardesign.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import java.util.Locale

/** Khí hậu tại toạ độ nhà + sản lượng ước tính theo tháng (khi có dữ liệu theo tháng). */
@Composable
fun ClimateCard(summary: Map<String, Any>) {
    val monthly = (summary["monthly_kwh"] as? List<*>)?.map { (it as Number).toDouble() }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Khí hậu & sản lượng", fontWeight = FontWeight.Bold)
            Text("PSH ${"%.2f".format(Locale.ROOT, (summary["psh_kwh_m2_day"] as Number).toDouble())} kWh/m²/ngày (mặt ngang) · " +
                "Tmin ${summary["tmin_c"]}°C · Tmax ${summary["tmax_c"]}°C (dùng để chọn số tấm/string)")
            Text("Sản lượng ước tính ~${"%,d".format(Locale.ROOT, (summary["annual_yield_kwh"] as Number).toLong())} kWh/năm")
            if (monthly != null) {
                val max = monthly.max()
                val bar = Color(0xFF2A7FB5)
                Canvas(Modifier.fillMaxWidth().height(90.dp)) {
                    val slot = size.width / 12
                    monthly.forEachIndexed { i, v ->
                        val h = (v / max * size.height).toFloat()
                        drawRect(bar, Offset(i * slot + slot * 0.15f, size.height - h), Size(slot * 0.7f, h))
                    }
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    (1..12).forEach { Text("$it", style = MaterialTheme.typography.labelSmall) }
                }
                Text("kWh theo tháng (1–12): thấp nhất ${"%,d".format(Locale.ROOT, monthly.min().toLong())}, " +
                    "cao nhất ${"%,d".format(Locale.ROOT, max.toLong())}", style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}
