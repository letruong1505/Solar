package com.solardesign.app

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.webkit.WebView
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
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
        else -> Unit
    }
}

@Composable
fun SettingsDialog(vm: ClaudeViewModel) = AlertDialog(
    onDismissRequest = { vm.showSettings = false },
    title = { Text("Máy chủ phân tích") },
    text = {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Địa chỉ máy chủ SolarDesign (khoá API Claude nằm trên máy chủ, không nằm trong app).", fontSize = 12.sp, color = Ui.Muted)
            Field("URL máy chủ", vm.serverUrl, placeholder = "https://solar.congty.vn") { vm.serverUrl = it }
            Field("Token truy cập", vm.serverToken) { vm.serverToken = it }
            Text("Trên emulator dùng http://10.0.2.2:8787. Máy thật nên dùng HTTPS.", fontSize = 11.sp, color = Ui.Muted)
        }
    },
    confirmButton = { TextButton(onClick = vm::saveSettings) { Text("Lưu") } },
    dismissButton = { TextButton(onClick = { vm.showSettings = false }) { Text("Đóng") } },
)

/** Bước 1: thông tin công trình. */
@Composable
fun InfoScreen(sv: SolarViewModel, vm: ClaudeViewModel) {
    if (vm.showSettings) SettingsDialog(vm)
    androidx.compose.runtime.LaunchedEffect(Unit) { if (vm.catalog == null) vm.loadCatalog() }
    AppScaffold(
        title = "Dự án mới", subtitle = "Bước 1/4 · Thông tin đầu vào", step = 1,
        trailing = {
            TextButton(onClick = { vm.showSettings = true }) { Text("⚙", fontSize = 20.sp) }
        },
        bottom = { PrimaryButton("Tiếp: Đính kèm bản vẽ →", { vm.begin(sv.input) }) },
    ) {
        Section("Khách hàng") {
            Field("Tên khách hàng", vm.customerName, placeholder = "VD: Anh Bắc") { vm.customerName = it }
            Field("Địa chỉ công trình", vm.address, placeholder = "Xã, huyện, tỉnh") { vm.address = it }
        }
        Section("Vị trí & hướng mái") { SiteFields(sv) }
        Section("Nhu cầu") {
            Label("Phương án cần Claude đề xuất")
            Seg(listOf("both" to "Cả hai", "storage" to "Có pin", "no_storage" to "Không pin"), vm.want) { vm.want = it }
            Field("Điện tiêu thụ / tháng", vm.monthlyKwh, number = true, suffix = "kWh") { vm.monthlyKwh = it }
        }
        Section("Thiết bị", accent = Ui.Ai) {
            val cat = vm.catalog
            if (cat == null) {
                Text(vm.catalogMsg ?: "Chưa có danh mục thiết bị.", fontSize = 13.sp, color = Ui.Muted)
                OutlinedButton(onClick = vm::loadCatalog, shape = RoundedCornerShape(10.dp), border = BorderStroke(1.dp, Ui.Line)) { Text("Tải danh mục", color = Ui.Navy) }
            } else {
                Picker("Tấm pin", cat.modules.map { Triple(it.id, it.name, it.spec) }, vm.prefModule) { vm.prefModule = it }
                Picker("Inverter", cat.inverters.map { Triple(it.id, it.name, it.spec) }, vm.prefInverter) { vm.prefInverter = it }
                Picker("Pin lưu trữ", cat.batteries.map { Triple(it.id, it.name, it.spec) }, vm.prefBattery) { vm.prefBattery = it }
                Text("Thiết bị nào để \"Claude tự chọn\" thì Claude sẽ đề xuất theo nhu cầu; thiết bị đã chọn sẽ được giữ cố định trong mọi phương án.", fontSize = 11.sp, color = Ui.Muted)
            }
            Label("Số lựa chọn BOM Claude đề xuất cho mỗi phương án")
            Seg(listOf(1 to "1", 2 to "2", 3 to "3"), vm.nOptions) { vm.nOptions = it }
        }
        TextButton(onClick = vm::openQuick, modifier = Modifier.fillMaxWidth()) {
            Text("Thiết kế nhanh không dùng Claude (chỉ BOM hoà lưới)", color = Ui.Muted, fontSize = 13.sp)
        }
    }
}

