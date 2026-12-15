package solardesign

import kotlinx.serialization.Serializable
import kotlinx.serialization.SerialName
import kotlinx.serialization.json.*
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.Base64

/** Lỗi từ máy chủ trung gian (mã HTTP + thông điệp tiếng Việt của máy chủ nếu có). */
class ServerException(message: String, val code: Int = 0) : Exception(message)

class Attachment(val name: String, val mediaType: String, val bytes: ByteArray) {
    companion object {
        val SUPPORTED = setOf("application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp")
        const val MAX_TOTAL_BYTES = 28L * 1024 * 1024
    }
}

@Serializable data class AiBuilding(
    val shape: String = "gable", @SerialName("length_m") val lengthM: Double = 0.0, @SerialName("width_m") val widthM: Double = 0.0,
    @SerialName("wall_height_m") val wallHeightM: Double = 0.0, @SerialName("pitch_deg") val pitchDeg: Double? = null,
    @SerialName("pv_azimuth_deg") val pvAzimuthDeg: Double? = null, val source: String = "",
)
@Serializable data class AiLayout(
    @SerialName("roof_type") val roofType: String = "tile", val orientation: String = "landscape",
    @SerialName("modules_per_row") val modulesPerRow: Int = 0,
)
@Serializable data class AiRoom(
    @SerialName("width_m") val widthM: Double = 0.0, @SerialName("depth_m") val depthM: Double = 0.0,
    @SerialName("height_m") val heightM: Double = 0.0, val location: String = "",
)
@Serializable data class CatalogItem(val id: String, val name: String, val spec: String = "")
@Serializable data class ServerCatalog(
    val modules: List<CatalogItem> = emptyList(), val inverters: List<CatalogItem> = emptyList(), val batteries: List<CatalogItem> = emptyList(),
)
@Serializable data class AiEquipQty(val id: String, val qty: Int)
@Serializable data class AiPlan(
    val variant: String, val option: Int = 1, @SerialName("option_name") val optionName: String = "", @SerialName("module_id") val moduleId: String, @SerialName("inverter_id") val inverterId: String,
    @SerialName("battery_id") val batteryId: String? = null, @SerialName("battery_qty") val batteryQty: Int = 0,
    @SerialName("total_modules") val totalModules: Int = 0, @SerialName("modules_per_string") val modulesPerString: Int = 0,
    @SerialName("n_strings") val nStrings: Int = 0, @SerialName("other_equipment") val otherEquipment: List<AiEquipQty> = emptyList(),
    val rationale: String = "",
)
@Serializable data class AiResult(
    val summary: String = "", val confidence: String = "low", val questions: List<String> = emptyList(),
    val warnings: List<String> = emptyList(), val building: AiBuilding = AiBuilding(), val layout: AiLayout = AiLayout(),
    val room: AiRoom = AiRoom(), val plans: List<AiPlan> = emptyList(),
)
@Serializable data class VerifyItem(
    val ok: Boolean, val modules: Int? = null, val kwp: Double? = null, val strings: String? = null,
    @SerialName("dc_ac") val dcAc: Double? = null, @SerialName("annual_kwh") val annualKwh: Double? = null,
    val warnings: List<String> = emptyList(), val error: String? = null,
)
@Serializable data class JobStatus(
    val status: String, val stage: String = "", @SerialName("stage_text") val stageText: String = "",
    @SerialName("elapsed_s") val elapsedS: Double = 0.0, val error: String? = null,
    val result: AiResult? = null, val verification: Map<String, VerifyItem> = emptyMap(),
    /** Project JSON đã áp đề xuất của Claude; giữ nguyên dạng JSON để gửi lại /api/package. */
    val project: JsonObject? = null,
)

/** Tạo project JSON gửi máy chủ (máy chủ hiểu định dạng giống file project của bản Python). */
object ServerProject {
    fun build(
        name: String, lat: Double?, lon: Double?, azimuthDeg: Double?, tiltDeg: Double?, roofType: String, phases: Int = 1,
        monthlyKwh: Double? = null, customerName: String = "", address: String = "", targetKwp: Double = 6.0,
    ): JsonObject = buildJsonObject {
        put("name", name)
        putJsonObject("site") { put("name", address); lat?.let { put("lat", it) }; lon?.let { put("lon", it) } }
        putJsonObject("system") { put("target_kwp", targetKwp); put("phases", phases) } // Claude quyết định số tấm thực
        putJsonObject("array") { azimuthDeg?.let { put("azimuth_deg", it) }; tiltDeg?.let { put("tilt_deg", it) } }
        putJsonObject("layout") { put("roof_type", roofType) }
        putJsonObject("customer") { put("name", customerName); put("address", address) }
        putJsonObject("economics") { monthlyKwh?.let { put("monthly_consumption_kwh", it) } }
    }
}

