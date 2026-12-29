plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val signupHost = providers.environmentVariable("JM_REFERRAL_HOST").orElse("").get()
if (signupHost.isNotEmpty()) {
    require(signupHost.length <= 253 &&
        signupHost.matches(Regex("([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}"))) {
        "JM_REFERRAL_HOST must be a lowercase DNS host."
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
        if (signupHost.isNotEmpty()) manifestPlaceholders["jmReferralHost"] = signupHost
        versionCode = 1
        versionName = "0.1.0"
    }

    if (signupHost.isNotEmpty()) {
        for (variant in listOf("debug", "release")) {
            sourceSets.getByName(variant).manifest.srcFile("src/ReferralManifest.xml")
        }
    }

    buildFeatures {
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
