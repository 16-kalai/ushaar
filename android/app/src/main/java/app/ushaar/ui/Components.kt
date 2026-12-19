package app.ushaar.ui

import android.content.Intent
import android.net.Uri
import android.text.format.DateUtils
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.animateIntAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Call
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Email
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.ushaar.R
import app.ushaar.core.Explain
import app.ushaar.core.ShieldResources
import app.ushaar.core.Verdict
import app.ushaar.inference.CheckResult
import app.ushaar.sms.WarningLog
import kotlinx.coroutines.delay
import java.util.Locale

/** Sample messages for trying the app. Senders and links are made up. */
data class Example(val label: String, val sender: String, val body: String)

val EXAMPLES = listOf(
    Example("Fake KYC", "+91 98765 43210", "Dear customer your SBI a/c will be blocked today. Update PAN now: sbi-kyc.top/u"),
    Example("Bank alert", "VM-HDFCBK-S", "Rs 1,500 debited from a/c XX1234 on 18-12. Not you? Call 18002586161 - HDFC Bank"),
    Example(
        "Tanglish job",
        "+91 90031 22841",
        "Hi sir, part time job irukku. Daily 3000 to 8000 earn pannalam. YouTube video like pannunga podhum. WhatsApp: wa.me/919003122841",
    ),
    Example("Hindi bill", "+91 98320 11457", "प्रिय उपभोक्ता, आपका बिजली कनेक्शन आज रात 9:30 बजे काट दिया जाएगा। तुरंत बिजली अधिकारी को कॉल करें 9832011457"),
)

private const val CYBER_HELPLINE = "1930"

// ================================================================ header

@Composable
fun Hero(protectionOn: Boolean, warningCount: Int) {
    val c = Ushaar.colors
    Box(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(bottomStart = 32.dp, bottomEnd = 32.dp))
            .background(Brush.linearGradient(listOf(c.heroStart, c.heroEnd))),
    ) {
        // Large faded shield as a watermark.
        Icon(
            painterResource(R.drawable.ic_shield),
            null,
            tint = Color.White.copy(alpha = 0.06f),
            modifier = Modifier.align(Alignment.TopEnd).offset(x = 48.dp, y = (-8).dp).size(220.dp),
        )
        Column(Modifier.statusBarsPadding().padding(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 24.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier.size(50.dp).clip(RoundedCornerShape(16.dp))
                        .background(Color.White.copy(alpha = 0.16f))
                        .border(1.dp, Color.White.copy(alpha = 0.22f), RoundedCornerShape(16.dp)),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(painterResource(R.drawable.ic_shield), null, tint = Color.White, modifier = Modifier.size(28.dp))
                }
                Spacer(Modifier.width(14.dp))
                Column {
                    Text("Ushaar", style = MaterialTheme.typography.headlineMedium, color = Color.White)
                    Text("Your SMS scam guard", style = MaterialTheme.typography.bodyMedium, color = Color.White.copy(alpha = 0.78f))
                }
            }
            Spacer(Modifier.height(22.dp))
            Text(
                if (protectionOn) "Every new SMS is checked\nbefore you tap." else "Turn on protection\nin two quick steps.",
                style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold, lineHeight = 30.sp),
                color = Color.White,
            )
            Spacer(Modifier.height(14.dp))
            StatusPill(protectionOn)
            Spacer(Modifier.height(18.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                StatTile("100%", "on-device")
                StatTile("0", "uploads")
                val shown by animateIntAsState(warningCount, tween(700), label = "count")
                StatTile(shown.toString(), if (warningCount == 1) "scam caught" else "scams caught")
            }
        }
    }
}

