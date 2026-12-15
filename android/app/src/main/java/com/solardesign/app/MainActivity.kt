package com.solardesign.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.enableEdgeToEdge
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import solardesign.BomLine

class MainActivity : ComponentActivity() {
    private val vm: SolarViewModel by viewModels()
    private val claude: ClaudeViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            SolarTheme {
                Surface(Modifier.fillMaxSize(), color = Ui.Bg) {
                    when (claude.screen) {
                        ClaudeScreen.INFO -> InfoScreen(vm, claude)
                        ClaudeScreen.QUICK -> if (vm.result == null) {
                            BackHandler { claude.close() }
                            InputScreen(vm, onBack = { claude.close() })
                        } else {
                            BackHandler { vm.back() }
                            ResultScreen(vm)
                        }
                        else -> {
                            BackHandler { if (claude.screen == ClaudeScreen.ATTACH) claude.close() else claude.backToAttach() }
                            ClaudeHost(claude)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun InputScreen(vm: SolarViewModel, onBack: () -> Unit) {
    val i = vm.input
    AppScaffold(
        title = "Thiết kế nhanh", subtitle = "Không dùng Claude · tính BOM hoà lưới tại chỗ",
        bottom = {
            GhostButton("← Quay lại", onBack, weight = 0.8f)
            PrimaryButton(if (vm.loading) "Đang lấy khí hậu…" else "Thiết kế & tạo BOM", vm::design, enabled = !vm.loading, weight = 1.2f)
        },
    ) {
        Section("Công trình") {
            Field("Tên dự án", i.name) { v -> vm.update { copy(name = v) } }
            Field("Công suất mục tiêu", i.targetKwp, number = true, suffix = "kWp") { v -> vm.update { copy(targetKwp = v) } }
            Label("Số pha"); Seg(listOf(1 to "1 pha", 3 to "3 pha"), i.phases) { v -> vm.update { copy(phases = v) } }
            Label("Loại mái"); Seg(listOf("metal_sheet" to "Mái tôn", "tile" to "Mái ngói", "flat" to "Mái bằng"), i.roofType) { v -> vm.update { copy(roofType = v) } }
            Label("Hướng đặt tấm"); Seg(listOf("portrait" to "Dọc", "landscape" to "Ngang"), i.orientation) { v -> vm.update { copy(orientation = v) } }
            Field("Số tấm tối đa mỗi hàng", i.modulesPerRow, number = true) { v -> vm.update { copy(modulesPerRow = v) } }
        }
        Section("Tấm pin") {
            Chips(vm.catalog.modules.values.map { it.id to it.label }, i.moduleId) { v -> vm.update { copy(moduleId = v) } }
        }
        Section("Vị trí & hướng mái") { SiteFields(vm) }
        Section("Dây dẫn & khí hậu") {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Field("Dây DC 1 chiều (m)", i.dcLengthM, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(dcLengthM = v) } }
                Field("Dây AC (m)", i.acLengthM, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(acLengthM = v) } }
            }
            Label("PSH, nhiệt độ thấp/cao nhất")
            Seg(listOf(true to "Tự động theo toạ độ", false to "Nhập tay"), i.climateAuto) { v -> vm.update { copy(climateAuto = v) } }
            if (i.climateAuto) Text("Lấy dữ liệu NASA POWER 20 năm tại toạ độ nhà (cần internet, lần sau dùng bộ nhớ đệm).", fontSize = 12.sp, color = Ui.Muted)
            else Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Field("Tmin (°C)", i.tminC, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(tminC = v) } }
                Field("Tmax (°C)", i.tmaxC, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(tmaxC = v) } }
                Field("PSH (h)", i.psh, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(psh = v) } }
            }
        }
        vm.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

