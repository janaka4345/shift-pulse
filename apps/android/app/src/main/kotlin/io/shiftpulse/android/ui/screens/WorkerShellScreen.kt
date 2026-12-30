package io.shiftpulse.android.ui.screens

import androidx.compose.foundation.BorderStroke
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
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.CachedTimesheetEntity
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import io.shiftpulse.android.ui.AppShellUiState
import io.shiftpulse.android.ui.ShiftsSubTab
import io.shiftpulse.android.ui.WorkerTab
import io.shiftpulse.android.ui.components.SyncStatusBanner
import io.shiftpulse.android.ui.theme.PhosphorIcons
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTabularMonoStyle
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge
import io.shiftpulse.contracts.models.AttendanceEventType
import java.util.Locale

@Composable
fun WorkerShellScreen(
  uiState: AppShellUiState,
  onSelectTab: (WorkerTab) -> Unit,
  onSelectShiftsSubTab: (ShiftsSubTab) -> Unit,
  onRefreshWorkerData: () -> Unit,
  onOpenCheckInForShift: (String) -> Unit,
  onClaimOpenShift: (String) -> Unit,
  onRequestLocationPermission: () -> Unit,
  onSlideCheckInConfirmed: (shiftId: String, eventType: AttendanceEventType, exceptionNote: String?) -> Unit,
  onRetryOutboxSync: () -> Unit,
  onSignInToResumeSync: () -> Unit,
  onSelectOutboxEvent: (PendingAttendanceEventEntity) -> Unit,
  onDismissOutboxEventSheet: () -> Unit,
  onToggleDarkOps: () -> Unit,
  onLockApp: () -> Unit,
  onSignOut: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val extended = ShiftPulseTheme.colors

  Scaffold(
    modifier = modifier.fillMaxSize(),
    containerColor = MaterialTheme.colorScheme.background,
    bottomBar = {
      Column {
        HorizontalDivider(thickness = ShiftPulseDimens.HairlineWidth, color = extended.borderHairline)
        NavigationBar(
          containerColor = extended.surfacePrimary,
          tonalElevation = 0.dp,
        ) {
          WorkerTab.entries.forEach { tab ->
            val selected = tab == uiState.activeTab
            val icon = when (tab) {
              WorkerTab.SHIFTS -> PhosphorIcons.calendarBlank(filled = selected)
              WorkerTab.CHECK_IN -> PhosphorIcons.mapPin(filled = selected)
              WorkerTab.OFFLINE -> PhosphorIcons.cloudArrowUp(filled = selected)
              WorkerTab.PROFILE -> PhosphorIcons.user(filled = selected)
            }
            NavigationBarItem(
              selected = selected,
              onClick = { onSelectTab(tab) },
              icon = {
                Icon(
                  imageVector = icon,
                  contentDescription = tab.label,
                  modifier = Modifier.size(22.dp),
                )
              },
              label = {
                Text(
                  text = tab.label,
                  style = MaterialTheme.typography.bodySmall,
                  fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                )
              },
              colors = NavigationBarItemDefaults.colors(
                selectedIconColor = extended.primaryText,
                selectedTextColor = extended.primaryText,
                unselectedIconColor = extended.mutedInk,
                unselectedTextColor = extended.mutedInk,
                indicatorColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.16f),
              ),
            )
          }
        }
      }
    },
  ) { innerPadding ->
    when (uiState.activeTab) {
      WorkerTab.SHIFTS -> ShiftsHubTabContent(
        uiState = uiState,
        onSelectSubTab = onSelectShiftsSubTab,
        onRefresh = onRefreshWorkerData,
        onOpenCheckInForShift = onOpenCheckInForShift,
        onClaimOpenShift = onClaimOpenShift,
        onOpenOfflineTab = { onSelectTab(WorkerTab.OFFLINE) },
        onToggleDarkOps = onToggleDarkOps,
        contentPadding = innerPadding,
      )
      WorkerTab.CHECK_IN -> OutdoorCheckInScreen(
        shift = uiState.activeCheckInShift,
        deviceKey = uiState.activeDeviceKey,
        location = uiState.currentLocation,
        hasLocationPermission = uiState.hasLocationPermission,
        statusMessage = uiState.statusMessage,
        onRequestLocationPermission = onRequestLocationPermission,
        onSlideConfirmed = onSlideCheckInConfirmed,
        contentPadding = innerPadding,
      )
      WorkerTab.OFFLINE -> {
        val shiftsById = remember(uiState.cachedShifts) {
          uiState.cachedShifts.associateBy { it.shiftId }
        }
        OfflineOutboxScreen(
          events = uiState.pendingEvents,
          shiftsById = shiftsById,
          syncBanner = uiState.syncBanner,
          selectedEventForSheet = uiState.selectedEventForSheet,
          onRetrySync = onRetryOutboxSync,
          onSignInToResume = onSignInToResumeSync,
          onSelectEvent = onSelectOutboxEvent,
          onDismissEventSheet = onDismissOutboxEventSheet,
          contentPadding = innerPadding,
        )
      }
      WorkerTab.PROFILE -> ProfileSecurityTabContent(
        workerEmail = uiState.workerEmail,
        deviceKey = uiState.activeDeviceKey,
        isDarkOps = uiState.isDarkOps,
        onToggleDarkOps = onToggleDarkOps,
        onLockApp = onLockApp,
        onSignOut = onSignOut,
        contentPadding = innerPadding,
      )
    }
  }
}

