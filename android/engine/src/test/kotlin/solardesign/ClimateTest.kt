package solardesign

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

private fun res(path: String) = ClimateTest::class.java.getResourceAsStream(path)!!.bufferedReader(Charsets.UTF_8).readText()

class ClimateTest {
    private val raw = res("/golden/nasa_hcm_2021_2023.json")
    private val expected = Json.parseToJsonElement(res("/golden/nasa_hcm_2021_2023_expected.json")).jsonObject

    @Test
    fun parseMatchesPython() {
        val c = ClimateService.parseDaily(raw, 10.78, 106.7, 2021, 2023)
        assertEquals(expected["psh_annual"]!!.jsonPrimitive.double, c.pshAnnual, 1e-9)
        assertEquals(expected["tmin_abs"]!!.jsonPrimitive.double, c.tminAbs, 1e-9)
        assertEquals(expected["tmax_abs"]!!.jsonPrimitive.double, c.tmaxAbs, 1e-9)
        assertEquals(expected["psh_monthly"]!!.jsonArray.map { it.jsonPrimitive.double }, c.pshMonthly)
        assertEquals(expected["end_year"]!!.jsonPrimitive.int, c.endYear)
    }

    @Test
    fun designTemperaturesRoundLikePython() {
        // 41.55 + 2 = 43.55 → Python round(...,1) = 43.5 (giá trị nhị phân hơi nhỏ hơn 43.55)
        val c = ClimateService.parseDaily(raw, 10.78, 106.7, 2021, 2023)
        assertEquals(43.5, c.tmaxDesign)
        assertEquals(12.7, c.tminDesign)
    }

    @Test
    fun urlUsesCoordinates() {
        val u = ClimateService.buildUrl(10.78, 106.7, 2006, 2025)
        assertTrue("latitude=10.7800" in u && "longitude=106.7000" in u && "start=20060101" in u && "end=20251231" in u)
    }

    @Test
    fun badPayloadsRejected() {
        for (bad in listOf("not json", "{}", """{"properties":{"parameter":{}}}""")) {
            assertFailsWith<ClimateException> { ClimateService.parseDaily(bad, 0.0, 0.0, 2021, 2023) }
        }
    }

    @Test
    fun cacheAvoidsSecondRequest() {
        val dir = Files.createTempDirectory("climate").toFile()
        var calls = 0
        val get = { _: String -> calls++; raw }
        val a = ClimateService.fetch(10.78, 106.7, years = 3, endYear = 2023, httpGet = get, cacheDir = dir)
        val b = ClimateService.fetch(10.78, 106.7, years = 3, endYear = 2023, httpGet = get, cacheDir = dir)
        assertEquals(a, b)
        assertEquals(1, calls)
        ClimateService.fetch(10.78, 106.7, years = 3, endYear = 2023, httpGet = get, cacheDir = dir, useCache = false)
        assertEquals(2, calls)
    }

    @Test
    fun resolveKeepsManualValues() {
        val get = { _: String -> raw }
        val s = ClimateService.resolveSite(Site(lat = 10.78, lon = 106.7, psh = 4.0), years = 3, endYear = 2023, httpGet = get)
        assertEquals(4.0, s.psh)
        assertEquals(null, s.pshMonthly)
        assertEquals(12.7, s.tminC)
        val full = Site(lat = 10.78, lon = 106.7, psh = 4.0, tminC = 10.0, tmaxC = 40.0)
        assertTrue(ClimateService.resolveSite(full, httpGet = { error("không được gọi mạng") }) === full)
        assertFailsWith<ClimateException> { ClimateService.resolveSite(Site(), httpGet = get) }
        assertFailsWith<ClimateException> { ClimateService.fetch(95.0, 0.0, httpGet = get) }
    }

    @Test
    fun designRequiresClimate() {
        val p = parseProject(res("/golden/house_auto_climate_project.json"))
        assertFailsWith<DesignException> { autoDesign(p, Catalog.default()) }
    }
}
