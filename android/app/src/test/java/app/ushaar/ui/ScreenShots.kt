package app.ushaar.ui

import androidx.compose.runtime.Composable
import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import app.ushaar.core.ShieldResources
import app.ushaar.core.Verdict
import app.ushaar.inference.CheckResult
import app.ushaar.sms.WarningLog
import com.android.resources.NightMode
import com.android.ide.common.rendering.api.SessionParams
import org.junit.Rule
import org.junit.Test
import java.io.File

/**
 * Renders every main screen state to PNG on the JVM, no emulator needed.
 * Record: ./gradlew recordPaparazziDebug   Check against the records: ./gradlew verifyPaparazziDebug
 */
class ScreenShots {
    @get:Rule
    val paparazzi = Paparazzi(
        deviceConfig = DeviceConfig.PIXEL_6,
        renderingMode = SessionParams.RenderingMode.V_SCROLL,
        maxPercentDifference = 0.1,
    )

    private val res = ShieldResources(
        File("src/main/assets/shield_resources.json").readText(),
        File("src/main/assets/public_suffixes.txt").readText(),
    )
    private val now = System.currentTimeMillis()
    private val min = 60_000L

    private val warnings = listOf(
        WarningLog.Entry(
            now - 2 * min, "8123456789",
            "ALERT: Your electricity connection will be disconnected tonight at 9:30 PM as your last bill is not updated. Call electricity officer immediately 8123456789",
            Verdict("scam", "utility_disconnect", listOf("urgency", "block_or_cut_threat", "personal_number_sender", "impersonates_authority"), 0.97),
        ),
        WarningLog.Entry(
            now - 41 * min, "9988776655",
            "Mumbai Police Cyber Cell: Your Aadhaar is linked to a money laundering case. Transfer Rs 95,000 for verification or face digital arrest.",
            Verdict("scam", "legal_threat", listOf("impersonates_authority", "asks_payment", "personal_number_sender"), 0.96),
        ),
        WarningLog.Entry(
            now - 3 * 60 * min, "9003122841",
            "Hi sir, part time job irukku. Daily 3000 to 8000 earn pannalam. YouTube video like pannunga podhum.",
            Verdict("scam", "job_task", listOf("unsolicited_income", "call_or_whatsapp_number", "personal_number_sender"), 0.97),
        ),
    )
    private val kyc = EXAMPLES[0]
    private val scamResult = CheckResult(
        Verdict("scam", "fake_kyc", listOf("lookalike_link", "odd_domain", "asks_personal_data", "personal_number_sender"), 0.97),
        raw = "", modelInput = "", millis = 3900,
    )
    private val safeResult = CheckResult(Verdict("safe", "bank_transaction", emptyList(), 0.95), raw = "", modelInput = "", millis = 3400)

    private fun shot(state: UiState) = paparazzi.snapshot { UshaarTheme { UshaarScreen(state, res, UiActions(), scrollable = false) } }

    @Test fun home() = shot(UiState(modelReady = true, permissionsOn = true, warnings = warnings))

    @Test fun homeFirstRun() = shot(UiState(modelReady = true, permissionsOn = true))

    @Test fun setup() = shot(UiState(modelReady = false, permissionsOn = false))

    @Test fun checking() = shot(UiState(modelReady = true, permissionsOn = true, text = kyc.body, sender = kyc.sender, checking = true, warnings = warnings))

    @Test fun scamResult() = shot(UiState(modelReady = true, permissionsOn = true, text = kyc.body, sender = kyc.sender, result = scamResult, warnings = warnings))

    @Test fun safeResult() = shot(
        UiState(modelReady = true, permissionsOn = true, text = EXAMPLES[1].body, sender = EXAMPLES[1].sender, result = safeResult, warnings = warnings),
    )

    @Test fun warningDetail() = shot(UiState(modelReady = true, permissionsOn = true, warnings = warnings, opened = warnings[0]))

    @Test fun darkScamResult() {
        paparazzi.unsafeUpdateConfig(deviceConfig = DeviceConfig.PIXEL_6.copy(nightMode = NightMode.NIGHT))
        shot(UiState(modelReady = true, permissionsOn = true, text = kyc.body, sender = kyc.sender, result = scamResult, warnings = warnings))
    }
}
