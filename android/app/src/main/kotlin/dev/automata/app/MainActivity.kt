package dev.automata.app

import android.graphics.drawable.ColorDrawable
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.toArgb
import androidx.core.content.ContextCompat
import dev.automata.app.ui.theme.AutomataTheme
import dev.automata.app.ui.theme.ThemeStore
import dev.automata.app.ui.theme.currentPalette

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ThemeStore.load(this)
        ThemeStore.saved?.let { window.setBackgroundDrawable(ColorDrawable(it.paper.toArgb())) }
        askForSmoothestScreen()
        enableEdgeToEdge()
        setContent {
            val palette = currentPalette()
            // Status and navigation bars take the paper colour, with icons that read on it.
            LaunchedEffect(palette) {
                val paper = palette.paper.toArgb()
                val bar = if (palette.light) SystemBarStyle.light(paper, paper) else SystemBarStyle.dark(paper)
                enableEdgeToEdge(statusBarStyle = bar, navigationBarStyle = bar)
            }
            AutomataTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background,
                ) {
                    MainNavigation()
                }
            }
        }
    }

    /** Many phones keep an app at 60 Hz unless it asks for the screen's fastest rate at this resolution. */
    private fun askForSmoothestScreen() {
        val display = ContextCompat.getDisplayOrDefault(this)
        val now = display.mode
        val best = display.supportedModes
            .filter { it.physicalWidth == now.physicalWidth && it.physicalHeight == now.physicalHeight }
            .maxByOrNull { it.refreshRate } ?: return
        window.attributes = window.attributes.apply { preferredDisplayModeId = best.modeId }
    }
}
