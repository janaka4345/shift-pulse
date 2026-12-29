package io.shiftpulse.android.ui.theme

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * 7-State Semantic Shift & Sync Matrix (WCAG 2.2 SC 1.4.1).
 * Every state pairs a distinct geometric glyph, semantic color triplet, and plain-language label.
 */
enum class SemanticStatus(
  val glyph: String,
  val defaultLabel: String,
) {
  CHECKED_IN("●", "Checked In"),
  LATE("▲", "Late"),
  BACKFILL_ACTIVE("◎", "Finding Replacement"),
  OPEN("◌", "Open"),
  OFFLINE_PENDING("◷", "Saved Offline"),
  SYNC_CONFLICT("◆", "Needs Review"),
  COMPLETED("✓", "Completed"),
}

@Composable
fun SemanticStatus.colors(): StatusColorTriplet {
  val extended = ShiftPulseTheme.colors
  return when (this) {
    SemanticStatus.CHECKED_IN -> extended.statusCheckedIn
    SemanticStatus.LATE -> extended.statusLate
    SemanticStatus.BACKFILL_ACTIVE -> extended.statusBackfill
    SemanticStatus.OPEN -> extended.statusOpen
    SemanticStatus.OFFLINE_PENDING -> extended.statusOffline
    SemanticStatus.SYNC_CONFLICT -> extended.statusConflict
    SemanticStatus.COMPLETED -> extended.statusCompleted
  }
}

@Composable
fun ShiftStatusBadge(
  status: SemanticStatus,
  modifier: Modifier = Modifier,
  label: String = status.defaultLabel,
) {
  val triplet = status.colors()
  val shape = RoundedCornerShape(999.dp)
  Row(
    modifier = modifier
      .clip(shape)
      .background(triplet.background)
      .border(BorderStroke(1.dp, triplet.border), shape)
      .padding(horizontal = 10.dp, vertical = 4.dp)
      .semantics(mergeDescendants = true) {
        contentDescription = label
      },
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(5.dp),
  ) {
    Text(
      text = status.glyph,
      color = triplet.foreground,
      fontSize = 11.sp,
      fontWeight = FontWeight.Bold,
      maxLines = 1,
      softWrap = false,
    )
    Text(
      text = label,
      color = triplet.foreground,
      style = MaterialTheme.typography.labelSmall,
      fontWeight = FontWeight.SemiBold,
      maxLines = 1,
      softWrap = false,
    )
  }
}
