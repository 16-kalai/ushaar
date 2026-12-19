package app.ushaar.inference

import android.content.Context
import android.util.Log
import app.ushaar.core.ModelInput
import app.ushaar.core.ShieldResources
import app.ushaar.core.Verdict
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

internal object NativeBridge {
    init {
        System.loadLibrary("ushaar")
    }

    external fun init(nativeLibDir: String)
    external fun load(modelPath: String, nThreads: Int, nCtx: Int): Long
    external fun classify(handle: Long, prompt: String, grammar: String, maxTokens: Int): String
    external fun free(handle: Long)
}

/** Result of checking one message, including timing for the diagnostics screen. */
data class CheckResult(val verdict: Verdict?, val raw: String, val modelInput: String, val millis: Long)

/**
 * Process-wide on-device classifier. The model loads once (memory-mapped) and stays
 * loaded while the process lives; calls are serialised because one llama context is
 * not thread-safe. Nothing leaves the device.
 */
class LlamaClassifier private constructor(private val appContext: Context) {
    val resources: ShieldResources = ShieldResources(
        appContext.assets.open("shield_resources.json").bufferedReader().readText(),
        appContext.assets.open("public_suffixes.txt").bufferedReader().readText(),
    )
    private val input = ModelInput(resources)
    private val grammar = appContext.assets.open("verdict.gbnf").bufferedReader().readText()
    private val mutex = Mutex()
    private var handle = 0L

    val isModelReady: Boolean get() = ModelStore.modelFile(appContext).exists()

    suspend fun check(body: String, sender: String?): CheckResult = withContext(Dispatchers.Default) {
        mutex.withLock {
            val started = System.nanoTime()
            ensureLoaded()
            val modelInput = input.build(body, sender)
            val raw = NativeBridge.classify(handle, input.chatPrompt(modelInput), grammar, MAX_NEW_TOKENS)
            val verdict = Verdict.parseForApp(raw, resources)
            CheckResult(verdict, raw, modelInput, (System.nanoTime() - started) / 1_000_000)
        }
    }

    private fun ensureLoaded() {
        if (handle != 0L) return
        val file = ModelStore.modelFile(appContext)
        check(file.exists()) { "model not installed" }
        NativeBridge.init(appContext.applicationInfo.nativeLibraryDir)
        // Leave one core for the UI and the rest of the phone: with every core busy, any preemption
        // stalls all llama threads at their sync points and a check can take 10x longer.
        val threads = (Runtime.getRuntime().availableProcessors() - 1).coerceIn(2, 4)
        handle = NativeBridge.load(file.absolutePath, threads, N_CTX)
        check(handle != 0L) { "model failed to load" }
        Log.i(TAG, "model loaded with $threads threads")
    }

    companion object {
        private const val TAG = "LlamaClassifier"
        private const val N_CTX = 1024 // prompts are capped at ~480 chars of message text
        private const val MAX_NEW_TOKENS = 64

        @Volatile private var instance: LlamaClassifier? = null

        fun get(context: Context): LlamaClassifier =
            instance ?: synchronized(this) { instance ?: LlamaClassifier(context.applicationContext).also { instance = it } }
    }
}
