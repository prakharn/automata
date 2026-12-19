package dev.automata.app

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
import dev.automata.app.ui.theme.AutomataTheme
import dev.automata.app.ui.theme.ThemeStore
import dev.automata.app.ui.theme.currentPalette

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ThemeStore.load(this)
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
}
