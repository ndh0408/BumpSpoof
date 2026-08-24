import java.lang.System

fun keystoreConfigured(): Boolean = System.getenv("BUMPSPOOF_KEYSTORE") != null

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "co.bumpspoof.companion"
    compileSdk = 34

    defaultConfig {
        applicationId = "co.bumpspoof.companion"
        // MUST mirror core/__init__.py:__version__ (single source of truth).
        // Guarded by tests/test_release_metadata.py — do not edit alone.
        versionCode = 3
        versionName = "2.1.0"
        minSdk = 24
        targetSdk = 34
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    signingConfigs {
        // Release signing comes from CI secrets when present; without them the
        // release build falls back to the debug key so `gradle assembleRelease`
        // still produces an installable APK on a fresh checkout. Never commit
        // a keystore or its passwords.
        create("release") {
            val storePath = System.getenv("BUMPSPOOF_KEYSTORE")
            if (storePath != null) {
                storeFile = file(storePath)
                storePassword = System.getenv("BUMPSPOOF_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("BUMPSPOOF_KEY_ALIAS")
                keyPassword = System.getenv("BUMPSPOOF_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            if (keystoreConfigured()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }
}

dependencies {
}
