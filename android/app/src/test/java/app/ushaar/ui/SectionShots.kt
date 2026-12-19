package app.ushaar.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import app.ushaar.core.ShieldResources
import app.ushaar.core.Verdict
import app.ushaar.inference.CheckResult
import app.ushaar.sms.WarningLog
import com.android.ide.common.rendering.api.SessionParams
import com.android.resources.Density
import org.junit.Rule
import org.junit.Test
import java.io.File

/** Each part of the screen on its own, at a size where details can be checked by eye. */
class SectionShots {
    @get:Rule
    val paparazzi = Paparazzi(
        deviceConfig = DeviceConfig.PIXEL_6.copy(screenWidth = 618, screenHeight = 1372, density = Density.HIGH, xdpi = 240, ydpi = 240),
        renderingMode = SessionParams.RenderingMode.SHRINK,
        maxPercentDifference = 0.1,
    )

    private val res = ShieldResources(
        File("src/main/assets/shield_resources.json").readText(),
        File("src/main/assets/public_suffixes.txt").readText(),
    )
    private val entry = WarningLog.Entry(
        System.currentTimeMillis() - 120_000, "8123456789",
        "ALERT: Your electricity connection will be disconnected tonight at 9:30 PM as your last bill is not updated. Call electricity officer immediately 8123456789",
        Verdict("scam", "utility_disconnect", listOf("urgency", "block_or_cut_threat", "personal_number_sender", "impersonates_authority"), 0.97),
    )

    private fun shot(content: @Composable () -> Unit) = paparazzi.snapshot {
        UshaarTheme { Column(Modifier.background(MaterialTheme.colorScheme.background).padding(16.dp)) { content() } }
    }

    @Test fun hero() = paparazzi.snapshot { UshaarTheme { Hero(protectionOn = true, warningCount = 3) } }

    @Test fun checkCard() = shot {
        CheckCard(EXAMPLES[0].body, {}, EXAMPLES[0].sender, {}, enabled = true, checking = false, onCheck = {}, onExample = {}, onClear = {})
    }

    @Test fun checking() = shot { CheckingCard() }

    @Test fun scamResult() = shot {
        ResultCard(
            CheckResult(Verdict("scam", "fake_kyc", listOf("lookalike_link", "odd_domain", "asks_personal_data", "personal_number_sender"), 0.97), "", "", 3900),
            res,
        )
    }

    @Test fun suspiciousResult() = shot {
        ResultCard(CheckResult(Verdict("suspicious", "parcel_delivery", listOf("shortened_link"), 0.71), "", "", 4100), res)
    }

    @Test fun safeResult() = shot { ResultCard(CheckResult(Verdict("safe", "bank_transaction", emptyList(), 0.95), "", "", 3400), res) }

    @Test fun warningDetail() = shot { WarningDetailCard(entry, res) {} }

    @Test fun warnings() = shot { WarningsSection(listOf(entry, entry.copy(at = entry.at - 3_600_000)), true, res, {}, {}) }

    @Test fun howItWorks() = shot { HowItWorksCard() }

    @Test fun setup() = shot { SetupCard(modelReady = true, permissionsOn = false, importProgress = null, importMessage = null, onPickModel = {}, onAllow = {}) }
}
