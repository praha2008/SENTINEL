package app.sentinel.ui.theme

import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import app.sentinel.data.ThemeChoice

/** Colours beyond Material's: the web/HUD line colour and the good / warn / bad signal colours. */
@Immutable
data class Skin(
    val choice: ThemeChoice,
    val bg: Color,
    val card: Color,
    val cardHigh: Color,
    val accent: Color,
    val accent2: Color,
    val web: Color,
    val text: Color,
    val muted: Color,
    val good: Color,
    val warn: Color,
    val bad: Color,
)

val SpiderSkin = Skin(
    choice = ThemeChoice.SPIDER,
    bg = Color(0xFF0A0A10), card = Color(0xFF16161F), cardHigh = Color(0xFF20202C),
    accent = Color(0xFFE3242B), accent2 = Color(0xFF2F6BFF),
    web = Color(0xFFFFFFFF), text = Color(0xFFF4F4F8), muted = Color(0xFF9A9AAE),
    good = Color(0xFF3DDC84), warn = Color(0xFFFFB020), bad = Color(0xFFFF4D5E),
)

val JarvisSkin = Skin(
    choice = ThemeChoice.JARVIS,
    bg = Color(0xFF050B14), card = Color(0xFF0C1726), cardHigh = Color(0xFF122033),
    accent = Color(0xFF3BE3FF), accent2 = Color(0xFFFFC247),
    web = Color(0xFF3BE3FF), text = Color(0xFFE8F6FF), muted = Color(0xFF8AA4B8),
    good = Color(0xFF3DDC84), warn = Color(0xFFFFC247), bad = Color(0xFFFF5470),
)

val LocalSkin = staticCompositionLocalOf { SpiderSkin }

private val type = Typography().let { t ->
    t.copy(
        displaySmall = t.displaySmall.copy(fontWeight = FontWeight.Black, letterSpacing = (-0.5).sp),
        headlineMedium = t.headlineMedium.copy(fontWeight = FontWeight.Bold),
        titleLarge = t.titleLarge.copy(fontWeight = FontWeight.Bold),
        titleMedium = t.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        labelSmall = t.labelSmall.copy(letterSpacing = 1.2.sp),
    )
}

/** Amounts use tabular (equal-width) digits, so columns of money line up. */
val Figures = TextStyle(fontWeight = FontWeight.Bold, fontFeatureSettings = "tnum")

@Composable
fun SentinelTheme(choice: ThemeChoice, content: @Composable () -> Unit) {
    val s = if (choice == ThemeChoice.JARVIS) JarvisSkin else SpiderSkin
    val scheme = darkColorScheme(
        primary = s.accent, onPrimary = if (choice == ThemeChoice.JARVIS) Color(0xFF00131A) else Color.White,
        secondary = s.accent2, onSecondary = Color.Black,
        background = s.bg, onBackground = s.text,
        surface = s.card, onSurface = s.text,
        surfaceVariant = s.cardHigh, onSurfaceVariant = s.muted,
        surfaceContainer = s.card, surfaceContainerHigh = s.cardHigh, surfaceContainerHighest = s.cardHigh,
        surfaceContainerLow = s.card, surfaceContainerLowest = s.bg,
        outline = s.muted.copy(alpha = 0.5f), outlineVariant = s.web.copy(alpha = 0.12f),
        error = s.bad, onError = Color.White,
        primaryContainer = s.accent.copy(alpha = 0.22f), onPrimaryContainer = s.text,
        secondaryContainer = s.accent2.copy(alpha = 0.22f), onSecondaryContainer = s.text,
    )
    CompositionLocalProvider(LocalSkin provides s) {
        MaterialTheme(colorScheme = scheme, typography = type) {
            CompositionLocalProvider(LocalContentColor provides s.text, content = content)
        }
    }
}
