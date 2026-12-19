package dev.automata.app.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.em
import dev.automata.app.R

// The web app's fonts (static/*.woff2, converted): Space Grotesk for text, IBM Plex Mono for
// labels and addresses, Cormorant for titles. Their licenses are in assets/licenses.
val Grotesk = FontFamily(
    Font(R.font.space_grotesk_regular, FontWeight.Normal),
    Font(R.font.space_grotesk_semibold, FontWeight.SemiBold),
    Font(R.font.space_grotesk_semibold, FontWeight.Bold),
)
val Plex = FontFamily(Font(R.font.ibm_plex_mono_regular, FontWeight.Normal))
val Cormorant = FontFamily(Font(R.font.cormorant_medium, FontWeight.Medium))

private fun TextStyle.grotesk() = copy(fontFamily = Grotesk, letterSpacing = (-0.012).em)

val Typography = Typography().run {
    Typography(
        displayLarge = displayLarge.grotesk(), displayMedium = displayMedium.grotesk(), displaySmall = displaySmall.grotesk(),
        headlineLarge = headlineLarge.grotesk(), headlineMedium = headlineMedium.grotesk(), headlineSmall = headlineSmall.grotesk(),
        titleLarge = titleLarge.grotesk(), titleMedium = titleMedium.grotesk(), titleSmall = titleSmall.grotesk(),
        bodyLarge = bodyLarge.grotesk(), bodyMedium = bodyMedium.grotesk(), bodySmall = bodySmall.grotesk(),
        labelLarge = labelLarge.grotesk(), labelMedium = labelMedium.grotesk(), labelSmall = labelSmall.grotesk(),
    )
}
