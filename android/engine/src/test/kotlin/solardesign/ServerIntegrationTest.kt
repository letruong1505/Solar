package solardesign

import kotlinx.serialization.json.*
import kotlin.test.*

/** Chỉ chạy khi đặt SOLAR_SERVER_URL (vd chạy `python tests/fake_server.py` rồi SOLAR_SERVER_URL=http://127.0.0.1:8799). */
class ServerIntegrationTest {
    @Test fun endToEndAgainstPythonServer() {
        val url = System.getenv("SOLAR_SERVER_URL") ?: return
        val c = ServerClient(url, "tok")
        assertTrue(c.health())
        // psh/tmin/tmax nhập tay để không cần mạng NASA — qua JSON thô vì ServerProject.build không có trường này
        val base = ServerProject.build("An House", 18.9225, 105.4003, 225.0, 32.0, "tile", monthlyKwh = 475.0)
        val proj = JsonObject(base + ("site" to buildJsonObject {
            put("lat", 18.9225); put("lon", 105.4003)
            put("tmin_c", 4.0); put("tmax_c", 43.2); put("psh", 3.94)
        }))
        val id = c.startAnalysis(proj, "thử", "both", emptyList())
        var s = c.poll(id)
        val stages = mutableSetOf<String>()
        repeat(200) { if (s.status == "running") { stages += s.stage; Thread.sleep(50); s = c.poll(id) } }
        assertEquals("done", s.status, s.error)
        assertEquals(10, s.verification["storage"]!!.modules)
        assertEquals("1 x 7", s.verification["no_storage"]!!.strings)
        val zip = c.buildPackage(s.project!!, "pricebook")
        assertEquals(0x50, zip[0].toInt()); assertEquals(0x4b, zip[1].toInt()) // "PK"
        assertTrue(zip.size > 10_000)
    }
}
