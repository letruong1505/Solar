package solardesign

import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.min

const val CELL_TEMP_RISE_C = 30.0
const val RHO_CU_70C = 0.0214

val DC_AMPACITY = listOf(4 to 30.0, 6 to 39.0, 10 to 53.0, 16 to 70.0, 25 to 93.0, 35 to 117.0)
val AC_AMPACITY = listOf(
    4 to 30.0, 6 to 38.0, 10 to 52.0, 16 to 69.0, 25 to 90.0, 35 to 111.0,
    50 to 133.0, 70 to 168.0, 95 to 201.0, 120 to 232.0,
)
val BREAKER_RATINGS = listOf(6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400)
val FUSE_RATINGS = listOf(10, 12, 15, 16, 20, 25, 30, 32)
val SPD_UCPV = listOf(600, 800, 1000, 1200, 1500)

class DesignException(message: String) : Exception(message)

data class StringLimits(val nMin: Int, val nMax: Int, val vocCold: Double, val vmpCold: Double, val vmpHot: Double)

class Design(
    val module: PVModule,
    val inverter: Inverter,
    val limits: StringLimits,
    val modulesPerString: Int,
    val nStrings: Int,
    val nInverters: Int,
    val stringsPerMppt: List<List<Int>>, // [inverter][mppt]
    val warnings: MutableList<String> = mutableListOf(),
) {
    val nModules get() = modulesPerString * nStrings
    val kwp get() = nModules * module.pmaxW / 1000
    val acKw get() = nInverters * inverter.pacKw
    val dcAcRatio get() = kwp / acKw
    val stringVocCold get() = modulesPerString * limits.vocCold
    val stringVmpStc get() = modulesPerString * module.vmp
    fun annualKwh(site: Site, pr: Double, orientationFactor: Double = 1.0) = kwp * site.psh!! * 365 * pr * orientationFactor
}

fun stringLimits(m: PVModule, inv: Inverter, site: Site): StringLimits {
    val kv = m.tempCoeffVoc / 100
    val tmin = site.tminC ?: throw DesignException("Thiếu tmin_c")
    val tmax = site.tmaxC ?: throw DesignException("Thiếu tmax_c")
    val vocCold = m.voc * (1 + kv * (tmin - 25))
    val vmpCold = m.vmp * (1 + kv * (tmin - 25))
    val vmpHot = m.vmp * (1 + kv * (tmax + CELL_TEMP_RISE_C - 25))
    val nMax = min(floor(inv.maxDcV / vocCold).toInt(), floor(inv.mpptMaxV / vmpCold).toInt())
    val nMin = ceil(inv.mpptMinV / vmpHot).toInt()
    return StringLimits(nMin, nMax, vocCold, vmpCold, vmpHot)
}

private fun spread(total: Int, parts: Int): List<Int> {
    val base = total / parts
    val extra = total % parts
    return List(parts) { base + if (it < extra) 1 else 0 }
}

private fun requireClimate(site: Site) {
    val missing = listOfNotNull("tmin_c".takeIf { site.tminC == null }, "tmax_c".takeIf { site.tmaxC == null }, "psh".takeIf { site.psh == null })
    if (missing.isNotEmpty()) throw DesignException("Thiếu ${missing.joinToString(", ")}: nhập tay hoặc dùng ClimateService.resolveSite() để lấy theo toạ độ.")
}

fun designFor(module: PVModule, inv: Inverter, project: Project): Design {
    requireClimate(project.site)
    val sp = project.system
    if (inv.phases != sp.phases) throw DesignException("${inv.id}: số pha (${inv.phases}) khác yêu cầu (${sp.phases})")
    val lim = stringLimits(module, inv, project.site)
    if (lim.nMin > lim.nMax) {
        throw DesignException("${module.id} + ${inv.id}: không có số tấm/string hợp lệ (min ${lim.nMin} > max ${lim.nMax})")
    }
    val target = maxOf(1, ceil(sp.targetKwp * 1000 / module.pmaxW).toInt())
    val mid = (inv.mpptMinV + inv.mpptMaxV) / 2

    var bestN = 0
    var bestS = 0
    var key1 = Int.MAX_VALUE
    var key2 = Double.MAX_VALUE
    for (n in lim.nMin..lim.nMax) {
        // Math.rint = làm tròn half-even, giống round() của Python
        val s = maxOf(1, Math.rint(target.toDouble() / n).toInt())
        val k1 = abs(s * n - target)
        val k2 = abs(n * module.vmp - mid)
        if (k1 < key1 || (k1 == key1 && k2 < key2)) {
            bestN = n; bestS = s; key1 = k1; key2 = k2
        }
    }
    val kwp = bestN * bestS * module.pmaxW / 1000
    var nInv = maxOf(
        ceil(bestS.toDouble() / inv.maxStrings).toInt(),
        ceil(kwp / (inv.pacKw * sp.maxDcAcRatio)).toInt(),
    )
    nInv = min(nInv, bestS)
    val perInv = spread(bestS, nInv)
    val perMppt = perInv.map { spread(it, inv.mpptCount) }
    val d = Design(module, inv, lim, bestN, bestS, nInv, perMppt)
    validate(d, project)
    return d
}

