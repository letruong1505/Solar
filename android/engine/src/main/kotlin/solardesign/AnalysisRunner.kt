package solardesign

import kotlinx.serialization.json.JsonObject
import kotlin.concurrent.thread

/** Chạy "gửi → hỏi trạng thái → nhận kết quả" ở luồng nền. Callback gọi trên luồng nền (UI phải tự chuyển về luồng chính). */
class AnalysisRunner(private val client: ServerClient, private val pollMs: Long = 2000, private val maxWaitMs: Long = 15 * 60_000) {
    interface Listener {
        fun onStatus(s: JobStatus)
        fun onDone(s: JobStatus)
        fun onError(message: String)
    }

    @Volatile private var cancelled = false
    private var worker: Thread? = null

    fun start(project: JsonObject, notes: String, want: String, attachments: List<Attachment>, l: Listener,
              prefs: Map<String, String> = emptyMap(), nOptions: Int = 1) {
        cancelled = false
        worker = thread(name = "solar-analysis", isDaemon = true) {
            try {
                val id = client.startAnalysis(project, notes, want, attachments, prefs, nOptions)
                val t0 = System.currentTimeMillis()
                while (!cancelled) {
                    val s = client.poll(id)
                    if (cancelled) return@thread
                    when (s.status) {
                        "done" -> { l.onDone(s); return@thread }
                        "error" -> { l.onError(s.error ?: "Phân tích thất bại"); return@thread }
                        else -> l.onStatus(s)
                    }
                    if (System.currentTimeMillis() - t0 > maxWaitMs) { l.onError("Quá thời gian chờ phân tích (${maxWaitMs / 60_000} phút)"); return@thread }
                    Thread.sleep(pollMs)
                }
            } catch (e: ServerException) {
                if (!cancelled) l.onError(e.message ?: "Lỗi máy chủ")
            } catch (e: InterruptedException) {
                // huỷ
            } catch (e: Exception) {
                if (!cancelled) l.onError("Lỗi: ${e.message ?: e.javaClass.simpleName}")
            }
        }
    }

    fun cancel() { cancelled = true; worker?.interrupt() }
}