/** Bước 2: đính kèm bản vẽ. */
@Composable
private fun AttachScreen(vm: ClaudeViewModel) {
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { vm.addUris(it) }
    AppScaffold(
        title = "Bản vẽ & hình ảnh", subtitle = "Bước 2/4 · Claude đọc bản vẽ để bố trí", step = 2,
        trailing = { TextButton(onClick = { vm.showSettings = true }) { Text("⚙", fontSize = 20.sp) } },
        bottom = {
            GhostButton("← Quay lại", vm::close, weight = 0.8f)
            PrimaryButton("✨ Phân tích", vm::startAnalysis, color = Ui.Ai, weight = 1.2f)
        },
    ) {
        Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color(0xFFF6FAFF))
                .border(BorderStroke(2.dp, Color(0xFFAAC4E4)), RoundedCornerShape(14.dp))
                .clickable { picker.launch(arrayOf("application/pdf", "image/*")) }.padding(18.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text("📎", fontSize = 26.sp)
            Text("Chọn hoặc chụp bản vẽ", fontWeight = FontWeight.Bold, color = Ui.Navy, fontSize = 16.sp)
            Text("PDF · ảnh · CAD xuất PDF", fontSize = 13.sp, color = Ui.Navy)
            Spacer(Modifier.height(4.dp))
            Text("Mặt bằng mái · Mặt cắt · Mặt bằng tầng 1", fontSize = 12.sp, color = Ui.Muted)
        }
        if (vm.attachments.isNotEmpty()) Section("Đã đính kèm (${vm.attachments.size})") {
            vm.attachments.forEach { a ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.size(40.dp).clip(RoundedCornerShape(10.dp)).background(Color(0xFFEAF2F9)), contentAlignment = Alignment.Center) {
                        Text(if (a.mediaType == "application/pdf") "📐" else "🖼", fontSize = 18.sp)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(a.name, fontWeight = FontWeight.Bold, color = Ui.Navy, fontSize = 14.sp, maxLines = 1)
                        Text("${a.bytes.size / 1024} KB", fontSize = 12.sp, color = Ui.Muted)
                    }
                    TextButton(onClick = { vm.removeAttachment(a) }) { Text("Xoá", color = Ui.Muted) }
                }
            }
        }
        Section("Ghi chú cho Claude") {
            OutlinedTextField(
                value = vm.notes, onValueChange = { vm.notes = it }, modifier = Modifier.fillMaxWidth().heightIn(min = 100.dp),
                shape = RoundedCornerShape(10.dp), placeholder = { Text("Vị trí đặt thiết bị, ràng buộc, mái dốc bao nhiêu…", color = Ui.Muted.copy(alpha = .6f)) },
                colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = Ui.Line, focusedBorderColor = Ui.Blue),
            )
        }
        Text("Bản vẽ có thể chứa thông tin khách và sẽ được gửi lên dịch vụ Claude để phân tích.", fontSize = 11.sp, color = Ui.Muted)
        vm.error?.let { Text(it, color = MaterialTheme.colorScheme.error, fontSize = 13.sp) }
    }
}

@Composable
private fun StepDot(state: Int) { // 0 chờ, 1 đang chạy, 2 xong
    val (bg, txt) = when (state) { 2 -> Ui.Green to "✓"; 1 -> Ui.Ai to "…"; else -> Color(0xFFD5DDE8) to "" }
    Box(Modifier.size(24.dp).clip(CircleShape).background(bg), contentAlignment = Alignment.Center) {
        Text(txt, color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Bold)
    }
}

