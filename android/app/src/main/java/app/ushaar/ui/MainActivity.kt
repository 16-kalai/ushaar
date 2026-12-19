package app.ushaar.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color as AndroidColor
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import app.ushaar.inference.CheckResult
import app.ushaar.inference.LlamaClassifier
import app.ushaar.inference.ModelStore
import app.ushaar.sms.WarningLog
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private var shared by mutableStateOf<String?>(null)
    private var openedWarning by mutableStateOf<Long?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        // The header is dark in both themes, so status-bar icons stay light.
        enableEdgeToEdge(statusBarStyle = SystemBarStyle.dark(AndroidColor.TRANSPARENT))
        super.onCreate(savedInstanceState)
        shared = sharedText(intent)
        openedWarning = warningAt(intent)
        setContent {
            UshaarTheme {
                Main(shared, openedWarning, onOpenWarning = { openedWarning = it }, onCloseWarning = { openedWarning = null })
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        sharedText(intent)?.let { shared = it }
        warningAt(intent)?.let { openedWarning = it }
    }

    private fun sharedText(intent: Intent?): String? =
        if (intent?.action == Intent.ACTION_SEND && intent.type == "text/plain") {
            intent.getStringExtra(Intent.EXTRA_TEXT)
        } else {
            null
        }

    private fun warningAt(intent: Intent?): Long? =
        intent?.getLongExtra(EXTRA_WARNING_AT, -1L)?.takeIf { it > 0 }

    companion object {
        /** Set by a warning notification: which logged warning to show. */
        const val EXTRA_WARNING_AT = "app.ushaar.WARNING_AT"
    }
}

/** Holds the screen's state and side effects; [UshaarScreen] only draws it. */
@Composable
private fun Main(shared: String?, openedWarning: Long?, onOpenWarning: (Long) -> Unit, onCloseWarning: () -> Unit) {
    val context = LocalContext.current
    val classifier = remember { LlamaClassifier.get(context) }
    val scope = rememberCoroutineScope()
    var modelReady by remember { mutableStateOf(classifier.isModelReady) }
    var importProgress by remember { mutableStateOf<Float?>(null) }
    var importMessage by remember { mutableStateOf<String?>(null) }
    var text by remember(shared) { mutableStateOf(shared.orEmpty()) }
    var sender by remember { mutableStateOf("") }
    var checking by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf<CheckResult?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var logVersion by remember { mutableIntStateOf(0) }
    fun granted(p: String) = context.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
    var smsOn by remember { mutableStateOf(granted(Manifest.permission.RECEIVE_SMS)) }
    var notifyOn by remember { mutableStateOf(granted(Manifest.permission.POST_NOTIFICATIONS)) }

    val pickModel = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        importMessage = null
        importProgress = 0f
        scope.launch {
            val r = ModelStore.import(context, uri) { importProgress = it }
            importProgress = null
            importMessage = when (r) {
                ModelStore.ImportResult.Ok -> null
                is ModelStore.ImportResult.WrongFile ->
                    "That isn't the Ushaar model file (its checksum is different). Pick ushaar-qwen3.5-2b-Q4_K_M.gguf."
                is ModelStore.ImportResult.Failed -> "Couldn't import the file: ${r.reason}"
            }
            modelReady = classifier.isModelReady
        }
    }
    val askPermissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        smsOn = granted(Manifest.permission.RECEIVE_SMS)
        notifyOn = granted(Manifest.permission.POST_NOTIFICATIONS)
    }

    fun runCheck() {
        if (text.isBlank() || checking) return
        checking = true
        error = null
        result = null
        scope.launch {
            try {
                result = classifier.check(text.trim(), sender.trim().ifBlank { null })
            } catch (e: Exception) {
                error = e.message ?: "The check failed. Please try again."
            }
            checking = false
        }
    }
    // Once per shared message: a failed check must show its error, not retry forever.
    LaunchedEffect(shared, modelReady) { if (shared != null && modelReady) runCheck() }

    val warnings = remember(result, logVersion, openedWarning) { WarningLog.all(context) }
    val state = UiState(
        modelReady = modelReady,
        permissionsOn = smsOn && notifyOn,
        importProgress = importProgress,
        importMessage = importMessage,
        text = text,
        sender = sender,
        checking = checking,
        result = result,
        error = error,
        warnings = warnings,
        opened = warnings.firstOrNull { it.at == openedWarning },
    )
    // The lambdas read and write the remembered state holders, so one instance stays correct.
    val actions = remember {
        UiActions(
            onText = { text = it; result = null; error = null },
            onSender = { sender = it; result = null },
            onCheck = { runCheck() },
            onExample = { ex -> text = ex.body; sender = ex.sender; result = null; error = null },
            onClear = { text = ""; sender = ""; result = null; error = null },
            onPickModel = { pickModel.launch(arrayOf("*/*")) },
            onAllow = {
                askPermissions.launch(arrayOf(Manifest.permission.RECEIVE_SMS, Manifest.permission.POST_NOTIFICATIONS))
            },
            onOpenWarning = { onOpenWarning(it) },
            onCloseWarning = { onCloseWarning() },
            onClearWarnings = { WarningLog.clear(context); logVersion++; onCloseWarning() },
        )
    }
    UshaarScreen(state, classifier.resources, actions)
}
