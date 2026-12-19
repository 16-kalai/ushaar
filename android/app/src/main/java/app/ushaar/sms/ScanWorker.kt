package app.ushaar.sms

import android.content.Context
import android.content.pm.ServiceInfo
import android.util.Log
import androidx.work.CoroutineWorker
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import app.ushaar.inference.LlamaClassifier

/** Checks one incoming SMS on the device and warns only when it looks like a scam. */
class ScanWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val body = inputData.getString(KEY_BODY) ?: return Result.success()
        val sender = inputData.getString(KEY_SENDER)
        val classifier = LlamaClassifier.get(applicationContext)
        if (!classifier.isModelReady) return Result.success() // nothing to do until setup is done
        return try {
            val result = classifier.check(body, sender)
            val verdict = result.verdict
            Log.i(TAG, "checked in ${result.millis} ms: ${verdict?.v ?: "no verdict"}")
            if (verdict != null && verdict.warns) {
                val at = System.currentTimeMillis()
                WarningLog.add(applicationContext, WarningLog.Entry(at, sender, body, verdict))
                Notifications.warn(applicationContext, at, sender, body, verdict, classifier.resources)
            }
            Result.success()
        } catch (e: Exception) {
            Log.e(TAG, "check failed", e)
            Result.success() // never retry-loop on a message; the user can still share it in
        }
    }

    override suspend fun getForegroundInfo(): ForegroundInfo =
        ForegroundInfo(
            Notifications.CHECKING_ID,
            Notifications.checking(applicationContext),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_SHORT_SERVICE,
        )

    companion object {
        const val KEY_BODY = "body"
        const val KEY_SENDER = "sender"
        const val CHAIN = "sms-scan"
        private const val TAG = "ScanWorker"
    }
}
