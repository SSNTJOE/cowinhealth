plugins {
    id("com.android.application")
}

android {
    namespace = "com.tube.healthing"
    compileSdk = 36
    defaultConfig {
        applicationId = "com.tube.healthing"
        minSdk = 26
        targetSdk = 36
        versionCode = 129
        versionName = "1.29"
    }
    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        viewBinding = true
        buildConfig = true
    }
}

/** Fail the build if a branch overlay wiped HIRE-108 designer email gates. */
tasks.register("assertDesignerGates") {
    doLast {
        val access = file("src/main/java/com/tube/healthing/DesignerAccess.kt").readText(Charsets.UTF_8)
        val main = file("src/main/java/com/tube/healthing/MainActivity.kt").readText(Charsets.UTF_8)
        val layout = file("src/main/res/layout/activity_main.xml").readText(Charsets.UTF_8)
        val norm = main.replace("\r\n", "\n")
        fun req(ok: Boolean, msg: String) {
            if (!ok) throw GradleException("Designer gate missing (HIRE-108): $msg")
        }
        req(access.contains("cowin.parts@gmail.com"), "DesignerAccess.DESIGNER_EMAIL")
        req(access.contains("canShowDesignerUi"), "DesignerAccess.canShowDesignerUi")
        req(access.contains("canShowPulseUi"), "DesignerAccess.canShowPulseUi")
        req(!access.contains("BuildConfig.DEBUG"), "DesignerAccess must not read BuildConfig.DEBUG itself")
        req(main.contains("DesignerAccess.canShowDesignerUi"), "MainActivity must call DesignerAccess")
        req(main.contains("DesignerAccess.canShowPulseUi"), "MainActivity must call canShowPulseUi")
        req(main.contains("canShowDetailExpand()"), "MainActivity.canShowDetailExpand")
        req(main.contains("canShowPulseMeasure()"), "MainActivity.canShowPulseMeasure")
        req(main.contains("rememberLoggedInEmail"), "MainActivity.rememberLoggedInEmail")
        req(main.contains("clearLoggedInEmail"), "MainActivity.clearLoggedInEmail")
        req(main.contains("refreshDesignerOnlyUi"), "MainActivity.refreshDesignerOnlyUi")
        // Pulse: release always hide; debug requires designer email (never DEBUG alone).
        req(
            Regex("""canShowPulseMeasure\(\)[\s\S]{0,160}DesignerAccess\.canShowPulseUi\(\s*BuildConfig\.DEBUG""")
                .containsMatchIn(norm),
            "canShowPulseMeasure must use DesignerAccess.canShowPulseUi(BuildConfig.DEBUG, …)",
        )
        req(
            !Regex("""fun canShowPulseMeasure\(\)[\s\S]{0,80}=\s*BuildConfig\.DEBUG\s*(//|/\*|$)""")
                .containsMatchIn(norm),
            "canShowPulseMeasure must not unlock on BuildConfig.DEBUG alone",
        )
        req(
            Regex("""android:id="@\+id/openPulse"[\s\S]*?android:visibility="gone"""")
                .containsMatchIn(layout.replace("\r\n", "\n")),
            "activity_main openPulse must start visibility=gone",
        )
        req(
            Regex("""android:id="@\+id/faceDetailToggle"[\s\S]*?android:visibility="gone"""")
                .containsMatchIn(layout.replace("\r\n", "\n")),
            "faceDetailToggle must start visibility=gone",
        )
        req(
            Regex("""android:id="@\+id/tongueDetailToggle"[\s\S]*?android:visibility="gone"""")
                .containsMatchIn(layout.replace("\r\n", "\n")),
            "tongueDetailToggle must start visibility=gone",
        )
    }
}
tasks.named("preBuild").configure { dependsOn("assertDesignerGates") }

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.constraintlayout:constraintlayout:2.2.0")
    implementation("androidx.camera:camera-core:1.4.1")
    implementation("androidx.camera:camera-camera2:1.4.1")
    implementation("androidx.camera:camera-lifecycle:1.4.1")
    implementation("androidx.camera:camera-view:1.4.1")
    implementation("androidx.health.connect:connect-client:1.1.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.google.android.gms:play-services-location:21.3.0")
    implementation("com.github.PhilJay:MPAndroidChart:v3.1.0")
}