/** Bước 3: hiển thị bước THẬT mà máy chủ báo về (không giả lập tiến độ). */
@Composable
private fun ProgressScreen(vm: ClaudeViewModel) {
    val s = vm.status
    val order = listOf("climate" to "Tra khí hậu theo toạ độ", "claude" to "Claude đọc bản vẽ & thiết kế phương án", "verify" to "Kiểm tra lại bằng tính toán")
    val cur = order.indexOfFirst { it.first == s?.stage }
    AppScaffold(
        title = "Claude đang làm việc", subtitle = "Bước 3/4 · khoảng 1–3 phút", step = 3,
        bottom = {
            GhostButton("Huỷ", vm::cancel, weight = 0.8f)
            PrimaryButton("Đang xử lý…", {}, enabled = false, color = Ui.Ai, weight = 1.2f)
        },
    ) {
        Section("✨ Tiến trình", accent = Ui.Ai) {
            order.forEachIndexed { i, (_, label) ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StepDot(when { cur < 0 -> if (i == 0) 1 else 0; i < cur -> 2; i == cur -> 1; else -> 0 })
                    Text(label, color = Ui.Navy, fontSize = 15.sp, fontWeight = if (i == cur) FontWeight.Bold else FontWeight.Normal)
                }
            }
            LinearProgressIndicator(Modifier.fillMaxWidth(), color = Ui.Ai, trackColor = Ui.Line)
            Text("Đã chạy ${(s?.elapsedS ?: 0.0).toInt()} giây${s?.stageText?.let { " · $it" } ?: ""}", fontSize = 12.sp, color = Ui.Muted)
        }
    }
}

/** Bước 4: duyệt phương án. */
@Composable
private fun ReviewScreen(vm: ClaudeViewModel) {
    val s = vm.status ?: return
    val r = s.result ?: return
    AppScaffold(
        title = "Duyệt phương án", subtitle = "Bước 4/4 · kỹ sư kiểm tra trước khi xuất hồ sơ", step = 4,
        bottom = {
            GhostButton("Yêu cầu sửa", vm::backToAttach, weight = 0.9f)
            PrimaryButton(if (vm.busy) "Đang dựng hồ sơ…" else "✓ Duyệt & tạo", { vm.approve() }, enabled = vm.canApprove && !vm.busy, weight = 1.1f)
        },
    ) {
        Section("Tóm tắt của Claude") {
            Text(r.summary, fontSize = 14.sp)
            val b = r.building
            KeyValue("Độ tin cậy", CONF_VI[r.confidence] ?: r.confidence)
            KeyValue("Mái", "${if (b.shape == "gable") "dốc 2 phía" else "bằng"} ${b.lengthM} × ${b.widthM} m" + (b.pitchDeg?.let { ", dốc ${it}°" } ?: ""))
            KeyValue("Phòng thiết bị", "${r.room.widthM} × ${r.room.depthM} × ${r.room.heightM} m")
            Text("Nguồn số liệu: ${b.source}", fontSize = 11.sp, color = Ui.Muted)
        }
        if (r.questions.isNotEmpty()) Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Ui.AmberBg)
                .border(BorderStroke(1.dp, Ui.Amber), RoundedCornerShape(12.dp)).padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text("Claude cần xác nhận", fontWeight = FontWeight.Bold, color = Ui.Navy)
            r.questions.forEach { Text(it, fontSize = 14.sp) }
            Field("Câu trả lời của bạn", vm.answer) { vm.answer = it }
            Row { PrimaryButton("Trả lời & phân tích lại", vm::answerAndRerun, enabled = !vm.busy, color = Ui.Amber) }
        }
        r.plans.groupBy { it.variant }.forEach { (variant, plans) ->
            Text(VARIANT_VI[variant] ?: variant, fontSize = 16.sp, fontWeight = FontWeight.Bold, color = Ui.Navy)
            plans.sortedBy { it.option }.forEach { p ->
                PlanCard(p, s.verification["$variant#${p.option}"], plans.size > 1, vm.chosen[variant] == p.option) { vm.chosen[variant] = p.option }
            }
        }
        val notes = r.warnings
        if (notes.isNotEmpty()) Section("Lý do & lưu ý") { notes.forEach { Text("•  $it", fontSize = 14.sp) } }
        vm.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        if (!vm.canApprove) Text("Có phương án không đạt kiểm tra tính toán. Hãy sửa thông số/ghi chú rồi phân tích lại.", color = MaterialTheme.colorScheme.error, fontSize = 13.sp)
    }
}

