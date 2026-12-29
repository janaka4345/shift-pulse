package io.shiftpulse.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.data.local.OutboxState
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import io.shiftpulse.android.ui.AppShellUiState
import io.shiftpulse.android.ui.WorkerTab
import io.shiftpulse.android.ui.theme.PhosphorIcons
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTabularMonoStyle
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge
import java.util.Locale

@Composable
fun WorkerShellScreen(
  uiState: AppShellUiState,
  onSelectTab: (WorkerTab) -> Unit,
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
      WorkerTab.SHIFTS -> ShiftsTabContent(
        shifts = uiState.cachedShifts,
        pendingCount = uiState.pendingEvents.count { it.outboxState != OutboxState.ACCEPTED },
        isDarkOps = uiState.isDarkOps,
        onToggleDarkOps = onToggleDarkOps,
        onStartCheckIn = { onSelectTab(WorkerTab.CHECK_IN) },
        contentPadding = innerPadding,
      )
      WorkerTab.CHECK_IN -> CheckInReadyTabContent(
        nextShift = uiState.cachedShifts.firstOrNull(),
        deviceKey = uiState.activeDeviceKey,
        onVerifyBiometric = onLockApp,
        contentPadding = innerPadding,
      )
      WorkerTab.OFFLINE -> OfflineOutboxTabContent(
        events = uiState.pendingEvents,
        contentPadding = innerPadding,
      )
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
private fun ShiftsTabContent(
  shifts: List<CachedShiftEntity>,
  pendingCount: Int,
  isDarkOps: Boolean,
  onToggleDarkOps: () -> Unit,
  onStartCheckIn: () -> Unit,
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
          if (pendingCount > 0) {
            ShiftStatusBadge(status = SemanticStatus.OFFLINE_PENDING, label = "$pendingCount Waiting")
          } else {
            ShiftStatusBadge(status = SemanticStatus.CHECKED_IN, label = "All Synced")
          }
          TextButton(
            onClick = onToggleDarkOps,
            modifier = Modifier.heightIn(min = ShiftPulseDimens.TouchTargetMin),
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
          ) {
            Text(
              text = if (isDarkOps) "Daylight" else "Dark Ops",
              style = MaterialTheme.typography.labelMedium,
              color = extended.primaryText,
              maxLines = 1,
              softWrap = false,
            )
          }
        }
      }
    }

    val primaryShift = shifts.firstOrNull()
    if (primaryShift != null) {
      item {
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
            Text(
              text = primaryShift.workSiteName,
              style = MaterialTheme.typography.titleMedium,
              color = MaterialTheme.colorScheme.onSurface,
            )
            ShiftStatusBadge(status = SemanticStatus.OPEN, label = formatShiftClock(primaryShift.startsAtIso))
          }

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            MetricTile(
              label = "Shift time",
              value = "${formatShiftClock(primaryShift.startsAtIso)}–${formatShiftClock(primaryShift.endsAtIso)}",
              modifier = Modifier.weight(1f),
            )
            MetricTile(
              label = "Pay rate",
              value = formatPayRate(primaryShift.payRateCents, primaryShift.currency),
              accent = true,
              modifier = Modifier.weight(1f),
            )
          }

          Button(
            onClick = onStartCheckIn,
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
              text = "Open Check-In",
              style = MaterialTheme.typography.labelLarge,
              fontWeight = FontWeight.Bold,
            )
          }
        }
      }
    }

    if (shifts.size > 1) {
      item {
        Text(
          text = "Upcoming",
          style = MaterialTheme.typography.titleSmall,
          color = extended.mutedInk,
          modifier = Modifier.padding(top = 4.dp),
        )
      }
      items(shifts.drop(1), key = { it.shiftId }) { shift ->
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(extended.surfacePrimary)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(14.dp))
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
    }
  }
}

@Composable
private fun CheckInReadyTabContent(
  nextShift: CachedShiftEntity?,
  deviceKey: DeviceKeyRecordEntity?,
  onVerifyBiometric: () -> Unit,
  contentPadding: PaddingValues,
) {
  val extended = ShiftPulseTheme.colors
  Column(
    modifier = Modifier
      .fillMaxSize()
      .padding(contentPadding)
      .padding(16.dp),
    verticalArrangement = Arrangement.SpaceBetween,
  ) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
      Text(
        text = "Site Check-In",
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
          text = nextShift?.workSiteName ?: "No shift cached yet",
          style = MaterialTheme.typography.titleMedium,
          color = MaterialTheme.colorScheme.onSurface,
        )
        Text(
          text = if (nextShift != null) {
            "Site boundary: ${nextShift.geofenceRadiusMeters.toInt()}m radius cached for offline check-in."
          } else {
            "Sign in while online to download your assigned shifts."
          },
          style = MaterialTheme.typography.bodyMedium,
          color = extended.mutedInk,
        )
        ShiftStatusBadge(
          status = if (deviceKey != null) SemanticStatus.CHECKED_IN else SemanticStatus.OFFLINE_PENDING,
          label = if (deviceKey != null) "Verified check-in ready" else "Sign-in needed",
        )
      }
    }

    Button(
      onClick = onVerifyBiometric,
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
        text = "Confirm Identity to Check In",
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.Bold,
      )
    }
  }
}

@Composable
private fun OfflineOutboxTabContent(
  events: List<PendingAttendanceEventEntity>,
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
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Text(
        text = "Saved Offline",
        style = MaterialTheme.typography.headlineMedium,
        color = MaterialTheme.colorScheme.onBackground,
      )
      ShiftStatusBadge(
        status = if (events.isEmpty()) SemanticStatus.CHECKED_IN else SemanticStatus.OFFLINE_PENDING,
        label = if (events.isEmpty()) "All Synced" else "${events.size} Saved",
      )
    }

    if (events.isEmpty()) {
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
          .background(extended.surfacePrimary)
          .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(ShiftPulseDimens.CardRadius))
          .padding(16.dp),
      ) {
        Text(
          text = "All check-ins are up to date. Any check-ins recorded without signal are stored safely here until uploaded.",
          style = MaterialTheme.typography.bodyMedium,
          color = extended.mutedInk,
        )
      }
    } else {
      events.forEach { event ->
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(extended.surfacePrimary)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(14.dp))
            .padding(14.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
              text = if (event.eventType == "CHECK_IN") "Check-In" else "Check-Out",
              style = MaterialTheme.typography.titleSmall,
              color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
              text = "Recorded on phone: ${event.clientRecordedAtIso}",
              style = ShiftPulseTabularMonoStyle,
              color = extended.mutedInk,
            )
          }
          val badgeStatus = when (event.outboxState) {
            OutboxState.ACCEPTED -> SemanticStatus.COMPLETED
            OutboxState.CONFLICT_FLAGGED, OutboxState.AUTH_REQUIRED -> SemanticStatus.SYNC_CONFLICT
            OutboxState.PENDING, OutboxState.SYNCING -> SemanticStatus.OFFLINE_PENDING
          }
          ShiftStatusBadge(status = badgeStatus)
        }
      }
    }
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

private fun formatPayRate(payRateCents: Int, currency: String): String {
  val dollars = payRateCents / 100.0
  val symbol = if (currency.equals("USD", ignoreCase = true)) "$" else "$currency "
  return String.format(Locale.US, "%s%.2f/hr", symbol, dollars)
}

internal fun formatShiftClock(isoOrClock: String): String {
  val tIndex = isoOrClock.indexOf('T')
  return if (tIndex >= 0 && isoOrClock.length >= tIndex + 6) {
    isoOrClock.substring(tIndex + 1, tIndex + 6)
  } else {
    isoOrClock
  }
}
