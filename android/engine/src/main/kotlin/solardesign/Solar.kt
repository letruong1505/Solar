package solardesign

import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.asin
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.tan

/**
 * Vị trí mặt trời, hướng/góc nghiêng mặt pin và hệ số hiệu chỉnh sản lượng. Port 1:1 từ solardesign/solar.py.
 * Góc phương vị theo la bàn: 0°=Bắc, 90°=Đông, 180°=Nam, 270°=Tây.
 */
object Solar {
    val MID_DAYS = listOf(17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344)
    val MONTH_LEN = listOf(31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    const val DAY_JUN_SOLSTICE = 172
    const val DAY_EQUINOX = 80
    const val DAY_DEC_SOLSTICE = 355
    private const val ALBEDO = 0.2

    private fun rad(d: Double) = Math.toRadians(d)
    private fun deg(r: Double) = Math.toDegrees(r)
    private fun pmod(x: Double, m: Double) = ((x % m) + m) % m

    fun declination(n: Int) = 23.45 * sin(rad(360.0 * (284 + n) / 365))

    fun equationOfTime(n: Int): Double {
        val b = rad(360.0 * (n - 81) / 364)
        return 9.87 * sin(2 * b) - 7.53 * cos(b) - 1.5 * sin(b)
    }

    fun solarNoonClock(lon: Double, tz: Double, n: Int) = 12 - (4 * (lon - 15 * tz) + equationOfTime(n)) / 60

    /** (độ cao, phương vị) theo GIỜ MẶT TRỜI (12 = chính ngọ). */
    fun sunPosition(lat: Double, n: Int, solarHour: Double): Pair<Double, Double> {
        val dec = rad(declination(n))
        val phi = rad(lat)
        val w = rad(15 * (solarHour - 12))
        val sinE = sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(w)
        val elev = deg(asin(max(-1.0, min(1.0, sinE))))
        val az = deg(atan2(sin(w), cos(w) * sin(phi) - tan(dec) * cos(phi))) + 180
        return elev to pmod(az, 360.0)
    }

    data class DayInfo(
        val label: String,
        val dayOfYear: Int,
        val declination: Double,
        val noonElevation: Double,
        val sunriseSolar: Double?,
        val sunsetSolar: Double?,
        val dayLengthH: Double,
        val sunriseAzimuth: Double?,
        val sunsetAzimuth: Double?,
        val noonClock: Double?,
    )

    fun dayInfo(lat: Double, n: Int, label: String, lon: Double? = null, tz: Double? = null): DayInfo {
        val dec = declination(n)
        val cosW0 = -tan(rad(lat)) * tan(rad(dec))
        val noonElev = sunPosition(lat, n, 12.0).first
        val noonClock = if (lon != null && tz != null) solarNoonClock(lon, tz, n) else null
        if (cosW0 >= 1) return DayInfo(label, n, dec, noonElev, null, null, 0.0, null, null, noonClock)
        if (cosW0 <= -1) return DayInfo(label, n, dec, noonElev, null, null, 24.0, null, null, noonClock)
        val w0 = deg(acos(cosW0)) / 15
        val rise = 12 - w0
        val set = 12 + w0
        return DayInfo(label, n, dec, noonElev, rise, set, 2 * w0,
            sunPosition(lat, n, rise).second, sunPosition(lat, n, set).second, noonClock)
    }

    /** Điểm trên quỹ đạo mặt trời: (giờ mặt trời, độ cao, phương vị), chỉ lúc ở trên đường chân trời. */
    fun sunPath(lat: Double, n: Int, stepH: Double = 1.0): List<Triple<Double, Double, Double>> {
        val out = mutableListOf<Triple<Double, Double, Double>>()
        var h = 0.0
        while (h <= 24 + 1e-9) {
            val (e, a) = sunPosition(lat, n, h)
            if (e > 0) out += Triple(h, e, a)
            h += stepH
        }
        return out
    }

    private fun clearSky(elev: Double, n: Int): Pair<Double, Double> {
        if (elev <= 2) return 0.0 to 0.0
        val am = 1 / (sin(rad(elev)) + 0.50572 * (elev + 6.07995).pow(-1.6364))
        val i0 = 1353 * (1 + 0.033 * cos(rad(360.0 * n / 365)))
        val dni = i0 * 0.7.pow(am.pow(0.678))
        return dni to 0.1 * dni
    }

    fun transpositionFactor(lat: Double, tilt: Double, azimuth: Double): Double {
        val t = rad(tilt)
        var poa = 0.0
        var ghi = 0.0
        for (i in MID_DAYS.indices) {
            val n = MID_DAYS[i]
            val days = MONTH_LEN[i]
            for (k in 0 until 48) {
                val (e, a) = sunPosition(lat, n, (k + 0.5) / 2)
                val (dni, dhi) = clearSky(e, n)
                if (dni <= 0) continue
                val se = sin(rad(e))
                val g = dni * se + dhi
                val cosT = se * cos(t) + cos(rad(e)) * sin(t) * cos(rad(a - azimuth))
                val p = dni * max(0.0, cosT) + dhi * (1 + cos(t)) / 2 + g * ALBEDO * (1 - cos(t)) / 2
                poa += p * days
                ghi += g * days
            }
        }
        return poa / ghi
    }

    fun equatorFacingAzimuth(lat: Double) = if (lat >= 0) 180.0 else 0.0

    fun optimalTilt(lat: Double, azimuth: Double? = null): Int {
        val az = azimuth ?: equatorFacingAzimuth(lat)
        var best = 0
        var bestF = transpositionFactor(lat, 0.0, az)
        for (t in 1..60) {
            val f = transpositionFactor(lat, t.toDouble(), az)
            if (f > bestF) { best = t; bestF = f } // hoà → giữ góc nhỏ hơn, giống bản Python
        }
        return best
    }

    /** Khoảng cách mép trước → mép trước giữa 2 hàng để không che bóng lúc 9h mặt trời ngày đông chí. */
    fun rowPitch(lat: Double, tilt: Double, azimuth: Double, slopeLenM: Double): Double {
        val n = if (lat >= 0) DAY_DEC_SOLSTICE else DAY_JUN_SOLSTICE
        val (elev, azSun) = sunPosition(lat, n, 9.0)
        val t = rad(tilt)
        val flat = slopeLenM * cos(t)
        if (elev <= 1) return flat
        val shadow = slopeLenM * sin(t) * max(0.0, cos(rad(azSun - azimuth))) / tan(rad(elev))
        return flat + shadow
    }

    class Report(
        val lat: Double, val lon: Double, val tz: Double,
        val tilt: Double, val azimuth: Double, val tiltAuto: Boolean, val azimuthAuto: Boolean,
        val factor: Double, val optimalTilt: Int, val optimalFactor: Double,
        val summer: DayInfo, val winter: DayInfo, val equinox: DayInfo,
        val warnings: MutableList<String> = mutableListOf(),
    ) {
        val lossVsOptimalPct get() = Math.round(100 * (1 - factor / optimalFactor) * 10) / 10.0
    }

    /** null nếu chưa nhập toạ độ (khi đó không hiệu chỉnh sản lượng). */
    fun analyze(site: Site, plane: ArrayPlane): Report? {
        val lat = site.lat ?: return null
        val lon = site.lon ?: return null
        require(lat in -90.0..90.0 && lon in -180.0..180.0) { "Vĩ độ phải trong [-90, 90], kinh độ trong [-180, 180]" }
        val tz = site.tz ?: Math.rint(lon / 15)
        val azAuto = plane.azimuthDeg == null
        val az = if (azAuto) equatorFacingAzimuth(lat) else pmod(plane.azimuthDeg!!, 360.0)
        val tiltAuto = plane.tiltDeg == null
        val tilt = if (tiltAuto) optimalTilt(lat, az).toDouble() else plane.tiltDeg!!
        require(tilt in 0.0..90.0) { "Góc nghiêng phải trong [0, 90]" }
        val opt = optimalTilt(lat)
        val rep = Report(
            lat, lon, tz, tilt, az, tiltAuto, azAuto,
            transpositionFactor(lat, tilt, az), opt,
            transpositionFactor(lat, opt.toDouble(), equatorFacingAzimuth(lat)),
            dayInfo(lat, DAY_JUN_SOLSTICE, "Hạ chí (21/6)", lon, tz),
            dayInfo(lat, DAY_DEC_SOLSTICE, "Đông chí (21/12)", lon, tz),
            dayInfo(lat, DAY_EQUINOX, "Xuân phân (21/3)", lon, tz),
        )
        val off = abs(pmod(az - equatorFacingAzimuth(lat) + 180, 360.0) - 180)
        if (off > 90) {
            rep.warnings += "Mặt pin hướng về phía cực (${f(az, 0)}°), cách hướng tối ưu ${f(off, 0)}°: sản lượng giảm mạnh."
        } else if (off > 45) {
            rep.warnings += "Mặt pin lệch ${f(off, 0)}° so với hướng tối ưu: mất khoảng ${rep.lossVsOptimalPct}% sản lượng."
        }
        if (tilt < 5) rep.warnings += "Góc nghiêng < 5°: dễ đọng nước/bụi bẩn; nên ≥ 10° nếu điều kiện cho phép."
        return rep
    }

    fun fmtHour(h: Double?): String {
        if (h == null) return "–"
        val x = pmod(h, 24.0)
        var hh = x.toInt()
        var mm = Math.rint((x - hh) * 60).toInt()
        if (mm == 60) { hh = (hh + 1) % 24; mm = 0 }
        return "%02d:%02d".format(hh, mm)
    }
}
