# Companion APK (bundled resource)

Drop the built companion APK here as `bumpspoof-companion.apk` and it ships
with the desktop app; `AndroidTransport._auto_install_companion()` then
installs it automatically over adb on first connect.

Build it from source:

    cd android_companion
    gradle assembleRelease          # or assembleDebug for a debug-keyed APK

Copy the artifact:

    cp app/build/outputs/apk/release/app-release.apk \
       core/resources/android/bumpspoof-companion.apk

CI builds the same project on every push and uploads the APK as an artifact
(see .github/workflows/ci.yml). Release signing uses the BUMPSPOOF_KEYSTORE*
environment variables when present; without them the build falls back to the
debug key. Never commit a keystore.

This directory is package data of `core` (pyproject.toml), so a wheel install
finds it at exactly the same relative path as a git checkout — that is what
lets `core.resources.find_companion_apk()` use one candidate path everywhere.
