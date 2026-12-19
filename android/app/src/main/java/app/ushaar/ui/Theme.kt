package app.ushaar.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Colours for one verdict: strong for text and icons, soft for backgrounds. */
@Immutable
data class Tone(val strong: Color, val soft: Color, val onStrong: Color = Color.White)

@Immutable
data class UshaarColors(
    val heroStart: Color,
    val heroEnd: Color,
    val scam: Tone,
    val suspicious: Tone,
    val safe: Tone,
    val muted: Color,
    val hairline: Color,
)

private val LightUshaar = UshaarColors(
    heroStart = Color(0xFF14185A),
    heroEnd = Color(0xFF3F3FD6),
    scam = Tone(Color(0xFFD92D20), Color(0xFFFEF3F2)),
    suspicious = Tone(Color(0xFFB54708), Color(0xFFFFF7E6)),
    safe = Tone(Color(0xFF067647), Color(0xFFECFDF3)),
    muted = Color(0xFF5B6375),
    hairline = Color(0xFFE4E7EC),
)

private val DarkUshaar = UshaarColors(
    heroStart = Color(0xFF0E1140),
    heroEnd = Color(0xFF2E2FA8),
    scam = Tone(Color(0xFFFF8A80), Color(0xFF3A1714), Color(0xFF2B0B08)),
    suspicious = Tone(Color(0xFFFFC266), Color(0xFF3A2A10), Color(0xFF2B1A00)),
    safe = Tone(Color(0xFF6CE9A6), Color(0xFF0F2E22), Color(0xFF00261A)),
    muted = Color(0xFFA0A7B8),
    hairline = Color(0xFF2A2F45),
)

val LocalUshaar = staticCompositionLocalOf { LightUshaar }

private val LightScheme = lightColorScheme(
    primary = Color(0xFF3F3FD6),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFE6E7FF),
    onPrimaryContainer = Color(0xFF14185A),
    background = Color(0xFFF4F5FA),
    onBackground = Color(0xFF101828),
    surface = Color.White,
    onSurface = Color(0xFF101828),
    surfaceVariant = Color(0xFFF1F2F7),
    onSurfaceVariant = Color(0xFF5B6375),
    outline = Color(0xFFD0D5DD),
    error = Color(0xFFD92D20),
)

private val DarkScheme = darkColorScheme(
    primary = Color(0xFFA9AAFF),
    onPrimary = Color(0xFF14185A),
    primaryContainer = Color(0xFF2A2C7A),
    onPrimaryContainer = Color(0xFFE6E7FF),
    background = Color(0xFF0B0D17),
    onBackground = Color(0xFFF2F4F7),
    surface = Color(0xFF151827),
    onSurface = Color(0xFFF2F4F7),
    surfaceVariant = Color(0xFF1D2133),
    onSurfaceVariant = Color(0xFFA0A7B8),
    outline = Color(0xFF3A3F57),
    error = Color(0xFFFF8A80),
)

private val Type = Typography().let { t ->
    t.copy(
        headlineMedium = t.headlineMedium.copy(fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp),
        titleLarge = t.titleLarge.copy(fontWeight = FontWeight.Bold),
        titleMedium = t.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        labelLarge = t.labelLarge.copy(fontWeight = FontWeight.SemiBold, fontSize = 15.sp),
        bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 23.sp),
    )
}

@Composable
fun UshaarTheme(content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    CompositionLocalProvider(LocalUshaar provides if (dark) DarkUshaar else LightUshaar) {
        MaterialTheme(colorScheme = if (dark) DarkScheme else LightScheme, typography = Type, content = content)
    }
}

object Ushaar {
    val colors: UshaarColors @Composable get() = LocalUshaar.current

    @Composable
    fun tone(verdict: String?): Tone = when (verdict) {
        "scam" -> colors.scam
        "suspicious" -> colors.suspicious
        "safe" -> colors.safe
        else -> Tone(colors.muted, MaterialTheme.colorScheme.surfaceVariant)
    }
}
