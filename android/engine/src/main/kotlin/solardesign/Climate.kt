package solardesign

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.double
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import java.math.BigDecimal
import java.math.RoundingMode
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.LocalDate

/**
 * Lấy PSH & nhiệt độ cực trị theo TOẠ ĐỘ từ NASA POWER (port từ solardesign/climate.py).
 * Toạ độ nhà được gửi tới NASA POWER để tra cứu (đó là mục đích của tính năng). Kết quả được cache theo toạ độ.
 */
class ClimateException(message: String) : Exception(message)

const val CLIMATE_MARGIN_C = 2.0
const val CLIMATE_YEARS = 20
private const val API = "https://power.larc.nasa.gov/api/temporal/daily/point"

/** Làm tròn giống round() của Python (half-even trên giá trị nhị phân chính xác). */
internal fun pyRound(x: Double, digits: Int): Double = BigDecimal(x).setScale(digits, RoundingMode.HALF_EVEN).toDouble()

@Serializable
data class Climate(
    val lat: Double,
    val lon: Double,
    @SerialName("start_year") val startYear: Int,
    @SerialName("end_year") val endYear: Int,
    @SerialName("psh_monthly") val pshMonthly: List<Double>,
    @SerialName("psh_annual") val pshAnnual: Double,
    @SerialName("tmin_abs") val tminAbs: Double,
    @SerialName("tmax_abs") val tmaxAbs: Double,
    val source: String = "NASA POWER",
) {
    val tminDesign get() = pyRound(tminAbs - CLIMATE_MARGIN_C, 1)
    val tmaxDesign get() = pyRound(tmaxAbs + CLIMATE_MARGIN_C, 1)
    val note
        get() = "$source $startYear–$endYear tại (${f(lat, 2)}, ${f(lon, 2)}): PSH ${f(pshAnnual, 2)}, " +
            "Tmin ${f(tminAbs, 1)}°C, Tmax ${f(tmaxAbs, 1)}°C (thiết kế ±${g(CLIMATE_MARGIN_C)}°C)"
}

object ClimateService {
    private val json = Json { ignoreUnknownKeys = true }

    fun buildUrl(lat: Double, lon: Double, y0: Int, y1: Int): String {
        fun enc(s: String) = URLEncoder.encode(s, "UTF-8")
        val q = linkedMapOf(
            "parameters" to "ALLSKY_SFC_SW_DWN,T2M_MAX,T2M_MIN", "community" to "RE",
            "longitude" to String.format(java.util.Locale.ROOT, "%.4f", lon),
            "latitude" to String.format(java.util.Locale.ROOT, "%.4f", lat),
            "start" to "${y0}0101", "end" to "${y1}1231", "format" to "JSON",
        )
        return API + "?" + q.entries.joinToString("&") { "${enc(it.key)}=${enc(it.value)}" }
    }

    fun parseDaily(text: String, lat: Double, lon: Double, y0: Int, y1: Int): Climate {
        val par: JsonObject
        val fill: Double
        try {
            val root = json.parseToJsonElement(text).jsonObject
            par = root["properties"]!!.jsonObject["parameter"]!!.jsonObject
            fill = root["header"]?.jsonObject?.get("fill_value")?.jsonPrimitive?.doubleOrNull ?: -999.0
        } catch (e: Exception) {
            throw ClimateException("Phản hồi NASA POWER không đúng định dạng: ${e.message}")
        }
        fun series(name: String): JsonObject =
            par[name]?.jsonObject ?: throw ClimateException("Phản hồi NASA POWER thiếu $name")
        fun values(o: JsonObject) = o.entries.mapNotNull { (day, v) ->
            val x = (v as? JsonPrimitive)?.doubleOrNull
            if (x == null || x == fill) null else day to x
        }
        val sums = DoubleArray(12)
        val counts = IntArray(12)
        for ((day, x) in values(series("ALLSKY_SFC_SW_DWN"))) {
            val m = day.substring(4, 6).toInt() - 1
            sums[m] += x; counts[m]++
        }
        if (counts.any { it == 0 }) throw ClimateException("Dữ liệu bức xạ thiếu cho một số tháng")
        val monthly = List(12) { sums[it] / counts[it] }
        val tmins = values(series("T2M_MIN")).map { it.second }
        val tmaxs = values(series("T2M_MAX")).map { it.second }
        if (tmins.isEmpty() || tmaxs.isEmpty()) throw ClimateException("Dữ liệu nhiệt độ trống")
        return Climate(lat, lon, y0, y1, monthly.map { pyRound(it, 3) }, pyRound(monthly.sum() / 12, 3), tmins.min(), tmaxs.max())
    }

    private fun httpGet(url: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 30_000; c.readTimeout = 60_000
            c.setRequestProperty("User-Agent", "solardesign")
            if (c.responseCode != 200) throw ClimateException("NASA POWER trả về HTTP ${c.responseCode}")
            return c.inputStream.bufferedReader(Charsets.UTF_8).readText()
        } catch (e: ClimateException) {
            throw e
        } catch (e: Exception) {
            throw ClimateException("Không kết nối được NASA POWER: ${e.message}")
        } finally {
            c.disconnect()
        }
    }

    /** Có thể gọi từ luồng nền (không dùng luồng chính trên Android). */
    fun fetch(
        lat: Double, lon: Double, years: Int = CLIMATE_YEARS, endYear: Int? = null,
        httpGet: (String) -> String = ::httpGet, cacheDir: File? = null, useCache: Boolean = true,
    ): Climate {
        if (lat !in -90.0..90.0 || lon !in -180.0..180.0) throw ClimateException("Vĩ độ phải trong [-90, 90], kinh độ trong [-180, 180]")
        val y1 = endYear ?: (LocalDate.now().year - 1)
        val y0 = y1 - years + 1
        val file = cacheDir?.let { File(it, "climate_${f(lat, 2)}_${f(lon, 2)}_${y0}_$y1.json") }
        if (useCache && file != null && file.exists()) {
            runCatching { return json.decodeFromString(Climate.serializer(), file.readText()) }
        }
        val c = parseDaily(httpGet(buildUrl(lat, lon, y0, y1)), lat, lon, y0, y1)
        if (useCache && file != null) runCatching { file.parentFile?.mkdirs(); file.writeText(json.encodeToString(Climate.serializer(), c)) }
        return c
    }

    /** Điền PSH / Tmin / Tmax còn trống theo toạ độ; giá trị nhập tay luôn được giữ nguyên. */
    fun resolveSite(
        site: Site, years: Int = CLIMATE_YEARS, endYear: Int? = null,
        httpGet: (String) -> String = ::httpGet, cacheDir: File? = null, useCache: Boolean = true,
    ): Site {
        val missing = listOfNotNull("psh".takeIf { site.psh == null }, "tmin_c".takeIf { site.tminC == null }, "tmax_c".takeIf { site.tmaxC == null })
        if (missing.isEmpty()) return site
        val lat = site.lat
        val lon = site.lon
        if (lat == null || lon == null) throw ClimateException("Thiếu ${missing.joinToString(", ")}: hãy nhập toạ độ (site.lat, site.lon) để tự lấy, hoặc nhập tay.")
        val c = fetch(lat, lon, years, endYear, httpGet, cacheDir, useCache)
        return site.copy(
            psh = site.psh ?: c.pshAnnual,
            tminC = site.tminC ?: c.tminDesign,
            tmaxC = site.tmaxC ?: c.tmaxDesign,
            pshMonthly = if (site.psh == null) c.pshMonthly else null,
            climateNote = c.note,
        )
    }
}
