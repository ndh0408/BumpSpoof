package co.bumpspoof.companion

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.location.Criteria
import android.location.Location
import android.location.LocationManager
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject
import java.io.BufferedReader
import java.io.BufferedWriter
import java.io.IOException
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketException

/**
 * MockLocationService — protocol v2.
 *
 * Foreground service that:
 *  1. Registers GPS_PROVIDER as a test provider (needs "Select mock location
 *     app" pointing here — that is Android's rule, not ours)
 *  2. Listens on TCP :12345, LOOPBACK ONLY. adb forward reaches the device's
 *     own loopback; binding all interfaces would let anything on the phone's
 *     network push locations into it.
 *  3. Injects each frame via LocationManager.setTestProviderLocation()
 *
 * Wire protocol (JSON Lines, one object per \n):
 *   desktop → hello        {"type":"hello","protocol":2,"client_version":"2.1"}
 *   phone   → hello_ack    {"type":"hello_ack","protocol":2,
 *                           "companion_version": BuildConfig.VERSION_NAME}
 *   desktop → set_location {"type":"set_location","fix_id":124,"lat":…, …}
 *            Legacy v1 senders omit type/fix_id; the numeric fields still
 *            parse, and no ack is sent for them.
 *   phone   → ack          {"type":"ack","fix_id":124}
 *   phone   → error        {"type":"error","fix_id":124,"code":"PROVIDER_ERROR"}
 *
 * Honesty note: fixes injected through a test provider are flagged as mock by
 * Android itself. This service exists to deliver coordinates reliably, not to
 * disguise them.
 */
class MockLocationService : Service() {

    companion object {
        private const val TAG = "BumpSpoofCompanion"
        private const val PROVIDER = LocationManager.GPS_PROVIDER
        const val PORT = 12345
        const val PROTOCOL_VERSION = 2
        private const val CHANNEL_ID = "bumpspoof"
        private const val NOTIF_ID = 1

        /** Longest inbound line we will buffer before dropping the rest. */
        private const val MAX_LINE_BYTES = 64 * 1024
    }

    private lateinit var locationManager: LocationManager
    private var running = false
    private var serverThread: Thread? = null

    // ── lifecycle ─────────────────────────────────────────────────────────────

    override fun onCreate() {
        super.onCreate()
        locationManager = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        createChannel()
        startForeground(NOTIF_ID, buildNotif())
        setupProvider()
        startServer()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int =
        START_STICKY

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        running = false
        removeProvider()
        super.onDestroy()
    }

    // ── mock provider ─────────────────────────────────────────────────────────

    private fun setupProvider() {
        try { locationManager.removeTestProvider(PROVIDER) } catch (_: Exception) {}
        try {
            locationManager.addTestProvider(
                PROVIDER,
                /* requiresNetwork     */ false,
                /* requiresSatellite   */ false,
                /* requiresCell        */ false,
                /* hasMonetaryCost     */ false,
                /* supportsAltitude    */ true,
                /* supportsSpeed       */ true,
                /* supportsBearing     */ true,
                /* powerRequirement    */ Criteria.POWER_LOW,
                /* accuracy            */ Criteria.ACCURACY_FINE
            )
            locationManager.setTestProviderEnabled(PROVIDER, true)
            providerReady = true
        } catch (e: Exception) {
            // Chưa được chọn làm "mock location app" (hoặc ROM chặn). KHÔNG để
            // service chết: TCP server vẫn lên, mỗi fix sẽ trả error frame
            // PROVIDER_ERROR về desktop — đúng hợp đồng protocol v2.
            providerReady = false
            Log.w(TAG, "addTestProvider bị từ chối (mock location app chưa chọn?): "
                + e.javaClass.simpleName)
        }
    }

    /** True khi addTestProvider đã thành công ít nhất một lần. */
    @Volatile
    private var providerReady = false

    private fun removeProvider() {
        try { locationManager.removeTestProvider(PROVIDER) } catch (_: Exception) {}
        providerReady = false
    }

    /**
     * Thử đăng ký lại provider khi chưa sẵn sàng (người dùng vừa chọn app này
     * làm mock location). Trả true nếu lần thử này thành công.
     */
    private fun retrySetup(): Boolean {
        if (providerReady) return true
        setupProvider()
        return providerReady
    }

    // ── TCP server ────────────────────────────────────────────────────────────

    private fun startServer() {
        running = true
        serverThread = Thread {
            try {
                // Loopback only: adb forward dials 127.0.0.1 ON THE DEVICE, so
                // this is exactly as reachable to the PC as before, while LAN
                // neighbours get nothing.
                ServerSocket(PORT, 1, InetAddress.getLoopbackAddress()).use { server ->
                    Log.i(TAG, "Listening on 127.0.0.1:$PORT (v$PROTOCOL_VERSION)")
                    var backoffMs = 100L
                    while (running) {
                        try {
                            val client = server.accept()
                            backoffMs = 100L
                            Thread { handleClient(client) }
                                .apply { isDaemon = true }.start()
                        } catch (e: IOException) {
                            if (!running) break
                            Log.w(TAG, "accept() failed: ${e.javaClass.simpleName}")
                            try { Thread.sleep(backoffMs) } catch (_: InterruptedException) {}
                            backoffMs = (backoffMs * 2).coerceAtMost(5_000L)
                        }
                    }
                }
            } catch (e: Exception) {
                Log.e(TAG, "Server died", e)
            }
        }.apply { isDaemon = true; name = "mock-server"; start() }
    }

