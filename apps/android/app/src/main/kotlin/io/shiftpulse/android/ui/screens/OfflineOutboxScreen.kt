package io.shiftpulse.android.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.OutboxState
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import io.shiftpulse.android.domain.SyncBannerPolicy
import io.shiftpulse.android.domain.SyncBannerSummary
import io.shiftpulse.android.ui.components.SyncStatusBanner
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTabularMonoStyle
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OfflineOutboxScreen(
  events: List<PendingAttendanceEventEntity>,
  shiftsById: Map<String, CachedShiftEntity>,
  syncBanner: SyncBannerSummary,
  selectedEventForSheet: PendingAttendanceEventEntity?,
  onRetrySync: () -> Unit,
  onSignInToResume: () -> Unit,
  onSelectEvent: (PendingAttendanceEventEntity) -> Unit,
  onDismissEventSheet: () -> Unit,
  contentPadding: PaddingValues,
) {
  val extended = ShiftPulseTheme.colors

  val bannerActionLabel = when {
    syncBanner.authRequiredCount > 0 -> "Sign In Again"
    syncBanner.pendingCount > 0 -> "Retry Sync"
    else -> null
  }
  val bannerAction: (() -> Unit)? = when {
    syncBanner.authRequiredCount > 0 -> onSignInToResume
    syncBanner.pendingCount > 0 -> onRetrySync
    else -> null
  }

  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(contentPadding)
      .padding(horizontal = 16.dp),
    contentPadding = PaddingValues(vertical = 16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    item {
      Text(
        text = "Saved Offline",
        style = MaterialTheme.typography.headlineMedium,
        color = MaterialTheme.colorScheme.onBackground,
      )
    }

    item {
      SyncStatusBanner(
        summary = syncBanner,
        actionLabel = bannerActionLabel,
        onActionClick = bannerAction,
      )
    }

    if (events.isEmpty()) {
      item {
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
            .background(extended.surfacePrimary)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(ShiftPulseDimens.CardRadius))
            .padding(16.dp),
        ) {
          Text(
            text = "All check-ins are up to date. Any check-ins recorded without signal are stored safely on this phone until uploaded.",
            style = MaterialTheme.typography.bodyMedium,
            color = extended.mutedInk,
          )
        }
      }
    } else {
      items(events, key = { it.eventId }) { event ->
        val siteName = shiftsById[event.shiftId]?.workSiteName ?: "Work Site"
        val (badgeStatus, badgeLabel) = when (event.outboxState) {
          OutboxState.ACCEPTED -> SemanticStatus.COMPLETED to "Synced"
          OutboxState.CONFLICT_FLAGGED -> SemanticStatus.SYNC_CONFLICT to "Needs Review"
          OutboxState.AUTH_REQUIRED -> SemanticStatus.SYNC_CONFLICT to "Sign-In Needed"
          OutboxState.SYNCING -> SemanticStatus.BACKFILL_ACTIVE to "Uploading"
          OutboxState.PENDING -> SemanticStatus.OFFLINE_PENDING to "Waiting"
        }

        Column(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(extended.surfacePrimary)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(14.dp))
            .clickable { onSelectEvent(event) }
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
              Text(
                text = "${if (event.eventType == "CHECK_IN") "Check-In" else "Check-Out"} · $siteName",
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
              )
              Text(
                text = "Recorded on phone: ${formatCompactIso(event.clientRecordedAtIso)}",
                style = ShiftPulseTabularMonoStyle,
                color = extended.mutedInk,
              )
            }
            ShiftStatusBadge(status = badgeStatus, label = badgeLabel)
          }

          if (event.outboxState == OutboxState.CONFLICT_FLAGGED) {
            Text(
              text = "Tap to inspect review details & timestamps",
              style = MaterialTheme.typography.bodySmall,
              color = extended.primaryText,
              fontWeight = FontWeight.Medium,
            )
          }
        }
      }
    }
  }

  // Scrim-backed Conflict / Attendance Detail Sheet (M3c, 28dp native radius)
  if (selectedEventForSheet != null) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
      onDismissRequest = onDismissEventSheet,
      sheetState = sheetState,
      shape = RoundedCornerShape(topStart = ShiftPulseDimens.SheetRadius, topEnd = ShiftPulseDimens.SheetRadius),
      containerColor = extended.surfacePrimary,
    ) {
      ConflictDetailSheetContent(
        event = selectedEventForSheet,
        workSiteName = shiftsById[selectedEventForSheet.shiftId]?.workSiteName ?: "Work Site",
        onClose = onDismissEventSheet,
      )
    }
  }
}