@Composable
private fun PlanCard(p: AiPlan, v: VerifyItem?, selectable: Boolean, selected: Boolean, onPick: () -> Unit) {
    val shape = RoundedCornerShape(14.dp)
    val ok = v?.ok == true
    Column(
        Modifier.fillMaxWidth().clip(shape).background(Color.White)
            .border(if (selected && selectable) 2.dp else 1.dp, if (selected && selectable) Ui.Blue else Ui.Line, shape)
            .clickable(enabled = selectable, onClick = onPick).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (selectable) Box(Modifier.size(20.dp).clip(CircleShape).border(2.dp, if (selected) Ui.Blue else Ui.Line, CircleShape).padding(4.dp)
                .background(if (selected) Ui.Blue else Color.Transparent, CircleShape))
            Text(p.optionName.ifBlank { "Phương án ${p.option}" }, fontWeight = FontWeight.Bold, color = Ui.Navy, fontSize = 16.sp, modifier = Modifier.weight(1f))
            if (v != null) Text(if (ok) "✓ Đạt" else "✗ Không đạt", color = if (ok) Ui.Green else MaterialTheme.colorScheme.error, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        }
        KeyValue("Công suất", v?.kwp?.let { "$it kWp (${p.totalModules} tấm)" } ?: "${p.totalModules} tấm")
        KeyValue("Tấm pin", p.moduleId)
        KeyValue("Inverter", p.inverterId)
        KeyValue("String", "${p.nStrings} × ${p.modulesPerString} tấm")
        p.batteryId?.let { KeyValue("Pin lưu trữ", "$it × ${p.batteryQty}") }
        if (p.otherEquipment.isNotEmpty()) KeyValue("Thiết bị khác", p.otherEquipment.joinToString { "${it.id} × ${it.qty}" })
        if (ok) KeyValue("Sản lượng", "~${v?.annualKwh?.toInt()} kWh/năm · DC/AC ${v?.dcAc}")
        Text(p.rationale, fontSize = 13.sp, color = Ui.Muted)
        if (v != null && !ok) Text(v.error ?: "", fontSize = 13.sp, color = MaterialTheme.colorScheme.error)
        v?.warnings?.forEach { Text("⚠ $it", fontSize = 12.sp, color = Ui.Muted) }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun Web(file: File?, modifier: Modifier = Modifier) {
    if (file == null) { Box(modifier, contentAlignment = Alignment.Center) { Text("Chưa có tệp này trong bộ hồ sơ", color = Ui.Muted) }; return }
    AndroidView(modifier = modifier, factory = { ctx ->
        WebView(ctx).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = true
            settings.useWideViewPort = true
            settings.loadWithOverviewMode = true
            loadUrl("file://${file.absolutePath}")
        }
    })
}

private fun openFile(ctx: Context, f: File, mime: String) {
    try {
        val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.fileprovider", f)
        ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    } catch (e: Exception) { Toast.makeText(ctx, "Không có ứng dụng mở tệp này (cài trình đọc PDF)", Toast.LENGTH_LONG).show() }
}

/** Bộ hồ sơ: thanh tab dưới Hồ sơ / PCCC / Mái / Báo giá; 3D và báo giá xem ngay trong app. */
@Composable
private fun DoneScreen(vm: ClaudeViewModel) {
    val ctx = LocalContext.current
    val v = vm.status?.verification?.values?.firstOrNull { it.ok }
    val saver = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        val z = vm.zipFile
        if (uri != null && z != null) runCatching { ctx.contentResolver.openOutputStream(uri)?.use { o -> z.inputStream().use { it.copyTo(o) } } }
            .onSuccess { Toast.makeText(ctx, "Đã lưu bộ hồ sơ", Toast.LENGTH_SHORT).show() }
    }
    val titles = listOf("Bộ hồ sơ khách hàng", "3D bố trí Pin & PCCC", "3D pin trên mái", "Báo giá sơ bộ")
    Column(Modifier.fillMaxSize().background(Ui.Bg)) {
        Box(Modifier.weight(1f)) {
            when (vm.tab) {
                1 -> Column(Modifier.fillMaxSize()) { Head(titles[1], "Xoay bằng 1 ngón · thu phóng bằng 2 ngón"); Web(vm.pkgFile("02", ".html"), Modifier.weight(1f).fillMaxWidth()) }
                2 -> Column(Modifier.fillMaxSize()) { Head(titles[2], "Hướng & bóng nắng theo giờ"); Web(vm.pkgFile("03", ".html"), Modifier.weight(1f).fillMaxWidth()) }
                3 -> Column(Modifier.fillMaxSize()) { Head(titles[3], "Tick có / không pin lưu trữ"); Web(vm.pkgFile("04-Bao-gia", ".html"), Modifier.weight(1f).fillMaxWidth()) }
                else -> AppScaffold(
                    title = titles[0], subtitle = "Hồ sơ gồm kỹ thuật, 3D và báo giá",
                    bottom = {
                        GhostButton("📥 Lưu về máy", { saver.launch("bo-ho-so-solar.zip") })
                        PrimaryButton("📤 Gửi Zalo / email", { vm.zipFile?.let { shareZip(ctx, it) } })
                    },
                ) {
                    if (v != null) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Kpi("${v.kwp} kWp", "${v.modules} tấm", Modifier.weight(1f))
                        Kpi("${v.annualKwh?.toInt() ?: "—"}", "kWh/năm", Modifier.weight(1f))
                        Kpi("${v.strings}", "string", Modifier.weight(1f))
                    }
                    FileRow("📄", "Hồ sơ kỹ thuật", "PDF · bấm để mở") { vm.pkgFile("01", ".pdf")?.let { openFile(ctx, it, "application/pdf") } }
                    FileRow("🧯", "3D bố trí Pin & PCCC", "Xoay trên điện thoại") { vm.tab = 1 }
                    FileRow("🏠", "3D pin trên mái", "Hướng & bóng nắng theo giờ") { vm.tab = 2 }
                    FileRow("💰", "Báo giá sơ bộ", "Tick có / không pin lưu trữ") { vm.tab = 3 }
                    Column(Modifier.fillMaxWidth().background(Ui.AmberBg).padding(12.dp)) {
                        Text("⚠ Giá thiết bị chỉ gồm thiết bị, chưa gồm vật tư phụ. Dòng giá giả định cần xác nhận.", fontSize = 12.sp)
                    }
                    OutlinedButton(onClick = vm::backToAttach, modifier = Modifier.fillMaxWidth()) { Text("Phân tích lại", color = Ui.Navy) }
                    TextButton(onClick = vm::close, modifier = Modifier.fillMaxWidth()) { Text("Xong · dự án mới", color = Ui.Muted) }
                }
            }
        }
        HorizontalDivider(color = Ui.Line)
        NavigationBar(containerColor = Color.White) {
            listOf("📄" to "Hồ sơ", "🧯" to "PCCC", "🏠" to "Mái", "💰" to "Báo giá").forEachIndexed { i, (ic, t) ->
                NavigationBarItem(
                    selected = vm.tab == i, onClick = { vm.tab = i },
                    icon = { Text(ic, fontSize = 20.sp) },
                    label = { Text(t, fontSize = 11.sp, fontWeight = if (vm.tab == i) FontWeight.Bold else FontWeight.Normal) },
                    colors = NavigationBarItemDefaults.colors(indicatorColor = Color(0xFFEAF2F9), selectedTextColor = Ui.Navy, unselectedTextColor = Ui.Muted),
                )
            }
        }
    }
}

