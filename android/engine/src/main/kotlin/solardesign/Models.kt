package solardesign

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class PVModule(
    val id: String,
    val brand: String,
    val model: String,
    @SerialName("pmax_w") val pmaxW: Double,
    val voc: Double,
    val isc: Double,
    val vmp: Double,
    val imp: Double,
    @SerialName("temp_coeff_voc") val tempCoeffVoc: Double, // %/°C (âm)
    @SerialName("length_mm") val lengthMm: Double,
    @SerialName("width_mm") val widthMm: Double,
    @SerialName("weight_kg") val weightKg: Double = 0.0,
    val price: Double? = null,
) {
    val label get() = "$brand $model ${g(pmaxW)}Wp"
}

@Serializable
data class Inverter(
    val id: String,
    val brand: String,
    val model: String,
    val phases: Int,
    @SerialName("pac_kw") val pacKw: Double,
    @SerialName("max_dc_v") val maxDcV: Double,
    @SerialName("mppt_min_v") val mpptMinV: Double,
    @SerialName("mppt_max_v") val mpptMaxV: Double,
    @SerialName("mppt_count") val mpptCount: Int,
    @SerialName("strings_per_mppt") val stringsPerMppt: Int,
    @SerialName("max_isc_per_mppt_a") val maxIscPerMpptA: Double,
    @SerialName("ac_voltage_v") val acVoltageV: Double = 230.0,
    @SerialName("has_dc_switch") val hasDcSwitch: Boolean = true,
    val price: Double? = null,
    val hybrid: Boolean = false,
) {
    val label get() = "$brand $model ${g(pacKw)}kW"
    val maxStrings get() = mpptCount * stringsPerMppt
    val acCurrentA: Double
        get() = if (phases == 3) pacKw * 1000 / (Math.sqrt(3.0) * acVoltageV) else pacKw * 1000 / acVoltageV
}

@Serializable
data class Site(
    // null = tự lấy theo toạ độ (NASA POWER); nhập tay thì giá trị nhập tay được ưu tiên.
    @SerialName("tmin_c") val tminC: Double? = null,
    @SerialName("tmax_c") val tmaxC: Double? = null,
    val psh: Double? = null, // giờ nắng đỉnh trên mặt phẳng NGANG
    val name: String = "",
    @SerialName("psh_monthly") val pshMonthly: List<Double>? = null,
    @SerialName("climate_note") val climateNote: String = "",
    val lat: Double? = null, // vĩ độ (Bắc dương). null → không hiệu chỉnh hướng/góc nghiêng
    val lon: Double? = null, // kinh độ (Đông dương)
    val tz: Double? = null, // múi giờ UTC+; null → làm tròn lon/15
)

/** Mặt phẳng dàn pin. Mái dốc: độ dốc & hướng mái. Mái bằng: tự chọn. null → tối ưu theo vĩ độ / hướng xích đạo. */
@Serializable
data class ArrayPlane(
    @SerialName("tilt_deg") val tiltDeg: Double? = null,
    @SerialName("azimuth_deg") val azimuthDeg: Double? = null, // 0=B, 90=Đ, 180=N, 270=T
)

@Serializable
data class Layout(
    @SerialName("roof_type") val roofType: String = "metal_sheet", // tile | metal_sheet | flat
    val orientation: String = "portrait", // portrait | landscape
    @SerialName("modules_per_row") val modulesPerRow: Int = 10,
    @SerialName("foot_spacing_m") val footSpacingM: Double? = null,
)

@Serializable
data class Cabling(
    @SerialName("dc_length_m") val dcLengthM: Double = 30.0,
    @SerialName("ac_length_m") val acLengthM: Double = 20.0,
    @SerialName("earth_length_m") val earthLengthM: Double = 20.0,
    @SerialName("max_dc_drop_pct") val maxDcDropPct: Double = 1.0,
    @SerialName("max_ac_drop_pct") val maxAcDropPct: Double = 2.0,
)

@Serializable
data class SystemSpec(
    @SerialName("target_kwp") val targetKwp: Double,
    val phases: Int = 1,
    @SerialName("module_id") val moduleId: String? = null,
    @SerialName("inverter_id") val inverterId: String? = null,
    @SerialName("max_dc_ac_ratio") val maxDcAcRatio: Double = 1.3,
    @SerialName("performance_ratio") val performanceRatio: Double = 0.8,
    @SerialName("include_rcd") val includeRcd: Boolean = true,
    @SerialName("storage_kwh") val storageKwh: Double = 0.0,
    @SerialName("battery_id") val batteryId: String? = null,
    @SerialName("zero_export") val zeroExport: Boolean = false,
)

@Serializable
data class Project(
    val name: String = "Solar project",
    val site: Site = Site(),
    val system: SystemSpec,
    val layout: Layout = Layout(),
    val array: ArrayPlane = ArrayPlane(),
    val cabling: Cabling = Cabling(),
)

data class BomLine(
    val category: String,
    val item: String,
    val description: String,
    val qty: Double,
    val unit: String,
    val unitPrice: Double? = null,
    val notes: String = "",
) {
    val total: Double? get() = unitPrice?.let { Math.round(qty * it * 100) / 100.0 }
}

/** Giống định dạng `:g` của Python cho số nguyên/đơn giản: 550.0 → "550", 4.2 → "4.2". */
internal fun g(x: Double): String = if (x == Math.rint(x) && Math.abs(x) < 1e15) x.toLong().toString() else x.toString()

/** Giống f"{x:.{digits}f}" của Python: làm tròn half-even trên giá trị nhị phân chính xác (41.55 → "41.5"). */
internal fun f(x: Double, digits: Int): String =
    java.math.BigDecimal(x).setScale(digits, java.math.RoundingMode.HALF_EVEN).toPlainString()
