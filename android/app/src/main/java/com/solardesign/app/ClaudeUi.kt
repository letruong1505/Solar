package com.solardesign.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import android.content.Context
import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import solardesign.AiPlan
import solardesign.VerifyItem
import java.io.File

private val VARIANT_VI = mapOf("storage" to "Có pin lưu trữ (hybrid)", "no_storage" to "Không lưu trữ (hoà lưới)")
private val CONF_VI = mapOf("high" to "Cao", "medium" to "Trung bình", "low" to "Thấp")

@Composable
fun ClaudeHost(vm: ClaudeViewModel) {
    if (vm.showSettings) SettingsDialog(vm)
    when (vm.screen) {
        ClaudeScreen.ATTACH -> AttachScreen(vm)
        ClaudeScreen.PROGRESS -> ProgressScreen(vm)
        ClaudeScreen.REVIEW -> ReviewScreen(vm)
        ClaudeScreen.DONE -> DoneScreen(vm)
        null -> Unit
    }
}

@Composable
private fun SettingsDialog(vm: ClaudeViewModel) = AlertDialog(
    onDismissRequest = { vm.showSettings = false },
    title = { Text("Máy chủ phân tích") },
    text = {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Địa chỉ máy chủ SolarDesign (khoá API Claude nằm trên máy chủ, không nằm trong app).", style = MaterialTheme.typography.bodySmall)
            OutlinedTextField(vm.serverUrl, { vm.serverUrl = it }, label = { Text("URL, vd https://solar.congty.vn") }, singleLine = true)
            OutlinedTextField(vm.serverToken, { vm.serverToken = it }, label = { Text("Token truy cập") }, singleLine = true)
            Text("Trên emulator dùng http://10.0.2.2:8787. Máy thật nên dùng HTTPS.", style = MaterialTheme.typography.labelSmall)
        }
    },
    confirmButton = { TextButton(onClick = vm::saveSettings) { Text("Lưu") } },
    dismissButton = { TextButton(onClick = { vm.showSettings = false }) { Text("Đóng") } },
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun AttachScreen(vm: ClaudeViewModel) {
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { vm.addUris(it) }
    Scaffold(topBar = {
        TopAppBar(
            title = { Text("Bản vẽ & ghi chú") },
            navigationIcon = { TextButton(onClick = vm::close) { Text("‹ Thoát") } },
            actions = { TextButton(onClick = { vm.showSettings = true }) { Text("Máy chủ") } },
        )
    }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Claude sẽ đọc bản vẽ và thông số để đề xuất phương án kỹ thuật & bố trí. Kỹ sư duyệt trước khi xuất hồ sơ.", style = MaterialTheme.typography.bodySmall)
            Label("Phương án cần đề xuất")
            Chips(listOf("both" to "Cả hai", "storage" to "Có pin", "no_storage" to "Không pin"), vm.want) { vm.want = it }
            Field("Tên khách hàng", vm.customerName) { vm.customerName = it }
            Field("Địa chỉ công trình", vm.address) { vm.address = it }
            Field("Điện tiêu thụ / tháng (kWh)", vm.monthlyKwh, number = true) { vm.monthlyKwh = it }
            Label("Bản vẽ & hình ảnh (PDF, PNG, JPG)")
            OutlinedButton(onClick = { picker.launch(arrayOf("application/pdf", "image/*")) }, modifier = Modifier.fillMaxWidth()) {
                Text("📎 Chọn tệp / ảnh bản vẽ")
            }
            vm.attachments.forEach { a ->
                Card(Modifier.fillMaxWidth()) {
                    Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(a.name, fontWeight = FontWeight.SemiBold)
                            Text("${a.bytes.size / 1024} KB · ${a.mediaType}", style = MaterialTheme.typography.labelSmall)
                        }
                        TextButton(onClick = { vm.removeAttachment(a) }) { Text("Xoá") }
                    }
                }
            }
            Text("Bản vẽ có thể chứa thông tin khách và sẽ được gửi lên dịch vụ Claude để phân tích.", style = MaterialTheme.typography.labelSmall)
            OutlinedTextField(
                value = vm.notes, onValueChange = { vm.notes = it }, label = { Text("Ghi chú cho Claude (vị trí đặt thiết bị, ràng buộc...)") },
                modifier = Modifier.fillMaxWidth().heightIn(min = 96.dp),
            )
            vm.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            Button(onClick = vm::startAnalysis, modifier = Modifier.fillMaxWidth()) { Text("✨ Nhờ Claude phân tích") }
        }
    }
}

