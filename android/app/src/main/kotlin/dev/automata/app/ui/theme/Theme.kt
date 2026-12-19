package dev.automata.app.ui.theme

import android.content.Context
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf

val LocalPalette = staticCompositionLocalOf { AutomataPalette.Light }

/**
 * The theme picked in Automata's own settings, read from the web app after each page load and kept,
 * so the app's screens look the same before the PC answers. Until then the phone's light or dark
 * setting decides.
 */
object ThemeStore {
    private const val PREFS = "automata_theme"
    var saved by mutableStateOf<AutomataPalette?>(null)
        private set

    fun load(context: Context) {
        val p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        saved = AutomataPalette.fromHex(
            p.getString("paper", "").orEmpty(), p.getString("ink", "").orEmpty(),
            p.getString("accent", "").orEmpty(), p.getString("second", "").orEmpty(),
        )
    }

    fun save(context: Context, palette: AutomataPalette) {
        if (palette == saved) return
        saved = palette
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString("paper", palette.paper.toHex()).putString("ink", palette.ink.toHex())
            .putString("accent", palette.accent.toHex()).putString("second", palette.second.toHex())
            .apply()
    }
}

@Composable
fun currentPalette(): AutomataPalette =
    ThemeStore.saved ?: if (isSystemInDarkTheme()) AutomataPalette.Dark else AutomataPalette.Light

@Composable
fun AutomataTheme(content: @Composable () -> Unit) {
    val k = currentPalette()
    val base = if (k.light) lightColorScheme() else darkColorScheme()
    val scheme = base.copy(
        primary = k.accent, onPrimary = k.onAccent,
        primaryContainer = k.lift, onPrimaryContainer = k.ink,
        secondary = k.secondInk, onSecondary = k.paper, tertiary = k.secondInk,
        background = k.paper, onBackground = k.ink,
        surface = k.surface, onSurface = k.ink,
        surfaceVariant = k.lift, onSurfaceVariant = k.muted,
        outline = k.rule, outlineVariant = k.rule, error = k.danger,
    )
    CompositionLocalProvider(LocalPalette provides k) {
        MaterialTheme(colorScheme = scheme, typography = Typography, content = content)
    }
}