@Composable
private fun ShiftsHubTabContent(
  uiState: AppShellUiState,
  onSelectSubTab: (ShiftsSubTab) -> Unit,
  onRefresh: () -> Unit,
  onOpenCheckInForShift: (String) -> Unit,
  onClaimOpenShift: (String) -> Unit,
  onOpenOfflineTab: () -> Unit,
  onToggleDarkOps: () -> Unit,
  contentPadding: PaddingValues,
) {
  val extended = ShiftPulseTheme.colors

  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(contentPadding)
      .padding(horizontal = 16.dp),
    contentPadding = PaddingValues(vertical = 16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    item {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(
          modifier = Modifier
            .weight(1f)
            .padding(end = 8.dp),
        ) {
          Text(
            text = "My Shifts",
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.onBackground,
          )
          Text(
            text = "Saved on phone for offline access",
            style = MaterialTheme.typography.bodySmall,
            color = extended.mutedInk,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
          )
        }
        Row(
          horizontalArrangement = Arrangement.spacedBy(4.dp),
          verticalAlignment = Alignment.CenterVertically,
        ) {
          TextButton(
            onClick = onRefresh,
            enabled = !uiState.isBusy,
            modifier = Modifier.heightIn(min = ShiftPulseDimens.TouchTargetMin),
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
          ) {
            Text(
              text = if (uiState.isBusy) "Updating..." else "Refresh",
              style = MaterialTheme.typography.labelMedium,
              color = extended.primaryText,
              maxLines = 1,
              softWrap = false,
            )
          }
          TextButton(
            onClick = onToggleDarkOps,
            modifier = Modifier.heightIn(min = ShiftPulseDimens.TouchTargetMin),
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
          ) {
            Text(
              text = if (uiState.isDarkOps) "Daylight" else "Dark Ops",
              style = MaterialTheme.typography.labelMedium,
              color = extended.primaryText,
              maxLines = 1,
              softWrap = false,
            )
          }
        }
      }
    }

    // Tri-state Sync Banner on My Shifts tab
    item {
      SyncStatusBanner(
        summary = uiState.syncBanner,
        onBannerClick = onOpenOfflineTab,
      )
    }

    // Segmented Sub-Tab Selector: Assigned | Open Shifts | Timesheets
    item {
      Row(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(12.dp))
          .background(extended.mutedSurface)
          .padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
      ) {
        ShiftsSubTab.entries.forEach { subTab ->
          val selected = subTab == uiState.shiftsSubTab
          val countSuffix = when (subTab) {
            ShiftsSubTab.ASSIGNED -> if (uiState.assignedShifts.isNotEmpty()) " (${uiState.assignedShifts.size})" else ""
            ShiftsSubTab.OPEN -> if (uiState.openShifts.isNotEmpty()) " (${uiState.openShifts.size})" else ""
            ShiftsSubTab.TIMESHEETS -> if (uiState.cachedTimesheets.isNotEmpty()) " (${uiState.cachedTimesheets.size})" else ""
          }
          Box(
            modifier = Modifier
              .weight(1f)
              .heightIn(min = ShiftPulseDimens.TouchTargetMin)
              .clip(RoundedCornerShape(9.dp))
              .background(if (selected) extended.surfacePrimary else extended.mutedSurface)
              .then(
                if (selected) {
                  Modifier.border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(9.dp))
                } else {
                  Modifier
                },
              )
              .clickable { onSelectSubTab(subTab) }
              .padding(horizontal = 4.dp, vertical = 8.dp),
            contentAlignment = Alignment.Center,
          ) {
            Text(
              text = "${subTab.label}$countSuffix",
              style = MaterialTheme.typography.bodySmall.copy(fontFeatureSettings = "tnum"),
              fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
              color = if (selected) MaterialTheme.colorScheme.onSurface else extended.mutedInk,
              maxLines = 1,
              overflow = TextOverflow.Ellipsis,
            )
          }
        }
      }
    }

    if (!uiState.statusMessage.isNullOrBlank()) {
      item {
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(extended.cardInset)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(12.dp))
            .padding(horizontal = 12.dp, vertical = 10.dp),
        ) {
          Text(
            text = uiState.statusMessage,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurface,
          )
        }
      }
    }

    when (uiState.shiftsSubTab) {
      ShiftsSubTab.ASSIGNED -> {
        val assigned = uiState.assignedShifts
        if (assigned.isEmpty()) {
          item {
            EmptyStateCard(
              message = "No assigned shifts saved on this phone yet. Check Open Shifts to pick up available work.",
            )
          }
        } else {
          val primaryShift = assigned.first()
          item {
            PrimaryAssignedShiftCard(
              shift = primaryShift,
              onOpenCheckIn = { onOpenCheckInForShift(primaryShift.shiftId) },
            )
          }
          if (assigned.size > 1) {
            item {
              Text(
                text = "Upcoming Assigned",
                style = MaterialTheme.typography.titleSmall,
                color = extended.mutedInk,
                modifier = Modifier.padding(top = 4.dp),
              )
            }
            items(assigned.drop(1), key = { it.shiftId }) { shift ->
              AssignedShiftRow(
                shift = shift,
                onClick = { onOpenCheckInForShift(shift.shiftId) },
              )
            }
          }
        }
      }

      ShiftsSubTab.OPEN -> {
        val open = uiState.openShifts
        if (open.isEmpty()) {
          item {
            EmptyStateCard(
              message = "No open shifts available right now. Tap Refresh while online to check for new openings.",
            )
          }
        } else {
          items(open, key = { it.shiftId }) { shift ->
            OpenShiftClaimCard(
              shift = shift,
              isBusy = uiState.isBusy,
              onClaim = { onClaimOpenShift(shift.shiftId) },
            )
          }
        }
      }

      ShiftsSubTab.TIMESHEETS -> {
        val timesheets = uiState.cachedTimesheets
        if (timesheets.isEmpty()) {
          item {
            EmptyStateCard(
              message = "No timesheets yet. Completed shifts automatically generate your timesheet here.",
            )
          }
        } else {
          items(timesheets, key = { it.timesheetId }) { timesheet ->
            TimesheetCard(timesheet = timesheet)
          }
        }
      }
    }
  }
}

