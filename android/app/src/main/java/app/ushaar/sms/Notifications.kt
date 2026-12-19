package app.ushaar.sms

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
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
    private const val SCAM_RED = 0xFFD92D20.toInt()
    private const val SUSPICIOUS_AMBER = 0xFFB54708.toInt()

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

    fun warn(context: Context, at: Long, sender: String?, body: String, v: Verdict, res: ShieldResources) {
        if (context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val id = (at % Int.MAX_VALUE).toInt()
        // A distinct request code per warning, so each notification opens its own message.
        val open = PendingIntent.getActivity(
            context, id,
            Intent(context, MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_WARNING_AT, at)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val reasons = Explain.reasons(v, res)
        val text = buildString {
            append(Explain.type(v, res))
            if (reasons.isNotEmpty()) append("\n• ").append(reasons.joinToString("\n• "))
            append("\n\nFrom ").append(sender ?: "unknown").append(": ").append(body.take(120))
        }
        // Opens the dialer with the national cyber fraud helpline filled in; the user still taps Call.
        val dialHelpline = PendingIntent.getActivity(
            context, 1,
            Intent(Intent.ACTION_DIAL, Uri.parse("tel:1930")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE,
        )
        val n = NotificationCompat.Builder(context, WARN_CHANNEL)
            .setSmallIcon(R.drawable.ic_shield)
            .setColor(if (v.v == "scam") SCAM_RED else SUSPICIOUS_AMBER)
            .setContentTitle(Explain.headline(v))
            .setContentText(Explain.type(v, res))
            .setSubText("Checked on this phone")
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .addAction(0, "Lost money? Call 1930", dialHelpline)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(context).notify(id, n)
    }
}
