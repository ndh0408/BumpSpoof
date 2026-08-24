package co.bumpspoof.companion

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Launcher + quyền runtime.
 *
 * Android 14+ không cho startForegroundService(type=location) khi app chưa có
 * ACCESS_FINE_LOCATION cấp runtime — service sẽ crash ngay trong onCreate.
 * MainActivity vì thế xin quyền TRƯỚC rồi mới start service; từ chối thì hiện
 * hướng dẫn thay vì để service chết im lặng.
 */
class MainActivity : Activity() {

    private lateinit var status: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        status = TextView(this).apply {
            textSize = 15f
            setPadding(48, 96, 48, 48)
        }
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(status)
        }
        setContentView(layout)
        paint()
        ensureService()
    }

    override fun onResume() {
        super.onResume()
        paint()
        ensureService()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int, permissions: Array<out String>, results: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (requestCode == REQ_PERMS) {
            paint()
            ensureService()
        }
    }

    private fun hasLocation(): Boolean =
        checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED

    private fun paint() {
        status.text = if (hasLocation()) {
            """
BumpSpoof Companion ${BuildConfig.VERSION_NAME}

Status: Mock GPS active on :${MockLocationService.PORT} (loopback only)
Protocol: v${MockLocationService.PROTOCOL_VERSION} — handshake + per-fix ACK

Setup (one-time):
  Developer Options
  → Select mock location app
  → BumpSpoof Companion

Then connect USB + start BumpSpoof on PC.
            """.trimIndent()
        } else {
            """
BumpSpoof Companion ${BuildConfig.VERSION_NAME}

Cần quyền Vị trí để chạy dịch vụ nền (Android 14+).
Bấm "Allow" ở hộp thoại vừa hiện, hoặc:
  Settings → Apps → BumpSpoof Companion → Permissions → Location → Allow
            """.trimIndent()
        }
    }

    private fun ensureService() {
        if (!hasLocation()) {
            requestPermissions(
                arrayOf(
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION,
                ), REQ_PERMS
            )
            return
        }
        startForegroundService(Intent(this, MockLocationService::class.java))
    }

    companion object {
        private const val REQ_PERMS = 1
    }
}