@Composable
private fun PrimaryAssignedShiftCard(
  shift: CachedShiftEntity,
  onOpenCheckIn: () -> Unit,
) {
  val extended = ShiftPulseTheme.colors
  val isInProgress = shift.status == "IN_PROGRESS"

  Column(
    modifier = Modifier
      .fillMaxWidth()
      .clip(RoundedCornerShape(18.dp))
      .background(extended.surfacePrimary)
      .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(18.dp))
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
        Text(
          text = shift.workSiteName,
          style = MaterialTheme.typography.titleMedium,
          color = MaterialTheme.colorScheme.onSurface,
        )
        Text(
          text = shift.roleRequired,
          style = MaterialTheme.typography.bodySmall,
          color = extended.mutedInk,
        )
      }
      ShiftStatusBadge(
        status = shiftStatusToSemantic(shift.status),
        label = shiftStatusPlainLabel(shift.status),
      )
    }

    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      MetricTile(
        label = "Shift time",
        value = "${formatShiftClock(shift.startsAtIso)}–${formatShiftClock(shift.endsAtIso)}",
        modifier = Modifier.weight(1f),
      )
      MetricTile(
        label = "Pay rate",
        value = formatPayRate(shift.payRateCents, shift.currency),
        accent = true,
        modifier = Modifier.weight(1f),
      )
    }

    Button(
      onClick = onOpenCheckIn,
      modifier = Modifier
        .fillMaxWidth()
        .height(ShiftPulseDimens.PrimaryCtaHeight),
      shape = RoundedCornerShape(999.dp),
      colors = ButtonDefaults.buttonColors(
        containerColor = MaterialTheme.colorScheme.primary,
        contentColor = MaterialTheme.colorScheme.onPrimary,
      ),
    ) {
      Text(
        text = if (isInProgress) "Open Check-Out" else "Open Check-In",
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.Bold,
      )
    }
  }
}

