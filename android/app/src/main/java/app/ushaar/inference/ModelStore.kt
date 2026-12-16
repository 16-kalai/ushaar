package app.ushaar.inference

import android.content.Context
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.security.MessageDigest

/**
 * Installs the model file into app-private storage.
 *
 * Test builds import the .gguf the user copied to the phone (Storage Access Framework,
 * no storage permission needed). The SHA-256 must match the published checksum, so a
 * truncated or wrong file is never loaded.
 */
object ModelStore {
    const val FILE_NAME = "ushaar-model.gguf"

    // runC-qwen3.5-2b-Q4_K_M.gguf, built 7 Dec 2026. Update together with the model.
    const val EXPECTED_SHA256 = "63e819a19de1f0084786db4ea0c501c442b887d6c34217df772dddc18f5422e0"

    fun modelFile(context: Context): File = File(context.filesDir, FILE_NAME)

    sealed class ImportResult {
        data object Ok : ImportResult()
        data class WrongFile(val sha256: String) : ImportResult()
        data class Failed(val reason: String) : ImportResult()
    }

    suspend fun import(context: Context, uri: Uri, onProgress: (Float) -> Unit): ImportResult =
        withContext(Dispatchers.IO) {
            val target = modelFile(context)
            val tmp = File(context.filesDir, "$FILE_NAME.part")
            try {
                val total = context.contentResolver.openFileDescriptor(uri, "r")?.use { it.statSize } ?: -1L
                val digest = MessageDigest.getInstance("SHA-256")
                context.contentResolver.openInputStream(uri).use { input ->
                    requireNotNull(input) { "cannot open the selected file" }
                    tmp.outputStream().use { out ->
                        val buf = ByteArray(1 shl 20)
                        var copied = 0L
                        while (true) {
                            val n = input.read(buf)
                            if (n < 0) break
                            out.write(buf, 0, n)
                            digest.update(buf, 0, n)
                            copied += n
                            if (total > 0) onProgress(copied.toFloat() / total)
                        }
                    }
                }
                val sha = digest.digest().joinToString("") { "%02x".format(it) }
                if (sha != EXPECTED_SHA256) {
                    tmp.delete()
                    return@withContext ImportResult.WrongFile(sha)
                }
                if (!tmp.renameTo(target)) error("could not move the model into place")
                ImportResult.Ok
            } catch (e: Exception) {
                tmp.delete()
                ImportResult.Failed(e.message ?: e.javaClass.simpleName)
            }
        }
}
