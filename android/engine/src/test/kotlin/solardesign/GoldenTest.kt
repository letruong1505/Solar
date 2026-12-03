package solardesign

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.ByteArrayInputStream
import java.util.zip.ZipInputStream
import kotlin.test.Test
import kotlin.test.assertContains
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

private fun res(path: String) = GoldenTest::class.java.getResourceAsStream(path)!!.bufferedReader(Charsets.UTF_8).readText()

class GoldenTest {
    private val cat = Catalog.default()

    private fun run(name: String): BomResult {
        val p0 = parseProject(res("/golden/${name}_project.json"))
        // Khí hậu tự lấy: dùng dữ liệu NASA POWER thật đã lưu (3 năm) thay cho gọi mạng
        val p = p0.copy(site = ClimateService.resolveSite(p0.site, years = 3, endYear = 2023, httpGet = { res("/golden/nasa_hcm_2021_2023.json") }))
        return buildBom(autoDesign(p, cat), p, cat)
    }

    /** BOM Kotlin phải khớp từng dòng với bản Python (xuất JSON từ `solardesign design -f json`). */
    @Test
    fun matchesPythonBom() {
        for (name in listOf("house_10kwp", "factory_100kwp", "house_hcm_solar", "factory_flat_roof", "house_auto_climate")) {
            val gold = Json.parseToJsonElement(res("/golden/${name}_bom.json")).jsonObject
            val goldLines = gold["lines"]!!.jsonArray.map { it.jsonObject }
            val bom = run(name)
            assertEquals(goldLines.size, bom.lines.size, "$name: số dòng")
            goldLines.zip(bom.lines).forEachIndexed { i, (g, l) ->
                val where = "$name dòng ${i + 1} (${l.item})"
                assertEquals(g.str("category"), l.category, where)
                assertEquals(g.str("item"), l.item, where)
                assertEquals(g.str("description"), l.description, where)
                assertEquals(g["qty"]!!.jsonPrimitive.double, l.qty, 1e-9, where)
                assertEquals(g.str("unit"), l.unit, where)
                assertEquals(g.str("notes"), l.notes, where)
            }
            assertEquals(gold["warnings"]!!.jsonArray.map { it.jsonPrimitive.content }, bom.warnings, "$name: cảnh báo")
            assertEquals(gold["assumptions"]!!.jsonArray.map { it.jsonPrimitive.content }, bom.assumptions, "$name: giả định")
            val gs = gold["summary"]!!.jsonObject
            val numeric = listOf("dc_kwp", "ac_kw", "dc_ac_ratio", "strings", "modules_per_string", "annual_yield_kwh",
                "string_voc_cold_v", "lat", "lon", "utc_offset", "tilt_deg", "azimuth_deg", "orientation_factor",
                "optimal_tilt_deg", "orientation_loss_pct", "sun_noon_elev_summer_deg", "sun_noon_elev_winter_deg",
                "sun_noon_elev_equinox_deg", "day_length_summer_h", "day_length_winter_h", "row_pitch_m",
                "psh_kwh_m2_day", "tmin_c", "tmax_c")
            val gm = gs["monthly_kwh"]?.jsonArray?.map { it.jsonPrimitive.double }
            assertEquals(gm, (bom.summary["monthly_kwh"] as List<*>?)?.map { (it as Number).toDouble() }, "$name: sản lượng theo tháng")
            for (k in numeric) {
                if (k in gs) assertEquals(gs[k]!!.jsonPrimitive.double, (bom.summary[k] as Number).toDouble(), 1e-9, "$name: $k")
                else assertTrue(k !in bom.summary, "$name: Kotlin có khoá '$k' mà Python không có")
            }
        }
    }

    @Test
    fun wrongPhaseRejected() {
        val p = Project(system = SystemSpec(targetKwp = 10.0, phases = 3, moduleId = "GEN-550", inverterId = "GEN-1P-8K"))
        assertFailsWith<DesignException> { autoDesign(p, cat) }
    }

    @Test
    fun solarGeometry() {
        // chính ngọ: độ cao = 90 − |vĩ độ − xích vĩ|
        for (n in listOf(Solar.DAY_JUN_SOLSTICE, Solar.DAY_EQUINOX, Solar.DAY_DEC_SOLSTICE)) {
            assertEquals(90 - Math.abs(40.0 - Solar.declination(n)), Solar.sunPosition(40.0, n, 12.0).first, 1e-6)
        }
        val (_, am) = Solar.sunPosition(40.0, 355, 9.0)
        val (_, ap) = Solar.sunPosition(40.0, 355, 15.0)
        assertTrue(am in 90.0..180.0 && ap in 180.0..270.0)
        assertEquals(1.0, Solar.transpositionFactor(40.0, 0.0, 180.0), 1e-9)
        assertTrue(Solar.transpositionFactor(40.0, 30.0, 180.0) > Solar.transpositionFactor(40.0, 30.0, 0.0))
        assertEquals("05:41", Solar.fmtHour(Solar.dayInfo(10.78, 172, "x").sunriseSolar))
        assertEquals(null, Solar.analyze(Site(), ArrayPlane()))
        assertFailsWith<IllegalArgumentException> { Solar.analyze(Site(lat = 95.0, lon = 0.0), ArrayPlane()) }
    }

    @Test
    fun csvAndXlsxExport() {
        val bom = run("house_10kwp")
        val csv = String(BomExport.csv(bom), Charsets.UTF_8)
        assertTrue(csv.startsWith("﻿STT,"))
        assertContains(csv, "Tấm pin PV")
        java.io.File("build/tmp").mkdirs(); java.io.File("build/tmp/house.xlsx").writeBytes(BomExport.xlsx(bom))
        val names = mutableListOf<String>()
        ZipInputStream(ByteArrayInputStream(BomExport.xlsx(bom))).use { z ->
            generateSequence { z.nextEntry }.forEach { names += it.name }
        }
        assertContains(names, "xl/worksheets/sheet1.xml")
    }
}

private fun JsonObject.str(k: String) = this[k]!!.jsonPrimitive.content
