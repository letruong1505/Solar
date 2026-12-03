package solardesign

import kotlin.math.ceil
import kotlin.math.sqrt

const val RAIL_LEN_M = 4.2
const val MODULE_GAP_M = 0.02
const val RAIL_OVERHANG_M = 0.10
val DEFAULT_SPAN_M = mapOf("tile" to 1.2, "metal_sheet" to 1.0, "flat" to 1.5)

class BomResult(
    val lines: List<BomLine>,
    val summary: Map<String, Any>,
    val assumptions: List<String>,
    val warnings: List<String>,
    val currency: String,
) {
    val total: Double?
        get() = lines.mapNotNull { it.total }.takeIf { it.isNotEmpty() }?.sum()?.let { Math.round(it * 100) / 100.0 }
    val unpricedCount get() = lines.count { it.unitPrice == null }
}

fun buildBom(d: Design, project: Project, cat: Catalog): BomResult {
    val lines = mutableListOf<BomLine>()
    val assumptions = mutableListOf<String>()
    val m = d.module
    val inv = d.inverter
    val cab = project.cabling

    fun add(category: String, key: String, item: String, desc: String, qty: Number, unit: String,
            price: Double? = null, notes: String = "") {
        val ov = cat.bos[key]
        lines += BomLine(category, ov?.item ?: item, ov?.description ?: desc, qty.toDouble(), ov?.unit ?: unit,
            ov?.price ?: price, ov?.notes ?: notes)
    }

    // --- Thiết bị chính ---
    val c1 = "1. Thiết bị chính"
    add(c1, "module:${m.id}", "Tấm pin PV", m.label, d.nModules, "tấm", m.price, "${d.nStrings} string × ${d.modulesPerString} tấm")
    add(c1, "inverter:${inv.id}", "Inverter hoà lưới", inv.label, d.nInverters, "bộ", inv.price, "${inv.phases} pha, ${inv.mpptCount} MPPT")

    // --- Cáp DC ---
    val c2 = "2. Cáp & đầu nối DC"
    val dcDrop = { size: Int -> 100 * 2 * cab.dcLengthM * m.imp * RHO_CU_70C / (size * d.stringVmpStc) }
    val (dcSize, dcPct) = pickCable(DC_AMPACITY, 1.25 * m.isc, dcDrop, cab.maxDcDropPct)
    if (dcPct > cab.maxDcDropPct) d.warnings += "Sụt áp DC ${f(dcPct, 2)}% > ${g(cab.maxDcDropPct)}% ngay cả với ${dcSize}mm²."
    val dcLen = d.nStrings * cab.dcLengthM
    add(c2, "dc_cable_red_$dcSize", "Cáp DC solar (đỏ, +)", "PV1-F 1×${dcSize}mm² 1.5kV DC, chống UV", dcLen, "m", notes = "sụt áp ~${f(dcPct, 2)}%")
    add(c2, "dc_cable_black_$dcSize", "Cáp DC solar (đen, −)", "PV1-F 1×${dcSize}mm² 1.5kV DC, chống UV", dcLen, "m")
    add(c2, "mc4", "Đầu nối MC4 (cặp đực/cái)", "MC4 tương thích cáp ${dcSize}mm², 1500V DC", 2 * d.nStrings, "cặp",
        notes = "2 cặp/string: đầu mảng + đầu inverter")
    add(c2, "mc4_tool", "Dụng cụ bấm MC4", "Kìm bấm + cờ lê MC4", 1, "bộ")

    // --- Bảo vệ DC ---
    val c3 = "3. Bảo vệ DC"
    val ucpv = nextRating(1.2 * d.stringVocCold, SPD_UCPV)
    val nMpptUsed = d.stringsPerMppt.flatten().count { it > 0 }
    add(c3, "dc_spd", "Chống sét lan truyền DC (SPD Type II)", "SPD DC Type II, Ucpv ≥ ${ucpv}V, 2P", nMpptUsed, "bộ", notes = "1 bộ / MPPT đang dùng")
    if (!inv.hasDcSwitch) {
        add(c3, "dc_isolator", "Cầu dao cách ly DC",
            "DC isolator ≥ ${ucpv}V, ≥ ${nextRating(1.25 * m.isc * 2, BREAKER_RATINGS)}A", nMpptUsed, "bộ",
            notes = "Inverter không có công tắc DC tích hợp")
    }
    if (d.stringsPerMppt.flatten().max() >= 3) {
        val fuse = nextRating(1.5 * m.isc, FUSE_RATINGS)
        add(c3, "dc_fuse_$fuse", "Cầu chì string DC (gPV)", "Cầu chì gPV 10×38 ${fuse}A ≥ ${ucpv}V DC kèm đế", 2 * d.nStrings, "cái",
            notes = "≥3 string song song/MPPT: cần bảo vệ dòng ngược (kiểm tra series-fuse của tấm pin)")
    } else {
        assumptions += "Không cần cầu chì string vì ≤2 string song song trên mỗi MPPT."
    }

    // --- AC ---
    val c4 = "4. AC & bảo vệ AC"
    val iAc = inv.acCurrentA
    val cores = if (inv.phases == 3) 5 else 3
    val k = if (inv.phases == 3) sqrt(3.0) else 2.0
    val acDrop = { s: Int -> 100 * k * cab.acLengthM * iAc * RHO_CU_70C / (s * inv.acVoltageV) }
    val (acSize, acPct) = pickCable(AC_AMPACITY, 1.25 * iAc, acDrop, cab.maxAcDropPct)
    if (acPct > cab.maxAcDropPct) d.warnings += "Sụt áp AC ${f(acPct, 2)}% > ${g(cab.maxAcDropPct)}% ngay cả với ${acSize}mm²."
    add(c4, "ac_cable_${cores}x$acSize", "Cáp AC", "Cu/XLPE/PVC ${cores}C×${acSize}mm²", d.nInverters * cab.acLengthM, "m",
        notes = "I = ${f(iAc, 1)}A/inverter, sụt áp ~${f(acPct, 2)}%")
    val brk = nextRating(1.25 * iAc, BREAKER_RATINGS)
    val poles = if (inv.phases == 3) "4P" else "2P"
    add(c4, "ac_breaker_${poles}_$brk", "MCB/MCCB AC cho inverter", "$poles ${brk}A, đường cong C", d.nInverters, "cái")
    if (d.nInverters > 1) {
        val totalI = d.nInverters * iAc
        val main = nextRating(1.25 * totalI, BREAKER_RATINGS)
        add(c4, "ac_main_${poles}_$main", "MCCB tổng AC", "$poles ${main}A", 1, "cái", notes = "Tổng dòng AC ${f(totalI, 1)}A")
    }
    if (project.system.includeRcd) {
        add(c4, "rcd", "Chống dòng rò (RCD)",
            "RCD $poles ${maxOf(brk, 25)}A 30mA — Type A (Type B nếu nhà sản xuất inverter yêu cầu)", d.nInverters, "cái")
    }
    add(c4, "ac_spd", "Chống sét lan truyền AC (SPD Type II)", "SPD AC Type II $poles, Uc ≥ 275/440V", 1, "bộ")
    add(c4, "ac_db", "Tủ điện AC", "Vỏ tủ IP65 kèm thanh cái/ray DIN", 1, "cái")

    mounting({ c, k, i, ds, q, u, p, n -> add(c, k, i, ds, q, u, p, n) }, d, project, assumptions)

    // --- Nối đất & phụ kiện ---
    val c6 = "6. Nối đất & phụ kiện"
    add(c6, "earth_cable", "Cáp nối đất", "Cu 1×16mm² vàng-xanh", cab.earthLengthM, "m")
    add(c6, "earth_rod", "Cọc tiếp địa", "Cọc thép mạ đồng Φ16 L=2.4m kèm kẹp", 1, "bộ",
        notes = "Đo điện trở nối đất & kiểm tra theo quy chuẩn địa phương")
    add(c6, "conduit", "Ống luồn/máng cáp", "Ống HDPE/PVC chống UV hoặc máng cáp", ceil(cab.dcLengthM + cab.acLengthM), "m")
    add(c6, "ties", "Phụ kiện đi dây", "Dây rút chống UV, ống co nhiệt, đầu cos", 1, "lô")
    add(c6, "labels", "Nhãn cảnh báo", "Nhãn cảnh báo DC/AC, sơ đồ một sợi", 1, "bộ")

    assumptions += listOf(
        "Nhiệt độ pin = Tmôi trường + ${g(CELL_TEMP_RISE_C)}°C; Voc/Vmp hiệu chỉnh bằng hệ số nhiệt Voc.",
        "Sụt áp tính cho đồng ở 70°C; dòng cho phép của cáp là giá trị tham khảo, cần đối chiếu TCVN/IEC 60364-5-52 & IEC 62548.",
        "Dòng cáp ≥ 1.25×Isc (DC); ≥ 1.25×In inverter (AC).",
        "Số lượng giá đỡ tính theo hình học đơn giản (hàng đều, 2 thanh ray/hàng), chưa xét tải gió/kết cấu mái.",
    )
    val rep = Solar.analyze(project.site, project.array)
    val factor = rep?.factor ?: 1.0
    val warnings = d.warnings.toMutableList()
    val solarSummary = linkedMapOf<String, Any>()
    if (rep != null) {
        warnings += rep.warnings
        fun r(x: Double, digits: Int): Double { val p = Math.pow(10.0, digits.toDouble()); return Math.round(x * p) / p }
        solarSummary["lat"] = rep.lat
        solarSummary["lon"] = rep.lon
        solarSummary["utc_offset"] = rep.tz
        solarSummary["tilt_deg"] = r(rep.tilt, 1)
        solarSummary["azimuth_deg"] = r(rep.azimuth, 1)
        solarSummary["orientation_factor"] = r(rep.factor, 4)
        solarSummary["optimal_tilt_deg"] = rep.optimalTilt
        solarSummary["orientation_loss_pct"] = rep.lossVsOptimalPct
        solarSummary["sun_noon_elev_summer_deg"] = r(rep.summer.noonElevation, 1)
        solarSummary["sun_noon_elev_winter_deg"] = r(rep.winter.noonElevation, 1)
        solarSummary["sun_noon_elev_equinox_deg"] = r(rep.equinox.noonElevation, 1)
        solarSummary["day_length_summer_h"] = r(rep.summer.dayLengthH, 2)
        solarSummary["day_length_winter_h"] = r(rep.winter.dayLengthH, 2)
        val lay = project.layout
        val nRows = (d.nModules + lay.modulesPerRow - 1) / lay.modulesPerRow
        if (lay.roofType == "flat" && rep.tilt > 0 && nRows > 1) {
            val slope = (if (lay.orientation == "portrait") m.lengthMm else m.widthMm) / 1000
            val pitch = Solar.rowPitch(rep.lat, rep.tilt, rep.azimuth, slope)
            solarSummary["row_pitch_m"] = r(pitch, 2)
            assumptions += "Mái bằng: khoảng cách giữa các hàng ${f(pitch, 2)}m (mép trước → mép trước) để không che bóng " +
                "từ 9h tới 15h giờ mặt trời ngày đông chí."
        }
        assumptions += "Sản lượng = kWp × PSH(mặt ngang) × 365 × PR × hệ số hướng/góc nghiêng ${f(rep.factor, 3)} " +
            "(tilt ${f(rep.tilt, 0)}°, hướng ${f(rep.azimuth, 0)}°; mô hình bầu trời quang, chỉ có giá trị so sánh tương đối)."
        if (project.layout.roofType != "flat") assumptions += "Mái dốc: góc nghiêng & hướng pin lấy theo độ dốc và hướng mái."
    }
    val site = project.site
    val pr = project.system.performanceRatio
    val monthlyKwh = site.pshMonthly?.takeIf { it.isNotEmpty() }?.let { psh ->
        psh.mapIndexed { i, p -> Math.rint(d.kwp * p * Solar.MONTH_LEN[i] * pr * factor).toLong() }
    }
    val annualKwh = monthlyKwh?.sum() ?: Math.rint(d.annualKwh(site, pr, factor)).toLong()
    if (site.climateNote.isNotEmpty()) assumptions += "Khí hậu theo toạ độ: ${site.climateNote}."
    val summary = linkedMapOf<String, Any>(
        "project" to project.name,
        "module" to m.label,
        "modules" to d.nModules,
        "inverter" to "${d.nInverters} × ${inv.label}",
        "dc_kwp" to Math.round(d.kwp * 100) / 100.0,
        "ac_kw" to Math.round(d.acKw * 100) / 100.0,
        "dc_ac_ratio" to Math.round(d.dcAcRatio * 100) / 100.0,
        "modules_per_string" to d.modulesPerString,
        "strings" to d.nStrings,
        "string_voc_cold_v" to Math.round(d.stringVocCold * 10) / 10.0,
        "string_vmp_stc_v" to Math.round(d.stringVmpStc * 10) / 10.0,
        "string_range_modules" to "${d.limits.nMin}–${d.limits.nMax}",
        "dc_cable_mm2" to dcSize,
        "ac_cable_mm2" to acSize,
        "annual_yield_kwh" to annualKwh,
        "psh_kwh_m2_day" to pyRound(site.psh!!, 3),
        "tmin_c" to site.tminC!!,
        "tmax_c" to site.tmaxC!!,
        "mppt_allocation" to d.stringsPerMppt,
        "module_area_m2" to Math.round(d.nModules * m.lengthMm * m.widthMm / 1e6 * 10) / 10.0,
    )
    if (monthlyKwh != null) {
        summary["psh_monthly"] = site.pshMonthly!!
        summary["monthly_kwh"] = monthlyKwh
    }
    summary.putAll(solarSummary)
    return BomResult(lines, summary, assumptions, warnings, cat.currency)
}

