/*
 * SENTINEL Android companion.
 *  :core  pure Kotlin/JVM: capture policy, fingerprinting, API client, sync engine. Unit-tested anywhere.
 *  :app   Android shell: NotificationListenerService, Room outbox, WorkManager, Compose UI.
 *
 * :app is only included when an Android SDK is available (Android Studio sets sdk.dir in
 * local.properties; CI sets ANDROID_HOME), so `gradle :core:test` works on any JDK machine.
 */
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
    plugins {
        kotlin("jvm") version "2.0.21"
        kotlin("plugin.serialization") version "2.0.21"
        kotlin("android") version "2.0.21"
        kotlin("plugin.compose") version "2.0.21"
        id("com.android.application") version "8.7.3"
        id("com.google.devtools.ksp") version "2.0.21-1.0.28"
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "sentinel-android"
include(":core")

val localProps = java.util.Properties().apply {
    val f = file("local.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
val hasAndroidSdk = localProps.getProperty("sdk.dir") != null ||
    System.getenv("ANDROID_HOME") != null || System.getenv("ANDROID_SDK_ROOT") != null
if (hasAndroidSdk) include(":app") else logger.lifecycle("No Android SDK found: building :core only.")