private fun validate(d: Design, project: Project) {
    val inv = d.inverter
    val m = d.module
    val w = d.warnings
    d.stringsPerMppt.forEachIndexed { i, mppts ->
        mppts.forEachIndexed { j, s ->
            if (s > inv.stringsPerMppt) throw DesignException("Inverter ${i + 1} MPPT ${j + 1}: $s string > tối đa ${inv.stringsPerMppt}")
            if (s * m.isc > inv.maxIscPerMpptA) {
                throw DesignException("Inverter ${i + 1} MPPT ${j + 1}: Isc ${f(s * m.isc, 1)}A > ${g(inv.maxIscPerMpptA)}A")
            }
        }
    }
    if (d.stringVocCold > inv.maxDcV) throw DesignException("Voc string vượt điện áp DC tối đa của inverter")
    val target = project.system.targetKwp
    if (abs(d.kwp - target) / target > 0.10) {
        w += "Công suất thực ${f(d.kwp, 2)} kWp lệch >10% so với mục tiêu ${g(target)} kWp (do ràng buộc string/MPPT)."
    }
    if (d.dcAcRatio > project.system.maxDcAcRatio + 1e-9) {
        w += "DC/AC = ${f(d.dcAcRatio, 2)} vượt ngưỡng ${project.system.maxDcAcRatio}."
    }
    if (d.dcAcRatio < 0.9) w += "DC/AC = ${f(d.dcAcRatio, 2)} thấp: inverter có thể dư công suất."
    val used = d.stringsPerMppt.flatten()
    if (used.filter { it != 0 }.toSet().size > 1 && used.size > 1) {
        w += "Số string giữa các MPPT không đều; nên bố trí cùng hướng/độ nghiêng trên mỗi MPPT."
    }
    if (used.any { it == 0 }) w += "Có MPPT không dùng."
}

fun autoDesign(project: Project, cat: Catalog): Design {
    val module = cat.module(project.system.moduleId)
    project.system.inverterId?.let { return designFor(module, cat.inverter(it), project) }
    val results = mutableListOf<Design>()
    val errors = mutableListOf<String>()
    val wantHybrid = project.system.storageKwh > 0
    for (inv in cat.inverters.values) {
        if (inv.hybrid != wantHybrid) continue // có lưu trữ → chỉ inverter hybrid; không → chỉ on-grid
        try { results += designFor(module, inv, project) } catch (e: DesignException) { errors += e.message!! }
    }
    if (results.isEmpty()) throw DesignException("Không inverter ${if (wantHybrid) "hybrid" else "on-grid"} nào phù hợp:\n  " + errors.joinToString("\n  "))
    val t = project.system.targetKwp
    return results.sortedWith(
        compareBy<Design>({ abs(it.kwp - t) / t > 0.10 }, { it.nInverters }, { abs(it.dcAcRatio - 1.15) })
    ).first()
}

/** Chọn tiết diện nhỏ nhất thoả dòng cho phép & sụt áp. Trả về (mm², %sụt áp). */
fun pickCable(table: List<Pair<Int, Double>>, minAmpacity: Double, dropFn: (Int) -> Double, maxDropPct: Double): Pair<Int, Double> {
    for ((size, amp) in table) {
        if (amp >= minAmpacity) {
            val drop = dropFn(size)
            if (drop <= maxDropPct) return size to drop
        }
    }
    val size = table.last().first
    return size to dropFn(size)
}

fun nextRating(value: Double, ratings: List<Int>): Int = ratings.firstOrNull { it >= value } ?: ratings.last()