@Composable
private fun StatusPill(on: Boolean) {
    // Pulses three times when the screen opens, then rests: a forever-running animation would cost
    // battery and compete with the on-device model for CPU.
    val halo = remember { Animatable(1f) }
    LaunchedEffect(on) {
        repeat(3) {
            halo.snapTo(1f)
            halo.animateTo(2.2f, tween(1400))
        }
    }
    val dot = if (on) Color(0xFF4ADE80) else Color(0xFFFBBF24)
    Surface(shape = CircleShape, color = Color.White.copy(alpha = 0.14f)) {
        Row(Modifier.padding(start = 12.dp, end = 16.dp, top = 8.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(18.dp), contentAlignment = Alignment.Center) {
                Box(Modifier.size(9.dp).scale(halo.value).alpha((2.2f - halo.value) / 1.2f * 0.5f).clip(CircleShape).background(dot))
                Box(Modifier.size(9.dp).clip(CircleShape).background(dot))
            }
            Spacer(Modifier.width(6.dp))
            Text(
                if (on) "Protection is on" else "Protection is off",
                color = Color.White,
                style = MaterialTheme.typography.labelLarge,
            )
        }
    }
}

@Composable
private fun RowScope.StatTile(value: String, label: String) {
    Column(
        Modifier.weight(1f).clip(RoundedCornerShape(18.dp)).background(Color.White.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 12.dp),
    ) {
        Text(value, color = Color.White, style = MaterialTheme.typography.titleLarge, maxLines = 1)
        Text(label, color = Color.White.copy(alpha = 0.72f), style = MaterialTheme.typography.bodySmall, maxLines = 2)
    }
}

// ================================================================ setup

@Composable
fun SetupCard(
    modelReady: Boolean,
    permissionsOn: Boolean,
    importProgress: Float?,
    importMessage: String?,
    onPickModel: () -> Unit,
    onAllow: () -> Unit,
) {
    SectionCard {
        CardTitle(Icons.Filled.Lock, "Finish setup", "Two quick steps. Everything stays on this phone.")
        Step(1, modelReady, "Add the AI model", "Download ushaar-qwen3.5-2b-Q4_K_M.gguf (1.3 GB) from Hugging Face or Kaggle, then select it. Ushaar verifies the file before using it.") {
            Button(onClick = onPickModel, enabled = importProgress == null, shape = RoundedCornerShape(14.dp)) {
                Text(if (importProgress == null) "Select model file" else "Importing…")
            }
            importProgress?.let {
                LinearProgressIndicator(progress = { it }, Modifier.fillMaxWidth().padding(top = 8.dp).clip(CircleShape))
            }
            importMessage?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
        }
        HorizontalDivider(color = Ushaar.colors.hairline)
        Step(2, permissionsOn, "Allow SMS and notifications", "So Ushaar can check new messages and warn you straight away.") {
            OutlinedButton(onClick = onAllow, shape = RoundedCornerShape(14.dp)) { Text("Allow") }
            Text(
                "If Android says the setting is restricted: Settings › Apps › Ushaar › ⋮ › Allow restricted settings.",
                style = MaterialTheme.typography.bodySmall,
                color = Ushaar.colors.muted,
            )
        }
    }
}

@Composable
private fun Step(n: Int, done: Boolean, title: String, body: String, action: @Composable () -> Unit) {
    val safe = Ushaar.colors.safe
    Row(verticalAlignment = Alignment.Top) {
        Box(
            Modifier.size(32.dp).clip(CircleShape)
                .background(if (done) safe.strong else MaterialTheme.colorScheme.primaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            if (done) {
                Icon(Icons.Filled.Check, null, tint = safe.onStrong, modifier = Modifier.size(18.dp))
            } else {
                Text("$n", color = MaterialTheme.colorScheme.onPrimaryContainer, fontWeight = FontWeight.Bold)
            }
        }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            if (done) {
                Text("Done", style = MaterialTheme.typography.bodyMedium, color = safe.strong)
            } else {
                Text(body, style = MaterialTheme.typography.bodyMedium, color = Ushaar.colors.muted)
                action()
            }
        }
    }
}

// ================================================================ check a message

