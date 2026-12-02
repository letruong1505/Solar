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
        val p = parseProject(res("/golden/${name}_project.json"))
        return buildBom(autoDesign(p, cat), p, cat)
    }

    /** BOM Kotlin phải khớp từng dòng với bản Python (xuất JSON từ `solardesign design -f json`). */
    @Test
    fun matchesPythonBom() {
        for (name in listOf("house_10kwp", "factory_100kwp")) {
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
            val gs = gold["summary"]!!.jsonObject
            for (k in listOf("dc_kwp", "ac_kw", "dc_ac_ratio", "strings", "modules_per_string", "annual_yield_kwh", "string_voc_cold_v")) {
                assertEquals(gs[k]!!.jsonPrimitive.double, (bom.summary[k] as Number).toDouble(), 1e-9, "$name: $k")
            }
        }
    }

    @Test
    fun wrongPhaseRejected() {
        val p = Project(system = SystemSpec(targetKwp = 10.0, phases = 3, moduleId = "GEN-550", inverterId = "GEN-1P-8K"))
        assertFailsWith<DesignException> { autoDesign(p, cat) }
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
