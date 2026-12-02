package com.solardesign.app

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import solardesign.BomExport
import solardesign.BomResult
import java.io.File

enum class ExportFormat(val ext: String, val mime: String) {
    XLSX("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    CSV("csv", "text/csv"),
    MD("md", "text/markdown"),
}

/** Ghi file vào cache rồi mở hộp thoại chia sẻ của Android (Zalo, email, Drive...). */
fun shareBom(context: Context, bom: BomResult, projectName: String, format: ExportFormat) {
    val bytes = when (format) {
        ExportFormat.XLSX -> BomExport.xlsx(bom)
        ExportFormat.CSV -> BomExport.csv(bom)
        ExportFormat.MD -> BomExport.markdown(bom)
    }
    val safe = projectName.replace(Regex("[^\\p{L}\\p{N}_-]+"), "_").trim('_').ifEmpty { "bom" }
    val dir = File(context.cacheDir, "exports").apply { mkdirs() }
    val file = File(dir, "${safe}_bom.${format.ext}").also { it.writeBytes(bytes) }
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = format.mime
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(send, "Chia sẻ BOM"))
}