@Composable
fun CheckCard(
    text: String,
    onText: (String) -> Unit,
    sender: String,
    onSender: (String) -> Unit,
    enabled: Boolean,
    checking: Boolean,
    onCheck: () -> Unit,
    onExample: (Example) -> Unit,
    onClear: () -> Unit,
) {
    val clipboard = LocalClipboardManager.current
    val fieldShape = RoundedCornerShape(18.dp)
    val fieldColors = OutlinedTextFieldDefaults.colors(
        unfocusedBorderColor = Color.Transparent,
        unfocusedContainerColor = MaterialTheme.colorScheme.surfaceVariant,
        focusedContainerColor = MaterialTheme.colorScheme.surface,
    )
    SectionCard {
        CardTitle(Icons.Filled.Search, "Check any message", "Paste an SMS, WhatsApp or email, or share it to Ushaar from any app.")
        OutlinedTextField(
            value = text,
            onValueChange = onText,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text("Paste the message here") },
            minLines = 4,
            shape = fieldShape,
            colors = fieldColors,
        )
        OutlinedTextField(
            value = sender,
            onValueChange = onSender,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text("Sender (optional), e.g. VM-HDFCBK-S") },
            singleLine = true,
            shape = fieldShape,
            colors = fieldColors,
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Try an example", style = MaterialTheme.typography.labelLarge, color = Ushaar.colors.muted, modifier = Modifier.weight(1f))
            TextButton(onClick = { clipboard.getText()?.text?.let(onText) }) { Text("Paste") }
            if (text.isNotEmpty() || sender.isNotEmpty()) TextButton(onClick = onClear) { Text("Clear") }
        }
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            EXAMPLES.forEach { ex ->
                val selected = text == ex.body
                val bg by animateColorAsState(
                    if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.primaryContainer,
                    label = "chip",
                )
                Surface(onClick = { onExample(ex) }, shape = CircleShape, color = bg) {
                    Text(
                        ex.label,
                        Modifier.padding(horizontal = 16.dp, vertical = 9.dp),
                        color = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onPrimaryContainer,
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
        }
        Button(
            onClick = onCheck,
            enabled = enabled && !checking && text.isNotBlank(),
            modifier = Modifier.fillMaxWidth().height(56.dp),
            shape = RoundedCornerShape(18.dp),
        ) {
            if (checking) {
                Icon(Icons.Filled.Lock, null, Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("Checking on this phone…")
            } else {
                Icon(Icons.Filled.Search, null, Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text("Check message")
            }
        }
        if (!enabled) {
            Text("Add the AI model in setup above to start checking.", style = MaterialTheme.typography.bodySmall, color = Ushaar.colors.muted)
        }
    }
}

/** Shown while the on-device model works (about 4 seconds), so the wait feels purposeful. */
@Composable
fun CheckingCard() {
    val steps = listOf("Reading the message", "Checking the link and sender", "Looking for scam patterns")
    var active by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) {
        while (active < steps.lastIndex) {
            delay(1200)
            active++
        }
    }
    SectionCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Checking on this phone", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            Icon(Icons.Filled.Lock, null, tint = Ushaar.colors.muted, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(4.dp))
            Text("offline", style = MaterialTheme.typography.labelMedium, color = Ushaar.colors.muted)
        }
        // Determinate bar that only moves when a step changes, so the model keeps the CPU.
        val progress by animateFloatAsState((active + 1) / (steps.size + 1f), tween(600), label = "progress")
        LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth().height(6.dp).clip(CircleShape))
        steps.forEachIndexed { i, label ->
            val done = i < active
            val current = i == active
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(22.dp), contentAlignment = Alignment.Center) {
                    when {
                        done -> Icon(Icons.Filled.CheckCircle, null, tint = Ushaar.colors.safe.strong, modifier = Modifier.size(20.dp))
                        current -> CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                        else -> Box(Modifier.size(8.dp).clip(CircleShape).background(Ushaar.colors.hairline))
                    }
                }
                Spacer(Modifier.width(10.dp))
                Text(
                    label,
                    style = MaterialTheme.typography.bodyLarge,
                    color = if (done || current) MaterialTheme.colorScheme.onSurface else Ushaar.colors.muted,
                    fontWeight = if (current) FontWeight.SemiBold else FontWeight.Normal,
                )
            }
        }
    }
}

