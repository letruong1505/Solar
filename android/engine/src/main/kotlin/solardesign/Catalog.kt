package solardesign

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Serializable
data class BosOverride(
    val item: String? = null,
    val description: String? = null,
    val unit: String? = null,
    val price: Double? = null,
    val notes: String? = null,
)

@Serializable
private data class CatalogFile(
    val currency: String = "USD",
    val modules: List<PVModule> = emptyList(),
    val inverters: List<Inverter> = emptyList(),
    val bos: Map<String, BosOverride> = emptyMap(),
)

class Catalog(
    val currency: String,
    val modules: Map<String, PVModule>,
    val inverters: Map<String, Inverter>,
    val bos: Map<String, BosOverride>,
) {
    fun module(id: String?): PVModule =
        if (id == null) modules.values.first() else modules[id] ?: error("Không có tấm pin '$id' trong catalog")

    fun inverter(id: String): Inverter = inverters[id] ?: error("Không có inverter '$id' trong catalog")

    companion object {
        private val json = Json { ignoreUnknownKeys = true }

        fun parse(text: String): Catalog {
            val c = json.decodeFromString<CatalogFile>(text)
            return Catalog(
                c.currency,
                c.modules.associateBy { it.id },
                c.inverters.associateBy { it.id },
                c.bos,
            )
        }

        /** Catalog mẫu đóng gói trong resources (cùng file với bản Python). */
        fun default(): Catalog =
            parse(Catalog::class.java.getResourceAsStream("/catalog.json")!!.bufferedReader(Charsets.UTF_8).readText())
    }
}

fun parseProject(text: String): Project =
    Json { ignoreUnknownKeys = false }.decodeFromString(Project.serializer(), text)