private typealias AddFn = (String, String, String, String, Number, String, Double?, String) -> Unit

private fun mounting(add: AddFn, d: Design, project: Project, assumptions: MutableList<String>) {
    val lay = project.layout
    val m = d.module
    require(lay.roofType in DEFAULT_SPAN_M) { "roof_type phải thuộc ${DEFAULT_SPAN_M.keys}" }
    require(lay.orientation == "portrait" || lay.orientation == "landscape") { "orientation phải là 'portrait' hoặc 'landscape'" }
    require(lay.modulesPerRow >= 1) { "modules_per_row phải ≥ 1" }
    val along = (if (lay.orientation == "portrait") m.widthMm else m.lengthMm) / 1000
    val span = lay.footSpacingM ?: DEFAULT_SPAN_M.getValue(lay.roofType)
    val full = d.nModules / lay.modulesPerRow
    val rest = d.nModules % lay.modulesPerRow
    val rows = List(full) { lay.modulesPerRow } + (if (rest > 0) listOf(rest) else emptyList())

    var railTotal = 0.0
    var splices = 0
    var feet = 0
    var mids = 0
    var ends = 0
    for (n in rows) {
        val run = n * along + (n - 1) * MODULE_GAP_M + 2 * RAIL_OVERHANG_M
        railTotal += 2 * run
        splices += 2 * (ceil(run / RAIL_LEN_M).toInt() - 1)
        feet += 2 * (ceil(run / span).toInt() + 1)
        mids += 2 * (n - 1)
        ends += 4
    }
    val rails = ceil(railTotal * 1.05 / RAIL_LEN_M).toInt()
    val c5 = "5. Giá đỡ"
    val (attachItem, attachDesc) = when (lay.roofType) {
        "tile" -> "Móc mái ngói" to "Móc mái ngói inox/nhôm điều chỉnh độ cao"
        "metal_sheet" -> "Chân L / kẹp tôn" to "Chân L nhôm + vít tự khoan có gioăng EPDM"
        else -> "Khung tam giác + đối trọng" to "Khung tam giác tăng góc + khối bê tông đối trọng"
    }
    fun a(key: String, item: String, desc: String, qty: Int, unit: String, notes: String = "", cat: String = c5) =
        add(cat, key, item, desc, qty.toDouble(), unit, null, notes)
    a("rail", "Thanh ray nhôm", "Ray nhôm ${RAIL_LEN_M}m", rails, "thanh", "${rows.size} hàng, tổng ~${f(railTotal, 0)}m (+5% hao hụt)")
    a("rail_splice", "Nối ray", "Bộ nối ray kèm bulong", splices, "bộ")
    a("attach_${lay.roofType}", attachItem, attachDesc, feet, "bộ", "khoảng cách ≤ ${span}m")
    a("mid_clamp", "Kẹp giữa", "Kẹp giữa tấm pin (khung ~30–35mm)", mids, "bộ")
    a("end_clamp", "Kẹp biên", "Kẹp biên tấm pin (khung ~30–35mm)", ends, "bộ")
    a("bond_lug", "Lug nối đất khung/ray", "1 cái/hàng", rows.size, "cái", cat = "6. Nối đất & phụ kiện")
    assumptions += "Bố trí ${lay.orientation}, tối đa ${lay.modulesPerRow} tấm/hàng, khe giữa các tấm ${g(MODULE_GAP_M * 1000)}mm."
}