@Composable
fun ErrorNote(message: String) {
    val t = Ushaar.colors.scam
    Surface(shape = RoundedCornerShape(18.dp), color = t.soft, modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Filled.Info, null, tint = t.strong)
            Spacer(Modifier.width(10.dp))
            Text(message, color = t.strong, style = MaterialTheme.typography.bodyMedium)
        }
    }
}

// ================================================================ verdicts

private data class Wording(val title: String, val summary: String, val advice: String)

private fun wording(verdict: String?): Wording = when (verdict) {
    "scam" -> Wording(
        "Likely scam",
        "Don't click, call or pay.",
        "Don't tap the link, call the number or share an OTP, PIN or card details. If you've lost money, call the cyber fraud helpline $CYBER_HELPLINE straight away.",
    )
    "suspicious" -> Wording(
        "Suspicious",
        "Verify before you act.",
        "Check through the official app, website or the number on your card. Don't use the link or number in this message.",
    )
    "safe" -> Wording(
        "No scam signs found",
        "This message looks normal.",
        "This isn't a guarantee. If a message asks for money, an OTP or an app install, verify it first.",
    )
    else -> Wording("Couldn't check this message", "Try again.", "The model didn't give a clear answer for this message.")
}

@Composable
fun ResultCard(r: CheckResult, resources: ShieldResources) {
    val confidence = r.verdict?.let { " · ${(it.c * 100).toInt()}% confident" }.orEmpty()
    VerdictCard(
        v = r.verdict,
        resources = resources,
        footer = "Checked on this phone in ${String.format(Locale.US, "%.1f", r.millis / 1000.0)} s$confidence",
    )
}

/** The warning the user tapped in a notification: the SMS itself plus the full explanation. */
@Composable
fun WarningDetailCard(w: WarningLog.Entry, resources: ShieldResources, onClose: () -> Unit) {
    VerdictCard(
        v = w.verdict,
        resources = resources,
        footer = "Arrived ${DateUtils.getRelativeTimeSpanString(w.at)} · checked automatically on this phone",
        message = w.sender to w.body,
        onClose = onClose,
    )
}

@Composable
private fun VerdictCard(
    v: Verdict?,
    resources: ShieldResources,
    footer: String,
    message: Pair<String?, String>? = null,
    onClose: (() -> Unit)? = null,
) {
    val tone = Ushaar.tone(v?.v)
    val w = wording(v?.v)
    val context = LocalContext.current
    val haptics = LocalHapticFeedback.current
    LaunchedEffect(v) { if (v?.warns == true) haptics.performHapticFeedback(HapticFeedbackType.LongPress) }

    Card(
        Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(28.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.5.dp, tone.strong.copy(alpha = 0.35f)),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp),
    ) {
        Column(Modifier.fillMaxWidth().background(tone.soft).padding(18.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier.size(56.dp).clip(CircleShape).background(tone.strong.copy(alpha = 0.15f)),
                    contentAlignment = Alignment.Center,
                ) {
                    Box(Modifier.size(42.dp).clip(CircleShape).background(tone.strong), contentAlignment = Alignment.Center) {
                        Icon(verdictIcon(v?.v), null, tint = tone.onStrong, modifier = Modifier.size(24.dp))
                    }
                }
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(w.title, style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold), color = tone.strong)
                    Text(w.summary, style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurface)
                }
                if (onClose != null) {
                    IconButton(onClick = onClose) { Icon(Icons.Filled.Close, "Close", tint = MaterialTheme.colorScheme.onSurface) }
                }
            }
            if (v != null) {
                Spacer(Modifier.height(16.dp))
                RiskMeter(v.v)
            }
        }
        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            message?.let { (sender, body) ->
                Labelled("The message") {
                    Surface(shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
                        Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("From ${sender ?: "unknown sender"}", style = MaterialTheme.typography.labelLarge, color = Ushaar.colors.muted)
                            Text(body, style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurface)
                        }
                    }
                }
            }
            if (v != null) {
                Labelled(if (v.warns) "Looks like" else "Type") {
                    Text(Explain.type(v, resources), style = MaterialTheme.typography.titleMedium)
                }
                val reasons = Explain.reasons(v, resources)
                if (reasons.isNotEmpty()) {
                    Labelled("Red flags found (${reasons.size})") {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            reasons.forEach { reason ->
                                Row(
                                    Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(tone.soft)
                                        .padding(horizontal = 12.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Icon(Icons.Filled.Warning, null, tint = tone.strong, modifier = Modifier.size(18.dp))
                                    Spacer(Modifier.width(10.dp))
                                    Text(reason, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
                                }
                            }
                        }
                    }
                }
            }
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(14.dp),
                verticalAlignment = Alignment.Top,
            ) {
                Icon(Icons.Filled.Info, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(10.dp))
                Column {
                    Text("What to do", style = MaterialTheme.typography.labelLarge)
                    Text(w.advice, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
                }
            }
            if (v?.warns == true) {
                Button(
                    onClick = {
                        context.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$CYBER_HELPLINE")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    },
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = tone.strong, contentColor = tone.onStrong),
                ) {
                    Icon(Icons.Filled.Call, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("Lost money? Call $CYBER_HELPLINE")
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Lock, null, tint = Ushaar.colors.muted, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(6.dp))
                Text(footer, style = MaterialTheme.typography.labelMedium, color = Ushaar.colors.muted)
            }
        }
    }
}