@Composable
private fun AssignedShiftRow(
  shift: CachedShiftEntity,
  onClick: () -> Unit,
) {
  val extended = ShiftPulseTheme.colors
  Row(
    modifier = Modifier
      .fillMaxWidth()
      .clip(RoundedCornerShape(14.dp))
      .background(extended.surfacePrimary)
      .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(14.dp))
      .clickable(onClick = onClick)
      .padding(14.dp),
    horizontalArrangement = Arrangement.SpaceBetween,
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Column(
      modifier = Modifier.weight(1f).padding(end = 12.dp),
      verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
      Text(
        text = shift.workSiteName,
        style = MaterialTheme.typography.titleSmall,
        color = MaterialTheme.colorScheme.onSurface,
      )
      Text(
        text = "${formatShiftClock(shift.startsAtIso)}–${formatShiftClock(shift.endsAtIso)} · ${shift.roleRequired}",
        style = ShiftPulseTabularMonoStyle,
        color = extended.mutedInk,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
      )
    }
    Text(
      text = formatPayRate(shift.payRateCents, shift.currency),
      style = ShiftPulseTabularMonoStyle,
      color = extended.primaryText,
      maxLines = 1,
      softWrap = false,
    )
  }
}

@Composable
private fun OpenShiftClaimCard(
  shift: CachedShiftEntity,
  isBusy: Boolean,
  onClaim: () -> Unit,
) {
  val extended = ShiftPulseTheme.colors
  Column(
    modifier = Modifier
      .fillMaxWidth()
      .clip(RoundedCornerShape(16.dp))
      .background(extended.surfacePrimary)
      .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(16.dp))
      .padding(14.dp),
    verticalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
        Text(
          text = shift.workSiteName,
          style = MaterialTheme.typography.titleMedium,
          color = MaterialTheme.colorScheme.onSurface,
        )
        Text(
          text = shift.roleRequired,
          style = MaterialTheme.typography.bodySmall,
          color = extended.mutedInk,
        )
      }
      ShiftStatusBadge(status = SemanticStatus.OPEN, label = "Open")
    }

    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      MetricTile(
        label = "Shift window",
        value = "${formatShiftClock(shift.startsAtIso)}–${formatShiftClock(shift.endsAtIso)}",
        modifier = Modifier.weight(1f),
      )
      MetricTile(
        label = "Pay rate",
        value = formatPayRate(shift.payRateCents, shift.currency),
        accent = true,
        modifier = Modifier.weight(1f),
      )
    }

    Button(
      onClick = onClaim,
      enabled = !isBusy,
      modifier = Modifier
        .fillMaxWidth()
        .heightIn(min = ShiftPulseDimens.TouchTargetMin),
      shape = RoundedCornerShape(999.dp),
      colors = ButtonDefaults.buttonColors(
        containerColor = MaterialTheme.colorScheme.primary,
        contentColor = MaterialTheme.colorScheme.onPrimary,
      ),
    ) {
      Text(
        text = "Claim Shift",
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.Bold,
      )
    }
  }
}

