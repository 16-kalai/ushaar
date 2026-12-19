package app.ushaar.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.windowInsetsTopHeight
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.ushaar.core.ShieldResources
import app.ushaar.inference.CheckResult
import app.ushaar.sms.WarningLog
import kotlinx.coroutines.delay

/** Everything the screen shows. Built by MainActivity; rendered without side effects, so it can be screenshot-tested. */
@Immutable
data class UiState(
    val modelReady: Boolean,
    val permissionsOn: Boolean,
    val importProgress: Float? = null,
    val importMessage: String? = null,
    val text: String = "",
    val sender: String = "",
    val checking: Boolean = false,
    val result: CheckResult? = null,
    val error: String? = null,
    val warnings: List<WarningLog.Entry> = emptyList(),
    val opened: WarningLog.Entry? = null,
) {
    val protectionOn: Boolean get() = modelReady && permissionsOn
}

/** What the user can do. Each callback only changes state in MainActivity. */
class UiActions(
    val onText: (String) -> Unit = {},
    val onSender: (String) -> Unit = {},
    val onCheck: () -> Unit = {},
    val onExample: (Example) -> Unit = {},
    val onClear: () -> Unit = {},
    val onPickModel: () -> Unit = {},
    val onAllow: () -> Unit = {},
    val onOpenWarning: (Long) -> Unit = {},
    val onCloseWarning: () -> Unit = {},
    val onClearWarnings: () -> Unit = {},
)

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun UshaarScreen(
    state: UiState,
    resources: ShieldResources,
    actions: UiActions,
    // Screenshot tests render the whole page at once instead of a scrolling viewport.
    scrollable: Boolean = true,
) {
    val scroll = rememberScrollState()
    val resultView = remember { BringIntoViewRequester() }
    val busyView = remember { BringIntoViewRequester() }
    LaunchedEffect(state.result) { if (state.result != null) { delay(250); resultView.bringIntoView() } }
    LaunchedEffect(state.checking) { if (state.checking) { delay(150); busyView.bringIntoView() } }
    LaunchedEffect(state.opened?.at) { if (state.opened != null) scroll.animateScrollTo(0) }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Column(
            Modifier
                .fillMaxWidth()
                .imePadding()
                .then(if (scrollable) Modifier.fillMaxSize().verticalScroll(scroll) else Modifier),
        ) {
            Hero(protectionOn = state.protectionOn, warningCount = state.warnings.size)

            Column(
                Modifier.padding(horizontal = 16.dp).padding(top = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Reveal(state.opened != null) {
                    state.opened?.let { WarningDetailCard(it, resources, onClose = actions.onCloseWarning) }
                }
                Reveal(!state.protectionOn) {
                    SetupCard(
                        modelReady = state.modelReady,
                        permissionsOn = state.permissionsOn,
                        importProgress = state.importProgress,
                        importMessage = state.importMessage,
                        onPickModel = actions.onPickModel,
                        onAllow = actions.onAllow,
                    )
                }
                CheckCard(
                    text = state.text,
                    onText = actions.onText,
                    sender = state.sender,
                    onSender = actions.onSender,
                    enabled = state.modelReady,
                    checking = state.checking,
                    onCheck = actions.onCheck,
                    onExample = actions.onExample,
                    onClear = actions.onClear,
                )
                Reveal(state.checking) { Box(Modifier.bringIntoViewRequester(busyView)) { CheckingCard() } }
                Reveal(state.error != null) { ErrorNote(state.error.orEmpty()) }
                Reveal(state.result != null) {
                    state.result?.let { Box(Modifier.bringIntoViewRequester(resultView)) { ResultCard(it, resources) } }
                }
                WarningsSection(
                    warnings = state.warnings,
                    protectionOn = state.protectionOn,
                    resources = resources,
                    onClear = actions.onClearWarnings,
                    onOpen = actions.onOpenWarning,
                )
                HowItWorksCard()
                PrivacyFooter()
                Spacer(Modifier.height(8.dp))
            }
            Spacer(Modifier.navigationBarsPadding())
        }
        // Keeps the status bar readable when cards scroll under it.
        Box(Modifier.fillMaxWidth().windowInsetsTopHeight(WindowInsets.statusBars).background(Ushaar.colors.heroStart))
    }
}

@Composable
private fun Reveal(visible: Boolean, content: @Composable () -> Unit) {
    AnimatedVisibility(visible, enter = fadeIn() + expandVertically(), exit = fadeOut() + shrinkVertically()) { content() }
}
