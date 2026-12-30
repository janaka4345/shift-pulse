package io.shiftpulse.android.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.domain.SyncBannerLevel
import io.shiftpulse.android.domain.SyncBannerSummary
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge
import io.shiftpulse.android.ui.theme.colors

/**
 * Tri-state offline sync banner: `Needs Attention`, `Uploading`, or `All Synced`.
 */
@Composable
fun SyncStatusBanner(
  summary: SyncBannerSummary,
  onActionClick: (() -> Unit)? = null,
  actionLabel: String? = null,
  onBannerClick: (() -> Unit)? = null,
  modifier: Modifier = Modifier,
) {
  val extended = ShiftPulseTheme.colors
  val semanticStatus = when (summary.level) {
    SyncBannerLevel.NEEDS_ATTENTION -> {
      if (summary.conflictCount > 0 || summary.authRequiredCount > 0) {
        SemanticStatus.SYNC_CONFLICT
      } else {
        SemanticStatus.OFFLINE_PENDING
      }
    }
    SyncBannerLevel.UPLOADING -> SemanticStatus.BACKFILL_ACTIVE
    SyncBannerLevel.ALL_SYNCED -> SemanticStatus.CHECKED_IN
  }
  val triplet = semanticStatus.colors()
  val shape = RoundedCornerShape(14.dp)

  Row(
    modifier = modifier
      .fillMaxWidth()
      .clip(shape)
      .background(if (summary.level == SyncBannerLevel.ALL_SYNCED) extended.surfacePrimary else triplet.background)
      .border(
        width = ShiftPulseDimens.HairlineWidth,
        color = if (summary.level == SyncBannerLevel.ALL_SYNCED) extended.borderHairline else triplet.border,
        shape = shape,
      )
      .then(if (onBannerClick != null) Modifier.clickable(onClick = onBannerClick) else Modifier)
      .padding(horizontal = 14.dp, vertical = 12.dp),
    horizontalArrangement = Arrangement.SpaceBetween,
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Column(
      modifier = Modifier
        .weight(1f)
        .padding(end = 8.dp),
      verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
      ShiftStatusBadge(status = semanticStatus, label = summary.label)
      Text(
        text = summary.detail,
        style = MaterialTheme.typography.bodySmall,
        color = if (summary.level == SyncBannerLevel.ALL_SYNCED) extended.mutedInk else triplet.foreground,
      )
    }

    if (onActionClick != null && actionLabel != null) {
      TextButton(
        onClick = onActionClick,
        modifier = Modifier.heightIn(min = ShiftPulseDimens.TouchTargetMin),
        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
      ) {
        Text(
          text = actionLabel,
          style = MaterialTheme.typography.labelLarge,
          fontWeight = FontWeight.Bold,
          color = if (summary.level == SyncBannerLevel.ALL_SYNCED) extended.primaryText else triplet.foreground,
          maxLines = 1,
          softWrap = false,
        )
      }
    }
  }
}