@Composable
private fun TimesheetCard(
  timesheet: CachedTimesheetEntity,
) {
  val extended = ShiftPulseTheme.colors
  val (badgeStatus, badgeLabel) = when (timesheet.status.uppercase(Locale.US)) {
    "APPROVED" -> SemanticStatus.CHECKED_IN to "Approved"
    "DISPUTED" -> SemanticStatus.SYNC_CONFLICT to "Needs Review"
    "LOCKED_FOR_PAYROLL" -> SemanticStatus.COMPLETED to "Locked"
    else -> SemanticStatus.OFFLINE_PENDING to "Pending Review"
  }

  Column(
    modifier = Modifier
      .fillMaxWidth()
      .clip(RoundedCornerShape(16.dp))
      .background(extended.surfacePrimary)
      .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(16.dp))
      .padding(14.dp),
    verticalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
        Text(
          text = timesheet.workSiteName,
          style = MaterialTheme.typography.titleSmall,
          color = MaterialTheme.colorScheme.onSurface,
        )
        Text(
          text = "${formatCompactIso(timesheet.checkInAtIso)} – ${formatShiftClock(timesheet.checkOutAtIso)}",
          style = ShiftPulseTabularMonoStyle,
          color = extended.mutedInk,
        )
      }
      ShiftStatusBadge(status = badgeStatus, label = badgeLabel)
    }

    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      MetricTile(
        label = "Payable hours",
        value = "${timesheet.payableHours} hrs",
        modifier = Modifier.weight(1f),
      )
      MetricTile(
        label = "Gross pay",
        value = formatCurrencyAmount(timesheet.grossPayCents, timesheet.currency),
        accent = true,
        modifier = Modifier.weight(1f),
      )
    }

    if (!timesheet.resolutionNote.isNullOrBlank()) {
      Text(
        text = "Note: ${timesheet.resolutionNote}",
        style = MaterialTheme.typography.bodySmall,
        color = extended.mutedInk,
      )
    }
  }
}

@Composable
private fun EmptyStateCard(message: String) {
  val extended = ShiftPulseTheme.colors
  Box(
    modifier = Modifier
      .fillMaxWidth()
      .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
      .background(extended.surfacePrimary)
      .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(ShiftPulseDimens.CardRadius))
      .padding(16.dp),
  ) {
    Text(
      text = message,
      style = MaterialTheme.typography.bodyMedium,
      color = extended.mutedInk,
    )
  }
}

