plugins {
    kotlin("jvm")
    kotlin("plugin.serialization")
}

// Target Java 17 bytecode (what Android's D8 expects) using whatever JDK runs Gradle.
java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

dependencies {
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    testImplementation(kotlin("test"))
}

tasks.test {
    useJUnitPlatform()
    // Integration tests run against a live backend only when SENTINEL_API_URL is set.
    environment("SENTINEL_API_URL", System.getenv("SENTINEL_API_URL") ?: "")
    testLogging { events("passed", "skipped", "failed"); showStandardStreams = false }
}
