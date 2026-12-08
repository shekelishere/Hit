package app.alpha.storagecleaner.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val Freeable = Color(0xFF2EBD6B)
val Danger = Color(0xFFE5484D)

private val LightColors = lightColorScheme(
    primary = Color(0xFF5F4AF4),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFE6E1FF),
    onPrimaryContainer = Color(0xFF1B0A6B),
    background = Color(0xFFF4F3F8),
    onBackground = Color(0xFF1A1A1F),
    surface = Color(0xFFF4F3F8),
    onSurface = Color(0xFF1A1A1F),
    surfaceContainer = Color.White,
    onSurfaceVariant = Color(0xFF6B6A78),
    outlineVariant = Color(0xFFE3E1EA),
    error = Danger,
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFF8D7CFF),
    onPrimary = Color(0xFF14083F),
    primaryContainer = Color(0xFF2E2470),
    onPrimaryContainer = Color(0xFFE6E1FF),
    background = Color(0xFF0F0E14),
    onBackground = Color(0xFFECEAF3),
    surface = Color(0xFF0F0E14),
    onSurface = Color(0xFFECEAF3),
    surfaceContainer = Color(0xFF1C1B24),
    onSurfaceVariant = Color(0xFF9F9DAD),
    outlineVariant = Color(0xFF2C2B36),
    error = Danger,
)

@Composable
fun AlphaTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) DarkColors else LightColors,
        content = content,
    )
}