/** Three-step scale with the verdict's step highlighted. */
@Composable
private fun RiskMeter(verdict: String) {
    val c = Ushaar.colors
    val levels = listOf("safe" to "Safe", "suspicious" to "Suspicious", "scam" to "Scam")
    val tones = listOf(c.safe, c.suspicious, c.scam)
    val active = levels.indexOfFirst { it.first == verdict }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            levels.forEachIndexed { i, _ ->
                Box(
                    Modifier.weight(1f).height(8.dp).clip(CircleShape)
                        .background(if (i <= active) tones[active].strong.copy(alpha = if (i == active) 1f else 0.45f) else c.hairline),
                )
            }
        }
        Row {
            levels.forEachIndexed { i, (_, label) ->
                Text(
                    label,
                    Modifier.weight(1f),
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = if (i == active) FontWeight.Bold else FontWeight.Normal,
                    color = if (i == active) tones[i].strong else c.muted,
                    textAlign = when (i) { 0 -> TextAlign.Start; 1 -> TextAlign.Center; else -> TextAlign.End },
                )
            }
        }
    }
}

private fun verdictIcon(verdict: String?): ImageVector = when (verdict) {
    "scam", "suspicious" -> Icons.Filled.Warning
    "safe" -> Icons.Filled.CheckCircle
    else -> Icons.Filled.Info
}

@Composable
private fun Labelled(label: String, content: @Composable () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(label.uppercase(), style = MaterialTheme.typography.labelSmall, color = Ushaar.colors.muted, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp)
        content()
    }
}

// ================================================================ recent warnings

@Composable
fun WarningsSection(
    warnings: List<WarningLog.Entry>,
    protectionOn: Boolean,
    resources: ShieldResources,
    onClear: () -> Unit,
    onOpen: (Long) -> Unit,
) {
    if (warnings.isEmpty() && !protectionOn) return
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Recent warnings", style = MaterialTheme.typography.titleLarge)
            if (warnings.isNotEmpty()) {
                Spacer(Modifier.width(8.dp))
                Surface(shape = CircleShape, color = Ushaar.colors.scam.soft) {
                    Text(
                        "${warnings.size}",
                        Modifier.padding(horizontal = 9.dp, vertical = 2.dp),
                        color = Ushaar.colors.scam.strong,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
            Spacer(Modifier.weight(1f))
            if (warnings.isNotEmpty()) TextButton(onClick = onClear) { Text("Clear") }
        }
        if (warnings.isEmpty()) {
            SectionCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        Modifier.size(44.dp).clip(CircleShape).background(Ushaar.colors.safe.soft),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(painterResource(R.drawable.ic_shield), null, tint = Ushaar.colors.safe.strong, modifier = Modifier.size(24.dp))
                    }
                    Spacer(Modifier.width(12.dp))
                    Column {
                        Text("All clear so far", style = MaterialTheme.typography.titleMedium)
                        Text(
                            "Ushaar checks every new SMS in the background and warns you here and in your notifications.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = Ushaar.colors.muted,
                        )
                    }
                }
            }
        }
        warnings.take(20).forEach { w -> WarningRow(w, resources) { onOpen(w.at) } }
    }
}

