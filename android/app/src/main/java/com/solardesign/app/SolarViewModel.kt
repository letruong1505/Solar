package com.solardesign.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import android.app.Application
import androidx.lifecycle.AndroidViewModel
import solardesign.*

/** Dữ liệu nhập ở dạng chuỗi để TextField sửa tự do; chuyển sang Project khi bấm "Thiết kế". */
data class InputState(
    val name: String = "Dự án mới",
    val targetKwp: String = "10",
    val phases: Int = 1,
    val moduleId: String? = null,
    val roofType: String = "metal_sheet",
    val orientation: String = "portrait",
    val modulesPerRow: String = "10",
    val dcLengthM: String = "30",
    val acLengthM: String = "20",
    val climateAuto: Boolean = true, // true: PSH/Tmin/Tmax tự lấy theo toạ độ (NASA POWER)
    val tminC: String = "",
    val tmaxC: String = "",
    val psh: String = "",
    val lat: String = "10.78",
    val lon: String = "106.70",
    val azimuth: Int? = null, // null = tự động (hướng về xích đạo)
    val tiltDeg: String = "", // trống = tự tính góc tối ưu
)

class SolarViewModel(app: Application) : AndroidViewModel(app) {
    val catalog: Catalog = app.assets.open("catalog.json").bufferedReader(Charsets.UTF_8).use { Catalog.parse(it.readText()) }

    var input by androidx.compose.runtime.mutableStateOf(InputState(moduleId = catalog.modules.keys.firstOrNull()))
    var result by androidx.compose.runtime.mutableStateOf<BomResult?>(null)
        private set
    var error by androidx.compose.runtime.mutableStateOf<String?>(null)
        private set

    /** Đơn giá người dùng nhập theo chỉ số dòng BOM. */
    val prices = androidx.compose.runtime.mutableStateMapOf<Int, Double>()

    var solar by androidx.compose.runtime.mutableStateOf<Solar.Report?>(null)
        private set
    var locationMessage by androidx.compose.runtime.mutableStateOf<String?>(null)

    fun update(block: InputState.() -> InputState) { input = input.block() }

    var loading by androidx.compose.runtime.mutableStateOf(false)
        private set

    private fun buildProject(i: InputState): Project {
        fun d(s: String, field: String) = s.replace(',', '.').toDoubleOrNull() ?: error("Giá trị '$field' không hợp lệ")
        val hasLat = i.lat.isNotBlank()
        val hasLon = i.lon.isNotBlank()
        require(hasLat == hasLon) { "Nhập đủ cả vĩ độ và kinh độ (hoặc để trống cả hai)" }
        require(!i.climateAuto || hasLat) { "Cần vĩ độ/kinh độ để tự lấy khí hậu – hoặc tắt \"Tự động\" và nhập tay PSH, Tmin, Tmax" }
        return Project(
            name = i.name,
            site = Site(
                // null = sẽ được điền theo toạ độ ở bước resolveSite
                tminC = if (i.climateAuto) null else d(i.tminC, "Tmin"),
                tmaxC = if (i.climateAuto) null else d(i.tmaxC, "Tmax"),
                psh = if (i.climateAuto) null else d(i.psh, "PSH"),
                lat = if (hasLat) d(i.lat, "Vĩ độ") else null, lon = if (hasLon) d(i.lon, "Kinh độ") else null),
            array = ArrayPlane(
                tiltDeg = if (i.tiltDeg.isBlank()) null else d(i.tiltDeg, "Góc nghiêng"),
                azimuthDeg = i.azimuth?.toDouble()),
            system = SystemSpec(targetKwp = d(i.targetKwp, "Công suất").also { require(it > 0) { "Công suất phải > 0" } },
                phases = i.phases, moduleId = i.moduleId),
            layout = Layout(roofType = i.roofType, orientation = i.orientation,
                modulesPerRow = i.modulesPerRow.toIntOrNull() ?: error("Số tấm/hàng không hợp lệ")),
            cabling = Cabling(dcLengthM = d(i.dcLengthM, "Dây DC"), acLengthM = d(i.acLengthM, "Dây AC")),
        )
    }

    /** Tra khí hậu theo toạ độ cần mạng nên chạy ở luồng nền; kết quả được đẩy về luồng chính. */
    fun design() {
        if (loading) return
        error = null
        val project = try { buildProject(input) } catch (e: RuntimeException) { error = e.message; return }
        loading = true
        val cacheDir = getApplication<Application>().cacheDir
        val main = android.os.Handler(android.os.Looper.getMainLooper())
        kotlin.concurrent.thread(name = "solar-design") {
            try {
                val p = project.copy(site = ClimateService.resolveSite(project.site, cacheDir = cacheDir))
                val bom = buildBom(autoDesign(p, catalog), p, catalog)
                val rep = Solar.analyze(p.site, p.array)
                main.post { prices.clear(); solar = rep; result = bom; loading = false }
            } catch (e: ClimateException) {
                main.post { error = "${e.message}\nBạn có thể tắt \"Tự động\" và nhập tay PSH, Tmin, Tmax."; loading = false }
            } catch (e: RuntimeException) { // DesignException là Exception thường → bắt riêng bên dưới
                main.post { error = e.message ?: e.toString(); loading = false }
            } catch (e: DesignException) {
                main.post { error = e.message; loading = false }
            }
        }
    }

    fun back() { result = null }

    /** BOM với đơn giá do người dùng nhập (ưu tiên hơn giá trong catalog). */
    fun pricedBom(): BomResult? = result?.let { r ->
        BomResult(
            r.lines.mapIndexed { idx, l -> prices[idx]?.let { l.copy(unitPrice = it) } ?: l },
            r.summary, r.assumptions, r.warnings, r.currency,
        )
    }
}
