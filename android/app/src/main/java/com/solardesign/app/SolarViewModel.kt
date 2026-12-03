package com.solardesign.app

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
    val tminC: String = "18",
    val tmaxC: String = "37",
    val psh: String = "4.5",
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

    fun design() {
        error = null
        try {
            val i = input
            fun d(s: String, field: String) = s.replace(',', '.').toDoubleOrNull() ?: error("Giá trị '$field' không hợp lệ")
            val hasLat = i.lat.isNotBlank()
            val hasLon = i.lon.isNotBlank()
            require(hasLat == hasLon) { "Nhập đủ cả vĩ độ và kinh độ (hoặc để trống cả hai)" }
            val project = Project(
                name = i.name,
                site = Site(tminC = d(i.tminC, "Tmin"), tmaxC = d(i.tmaxC, "Tmax"), psh = d(i.psh, "PSH"),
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
            prices.clear()
            val bom = buildBom(autoDesign(project, catalog), project, catalog)
            solar = Solar.analyze(project.site, project.array)
            result = bom
        } catch (e: DesignException) {
            error = e.message
        } catch (e: IllegalStateException) {
            error = e.message
        } catch (e: IllegalArgumentException) {
            error = e.message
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