/** Vĩ độ/kinh độ + nút vị trí + hướng & độ dốc mái (dùng chung cho màn bước 1 và chế độ nhanh). */
@Composable
fun SiteFields(vm: SolarViewModel) {
    val i = vm.input
    LocationSection(vm)
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Field("Hướng mặt mái PV (°) · ${i.azimuth?.let { azName(it) } ?: "tự động"}", i.azimuth?.toString() ?: "", number = true,
            placeholder = "tự động", modifier = Modifier.weight(1f)) { v -> vm.update { copy(azimuth = v.trim().toIntOrNull()?.coerceIn(0, 359)) } }
        Field("Độ dốc mái (°)", i.tiltDeg, number = true, placeholder = "tự tính", modifier = Modifier.weight(1f)) { v -> vm.update { copy(tiltDeg = v) } }
    }
    Text("0°=Bắc, 90°=Đông, 180°=Nam, 225°=Tây Nam. Để trống = tự chọn hướng về xích đạo.", fontSize = 11.sp, color = Ui.Muted)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ResultScreen(vm: SolarViewModel) {
    val bom = vm.pricedBom() ?: return
    val s = bom.summary
    val ctx = LocalContext.current
    Scaffold(topBar = {
        TopAppBar(title = { Text("Kết quả & BOM") }, navigationIcon = { TextButton(onClick = vm::back) { Text("‹ Sửa") } })
    }) { pad ->
        LazyColumn(Modifier.padding(pad).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("${s["dc_kwp"]} kWp – ${s["modules"]} × ${s["module"]}", fontWeight = FontWeight.Bold)
                        Text("Inverter: ${s["inverter"]} (DC/AC ${s["dc_ac_ratio"]})")
                        Text("${s["strings"]} string × ${s["modules_per_string"]} tấm, Voc lạnh ${s["string_voc_cold_v"]} V")
                        Text("Sản lượng ước tính ~${s["annual_yield_kwh"]} kWh/năm")
                    }
                }
            }
            item { ClimateCard(s) }
            vm.solar?.let { rep -> item { SunCard(rep) } }
            if (bom.warnings.isNotEmpty()) item {
                Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                    Column(Modifier.padding(12.dp)) { bom.warnings.forEach { Text("⚠ $it") } }
                }
            }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ExportFormat.entries.forEach { f ->
                        OutlinedButton(onClick = { shareBom(ctx, bom, vm.input.name, f) }) { Text("Xuất ${f.ext.uppercase()}") }
                    }
                }
            }
            itemsIndexed(bom.lines) { idx, l ->
                if (bom.lines.getOrNull(idx - 1)?.category != l.category) {
                    Text(l.category, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 8.dp))
                }
                BomRow(l, vm.prices[idx]) { p -> if (p == null) vm.prices.remove(idx) else vm.prices[idx] = p }
            }
            item {
                val t = bom.total
                Text(
                    if (t != null) "Tổng: ${"%,.2f".format(t)} ${bom.currency} (${bom.unpricedCount} dòng chưa có giá)"
                    else "Nhập đơn giá từng dòng để tính tổng.",
                    fontWeight = FontWeight.Bold, modifier = Modifier.padding(vertical = 12.dp),
                )
            }
        }
    }
}

@Composable
private fun BomRow(l: BomLine, userPrice: Double?, onPrice: (Double?) -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text(l.item, fontWeight = FontWeight.SemiBold)
            Text(l.description, style = MaterialTheme.typography.bodySmall)
            if (l.notes.isNotBlank()) Text(l.notes, style = MaterialTheme.typography.labelSmall)
            Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("SL: ${if (l.qty == Math.rint(l.qty)) l.qty.toLong() else l.qty} ${l.unit}", Modifier.weight(1f))
                var text by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(userPrice?.toString() ?: "") }
                OutlinedTextField(
                    value = text,
                    onValueChange = { v -> text = v; onPrice(v.replace(',', '.').toDoubleOrNull()) },
                    label = { Text("Đơn giá") }, singleLine = true,
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal),
                    modifier = Modifier.weight(1f),
                )
            }
            l.total?.let { Text("Thành tiền: ${"%,.2f".format(it)}", style = MaterialTheme.typography.labelMedium) }
        }
    }
}

