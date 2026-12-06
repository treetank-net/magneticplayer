package net.treetank.magneticplayer

import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.IconButton
import androidx.compose.material3.PlainTooltip
import androidx.compose.material3.Text
import androidx.compose.material3.TooltipBox
import androidx.compose.material3.TooltipDefaults
import androidx.compose.material3.rememberTooltipState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier

/**
 * The name of an icon-only button on a long press (plan-navigation.md, the owner's decision 5 of 2026-12-06: icons
 * stay where they are clear, and each one says what it is when held). [tip] null: no tooltip.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Tip(tip: String?, content: @Composable () -> Unit) {
    if (tip.isNullOrBlank()) return content()
    TooltipBox(TooltipDefaults.rememberPlainTooltipPositionProvider(), { PlainTooltip { Text(tip) } }, rememberTooltipState()) {
        content()
    }
}

/** [IconButton] with its name as a long-press tooltip ([Tip]); the icon keeps its content description. */
@Composable
fun TipIconButton(tip: String?, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true,
                  content: @Composable () -> Unit) {
    Tip(tip) { IconButton(onClick, modifier, enabled, content = content) }
}
