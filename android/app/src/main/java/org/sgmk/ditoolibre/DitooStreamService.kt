package org.sgmk.ditoolibre

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.content.ContextCompat

/**
 * Lightweight Foreground Service keeping Bluetooth SPP & live streaming alive
 * when the user switches to another app (e.g. Spotify) or locks the phone.
 */
class DitooStreamService : Service() {

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }

        val label = intent?.getStringExtra(EXTRA_LABEL) ?: "Streaming to Ditoo"
        ensureChannel()
        val openIntent = Intent(this, MainActivity::class.java).apply {
            this.flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val piFlags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        val pendingOpen = PendingIntent.getActivity(this, 0, openIntent, piFlags)

        val notif = Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("ditoo-libre active")
            .setContentText(label)
            .setSmallIcon(R.drawable.ic_launcher)
            .setOngoing(true)
            .setContentIntent(pendingOpen)
            .build()

        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                startForeground(
                    NOTIF_ID,
                    notif,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE,
                )
            } else {
                startForeground(NOTIF_ID, notif)
            }
        } catch (_: Exception) {
            stopSelf()
            return START_NOT_STICKY
        }
        return START_STICKY
    }

    private fun ensureChannel() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        if (nm.getNotificationChannel(CHANNEL_ID) != null) return
        val ch = NotificationChannel(
            CHANNEL_ID,
            "Ditoo Live Connection",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Keeps Bluetooth streaming active in the background"
            setShowBadge(false)
        }
        nm.createNotificationChannel(ch)
    }

    companion object {
        private const val CHANNEL_ID = "ditoo_stream"
        private const val NOTIF_ID = 1616
        private const val ACTION_STOP = "org.sgmk.ditoolibre.STOP_STREAM"
        private const val EXTRA_LABEL = "label"

        fun start(context: Context, label: String = "Connected to Ditoo") {
            try {
                val intent = Intent(context, DitooStreamService::class.java).putExtra(EXTRA_LABEL, label)
                ContextCompat.startForegroundService(context, intent)
            } catch (_: Exception) {
            }
        }

        fun stop(context: Context) {
            try {
                val intent = Intent(context, DitooStreamService::class.java).setAction(ACTION_STOP)
                context.startService(intent)
            } catch (_: Exception) {
            }
        }
    }
}
