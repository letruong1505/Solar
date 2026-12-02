plugins {
    kotlin("jvm")
    kotlin("plugin.serialization")
}

dependencies {
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    testImplementation(kotlin("test"))
}

// Dùng chung catalog.json với bản Python.
sourceSets.main { resources.srcDir("../../solardesign/data") }
tasks.test { useJUnitPlatform() }
