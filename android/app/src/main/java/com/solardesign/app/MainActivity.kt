package com.solardesign.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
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
import solardesign.BomLine

class MainActivity : ComponentActivity() {
    private val vm: SolarViewModel by viewModels()
    private val claude: ClaudeViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(Modifier.fillMaxSize()) {
                    if (claude.screen != null) {
                        BackHandler { if (claude.screen == ClaudeScreen.ATTACH) claude.close() else claude.backToAttach() }
                        ClaudeHost(claude)
                    } else if (vm.result == null) InputScreen(vm, onClaude = { claude.begin(vm.input) }) else {
                        BackHandler { vm.back() }
                        ResultScreen(vm)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun InputScreen(vm: SolarViewModel, onClaude: () -> Unit) {
    val i = vm.input
    Scaffold(topBar = { TopAppBar(title = { Text("SolarDesign – Thiết kế PV on-grid") }) }) { pad ->
        Column(
            Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Field("Tên dự án", i.name) { v -> vm.update { copy(name = v) } }
            Field("Công suất mục tiêu (kWp)", i.targetKwp, number = true) { v -> vm.update { copy(targetKwp = v) } }

            Label("Số pha")
            Chips(listOf(1 to "1 pha", 3 to "3 pha"), i.phases) { v -> vm.update { copy(phases = v) } }

            Label("Tấm pin")
            Chips(vm.catalog.modules.values.map { it.id to it.label }, i.moduleId) { v -> vm.update { copy(moduleId = v) } }

            Label("Loại mái")
            Chips(listOf("metal_sheet" to "Mái tôn", "tile" to "Mái ngói", "flat" to "Mái bằng"), i.roofType) { v -> vm.update { copy(roofType = v) } }

            Label("Hướng đặt tấm")
            Chips(listOf("portrait" to "Dọc", "landscape" to "Ngang"), i.orientation) { v -> vm.update { copy(orientation = v) } }

            Label("Vị trí nhà & hướng mái")
            LocationSection(vm)
            Label("Hướng mặt pin (hướng dốc mái)")
            Chips(listOf<Pair<Int?, String>>(null to "Tự động", 0 to "Bắc", 45 to "Đ.Bắc", 90 to "Đông", 135 to "Đ.Nam",
                180 to "Nam", 225 to "T.Nam", 270 to "Tây", 315 to "T.Bắc"), i.azimuth) { v -> vm.update { copy(azimuth = v) } }
            Field("Góc nghiêng / độ dốc mái (°) – trống = tự tính", i.tiltDeg, number = true) { v -> vm.update { copy(tiltDeg = v) } }

            Field("Số tấm tối đa mỗi hàng", i.modulesPerRow, number = true) { v -> vm.update { copy(modulesPerRow = v) } }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Field("Dây DC 1 chiều (m)", i.dcLengthM, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(dcLengthM = v) } }
                Field("Dây AC (m)", i.acLengthM, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(acLengthM = v) } }
            }
            Label("Khí hậu (PSH, nhiệt độ thấp/cao nhất)")
            Chips(listOf(true to "Tự động theo toạ độ", false to "Nhập tay"), i.climateAuto) { v -> vm.update { copy(climateAuto = v) } }
            if (i.climateAuto) {
                Text("Lấy dữ liệu NASA POWER 20 năm tại toạ độ nhà (cần internet, lần sau dùng bộ nhớ đệm).",
                    style = MaterialTheme.typography.labelSmall)
            } else {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Field("Tmin (°C)", i.tminC, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(tminC = v) } }
                    Field("Tmax (°C)", i.tmaxC, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(tmaxC = v) } }
                    Field("PSH (h)", i.psh, number = true, modifier = Modifier.weight(1f)) { v -> vm.update { copy(psh = v) } }
                }
            }
            vm.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            Button(onClick = onClaude, modifier = Modifier.fillMaxWidth()) { Text("✨ Claude phân tích bản vẽ & đề xuất phương án") }
            OutlinedButton(onClick = vm::design, enabled = !vm.loading, modifier = Modifier.fillMaxWidth()) {
                if (vm.loading) {
                    CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.width(8.dp))
                    Text("Đang lấy dữ liệu khí hậu…")
                } else Text("Thiết kế & tạo BOM")
            }
        }
    }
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

@Composable fun Label(t: String) = Text(t, style = MaterialTheme.typography.labelLarge)

@Composable
fun Field(label: String, value: String, modifier: Modifier = Modifier.fillMaxWidth(), number: Boolean = false, onChange: (String) -> Unit) =
    OutlinedTextField(
        value = value, onValueChange = onChange, label = { Text(label) }, singleLine = true, modifier = modifier,
        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(
            keyboardType = if (number) androidx.compose.ui.text.input.KeyboardType.Decimal else androidx.compose.ui.text.input.KeyboardType.Text),
    )

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun <T> Chips(options: List<Pair<T, String>>, selected: T?, onSelect: (T) -> Unit) =
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { (v, text) -> FilterChip(selected = v == selected, onClick = { onSelect(v) }, label = { Text(text) }) }
    }
