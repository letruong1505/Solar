package com.solardesign.app

import android.app.Application
import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import solardesign.*
import java.io.File
import kotlin.concurrent.thread

enum class ClaudeScreen { INFO, ATTACH, PROGRESS, REVIEW, DONE, QUICK }

/** Luồng "Claude phân tích bản vẽ": đính kèm → tiến trình → duyệt phương án → dựng hồ sơ (zip). Khoá API nằm trên máy chủ. */
class ClaudeViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("solardesign", Context.MODE_PRIVATE)
    private val main = Handler(Looper.getMainLooper())
    private var runner: AnalysisRunner? = null
    private var base: InputState? = null

    var screen by mutableStateOf(ClaudeScreen.INFO)
        private set
    var serverUrl by mutableStateOf(prefs.getString("server_url", "") ?: "")
    var serverToken by mutableStateOf(prefs.getString("server_token", "") ?: "")
    var showSettings by mutableStateOf(false)

    var customerName by mutableStateOf("")
    var address by mutableStateOf("")
    var monthlyKwh by mutableStateOf("")
    var notes by mutableStateOf("")
    var want by mutableStateOf("both")
    var nOptions by mutableStateOf(2)
    /** Thiết bị người dùng chốt cố định (null = để Claude tự chọn). */
    var prefModule by mutableStateOf<String?>(null)
    var prefInverter by mutableStateOf<String?>(null)
    var prefBattery by mutableStateOf<String?>(null)
    var catalog by mutableStateOf<ServerCatalog?>(null)
        private set
    var catalogMsg by mutableStateOf<String?>(null)
        private set
    /** Lựa chọn BOM đã chọn cho mỗi phương án: "storage" → 2. */
    val chosen = androidx.compose.runtime.mutableStateMapOf<String, Int>()

    fun loadCatalog() {
        if (serverUrl.isBlank()) { catalogMsg = "Nhập địa chỉ máy chủ (⚙) để tải danh mục thiết bị."; return }
        catalogMsg = "Đang tải danh mục thiết bị…"
        thread(name = "load-catalog") {
            try { val c = client().catalog(); main.post { catalog = c; catalogMsg = null } }
            catch (e: Exception) { main.post { catalogMsg = "Không tải được danh mục: ${e.message}" } }
        }
    }
    val attachments = mutableStateListOf<Attachment>()

    var status by mutableStateOf<JobStatus?>(null)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var zipFile by mutableStateOf<File?>(null)
        private set
    var answer by mutableStateOf("")

    fun saveSettings() {
        prefs.edit().putString("server_url", serverUrl.trim()).putString("server_token", serverToken).apply()
        showSettings = false
        loadCatalog()
    }

    /** Vào luồng Claude với các thông số đã nhập ở màn hình đầu (toạ độ, hướng, độ dốc, loại mái, số pha). */
    fun begin(input: InputState) {
        base = input; error = null; status = null; zipFile = null; screen = ClaudeScreen.ATTACH
        if (serverUrl.isBlank()) showSettings = true
    }

    fun close() { runner?.cancel(); screen = ClaudeScreen.INFO; busy = false }
    fun openQuick() { screen = ClaudeScreen.QUICK }
    var tab by mutableStateOf(0)
    var pkgDir by mutableStateOf<File?>(null)
        private set
    /** Tìm tệp trong bộ hồ sơ đã giải nén theo tiền tố tên (01-, 02-, 03-, 04-Bao-gia.html). */
    fun pkgFile(prefix: String, ext: String): File? = pkgDir?.listFiles()?.firstOrNull { it.name.startsWith(prefix) && it.name.endsWith(ext) }
    fun backToAttach() { runner?.cancel(); busy = false; screen = ClaudeScreen.ATTACH }

    fun addUris(uris: List<Uri>) {
        val cr = getApplication<Application>().contentResolver
        thread(name = "read-attachments") {
            val added = mutableListOf<Attachment>()
            var err: String? = null
            for (u in uris) {
                try {
                    val name = cr.query(u, null, null, null, null)?.use { c ->
                        val i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME); if (c.moveToFirst() && i >= 0) c.getString(i) else null
                    } ?: "tep"
                    val mime = cr.getType(u) ?: ""
                    if (mime !in Attachment.SUPPORTED) { err = "'$name': định dạng ${mime.ifBlank { "không rõ" }} chưa hỗ trợ (dùng PDF hoặc ảnh; CAD hãy xuất PDF)"; continue }
                    val bytes = cr.openInputStream(u)?.use { it.readBytes() } ?: throw IllegalStateException("không đọc được")
                    added += Attachment(name, mime, bytes)
                } catch (e: Exception) { err = "Không đọc được tệp: ${e.message}" }
            }
            main.post { attachments.addAll(added); if (err != null) error = err }
        }
    }

    fun removeAttachment(a: Attachment) { attachments.remove(a) }

    private fun client() = ServerClient(serverUrl, serverToken)

    private fun projectJson(): kotlinx.serialization.json.JsonObject {
        val i = base ?: throw IllegalStateException("Chưa có thông số công trình")
        fun d(s: String) = s.replace(',', '.').toDoubleOrNull()
        return ServerProject.build(
            name = customerName.ifBlank { i.name }, lat = d(i.lat), lon = d(i.lon), azimuthDeg = i.azimuth?.toDouble(), tiltDeg = d(i.tiltDeg),
            roofType = i.roofType, phases = i.phases, monthlyKwh = d(monthlyKwh), customerName = customerName, address = address)
    }

    fun startAnalysis() {
        if (busy) return
        if (serverUrl.isBlank()) { showSettings = true; return }
        error = null; status = null
        val project = try { projectJson() } catch (e: RuntimeException) { error = e.message; return }
        busy = true; screen = ClaudeScreen.PROGRESS
        runner = AnalysisRunner(client()).also { r ->
            val fixed = buildMap {
                prefModule?.let { put("module_id", it) }; prefInverter?.let { put("inverter_id", it) }; prefBattery?.let { put("battery_id", it) }
            }
            r.start(project, notes, want, attachments.toList(), object : AnalysisRunner.Listener {
                override fun onStatus(s: JobStatus) { main.post { status = s } }
                override fun onDone(s: JobStatus) {
                    main.post {
                        status = s; busy = false; screen = ClaudeScreen.REVIEW
                        chosen.clear()
                        s.result?.plans?.groupBy { it.variant }?.forEach { (v, ps) -> chosen[v] = ps.minOf { it.option } }
                    }
                }
                override fun onError(message: String) { main.post { error = message; busy = false; screen = ClaudeScreen.ATTACH } }
            }, fixed, nOptions)
        }
    }

    fun cancel() { runner?.cancel(); busy = false; screen = ClaudeScreen.ATTACH }

    /** Trả lời câu hỏi của Claude rồi phân tích lại (câu trả lời được thêm vào ghi chú). */
    fun answerAndRerun() {
        if (answer.isNotBlank()) { notes = (notes + "\nTrả lời câu hỏi của Claude: " + answer.trim()).trim(); answer = "" }
        startAnalysis()
    }

    val canApprove: Boolean get() {
        val v = status?.verification ?: return false
        return chosen.isNotEmpty() && chosen.all { (variant, opt) -> v["$variant#$opt"]?.ok == true }
    }

    /** Duyệt: gửi project đã áp đề xuất lên máy chủ để dựng bộ hồ sơ, lưu zip vào cache. */
    fun approve(quoteMode: String = "equipment") {
        val proj = status?.project ?: return
        if (busy) return
        busy = true; error = null
        val dir = File(getApplication<Application>().cacheDir, "packages").apply { mkdirs() }
        thread(name = "build-package") {
            try {
                val bytes = client().buildPackage(proj, quoteMode, chosen.toMap())
                val f = File(dir, "bo-ho-so.zip").also { it.writeBytes(bytes) }
                val out = File(dir, "bo-ho-so").also { it.deleteRecursively(); it.mkdirs() }
                java.util.zip.ZipInputStream(f.inputStream()).use { z ->
                    generateSequence { z.nextEntry }.forEach { e ->
                        if (!e.isDirectory) File(out, File(e.name).name).outputStream().use { o -> z.copyTo(o) }
                    }
                }
                main.post { zipFile = f; pkgDir = out; tab = 0; busy = false; screen = ClaudeScreen.DONE }
            } catch (e: ServerException) { main.post { error = e.message; busy = false }
            } catch (e: Exception) { main.post { error = "Lỗi: ${e.message}"; busy = false } }
        }
    }
}