@Composable
private fun Head(title: String, sub: String) = Column(Modifier.fillMaxWidth().background(Color.White).statusBarsPadding().padding(horizontal = 20.dp, vertical = 12.dp)) {
    Text(title, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = Ui.Navy)
    Text(sub, fontSize = 13.sp, color = Ui.Muted)
}

@Composable
private fun Kpi(big: String, small: String, modifier: Modifier) = Column(
    modifier.clip(RoundedCornerShape(12.dp)).background(Color.White).border(1.dp, Ui.Line, RoundedCornerShape(12.dp)).padding(vertical = 12.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
) { Text(big, fontSize = 17.sp, fontWeight = FontWeight.Bold, color = Ui.Navy); Text(small, fontSize = 11.sp, color = Ui.Muted) }

@Composable
private fun FileRow(icon: String, title: String, sub: String, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color.White).border(1.dp, Ui.Line, RoundedCornerShape(14.dp))
        .clickable(onClick = onClick).padding(14.dp),
    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
) {
    Box(Modifier.size(42.dp).clip(RoundedCornerShape(10.dp)).background(Color(0xFFEAF2F9)), contentAlignment = Alignment.Center) { Text(icon, fontSize = 20.sp) }
    Column(Modifier.weight(1f)) { Text(title, fontWeight = FontWeight.Bold, color = Ui.Navy, fontSize = 15.sp); Text(sub, fontSize = 12.sp, color = Ui.Muted) }
    Text("›", fontSize = 22.sp, color = Ui.Blue)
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