class ServerClient(baseUrl: String, private val token: String? = null, private val readTimeoutMs: Int = 600_000) {
    private val base = baseUrl.trim().trimEnd('/')
    private val json = Json { ignoreUnknownKeys = true }

    private fun open(path: String, method: String): HttpURLConnection {
        val c = URL(base + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.connectTimeout = 15_000
        c.readTimeout = readTimeoutMs
        token?.takeIf { it.isNotBlank() }?.let { c.setRequestProperty("Authorization", "Bearer $it") }
        return c
    }

    private fun readAll(c: HttpURLConnection): ByteArray {
        val code = c.responseCode
        val stream = if (code in 200..299) c.inputStream else c.errorStream
        val bytes = stream?.use { s -> ByteArrayOutputStream().also { s.copyTo(it) }.toByteArray() } ?: ByteArray(0)
        if (code !in 200..299) {
            val msg = runCatching { json.parseToJsonElement(bytes.decodeToString()).jsonObject["error"]?.jsonPrimitive?.content }.getOrNull()
            throw ServerException(msg ?: "Máy chủ trả lỗi HTTP $code", code)
        }
        return bytes
    }

    private fun call(path: String, method: String, body: JsonObject? = null): ByteArray = try {
        val c = open(path, method)
        if (body != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        }
        readAll(c)
    } catch (e: ServerException) { throw e
    } catch (e: java.io.IOException) { throw ServerException("Không kết nối được máy chủ ($base): ${e.message}") }

    /** Danh mục thiết bị (id, tên, thông số — không giá) để người dùng chọn cố định. */
    fun catalog(): ServerCatalog = json.decodeFromString(ServerCatalog.serializer(), call("/api/catalog", "GET").decodeToString())

    fun health(): Boolean = call("/health", "GET").decodeToString().contains("\"ok\"")

    /** Gửi thông số + bản vẽ; trả job_id. Kiểm tra định dạng/dung lượng file trước khi gửi. */
    fun startAnalysis(project: JsonObject, notes: String, want: String, attachments: List<Attachment>,
                      prefs: Map<String, String> = emptyMap(), nOptions: Int = 1): String {
        attachments.forEach {
            if (it.mediaType !in Attachment.SUPPORTED)
                throw ServerException("'${it.name}': định dạng ${it.mediaType.ifBlank { "không rõ" }} chưa hỗ trợ. Dùng PDF hoặc ảnh PNG/JPG/WEBP (bản vẽ CAD hãy xuất ra PDF).")
        }
        val total = attachments.sumOf { it.bytes.size.toLong() }
        if (total > Attachment.MAX_TOTAL_BYTES) throw ServerException("Tệp đính kèm tổng ${total / 1_000_000} MB vượt giới hạn ${Attachment.MAX_TOTAL_BYTES / 1_000_000} MB")
        val body = buildJsonObject {
            put("project", project); put("notes", notes); put("want", want); put("n_options", nOptions)
            putJsonObject("prefs") { prefs.forEach { (k, v) -> put(k, v) } }
            putJsonArray("attachments") {
                attachments.forEach { a ->
                    addJsonObject {
                        put("name", a.name); put("media_type", a.mediaType)
                        put("data", Base64.getEncoder().encodeToString(a.bytes))
                    }
                }
            }
        }
        val resp = json.parseToJsonElement(call("/api/analyze", "POST", body).decodeToString()).jsonObject
        return resp["job_id"]?.jsonPrimitive?.content ?: throw ServerException("Máy chủ không trả job_id")
    }

    fun poll(jobId: String): JobStatus =
        json.decodeFromString(JobStatus.serializer(), call("/api/jobs/$jobId", "GET").decodeToString())

    /** Dựng bộ hồ sơ (zip: PDF, 2 file 3D, báo giá...) từ project đã được duyệt. */
    fun buildPackage(project: JsonObject, quoteMode: String = "equipment", choose: Map<String, Int> = emptyMap()): ByteArray {
        val body = buildJsonObject {
            put("project", project); put("quote_mode", quoteMode)
            putJsonObject("choose") { choose.forEach { (k, v) -> put(k, v) } }
        }
        return call("/api/package", "POST", body)
    }
}
