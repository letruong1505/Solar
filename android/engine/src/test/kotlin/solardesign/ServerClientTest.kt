package solardesign

import com.sun.net.httpserver.HttpServer
import kotlinx.serialization.json.*
import java.net.InetSocketAddress
import kotlin.test.*

class ServerClientTest {
    private lateinit var srv: HttpServer
    private var polls = 0
    private var lastAuth: String? = null
    private var lastBody: String = ""
    private val resultJson = """{"status":"done","stage":"done","stage_text":"Hoàn tất","elapsed_s":42.5,
      "result":{"summary":"Mái ngói 17,4x7,5","confidence":"medium","questions":["Đặt inverter ở đâu?"],"warnings":["Dùng phòng mặc định"],
        "building":{"shape":"gable","length_m":17.4,"width_m":7.5,"wall_height_m":3.9,"pitch_deg":32,"pv_azimuth_deg":null,"source":"Mặt cắt"},
        "layout":{"roof_type":"tile","orientation":"landscape","modules_per_row":5,"ridge_margin_m":0.5},
        "room":{"width_m":3.0,"depth_m":2.4,"height_m":3.0,"location":"Sân giặt"},
        "plans":[{"variant":"storage","module_id":"M","inverter_id":"I","battery_id":"B","battery_qty":1,"total_modules":10,"modules_per_string":5,"n_strings":2,"other_equipment":[{"id":"CT1","qty":1}],"rationale":"ok"}]},
      "verification":{"storage":{"ok":true,"modules":10,"kwp":6.2,"strings":"2 x 5","dc_ac":1.03,"annual_kwh":7044,"warnings":[]},
                      "no_storage":{"ok":false,"error":"ngoài dải"}},
      "project":{"name":"X","variants":{"storage":{"n_strings":2}}}}"""

    @BeforeTest fun up() {
        srv = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        srv.createContext("/api/analyze") { ex ->
            lastAuth = ex.requestHeaders.getFirst("Authorization"); lastBody = ex.requestBody.readBytes().decodeToString()
            val b = """{"job_id":"abc"}""".toByteArray(); ex.sendResponseHeaders(202, b.size.toLong()); ex.responseBody.use { it.write(b) }
        }
        srv.createContext("/api/jobs/abc") { ex ->
            val body = if (polls++ == 0) """{"status":"running","stage":"claude","stage_text":"Claude đang đọc bản vẽ","elapsed_s":3.0}""" else resultJson
            val b = body.toByteArray(); ex.sendResponseHeaders(200, b.size.toLong()); ex.responseBody.use { it.write(b) }
        }
        srv.createContext("/api/package") { ex ->
            ex.requestBody.readBytes(); val b = byteArrayOf(0x50, 0x4b, 3, 4); ex.sendResponseHeaders(200, b.size.toLong()); ex.responseBody.use { it.write(b) }
        }
        srv.createContext("/health") { ex -> val b = """{"ok": true}""".toByteArray(); ex.sendResponseHeaders(200, b.size.toLong()); ex.responseBody.use { it.write(b) } }
        srv.createContext("/api/bad") { ex ->
            val b = """{"error":"Sai hoặc thiếu token"}""".toByteArray(); ex.sendResponseHeaders(401, b.size.toLong()); ex.responseBody.use { it.write(b) }
        }
        srv.start()
    }
    @AfterTest fun down() = srv.stop(0)
    private fun url() = "http://127.0.0.1:${srv.address.port}/"

    @Test fun analysisFlowParsesResultAndVerification() {
        val c = ServerClient(url(), "tok")
        assertTrue(c.health())
        val proj = ServerProject.build("An House", 18.9225, 105.4003, 225.0, 32.0, "tile", monthlyKwh = 475.0)
        val id = c.startAnalysis(proj, "ghi chú", "both", listOf(Attachment("mb.pdf", "application/pdf", "%PDF-1.4".toByteArray())))
        assertEquals("abc", id)
        assertEquals("Bearer tok", lastAuth)
        val sent = Json.parseToJsonElement(lastBody).jsonObject
        assertEquals("mb.pdf", sent["attachments"]!!.jsonArray[0].jsonObject["name"]!!.jsonPrimitive.content)
        assertEquals(18.9225, sent["project"]!!.jsonObject["site"]!!.jsonObject["lat"]!!.jsonPrimitive.double)
        val s1 = c.poll(id)
        assertEquals("running", s1.status); assertEquals("Claude đang đọc bản vẽ", s1.stageText)
        val s2 = c.poll(id)
        assertEquals("done", s2.status)
        val r = s2.result!!
        assertEquals("medium", r.confidence); assertEquals(1, r.questions.size)
        assertEquals(10, r.plans[0].totalModules); assertEquals("CT1", r.plans[0].otherEquipment[0].id)
        assertNull(r.building.pvAzimuthDeg); assertEquals(17.4, r.building.lengthM)
        assertTrue(s2.verification["storage"]!!.ok); assertEquals("ngoài dải", s2.verification["no_storage"]!!.error)
        assertNotNull(s2.project!!["variants"])
        assertEquals(4, c.buildPackage(s2.project!!).size)
    }

