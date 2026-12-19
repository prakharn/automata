package dev.automata.app.ui.main

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import dev.automata.app.ui.theme.Grotesk
import dev.automata.app.ui.theme.LocalPalette
import dev.automata.app.ui.theme.Plex

// Pieces of Automata's look (static/automata.css), for the app's own screens.

/** Square corners with a slight round, as on the web app's buttons and cards. */
val Corner = RoundedCornerShape(3.dp)

/** The paper with its faint 32px grid. */
@Composable
fun Modifier.paperGrid(): Modifier {
    val k = LocalPalette.current
    return background(k.paper).drawBehind {
        val step = 32.dp.toPx()
        val line = 1.dp.toPx()
        var x = 0f
        while (x < size.width) { drawLine(k.soft, Offset(x, 0f), Offset(x, size.height), line); x += step }
        var y = 0f
        while (y < size.height) { drawLine(k.soft, Offset(0f, y), Offset(size.width, y), line); y += step }
    }
}

/** A small uppercase mono label, like the web app's section titles. */
@Composable
fun Eyebrow(text: String, modifier: Modifier = Modifier, color: Color = LocalPalette.current.secondInk) {
    Text(
        text = text.uppercase(),
        color = color,
        fontFamily = Plex,
        fontSize = 11.sp,
        letterSpacing = 0.09.em,
        modifier = modifier,
    )
}

/** The diamond marker; hollow while something is pending. */
@Composable
fun Diamond(color: Color, size: Dp = 8.dp, hollow: Boolean = false) {
    Box(
        Modifier
            .size(size)
            .rotate(45f)
            .then(if (hollow) Modifier.border(1.25.dp, color) else Modifier.background(color)),
    )
}

/** The main action: accent fill, ink edge and a hard offset shadow that the press pushes into. */
@Composable
fun HotButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    busy: Boolean = false,
) {
    val k = LocalPalette.current
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val shift = if (pressed && enabled) 2.dp else 0.dp
    Box(modifier = modifier) {
        Box(
            Modifier
                .matchParentSize()
                .offset(2.dp, 2.dp)
                .background(if (pressed || !enabled) Color.Transparent else k.hair, Corner),
        )
        Row(
            modifier = Modifier
                .offset(shift, shift)
                .fillMaxWidth()
                .heightIn(min = 46.dp)
                .background(if (enabled) k.accent else k.faint, Corner)
                .border(1.dp, k.ink, Corner)
                .clickable(source, indication = null, enabled = enabled, role = Role.Button, onClick = onClick)
                .padding(horizontal = 18.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (busy) {
                CircularProgressIndicator(Modifier.size(15.dp), color = k.onAccent, strokeWidth = 1.5.dp)
                Spacer(Modifier.size(10.dp))
            }
            Text(text, color = k.onAccent, fontFamily = Grotesk, fontWeight = FontWeight.Bold, fontSize = 15.sp,
                letterSpacing = (-0.02).em)
        }
    }
}

/** A quiet bordered button. */
@Composable
fun PlainButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val k = LocalPalette.current
    Box(
        modifier = modifier
            .heightIn(min = 46.dp)
            .background(k.surface, Corner)
            .border(1.dp, k.rule, Corner)
            .clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 18.dp, vertical = 10.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, color = k.ink, fontFamily = Grotesk, fontSize = 15.sp)
    }
}

/** A small text action, underlined when it's the one to notice. */
@Composable
fun TextAction(text: String, onClick: () -> Unit, strong: Boolean = false) {
    val k = LocalPalette.current
    Text(
        text = text,
        color = if (strong) k.ink else k.muted,
        fontFamily = Grotesk,
        fontSize = 13.sp,
        fontWeight = if (strong) FontWeight.SemiBold else FontWeight.Normal,
        textDecoration = if (strong) TextDecoration.Underline else null,
        modifier = Modifier
            .clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 8.dp, vertical = 10.dp),
    )
}

/** A bordered card on the paper. */
@Composable
fun Modifier.card(border: Color = LocalPalette.current.rule): Modifier {
    val k = LocalPalette.current
    return background(k.surface, Corner).border(BorderStroke(1.dp, border), Corner)
}

@Composable
fun automataFieldColors() = LocalPalette.current.let { k ->
    OutlinedTextFieldDefaults.colors(
        focusedTextColor = k.ink,
        unfocusedTextColor = k.ink,
        focusedBorderColor = k.ink,
        unfocusedBorderColor = k.rule,
        focusedLabelColor = k.ink,
        unfocusedLabelColor = k.muted,
        cursorColor = k.ink,
        focusedContainerColor = k.surface,
        unfocusedContainerColor = k.surface,
        focusedPlaceholderColor = k.faint,
        unfocusedPlaceholderColor = k.faint,
    )
}

/** A full-width hairline. */
@Composable
fun Hairline(modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().height(1.dp).background(LocalPalette.current.rule))
}
