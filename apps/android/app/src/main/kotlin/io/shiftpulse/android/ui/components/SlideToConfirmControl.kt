package io.shiftpulse.android.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import kotlin.math.roundToInt

/**
 * Thumb-zone 56dp slide-to-confirm control preventing accidental taps in field conditions.
 * Accessible via semantic click action for TalkBack / automated UI tests as well as drag gesture.
 */
@Composable
fun SlideToConfirmControl(
  label: String,
  enabled: Boolean,
  onConfirmed: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val extended = ShiftPulseTheme.colors
  val density = LocalDensity.current
  val thumbSize = 48.dp
  val trackPadding = 4.dp

  var rawOffsetPx by remember(label) { mutableFloatStateOf(0f) }
  val animatedOffsetPx by animateFloatAsState(targetValue = rawOffsetPx, label = "slideThumb")

  BoxWithConstraints(
    modifier = modifier
      .fillMaxWidth()
      .height(ShiftPulseDimens.PrimaryCtaHeight)
      .clip(RoundedCornerShape(999.dp))
      .background(if (enabled) MaterialTheme.colorScheme.secondary else extended.mutedSurface)
      .border(
        width = ShiftPulseDimens.HairlineWidth,
        color = if (enabled) MaterialTheme.colorScheme.primary else extended.borderHairline,
        shape = RoundedCornerShape(999.dp),
      )
      .semantics(mergeDescendants = true) {
        contentDescription = label
        role = Role.Button
        if (enabled) {
          onClick(label = label) {
            onConfirmed()
            true
          }
        }
      },
    contentAlignment = Alignment.CenterStart,
  ) {
    val maxOffsetPx = with(density) {
      (maxWidth - thumbSize - trackPadding * 2).toPx().coerceAtLeast(1f)
    }

    Text(
      text = label,
      style = MaterialTheme.typography.labelLarge,
      fontWeight = FontWeight.Bold,
      color = if (enabled) MaterialTheme.colorScheme.onSecondary else extended.mutedInk,
      modifier = Modifier.align(Alignment.Center),
    )

    Box(
      modifier = Modifier
        .padding(start = trackPadding)
        .offset { IntOffset(animatedOffsetPx.roundToInt(), 0) }
        .size(thumbSize)
        .clip(CircleShape)
        .background(if (enabled) MaterialTheme.colorScheme.primary else extended.borderHairline)
        .draggable(
          enabled = enabled,
          orientation = Orientation.Horizontal,
          state = rememberDraggableState { delta ->
            rawOffsetPx = (rawOffsetPx + delta).coerceIn(0f, maxOffsetPx)
          },
          onDragStopped = {
            if (rawOffsetPx >= maxOffsetPx * 0.78f) {
              rawOffsetPx = 0f
              onConfirmed()
            } else {
              rawOffsetPx = 0f
            }
          },
        ),
      contentAlignment = Alignment.Center,
    ) {
      Text(
        text = "→",
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onPrimary,
      )
    }
  }
}
