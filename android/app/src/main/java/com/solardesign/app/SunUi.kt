package com.solardesign.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import solardesign.Solar

@SuppressLint("MissingPermission")
private fun lastKnownLocation(ctx: Context): Location? {
    val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
    return lm.getProviders(true).mapNotNull { runCatching { lm.getLastKnownLocation(it) }.getOrNull() }
        .maxByOrNull { it.time }
}

@Composable
fun LocationSection(vm: SolarViewModel) {
    val ctx = LocalContext.current
    fun fill() {
        val loc = lastKnownLocation(ctx)
        if (loc == null) {
            vm.locationMessage = "Chưa lấy được vị trí. Hãy bật định vị rồi thử lại, hoặc nhập tay."
        } else {
            vm.locationMessage = null
            vm.update { copy(lat = "%.5f".format(java.util.Locale.ROOT, loc.latitude), lon = "%.5f".format(java.util.Locale.ROOT, loc.longitude)) }
        }
    }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) fill() else vm.locationMessage = "Chưa được cấp quyền vị trí – hãy nhập tay vĩ độ/kinh độ."
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Field("Vĩ độ (°, Bắc +)", vm.input.lat, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(lat = v) } }
            Field("Kinh độ (°, Đông +)", vm.input.lon, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(lon = v) } }
        }
        OutlinedButton(onClick = {
            if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED) fill()
            else launcher.launch(Manifest.permission.ACCESS_COARSE_LOCATION)
        }, modifier = Modifier.fillMaxWidth(), shape = androidx.compose.foundation.shape.RoundedCornerShape(10.dp),
            border = androidx.compose.foundation.BorderStroke(1.dp, Ui.Line)) { Text("📍 Vị trí hiện tại", color = Ui.Navy) }
        vm.locationMessage?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.error) }
    }
}

private val SUMMER = Color(0xFFF5A623)
private val EQUINOX = Color(0xFF2E9E5B)
private val WINTER = Color(0xFF2A7FB5)

private fun compass(az: Double): String {
    val names = listOf("B", "ĐB", "Đ", "ĐN", "N", "TN", "T", "TB")
    return names[(((az + 22.5) % 360) / 45).toInt() % 8]
}

@Composable
fun SunCard(rep: Solar.Report) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Mặt trời & hướng mặt pin", fontWeight = FontWeight.Bold)
            Text("Vị trí ${"%.4f".format(java.util.Locale.ROOT, rep.lat)}°, ${"%.4f".format(java.util.Locale.ROOT, rep.lon)}° (UTC+${"%.0f".format(rep.tz)})",
                style = MaterialTheme.typography.bodySmall)
            Text("Mặt pin: nghiêng ${"%.0f".format(rep.tilt)}°${if (rep.tiltAuto) " (tự tính)" else ""}, " +
                "hướng ${"%.0f".format(rep.azimuth)}° (${compass(rep.azimuth)})${if (rep.azimuthAuto) " (hướng xích đạo)" else ""}")
            Text("Hệ số hướng/góc nghiêng ${"%.3f".format(java.util.Locale.ROOT, rep.factor)} · tối ưu: nghiêng ${rep.optimalTilt}° · " +
                "mất ${rep.lossVsOptimalPct}% so với tối ưu", style = MaterialTheme.typography.bodySmall)
            HorizontalDivider()
            listOf(SUMMER to rep.summer, EQUINOX to rep.equinox, WINTER to rep.winter).forEach { (c, d) ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Canvas(Modifier.size(10.dp)) { drawCircle(c) }
                    Column {
                        Text(d.label, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodySmall)
                        Text("Chính ngọ cao ${"%.1f".format(java.util.Locale.ROOT, d.noonElevation)}° · mọc ${Solar.fmtHour(d.sunriseSolar)} " +
                            "· lặn ${Solar.fmtHour(d.sunsetSolar)} · dài ${"%.1f".format(java.util.Locale.ROOT, d.dayLengthH)}h",
                            style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
            SunPathChart(rep)
        }
    }
}

/** Quỹ đạo mặt trời: trục x = phương vị tính từ hướng Nam (−180…180), trục y = độ cao 0…90°. */
@Composable
fun SunPathChart(rep: Solar.Report) {
    val grid = Color(0x33000000)
    Column {
        Canvas(Modifier.fillMaxWidth().height(160.dp)) {
            val w = size.width
            val h = size.height
            fun x(az: Double) = (((az - 180 + 540) % 360) - 180).let { ((it + 180) / 360 * w).toFloat() }
            fun y(el: Double) = (h - el / 90 * h).toFloat()
            for (el in listOf(0, 30, 60, 90)) drawLine(grid, Offset(0f, y(el.toDouble())), Offset(w, y(el.toDouble())), 1f)
            for (az in listOf(90, 180, 270)) drawLine(grid, Offset(x(az.toDouble()), 0f), Offset(x(az.toDouble()), h), 1f)
            listOf(SUMMER to Solar.DAY_JUN_SOLSTICE, EQUINOX to Solar.DAY_EQUINOX, WINTER to Solar.DAY_DEC_SOLSTICE).forEach { (c, n) ->
                val pts = Solar.sunPath(rep.lat, n, 0.25)
                for (k in 1 until pts.size) {
                    val (_, e1, a1) = pts[k - 1]
                    val (_, e2, a2) = pts[k]
                    val x1 = x(a1); val x2 = x(a2)
                    if (kotlin.math.abs(x2 - x1) < w / 2) drawLine(c, Offset(x1, y(e1)), Offset(x2, y(e2)), 4f)
                }
            }
            val xp = x(rep.azimuth)
            drawLine(Color(0xFFD32F2F), Offset(xp, 0f), Offset(xp, h), 3f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(12f, 10f)))
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            listOf("Bắc", "Đông", "Nam", "Tây", "Bắc").forEach { Text(it, style = MaterialTheme.typography.labelSmall) }
        }
        Text("Đường đứt đỏ = hướng mặt pin. Trục dọc: độ cao mặt trời 0–90°.", style = MaterialTheme.typography.labelSmall)
    }
}
