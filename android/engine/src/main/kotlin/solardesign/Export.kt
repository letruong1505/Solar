package solardesign

import java.io.ByteArrayOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

val BOM_HEADERS = listOf("STT", "Hạng mục", "Vật tư", "Mô tả / quy cách", "SL", "ĐVT", "Đơn giá", "Thành tiền", "Ghi chú")

private fun num(x: Double) = if (x == Math.rint(x)) x.toLong().toString() else x.toString()

private fun rows(bom: BomResult): List<List<String>> = bom.lines.mapIndexed { i, l ->
    listOf((i + 1).toString(), l.category, l.item, l.description, num(l.qty), l.unit,
        l.unitPrice?.let(::num) ?: "", l.total?.let(::num) ?: "", l.notes)
}

object BomExport {
    /** CSV UTF-8 có BOM để Excel đọc đúng tiếng Việt. */
    fun csv(bom: BomResult): ByteArray {
        fun esc(s: String) = if (s.any { it in ",\"\n\r" }) "\"" + s.replace("\"", "\"\"") + "\"" else s
        val sb = StringBuilder("﻿")
        sb.append(BOM_HEADERS.joinToString(",") { esc(it) }).append("\r\n")
        rows(bom).forEach { sb.append(it.joinToString(",") { c -> esc(c) }).append("\r\n") }
        bom.total?.let {
            sb.append(listOf("", "", "", "", "", "", "TỔNG", num(it), "${bom.currency}; ${bom.unpricedCount} dòng chưa có giá")
                .joinToString(",") { c -> esc(c) }).append("\r\n")
        }
        return sb.toString().toByteArray(Charsets.UTF_8)
    }

    fun markdown(bom: BomResult): ByteArray {
        val s = bom.summary
        val out = mutableListOf(
            "# BOM – ${s["project"]}", "",
            "- Công suất DC: **${s["dc_kwp"]} kWp** (${s["modules"]} × ${s["module"]})",
            "- Inverter: ${s["inverter"]} (AC ${s["ac_kw"]} kW, DC/AC ${s["dc_ac_ratio"]})",
            "- Cấu hình: ${s["strings"]} string × ${s["modules_per_string"]} tấm (Voc lạnh ${s["string_voc_cold_v"]} V)",
            "- Sản lượng ước tính: ~${s["annual_yield_kwh"]} kWh/năm", "",
        )
        if ("tilt_deg" in s) {
            out.add(out.size - 1, "- Mặt pin: nghiêng ${s["tilt_deg"]}°, hướng ${s["azimuth_deg"]}° (hệ số hướng ${s["orientation_factor"]}; " +
                "tối ưu ${s["optimal_tilt_deg"]}°). Mặt trời chính ngọ cao ${s["sun_noon_elev_winter_deg"]}° (đông chí) – ${s["sun_noon_elev_summer_deg"]}° (hạ chí)")
        }
        if (bom.warnings.isNotEmpty()) { out += "## Cảnh báo"; bom.warnings.forEach { out += "- ⚠️ $it" }; out += "" }
        out += "| ${BOM_HEADERS.joinToString(" | ")} |"
        out += "|" + "---|".repeat(BOM_HEADERS.size)
        rows(bom).forEach { out += "| " + it.joinToString(" | ") { c -> c.replace("|", "/") } + " |" }
        bom.total?.let { out += "\n**Tổng: $it ${bom.currency}** (${bom.unpricedCount} dòng chưa có giá)" }
        out += ""; out += "## Giả định"; bom.assumptions.forEach { out += "- $it" }
        return (out.joinToString("\n") + "\n").toByteArray(Charsets.UTF_8)
    }

    /** XLSX tối giản (không cần thư viện ngoài): 1 sheet BOM, cột Thành tiền là công thức. */
    fun xlsx(bom: BomResult): ByteArray {
        fun xml(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;")
        fun str(ref: String, s: String) = """<c r="$ref" t="inlineStr"><is><t xml:space="preserve">${xml(s)}</t></is></c>"""
        fun numc(ref: String, v: Double) = """<c r="$ref"><v>${num(v)}</v></c>"""
        fun fml(ref: String, f: String, cached: Double?) =
            """<c r="$ref"><f>${xml(f)}</f>${cached?.let { "<v>${num(it)}</v>" } ?: ""}</c>"""
        val cols = "ABCDEFGHI"
        val sb = StringBuilder()
        sb.append("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">""")
        sb.append("""<cols><col min="1" max="1" width="5" customWidth="1"/><col min="2" max="2" width="24" customWidth="1"/><col min="3" max="3" width="34" customWidth="1"/><col min="4" max="4" width="52" customWidth="1"/><col min="5" max="6" width="8" customWidth="1"/><col min="7" max="8" width="14" customWidth="1"/><col min="9" max="9" width="48" customWidth="1"/></cols><sheetData>""")
        sb.append("""<row r="1">""")
        BOM_HEADERS.forEachIndexed { i, h -> sb.append(str("${cols[i]}1", h)) }
        sb.append("</row>")
        bom.lines.forEachIndexed { i, l ->
            val r = i + 2
            sb.append("""<row r="$r">""")
            sb.append(numc("A$r", (i + 1).toDouble()))
            sb.append(str("B$r", l.category)).append(str("C$r", l.item)).append(str("D$r", l.description))
            sb.append(numc("E$r", l.qty)).append(str("F$r", l.unit))
            sb.append(l.unitPrice?.let { numc("G$r", it) } ?: "")
            sb.append(fml("H$r", """IF(G$r="","",E$r*G$r)""", l.total))
            sb.append(str("I$r", l.notes))
            sb.append("</row>")
        }
        val last = bom.lines.size + 1
        val tr = last + 1
        sb.append("""<row r="$tr">""").append(str("G$tr", "TỔNG")).append(fml("H$tr", "SUM(H2:H$last)", bom.total ?: 0.0))
            .append(str("I$tr", bom.currency)).append("</row></sheetData></worksheet>")

        val files = linkedMapOf(
            "[Content_Types].xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>""",
            "_rels/.rels" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>""",
            "xl/workbook.xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="BOM" sheetId="1" r:id="rId1"/></sheets><calcPr fullCalcOnLoad="1"/></workbook>""",
            "xl/_rels/workbook.xml.rels" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>""",
            "xl/worksheets/sheet1.xml" to sb.toString(),
        )
        val bos = ByteArrayOutputStream()
        ZipOutputStream(bos).use { z ->
            files.forEach { (name, content) -> z.putNextEntry(ZipEntry(name)); z.write(content.toByteArray(Charsets.UTF_8)); z.closeEntry() }
        }
        return bos.toByteArray()
    }
}
