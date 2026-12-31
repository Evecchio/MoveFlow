package ar.com.monittour.central

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.launch
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicInteger

object LiveEventBus {
    private val _events = MutableSharedFlow<String>(extraBufferCapacity = 32)
    val events = _events.asSharedFlow()

    fun emit(type: String) {
        _events.tryEmit(type)
    }
}

class LiveSyncService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val api by lazy { MonitApi { SessionStore(this).serverUrl } }
    private var webSocket: WebSocket? = null
    private var reconnectJob: Job? = null
    private val notifCounter = AtomicInteger(100)
    @Volatile private var stopped = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ensureChannels()
        startForeground(1, buildStatusNotification("Conectado 24/7 a la Central"))
        connectWebSocket()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopped = true
            webSocket?.close(1000, "stopped")
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }
        return START_STICKY
    }

    override fun onDestroy() {
        stopped = true
        reconnectJob?.cancel()
        webSocket?.close(1000, "destroyed")
        scope.cancel()
        super.onDestroy()
    }

    private fun connectWebSocket() {
        if (stopped) return
        val token = SessionStore(this).token
        if (token.isBlank()) {
            stopSelf()
            return
        }
        val req = Request.Builder().url(api.buildAdminWsUrl(token)).build()
        webSocket?.cancel()
        webSocket = api.httpClient.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                LiveEventBus.emit("ws_connected")
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                handleEvent(text)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                scheduleReconnect()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                scheduleReconnect()
            }
        })
    }

    private fun scheduleReconnect() {
        if (stopped) return
        reconnectJob?.cancel()
        reconnectJob = scope.launch {
            delay(5000)
            connectWebSocket()
        }
    }

    private fun handleEvent(raw: String) {
        try {
            val json = JSONObject(raw)
            val type = json.optString("type", "")
            LiveEventBus.emit(type)

            when (type) {
                "booking_created", "booking_updated" -> {
                    val b = json.optJSONObject("booking") ?: return
                    val status = b.optString("status", "")
                    val name = b.optString("customer_name", "Pasajero")
                    val dest = b.optString("destination", "Traslado")
                    if (type == "booking_created" || status == "esperando_aprobacion" || status == "pendiente_despacho") {
                        val title = when (status) {
                            "esperando_aprobacion" -> "Aprobación pendiente · $name"
                            "pendiente_despacho" -> "Listo para despachar · $name"
                            else -> "Nuevo traslado · $name"
                        }
                        showAlertNotification(title, "$dest (${b.optString("formatted_price", "")})")
                    }
                }
                "new_message", "message_created" -> {
                    val m = json.optJSONObject("message") ?: return
                    if (m.optString("sender") == "customer") {
                        showAlertNotification("Nuevo mensaje de pasajero", m.optString("content", "").take(120))
                    }
                }
                "alert" -> {
                    showAlertNotification(
                        json.optString("title", "Alerta Monit Tour"),
                        json.optString("body", "Revisá la Central Operativa.")
                    )
                }
            }
        } catch (_: Exception) {
        }
    }

    private fun ensureChannels() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val statusCh = NotificationChannel(
                CHANNEL_STATUS,
                "Conexión Central 24/7",
                NotificationManager.IMPORTANCE_MIN
            ).apply {
                description = "Mantiene Monit Tour conectado para recibir avisos sin Google Play"
                setShowBadge(false)
            }
            val alertCh = NotificationChannel(
                CHANNEL_ALERTS,
                "Alertas y Traslados",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Nuevas consultas, aprobaciones y mensajes de pasajeros"
                enableVibration(true)
            }
            nm.createNotificationChannel(statusCh)
            nm.createNotificationChannel(alertCh)
        }
    }

    private fun openAppPendingIntent(): PendingIntent {
        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        return PendingIntent.getActivity(
            this, 0, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }

    private fun buildStatusNotification(text: String): Notification {
        val brand = SessionStore(this).tenantName
        return NotificationCompat.Builder(this, CHANNEL_STATUS)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle("$brand · 24/7")
            .setContentText(text)
            .setOngoing(true)
            .setSilent(true)
            .setContentIntent(openAppPendingIntent())
            .build()
    }

    private fun showAlertNotification(title: String, body: String) {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val notif = NotificationCompat.Builder(this, CHANNEL_ALERTS)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setDefaults(NotificationCompat.DEFAULT_ALL)
            .setContentIntent(openAppPendingIntent())
            .build()
        nm.notify(notifCounter.incrementAndGet(), notif)
    }

    companion object {
        const val CHANNEL_STATUS = "monit_status"
        const val CHANNEL_ALERTS = "monit_alerts"
        const val ACTION_STOP = "ar.com.monittour.central.STOP_SYNC"

        fun start(context: Context) {
            val intent = Intent(context, LiveSyncService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            val intent = Intent(context, LiveSyncService::class.java).apply { action = ACTION_STOP }
            context.startService(intent)
        }
    }
}