/** Hiển thị bước THẬT mà máy chủ báo về (không giả lập tiến độ). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ProgressScreen(vm: ClaudeViewModel) {
    val s = vm.status
    val order = listOf("climate" to "Tra khí hậu theo toạ độ", "claude" to "Claude đọc bản vẽ & thiết kế phương án", "verify" to "Kiểm tra lại bằng tính toán")
    val cur = order.indexOfFirst { it.first == s?.stage }
    Scaffold(topBar = { TopAppBar(title = { Text("Claude đang làm việc") }) }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            LinearProgressIndicator(Modifier.fillMaxWidth())
            Text("Đã chạy ${(s?.elapsedS ?: 0.0).toInt()} giây · thường mất 1–3 phút. Có thể để app chạy nền.", style = MaterialTheme.typography.bodySmall)
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    order.forEachIndexed { i, (_, label) ->
                        val mark = when { cur < 0 -> "○"; i < cur -> "✓"; i == cur -> "…"; else -> "○" }
                        Text("$mark  $label", fontWeight = if (i == cur) FontWeight.Bold else FontWeight.Normal)
                    }
                }
            }
            OutlinedButton(onClick = vm::cancel, modifier = Modifier.fillMaxWidth()) { Text("Huỷ") }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ReviewScreen(vm: ClaudeViewModel) {
    val s = vm.status ?: return
    val r = s.result ?: return
    Scaffold(topBar = {
        TopAppBar(title = { Text("Duyệt phương án") }, navigationIcon = { TextButton(onClick = vm::backToAttach) { Text("‹ Sửa") } })
    }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Độ tin cậy: ${CONF_VI[r.confidence] ?: r.confidence}", fontWeight = FontWeight.Bold)
                    Text(r.summary)
                    Text("Nguồn số liệu: ${r.building.source}", style = MaterialTheme.typography.labelSmall)
                    val b = r.building
                    Text("Mái ${if (b.shape == "gable") "dốc 2 phía" else "bằng"} ${b.lengthM} × ${b.widthM} m, cao tường ${b.wallHeightM} m" +
                        (b.pitchDeg?.let { ", dốc ${it}°" } ?: ""), style = MaterialTheme.typography.bodySmall)
                    Text("Phòng thiết bị ${r.room.widthM} × ${r.room.depthM} × ${r.room.heightM} m — ${r.room.location}", style = MaterialTheme.typography.bodySmall)
                }
            }
            if (r.questions.isNotEmpty()) Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.tertiaryContainer)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Claude cần bạn xác nhận", fontWeight = FontWeight.Bold)
                    r.questions.forEach { Text("❓ $it") }
                    OutlinedTextField(vm.answer, { vm.answer = it }, label = { Text("Câu trả lời của bạn") }, modifier = Modifier.fillMaxWidth())
                    Button(onClick = vm::answerAndRerun, enabled = !vm.busy) { Text("Trả lời & phân tích lại") }
                }
            }
            r.plans.forEach { PlanCard(it, s.verification[it.variant]) }
            if (r.warnings.isNotEmpty()) Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                Column(Modifier.padding(12.dp)) { r.warnings.forEach { Text("⚠ $it") } }
            }
            vm.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            if (!vm.canApprove) Text("Có phương án không đạt kiểm tra tính toán. Hãy sửa thông số/ghi chú rồi phân tích lại.", color = MaterialTheme.colorScheme.error)
            Button(onClick = { vm.approve() }, enabled = vm.canApprove && !vm.busy, modifier = Modifier.fillMaxWidth()) {
                if (vm.busy) { CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp); Spacer(Modifier.width(8.dp)); Text("Đang dựng hồ sơ…") }
                else Text("✓ Duyệt & tạo bộ hồ sơ")
            }
        }
    }
}

@Composable
private fun PlanCard(p: AiPlan, v: VerifyItem?) = Card(Modifier.fillMaxWidth()) {
    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(VARIANT_VI[p.variant] ?: p.variant, fontWeight = FontWeight.Bold)
        Text("${p.totalModules} tấm (${p.nStrings} string × ${p.modulesPerString}) · tấm ${p.moduleId} · inverter ${p.inverterId}" +
            (p.batteryId?.let { " · pin $it × ${p.batteryQty}" } ?: ""))
        if (p.otherEquipment.isNotEmpty()) Text("Thiết bị khác: " + p.otherEquipment.joinToString { "${it.id} × ${it.qty}" })
        Text(p.rationale, style = MaterialTheme.typography.bodySmall)
        when {
            v == null -> Text("Chưa kiểm tra", style = MaterialTheme.typography.labelMedium)
            v.ok -> {
                Text("✓ Đạt kiểm tra: ${v.kwp} kWp · DC/AC ${v.dcAc} · ~${v.annualKwh?.toInt()} kWh/năm", color = MaterialTheme.colorScheme.primary)
                v.warnings.forEach { Text("⚠ $it", style = MaterialTheme.typography.labelSmall) }
            }
            else -> Text("✗ Không đạt: ${v.error}", color = MaterialTheme.colorScheme.error)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DoneScreen(vm: ClaudeViewModel) {
    val ctx = LocalContext.current
    Scaffold(topBar = { TopAppBar(title = { Text("Bộ hồ sơ đã sẵn sàng") }) }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Bộ hồ sơ (zip) gồm: hồ sơ kỹ thuật PDF, 3D bố trí pin & PCCC, 3D pin trên mái, báo giá thiết bị (HTML/PDF/Excel) và canh-bao.txt. " +
                "Giải nén rồi mở file .html bằng trình duyệt để xoay 3D.")
            Button(onClick = { vm.zipFile?.let { shareZip(ctx, it) } }, modifier = Modifier.fillMaxWidth()) { Text("📤 Chia sẻ bộ hồ sơ (Zalo, email, Drive…)") }
            OutlinedButton(onClick = vm::backToAttach, modifier = Modifier.fillMaxWidth()) { Text("Phân tích lại") }
            OutlinedButton(onClick = vm::close, modifier = Modifier.fillMaxWidth()) { Text("Xong") }
        }
    }
}

fun shareZip(context: Context, file: File) {
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "application/zip"
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(send, "Chia sẻ bộ hồ sơ"))
}
