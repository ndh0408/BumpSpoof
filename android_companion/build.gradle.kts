// Root build file. The Android plugin version is declared here once; the app
// module keeps its own SDK/versions so a release bump only ever touches one
// place (and tests/test_release_metadata.py guards versionName against
// core.__version__).
plugins {
    id("com.android.application") version "8.5.2" apply false
    id("org.jetbrains.kotlin.android") version "1.9.24" apply false
}