    private fun handleClient(socket: Socket) {
        var writer: BufferedWriter? = null
        try {
            socket.soTimeout = 0                       // a silent link is healthy
            socket.tcpNoDelay = true
            val reader = BufferedReader(
                InputStreamReader(socket.getInputStream(), Charsets.UTF_8),
                MAX_LINE_BYTES
            )
            writer = BufferedWriter(OutputStreamWriter(socket.getOutputStream(), Charsets.UTF_8))
            val sb = StringBuilder(MAX_LINE_BYTES)
            var oversized = false

            fun readLineCapped(): String? {
                sb.setLength(0)
                oversized = false
                while (true) {
                    val c = reader.read()
                    if (c == -1) {
                        // EOF with a partial (non-empty) line still yields it.
                        return if (sb.isEmpty() && !oversized) null else sb.toString()
                    }
                    if (c == '\n'.code) return sb.toString()
                    if (sb.length < MAX_LINE_BYTES) sb.append(c.toChar())
                    else oversized = true      // keep consuming, refuse the frame
                }
            }

            var line = readLineCapped()
            while (line != null && running) {
                when {
                    oversized -> writeError(writer, null, "OVERSIZED_FRAME")
                    line.isBlank() -> Unit                  // keep-alive newline
                    else -> handleFrame(line.trim(), writer)
                }
                line = readLineCapped()
            }
        } catch (_: SocketException) {
            // Peer hung up mid-frame: normal on reconnect, never fatal.
        } catch (e: IOException) {
            Log.w(TAG, "client io error: ${e.javaClass.simpleName}")
        } finally {
            try { socket.close() } catch (_: Exception) {}
        }
    }

    private fun handleFrame(line: String, writer: BufferedWriter?) {
        val json: JSONObject = try {
            JSONObject(line)
        } catch (_: Exception) {
            // Malformed JSON must not crash the provider loop.
            writeError(writer, null, "BAD_REQUEST")
            return
        }
        when (json.optString("type", "")) {
            "hello" -> {
                writeFrame(writer, JSONObject().apply {
                    put("type", "hello_ack")
                    put("protocol", PROTOCOL_VERSION)
                    put("companion_version", BuildConfig.VERSION_NAME)
                })
            }
            "set_location" -> {
                val fixId = if (json.has("fix_id")) json.optInt("fix_id") else -1
                val ok = if (providerReady || retrySetup()) injectLocation(json) else false
                if (ok && fixId >= 0) {
                    writeFrame(writer, JSONObject().apply {
                        put("type", "ack"); put("fix_id", fixId)
                    })
                } else if (!ok) {
                    writeError(writer, fixId, "PROVIDER_ERROR")
                }
                // v1 frames (no fix_id): stay fire-and-forget silent on success.
            }
            "" -> {
                // A legacy v1 frame: bare numbers, no envelope. Parse + inject,
                // reply nothing — an old desktop build would choke on input.
                if (json.has("lat") && json.has("lon")) {
                    injectLocation(json)
                } else {
                    writeError(writer, null, "BAD_REQUEST")
                }
            }
            else -> writeError(writer, json.optInt("fix_id", -1).takeIf { it >= 0 },
                               "UNKNOWN_TYPE")
        }
    }

    private fun writeError(writer: BufferedWriter?, fixId: Int?, code: String) {
        val obj = JSONObject().apply {
            put("type", "error")
            if (fixId != null && fixId >= 0) put("fix_id", fixId)
            put("code", code)
        }
        writeFrame(writer, obj)
    }

    private fun writeFrame(writer: BufferedWriter?, obj: JSONObject) {
        if (writer == null) return
        try {
            synchronized(writer) {
                writer.write(obj.toString())
                writer.write("\n")
                writer.flush()
            }
        } catch (_: IOException) {
            // Peer vanished between request and ack; the next connect retries.
        }
    }

    // ── location injection ────────────────────────────────────────────────────

    private fun injectLocation(json: JSONObject): Boolean {
        val loc = Location(PROVIDER).apply {
            latitude = json.getDouble("lat")
            longitude = json.getDouble("lon")
            altitude = json.optDouble("alt", 10.0)
            accuracy = json.optDouble("accuracy", 8.0).toFloat()
            bearing = json.optDouble("bearing", 0.0).toFloat()
            speed = json.optDouble("speed", 0.0).toFloat()
            time = System.currentTimeMillis()
            elapsedRealtimeNanos = SystemClock.elapsedRealtimeNanos()

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                bearingAccuracyDegrees = 1.0f
                speedAccuracyMetersPerSecond = 0.5f
                verticalAccuracyMeters = 2.0f
            }
        }

        try {
            locationManager.setTestProviderLocation(PROVIDER, loc)
            return true
        } catch (_: Exception) {
            // provider was removed externally (e.g. mock app re-selected);
            // re-add and retry once before reporting failure upward.
            setupProvider()
            return try {
                locationManager.setTestProviderLocation(PROVIDER, loc)
                true
            } catch (_: Exception) {
                false
            }
        }
    }

    // ── notification ──────────────────────────────────────────────────────────

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(
                CHANNEL_ID, "BumpSpoof", NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(ch)
        }
    }

    @Suppress("DEPRECATION")
    private fun buildNotif(): Notification {
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
            Notification.Builder(this, CHANNEL_ID)
        else
            Notification.Builder(this)

        return builder
            .setContentTitle("BumpSpoof Companion")
            .setContentText("Mock GPS active · listening :$PORT")
            .setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .build()
    }
}
