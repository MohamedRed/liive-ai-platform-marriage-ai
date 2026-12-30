plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val preview = listOf("JM_SANDBOX_PROJECT", "JM_SANDBOX_WEB_KEY", "JM_REFERRAL_HOST",
    "JM_PHONE_SANDBOX_PROJECT", "JM_VOICE_SANDBOX_HOST", "JM_VIDEO_SANDBOX_HOST")
    .none { providers.environmentVariable(it).orElse("").get().isNotEmpty() }
val signupHost = providers.environmentVariable("JM_REFERRAL_HOST").orElse("").get()
val videoHost = providers.environmentVariable("JM_VIDEO_SANDBOX_HOST").orElse("").get()
for (host in listOf(signupHost, videoHost).filter { it.isNotEmpty() }) {
    require(host.length <= 253 &&
        host.matches(Regex("([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}"))) {
        "Referral and video hosts must be lowercase DNS names."
    }
}

android {
    namespace = "com.justmarriage"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.justmarriage"
        minSdk = 26
        targetSdk = 35
        resValue("string", "jm_sandbox_project", providers.environmentVariable("JM_SANDBOX_PROJECT").orElse("").get())
        resValue("string", "jm_sandbox_web_key", providers.environmentVariable("JM_SANDBOX_WEB_KEY").orElse("").get())
        resValue("string", "jm_voice_sandbox_host", providers.environmentVariable("JM_VOICE_SANDBOX_HOST").orElse("").get())
        resValue("string", "jm_deletion_sandbox_project",
            providers.environmentVariable("JM_DELETION_SANDBOX_PROJECT").orElse("").get())
        resValue("string", "jm_referral_host", signupHost)
        resValue("string", "jm_video_sandbox_host", videoHost)
        resValue("string", "jm_phone_sandbox_project", providers.environmentVariable("JM_PHONE_SANDBOX_PROJECT").orElse("").get())
        resValue("string", "jm_phone_app_id", providers.environmentVariable("JM_PHONE_APP_ID").orElse("").get())
        if (signupHost.isNotEmpty()) manifestPlaceholders["jmReferralHost"] = signupHost
        versionCode = 1
        versionName = "0.1.0"
    }

    if (videoHost.isNotEmpty()) {
        val template = layout.projectDirectory.file("src/main/AndroidManifest.xml")
        val manifest = layout.buildDirectory.file("generated/video/AndroidManifest.xml")
        val enableVideo = tasks.register("enableSandboxCamera") {
            inputs.file(template)
            outputs.file(manifest)
            doLast {
                val marker = """android.permission.CAMERA" tools:node="remove""""
                val xml = template.asFile.readText()
                require(marker in xml)
                manifest.get().asFile.apply {
                    parentFile.mkdirs()
                    writeText(xml.replace(marker, "android.permission.CAMERA\""))
                }
            }
        }
        tasks.named("preBuild").configure { dependsOn(enableVideo) }
        sourceSets.getByName("main").manifest.srcFile(manifest)
    }

    if (signupHost.isNotEmpty()) {
        for (variant in listOf("debug", "release")) {
            sourceSets.getByName(variant).manifest.srcFile("src/ReferralManifest.xml")
        }
    }

    if (preview) sourceSets.getByName("debug").manifest.srcFile("src/PreviewManifest.xml")
    buildTypes {
        debug { buildConfigField("boolean", "VISUAL_PREVIEW", preview.toString()) }
        release { buildConfigField("boolean", "VISUAL_PREVIEW", "false") }
    }
    buildFeatures {
        buildConfig = true
        compose = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation("io.livekit:livekit-android:2.32.0")
    implementation("com.google.firebase:firebase-auth:23.2.1")
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")

    debugImplementation("androidx.compose.ui:ui-tooling")
}