@Composable
private fun ProfileSecurityTabContent(
  workerEmail: String?,
  deviceKey: DeviceKeyRecordEntity?,
  isDarkOps: Boolean,
  onToggleDarkOps: () -> Unit,
  onLockApp: () -> Unit,
  onSignOut: () -> Unit,
  contentPadding: PaddingValues,
) {
  val extended = ShiftPulseTheme.colors
  Column(
    modifier = Modifier
      .fillMaxSize()
      .padding(contentPadding)
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Text(
      text = "Profile & Security",
      style = MaterialTheme.typography.headlineMedium,
      color = MaterialTheme.colorScheme.onBackground,
    )

    Column(
      modifier = Modifier
        .fillMaxWidth()
        .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
        .background(extended.surfacePrimary)
        .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(ShiftPulseDimens.CardRadius))
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      Text(
        text = workerEmail ?: "Worker",
        style = MaterialTheme.typography.titleMedium,
        color = MaterialTheme.colorScheme.onSurface,
      )
      Text(
        text = if (deviceKey != null) {
          "Verified check-in active on this phone"
        } else {
          "Verified check-in ready after sign-in"
        },
        style = MaterialTheme.typography.bodySmall,
        color = extended.mutedInk,
      )
    }

    OutlinedButton(
      onClick = onToggleDarkOps,
      modifier = Modifier
        .fillMaxWidth()
        .heightIn(min = ShiftPulseDimens.TouchTargetMin),
      shape = RoundedCornerShape(999.dp),
      border = BorderStroke(1.dp, extended.borderStrong),
    ) {
      Text(
        text = if (isDarkOps) "Switch to Daylight Theme" else "Switch to Dark Ops Theme",
        style = MaterialTheme.typography.labelLarge,
        color = MaterialTheme.colorScheme.onBackground,
      )
    }

    OutlinedButton(
      onClick = onLockApp,
      modifier = Modifier
        .fillMaxWidth()
        .heightIn(min = ShiftPulseDimens.TouchTargetMin),
      shape = RoundedCornerShape(999.dp),
      border = BorderStroke(1.dp, extended.borderStrong),
    ) {
      Text(
        text = "Lock App Now",
        style = MaterialTheme.typography.labelLarge,
        color = MaterialTheme.colorScheme.onBackground,
      )
    }

    TextButton(
      onClick = onSignOut,
      modifier = Modifier
        .fillMaxWidth()
        .heightIn(min = ShiftPulseDimens.TouchTargetMin),
    ) {
      Text(
        text = "Sign Out",
        style = MaterialTheme.typography.labelLarge,
        color = MaterialTheme.colorScheme.error,
      )
    }
  }
}

@Composable
private fun MetricTile(
  label: String,
  value: String,
  modifier: Modifier = Modifier,
  accent: Boolean = false,
) {
  val extended = ShiftPulseTheme.colors
  Column(
    modifier = modifier
      .clip(RoundedCornerShape(10.dp))
      .background(extended.cardInset)
      .padding(10.dp),
    verticalArrangement = Arrangement.spacedBy(3.dp),
  ) {
    Text(
      text = label,
      style = MaterialTheme.typography.bodySmall,
      color = extended.mutedInk,
    )
    Text(
      text = value,
      style = ShiftPulseTabularMonoStyle,
      color = if (accent) extended.primaryText else MaterialTheme.colorScheme.onSurface,
      fontWeight = FontWeight.SemiBold,
    )
  }
}

private fun shiftStatusToSemantic(status: String): SemanticStatus = when (status.uppercase(Locale.US)) {
  "IN_PROGRESS" -> SemanticStatus.CHECKED_IN
  "COMPLETED", "APPROVED", "LOCKED_FOR_PAYROLL" -> SemanticStatus.COMPLETED
  "EXCEPTION_REVIEW", "DISPUTED" -> SemanticStatus.SYNC_CONFLICT
  "BACKFILL_IN_PROGRESS" -> SemanticStatus.BACKFILL_ACTIVE
  "NO_SHOW_RISK" -> SemanticStatus.LATE
  else -> SemanticStatus.OPEN
}

private fun shiftStatusPlainLabel(status: String): String = when (status.uppercase(Locale.US)) {
  "IN_PROGRESS" -> "Checked In"
  "ASSIGNED" -> "Assigned"
  "PUBLISHED" -> "Open"
  "COMPLETED" -> "Completed"
  "APPROVED" -> "Approved"
  "EXCEPTION_REVIEW", "DISPUTED" -> "Needs Review"
  else -> status.replace('_', ' ').lowercase(Locale.US).replaceFirstChar { it.uppercase() }
}

private fun formatPayRate(payRateCents: Int, currency: String): String =
  "${formatCurrencyAmount(payRateCents, currency)}/hr"

private fun formatCurrencyAmount(cents: Int, currency: String): String {
  val dollars = cents / 100.0
  val symbol = if (currency.equals("USD", ignoreCase = true)) "$" else "$currency "
  return String.format(Locale.US, "%s%.2f", symbol, dollars)
}

internal fun formatShiftClock(isoOrClock: String): String {
  val tIndex = isoOrClock.indexOf('T')
  return if (tIndex >= 0 && isoOrClock.length >= tIndex + 6) {
    isoOrClock.substring(tIndex + 1, tIndex + 6)
  } else {
    isoOrClock
  }
}
