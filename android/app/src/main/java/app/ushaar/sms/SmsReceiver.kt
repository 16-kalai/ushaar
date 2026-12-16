package app.ushaar.sms

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import androidx.work.Data
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.WorkManager

/**
 * Receives incoming SMS and hands them to [ScanWorker]. The receiver itself does no
 * inference (it has ~10 s); the expedited work request runs it right away.
 * Multi-part messages arrive as several PDUs and are joined per sender.
 */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val parts = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        parts.groupBy { it.originatingAddress.orEmpty() }.forEach { (sender, pdus) ->
            val body = pdus.joinToString("") { it.messageBody.orEmpty() }
            if (body.isBlank()) return@forEach
            val data = Data.Builder()
                .putString(ScanWorker.KEY_SENDER, sender)
                .putString(ScanWorker.KEY_BODY, body.take(MAX_BODY_CHARS))
                .build()
            val request = OneTimeWorkRequestBuilder<ScanWorker>()
                .setInputData(data)
                .setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
                .build()
            // One chain: messages are checked in arrival order on a single loaded model.
            WorkManager.getInstance(context)
                .beginUniqueWork(ScanWorker.CHAIN, ExistingWorkPolicy.APPEND_OR_REPLACE, request)
                .enqueue()
        }
    }

    private companion object {
        const val MAX_BODY_CHARS = 2000 // WorkManager Data is capped at 10 KB
    }
}