    @Test fun rejectsUnsupportedAndOversizedAttachmentsLocally() {
        val c = ServerClient(url())
        val proj = ServerProject.build("x", 1.0, 1.0, null, null, "tile")
        val e = assertFailsWith<ServerException> { c.startAnalysis(proj, "", "both", listOf(Attachment("a.dwg", "application/acad", ByteArray(1)))) }
        assertTrue(e.message!!.contains("PDF"))
        val big = Attachment("b.pdf", "application/pdf", ByteArray(29 * 1024 * 1024))
        assertFailsWith<ServerException> { c.startAnalysis(proj, "", "both", listOf(big)) }
    }

    @Test fun mapsServerErrorAndConnectionFailure() {
        val e = assertFailsWith<ServerException> { ServerClient(url() + "api/bad", "x").health() }
        assertEquals(401, e.code); assertEquals("Sai hoặc thiếu token", e.message)
        val d = assertFailsWith<ServerException> { ServerClient("http://127.0.0.1:1").health() }
        assertTrue(d.message!!.startsWith("Không kết nối được máy chủ"))
    }
}

class AnalysisRunnerTest {
    private fun serve(jobBodies: List<String>): Pair<HttpServer, ServerClient> {
        val srv = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        var i = 0
        srv.createContext("/api/analyze") { ex -> ex.requestBody.readBytes(); val b = """{"job_id":"j"}""".toByteArray(); ex.sendResponseHeaders(202, b.size.toLong()); ex.responseBody.use { it.write(b) } }
        srv.createContext("/api/jobs/j") { ex -> val b = jobBodies[minOf(i++, jobBodies.size - 1)].toByteArray(); ex.sendResponseHeaders(200, b.size.toLong()); ex.responseBody.use { it.write(b) } }
        srv.start()
        return srv to ServerClient("http://127.0.0.1:${srv.address.port}")
    }
    private class L : AnalysisRunner.Listener {
        val stages = java.util.concurrent.CopyOnWriteArrayList<String>()
        val latch = java.util.concurrent.CountDownLatch(1)
        @Volatile var done: JobStatus? = null
        @Volatile var err: String? = null
        override fun onStatus(s: JobStatus) { stages += s.stage }
        override fun onDone(s: JobStatus) { done = s; latch.countDown() }
        override fun onError(message: String) { err = message; latch.countDown() }
    }
    private val proj = ServerProject.build("x", 1.0, 1.0, null, null, "tile")

    @Test fun reportsStagesThenDone() {
        val (srv, c) = serve(listOf("""{"status":"running","stage":"climate"}""", """{"status":"running","stage":"claude"}""",
            """{"status":"done","stage":"done","result":{"summary":"ok"},"project":{"a":1}}"""))
        try {
            val l = L(); AnalysisRunner(c, pollMs = 5).start(proj, "", "both", emptyList(), l)
            assertTrue(l.latch.await(5, java.util.concurrent.TimeUnit.SECONDS))
            assertEquals(listOf("climate", "claude"), l.stages); assertEquals("ok", l.done!!.result!!.summary)
        } finally { srv.stop(0) }
    }

    @Test fun surfacesServerSideError() {
        val (srv, c) = serve(listOf("""{"status":"error","error":"Claude từ chối"}"""))
        try {
            val l = L(); AnalysisRunner(c, pollMs = 5).start(proj, "", "both", emptyList(), l)
            assertTrue(l.latch.await(5, java.util.concurrent.TimeUnit.SECONDS)); assertEquals("Claude từ chối", l.err)
        } finally { srv.stop(0) }
    }

    @Test fun cancelStopsPollingWithoutCallbacks() {
        val (srv, c) = serve(listOf("""{"status":"running","stage":"claude"}"""))
        try {
            val l = L(); val r = AnalysisRunner(c, pollMs = 5); r.start(proj, "", "both", emptyList(), l)
            Thread.sleep(100); r.cancel(); Thread.sleep(100)
            val n = l.stages.size; Thread.sleep(100)
            assertEquals(n, l.stages.size); assertNull(l.err); assertNull(l.done)
        } finally { srv.stop(0) }
    }
}
