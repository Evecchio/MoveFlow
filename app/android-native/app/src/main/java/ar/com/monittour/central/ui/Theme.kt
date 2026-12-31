package ar.com.monittour.central.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val MonitGreen = Color(0xFF22C55E)
val MonitGreenDark = Color(0xFF16A34A)
val MonitAmber = Color(0xFFF59E0B)
val MonitRed = Color(0xFFEF4444)
val MonitBlue = Color(0xFF38BDF8)

private val DarkColors = darkColorScheme(
    primary = MonitGreen,
    onPrimary = Color(0xFF042411),
    primaryContainer = Color(0xFF134E2A),
    onPrimaryContainer = Color(0xFFD1FAE5),
    secondary = MonitBlue,
    onSecondary = Color(0xFF082F49),
    background = Color(0xFF0B1120),
    onBackground = Color(0xFFF8FAFC),
    surface = Color(0xFF131C31),
    onSurface = Color(0xFFF8FAFC),
    surfaceVariant = Color(0xFF19243D),
    onSurfaceVariant = Color(0xFF94A3B8),
    outline = Color(0xFF29354F),
    error = MonitRed,
    onError = Color.White
)

private val LightColors = lightColorScheme(
    primary = MonitGreenDark,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFDCFCE7),
    onPrimaryContainer = Color(0xFF064E3B),
    secondary = Color(0xFF0284C7),
    onSecondary = Color.White,
    background = Color(0xFFF4F6FA),
    onBackground = Color(0xFF0F172A),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF0F172A),
    surfaceVariant = Color(0xFFE9EEF5),
    onSurfaceVariant = Color(0xFF475569),
    outline = Color(0xFFCBD5E1),
    error = Color(0xFFDC2626),
    onError = Color.White
)

@Composable
fun MonitTourTheme(darkTheme: Boolean, content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        content = content
    )
}