@Composable
private fun WarningRow(w: WarningLog.Entry, resources: ShieldResources, onClick: () -> Unit) {
    val tone = Ushaar.tone(w.verdict.v)
    Card(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, Ushaar.colors.hairline),
    ) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(42.dp).clip(CircleShape).background(tone.soft), contentAlignment = Alignment.Center) {
                Icon(Icons.Filled.Warning, null, tint = tone.strong, modifier = Modifier.size(22.dp))
            }
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        w.sender ?: "Unknown sender",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.weight(1f, fill = false),
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(
                        DateUtils.getRelativeTimeSpanString(w.at).toString(),
                        style = MaterialTheme.typography.labelMedium,
                        color = Ushaar.colors.muted,
                    )
                }
                Text(
                    "${wording(w.verdict.v).title} · ${Explain.type(w.verdict, resources)}",
                    style = MaterialTheme.typography.labelMedium,
                    color = tone.strong,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(w.body, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            Icon(Icons.Filled.KeyboardArrowRight, null, tint = Ushaar.colors.muted)
        }
    }
}

// ================================================================ how it works, footer

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun HowItWorksCard() {
    SectionCard {
        Text("How Ushaar protects you", style = MaterialTheme.typography.titleLarge)
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            HowStep(Icons.Filled.Email, "An SMS arrives")
            HowStep(Icons.Filled.Lock, "AI checks it on your phone")
            HowStep(Icons.Filled.Notifications, "You're warned before you tap")
        }
        HorizontalDivider(color = Ushaar.colors.hairline)
        Text("Understands", style = MaterialTheme.typography.labelLarge, color = Ushaar.colors.muted)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("English", "हिंदी", "Hinglish", "தமிழ்", "Tanglish").forEach { lang ->
                Surface(shape = CircleShape, color = MaterialTheme.colorScheme.surfaceVariant) {
                    Text(lang, Modifier.padding(horizontal = 14.dp, vertical = 7.dp), style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}

@Composable
private fun RowScope.HowStep(icon: ImageVector, label: String) {
    Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            Modifier.size(48.dp).clip(RoundedCornerShape(16.dp)).background(MaterialTheme.colorScheme.primaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(24.dp))
        }
        Spacer(Modifier.height(8.dp))
        Text(label, style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center, fontWeight = FontWeight.Medium)
    }
}

@Composable
fun PrivacyFooter() {
    Row(Modifier.padding(horizontal = 4.dp, vertical = 4.dp), verticalAlignment = Alignment.Top) {
        Icon(Icons.Filled.Lock, null, tint = Ushaar.colors.muted, modifier = Modifier.size(16.dp).padding(top = 2.dp))
        Spacer(Modifier.width(8.dp))
        Text(
            "Private by design: the AI model runs on this phone and Ushaar has no internet permission, so your messages never leave it. " +
                "\"No scam signs\" is not a guarantee: when in doubt, call the official number.",
            style = MaterialTheme.typography.bodySmall,
            color = Ushaar.colors.muted,
        )
    }
}

// ================================================================ shared bits

@Composable
private fun CardTitle(icon: ImageVector, title: String, subtitle: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier.size(42.dp).clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.primaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(22.dp))
        }
        Spacer(Modifier.width(12.dp))
        Column {
            Text(title, style = MaterialTheme.typography.titleLarge)
            Text(subtitle, style = MaterialTheme.typography.bodyMedium, color = Ushaar.colors.muted)
        }
    }
}

@Composable
private fun SectionCard(content: @Composable () -> Unit) {
    Card(
        Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(28.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, Ushaar.colors.hairline),
    ) {
        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) { content() }
    }
}