@Composable
private fun ConflictDetailSheetContent(
  event: PendingAttendanceEventEntity,
  workSiteName: String,
  onClose: () -> Unit,
) {
  val extended = ShiftPulseTheme.colors
  val reasons = event.conflictReasonsCsv
    ?.split(",")
    ?.map { it.trim() }
    ?.filter { it.isNotEmpty() }
    .orEmpty()

  Column(
    modifier = Modifier
      .fillMaxWidth()
      .padding(horizontal = 20.dp, vertical = 12.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Text(
        text = if (event.outboxState == OutboxState.CONFLICT_FLAGGED) {
          "Check-In Needs Review"
        } else {
          "Check-In Details"
        },
        style = MaterialTheme.typography.titleLarge,
        color = MaterialTheme.colorScheme.onSurface,
      )
      ShiftStatusBadge(
        status = when (event.outboxState) {
          OutboxState.ACCEPTED -> SemanticStatus.COMPLETED
          OutboxState.CONFLICT_FLAGGED, OutboxState.AUTH_REQUIRED -> SemanticStatus.SYNC_CONFLICT
          OutboxState.PENDING, OutboxState.SYNCING -> SemanticStatus.OFFLINE_PENDING
        },
        label = when (event.outboxState) {
          OutboxState.ACCEPTED -> "Synced"
          OutboxState.CONFLICT_FLAGGED -> "Needs Review"
          OutboxState.AUTH_REQUIRED -> "Sign-In Needed"
          OutboxState.SYNCING -> "Uploading"
          OutboxState.PENDING -> "Saved Offline"
        },
      )
    }

    Text(
      text = "${if (event.eventType == "CHECK_IN") "Check-In" else "Check-Out"} at $workSiteName",
      style = MaterialTheme.typography.bodyMedium,
      color = extended.mutedInk,
    )

    // Dual timestamps block ("Recorded on phone" vs "Received by system")
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .clip(RoundedCornerShape(12.dp))
        .background(extended.cardInset)
        .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(12.dp))
        .padding(14.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      DualTimestampRow(
        label = "Recorded on phone",
        value = formatCompactIso(event.clientRecordedAtIso),
      )
      HorizontalDivider(thickness = ShiftPulseDimens.HairlineWidth, color = extended.borderHairline)
      DualTimestampRow(
        label = "Received by system",
        value = event.serverReceivedAtIso?.let { formatCompactIso(it) } ?: "Waiting for upload",
      )
    }

    if (reasons.isNotEmpty()) {
      Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
          text = "Reason flagged",
          style = MaterialTheme.typography.titleSmall,
          color = MaterialTheme.colorScheme.onSurface,
        )
        reasons.forEach { code ->
          Text(
            text = "• ${SyncBannerPolicy.plainLanguageReason(code)}",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface,
          )
        }
      }
    }

    if (!event.exceptionNote.isNullOrBlank()) {
      Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
          text = "Your note",
          style = MaterialTheme.typography.titleSmall,
          color = MaterialTheme.colorScheme.onSurface,
        )
        Text(
          text = event.exceptionNote,
          style = MaterialTheme.typography.bodyMedium,
          color = extended.mutedInk,
        )
      }
    }

    Text(
      text = "Your check-in is saved safely. Supervisors see both timestamps before approving your timesheet.",
      style = MaterialTheme.typography.bodySmall,
      color = extended.mutedInk,
    )

    Button(
      onClick = onClose,
      modifier = Modifier
        .fillMaxWidth()
        .heightIn(min = ShiftPulseDimens.TouchTargetMin)
        .padding(bottom = 16.dp),
      shape = RoundedCornerShape(999.dp),
      colors = ButtonDefaults.buttonColors(
        containerColor = MaterialTheme.colorScheme.primary,
        contentColor = MaterialTheme.colorScheme.onPrimary,
      ),
    ) {
      Text(
        text = "Done",
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.Bold,
      )
    }
  }
}

@Composable
private fun DualTimestampRow(
  label: String,
  value: String,
) {
  val extended = ShiftPulseTheme.colors
  Row(
    modifier = Modifier.fillMaxWidth(),
    horizontalArrangement = Arrangement.SpaceBetween,
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Text(
      text = label,
      style = MaterialTheme.typography.bodySmall,
      color = extended.mutedInk,
    )
    Text(
      text = value,
      style = ShiftPulseTabularMonoStyle,
      color = MaterialTheme.colorScheme.onSurface,
      fontWeight = FontWeight.SemiBold,
    )
  }
}

internal fun formatCompactIso(iso: String): String {
  val tIndex = iso.indexOf('T')
  if (tIndex < 0) return iso
  val datePart = iso.substring(0, tIndex)
  val timePart = iso.substring(tIndex + 1).removeSuffix("Z").take(8)
  return "$datePart $timePart"
}
