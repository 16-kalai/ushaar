package app.ushaar.sms

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import app.ushaar.R
import app.ushaar.core.Explain
import app.ushaar.core.ShieldResources
import app.ushaar.core.Verdict
import app.ushaar.ui.MainActivity

object Notifications {
    private const val WARN_CHANNEL = "scam_warnings"
    private const val WORK_CHANNEL = "checking"
    const val CHECKING_ID = 1

    fun createChannels(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(WARN_CHANNEL, "Scam warnings", NotificationManager.IMPORTANCE_HIGH)
                .apply { description = "Warnings about suspicious SMS, checked on this phone" },
        )
        nm.createNotificationChannel(
            NotificationChannel(WORK_CHANNEL, "Checking messages", NotificationManager.IMPORTANCE_MIN),
        )
    }

    fun checking(context: Context): Notification =
        NotificationCompat.Builder(context, WORK_CHANNEL)
            .setSmallIcon(R.drawable.ic_shield)
            .setContentTitle("Checking a new message on this phone")
            .setOngoing(true)
            .build()

    fun warn(context: Context, sender: String?, body: String, v: Verdict, res: ShieldResources) {
        if (context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val open = PendingIntent.getActivity(
            context, 0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE,
        )
        val reasons = Explain.reasons(v, res)
        val text = buildString {
            append(Explain.type(v, res))
            if (reasons.isNotEmpty()) append("\n• ").append(reasons.joinToString("\n• "))
            append("\n\nFrom ").append(sender ?: "unknown").append(": ").append(body.take(120))
        }
        val n = NotificationCompat.Builder(context, WARN_CHANNEL)
            .setSmallIcon(R.drawable.ic_shield)
            .setContentTitle(Explain.headline(v))
            .setContentText(Explain.type(v, res))
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(context).notify((System.currentTimeMillis() % Int.MAX_VALUE).toInt(), n)
    }
}
