plugins {
    id("com.android.application")
    kotlin("android")
}
android {
    namespace = "app.polaris.dualaccount"
    compileSdk = 36
    defaultConfig {
        applicationId = "app.polaris.dualaccount"
        minSdk = 28
        targetSdk = 34
        versionCode = 10
        versionName = "1.0"
    }
    signingConfigs {
        getByName("debug") {
            storeFile = rootProject.file("polaris.jks")
            storePassword = "android"
            keyAlias = "polarisdebug"
            keyPassword = "android"
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_21
        targetCompatibility = JavaVersion.VERSION_21
    }
    packaging { resources.excludes += setOf("META-INF/DEPENDENCIES", "META-INF/LICENSE", "META-INF/LICENSE.txt", "META-INF/NOTICE", "META-INF/NOTICE.txt", "META-INF/INDEX.LIST", "META-INF/io.netty.versions.properties") }
}
kotlin { jvmToolchain(21) }
dependencies {
    implementation(project(":innertube"))
    implementation("androidx.media3:media3-exoplayer:1.8.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    testImplementation("junit:junit:4.13.2")
}
