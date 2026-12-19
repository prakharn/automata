package dev.automata.app.ui.theme

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import kotlin.math.max
import kotlin.math.min

/**
 * Automata's colours, worked out the way the web app's theme.js and automata.css do: a paper and an
 * ink, an accent (ink by default) and a second accent (rust), with the in-between tones mixed from
 * paper and ink in sRGB, like CSS color-mix().
 */
data class AutomataPalette(
    val paper: Color,
    val ink: Color,
    val accent: Color,
    val second: Color,
) {
    val light: Boolean = paper.luminance() > 0.35f
    val surface: Color = mix(paper, ink, 0.03f)
    val lift: Color = mix(paper, ink, 0.06f)
    val rule: Color = mix(paper, ink, 0.12f)
    val faint: Color = mix(paper, ink, 0.60f)
    val muted: Color = mix(paper, ink, 0.71f)
    val hair: Color = ink.copy(alpha = 0.24f)   // hard offset shadows
    val soft: Color = ink.copy(alpha = 0.04f)   // the 32px background grid
    val accentInk: Color = readable(accent)
    val secondInk: Color = readable(second)
    val onAccent: Color = onColour(accent)
    val danger: Color = readable(if (light) Color(0xFF9E3B2C) else Color(0xFFFF8A7A))
    val warn: Color = readable(if (light) Color(0xFF8A6418) else Color(0xFFFFCF78))

    /** The colour itself if it reads on paper (4.5:1), else moved toward black or white until it does. */
    private fun readable(c: Color): Color {
        if (contrast(c, paper) >= 4.5f) return c
        val toward = if (light) Color.Black else Color.White
        var t = 0.05f
        while (t < 1f) {
            val m = mix(c, toward, t)
            if (contrast(m, paper) >= 4.5f) return m
            t += 0.05f
        }
        return toward
    }

    companion object {
        val Light = AutomataPalette(Color(0xFFE4E1D5), Color(0xFF302F2A), Color(0xFF302F2A), Color(0xFF844634))
        val Dark = AutomataPalette(Color(0xFF161714), Color(0xFFE8E5D9), Color(0xFFE8E5D9), Color(0xFFE7B0A4))

        /** Builds a palette from the web app's --paper, --ink, --acid and --violet values ("#rrggbb"). */
        fun fromHex(paper: String, ink: String, accent: String, second: String): AutomataPalette? {
            val p = hex(paper) ?: return null
            val i = hex(ink) ?: return null
            val base = if (p.luminance() > 0.35f) Light else Dark
            return AutomataPalette(p, i, hex(accent) ?: i, hex(second) ?: base.second)
        }

        fun hex(v: String): Color? {
            val s = v.trim()
            if (!Regex("^#[0-9a-fA-F]{6}$").matches(s)) return null
            return Color(0xFF000000 or s.substring(1).toLong(16))
        }
    }
}

fun Color.toHex(): String = "#%06x".format(
    (Math.round(red * 255) shl 16) or (Math.round(green * 255) shl 8) or Math.round(blue * 255)
)

private fun mix(a: Color, b: Color, t: Float) = Color(
    red = a.red + (b.red - a.red) * t,
    green = a.green + (b.green - a.green) * t,
    blue = a.blue + (b.blue - a.blue) * t,
    alpha = 1f,
)

private fun contrast(a: Color, b: Color): Float {
    val x = a.luminance() + 0.05f
    val y = b.luminance() + 0.05f
    return max(x, y) / min(x, y)
}

private fun onColour(c: Color): Color {
    val dark = Color(0xFF11130A)
    val light = Color(0xFFF6F4EC)
    return if (contrast(c, dark) >= contrast(c, light)) dark else light
}
