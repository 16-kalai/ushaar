package app.ushaar.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.ushaar.core.Explain
import app.ushaar.inference.CheckResult
import app.ushaar.inference.LlamaClassifier
import app.ushaar.inference.ModelStore
import app.ushaar.sms.WarningLog
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.util.Date

class MainActivity : ComponentActivity() {
    private var shared by mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        shared = sharedText(intent)
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()) {
                Surface(Modifier.fillMaxSize()) { Screen(shared) }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        sharedText(intent)?.let { shared = it }
    }

    private fun sharedText(intent: Intent?): String? =
        if (intent?.action == Intent.ACTION_SEND && intent.type == "text/plain") {
            intent.getStringExtra(Intent.EXTRA_TEXT)
        } else {
            null
        }
}

@Composable
private fun Screen(shared: String?) {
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
                ModelStore.ImportResult.Ok -> "Model installed. Protection is on."
                is ModelStore.ImportResult.WrongFile -> "That is not the expected model file (checksum differs)."
                is ModelStore.ImportResult.Failed -> "Import failed: ${r.reason}"
            }
            modelReady = classifier.isModelReady
        }
    }
    val askPermissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        smsOn = granted(Manifest.permission.RECEIVE_SMS)
        notifyOn = granted(Manifest.permission.POST_NOTIFICATIONS)
    }

    fun runCheck() {
        if (text.isBlank()) return
        checking = true
        error = null
        result = null
        scope.launch {
            try {
                result = classifier.check(text, sender.ifBlank { null })
            } catch (e: Exception) {
                error = e.message ?: "check failed"
            }
            checking = false
        }
    }
    // Once per shared message: a failed check must show its error, not retry forever.
    LaunchedEffect(shared, modelReady) { if (shared != null && modelReady) runCheck() }

    Column(
        Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Ushaar", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Text(
            "Checks SMS for scams on this phone. Messages are never uploaded.",
            style = MaterialTheme.typography.bodyMedium,
        )

        if (!modelReady || !smsOn || !notifyOn) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Set up", style = MaterialTheme.typography.titleMedium)
                    if (!modelReady) {
                        Text("1. Copy the model file (ushaar-2b-Q4_K_M.gguf, 1.3 GB) to this phone, then select it.")
                        Button(onClick = { pickModel.launch(arrayOf("*/*")) }, enabled = importProgress == null) {
                            Text("Select model file")
                        }
                        importProgress?.let { LinearProgressIndicator(progress = { it }, Modifier.fillMaxWidth()) }
                    }
                    if (!smsOn || !notifyOn) {
                        Text("2. Allow SMS and notifications so new messages are checked automatically.")
                        OutlinedButton(onClick = {
                            askPermissions.launch(arrayOf(Manifest.permission.RECEIVE_SMS, Manifest.permission.POST_NOTIFICATIONS))
                        }) { Text("Allow") }
                        Text(
                            "If Android says the setting is restricted: Settings > Apps > Ushaar > ⋮ > Allow restricted settings.",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    importMessage?.let { Text(it) }
                }
            }
        } else {
            Text("✓ Protection is on: new SMS are checked automatically.", color = Color(0xFF2E7D32))
            importMessage?.let { Text(it) }
        }

        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Check a message", style = MaterialTheme.typography.titleMedium)
                Text("Paste any SMS or WhatsApp message, or share it to Ushaar from any app.", style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth(), label = { Text("Message") }, minLines = 3)
                OutlinedTextField(
                    sender, { sender = it }, Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text("Sender (optional), e.g. VM-HDFCBK-S or +91 98…") },
                )
                Button(onClick = { runCheck() }, enabled = modelReady && !checking && text.isNotBlank()) {
                    Text(if (checking) "Checking…" else "Check")
                }
                if (checking) LinearProgressIndicator(Modifier.fillMaxWidth())
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                result?.let { ResultCard(it, classifier) }
            }
        }

        val warnings = remember(result) { WarningLog.all(context) }
        if (warnings.isNotEmpty()) {
            Text("Recent warnings", style = MaterialTheme.typography.titleMedium)
            val fmt = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
            warnings.take(10).forEach { w ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(Explain.headline(w.verdict), fontWeight = FontWeight.SemiBold)
                        Text("${fmt.format(Date(w.at))} · ${w.sender ?: "unknown sender"}", style = MaterialTheme.typography.bodySmall)
                        Text(w.body.take(160), style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
        Spacer(Modifier.height(24.dp))
        Text(
            "Test build. A \"no scam signs\" result is not a guarantee: when in doubt, call the official number.",
            style = MaterialTheme.typography.bodySmall,
        )
    }
}

@Composable
private fun ResultCard(r: CheckResult, classifier: LlamaClassifier) {
    val v = r.verdict
    val color = when (v?.v) {
        "scam" -> Color(0xFFC62828)
        "suspicious" -> Color(0xFFEF6C00)
        "safe" -> Color(0xFF2E7D32)
        else -> Color.Gray
    }
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = color.copy(alpha = 0.12f))) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (v == null) {
                Text("Could not get a verdict for this message.", color = color)
                return@Column
            }
            Text(Explain.headline(v), color = color, fontWeight = FontWeight.Bold)
            Text(Explain.type(v, classifier.resources))
            Explain.reasons(v, classifier.resources).forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
            Text("Checked on this phone in ${r.millis} ms", style = MaterialTheme.typography.labelSmall)
        }
    }
}
