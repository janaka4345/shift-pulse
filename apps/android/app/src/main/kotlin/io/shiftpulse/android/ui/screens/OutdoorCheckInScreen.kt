package io.shiftpulse.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.domain.GeofenceAssessmentStatus
import io.shiftpulse.android.domain.GeofenceMath
import io.shiftpulse.android.location.DeviceLocationSnapshot
import io.shiftpulse.android.ui.components.SlideToConfirmControl
import io.shiftpulse.android.ui.theme.DaylightBackground
import io.shiftpulse.android.ui.theme.DaylightBorder
import io.shiftpulse.android.ui.theme.DaylightDestructive
import io.shiftpulse.android.ui.theme.DaylightExtendedColors
import io.shiftpulse.android.ui.theme.DaylightForeground
import io.shiftpulse.android.ui.theme.DaylightMutedForeground
import io.shiftpulse.android.ui.theme.DaylightPrimary
import io.shiftpulse.android.ui.theme.DaylightPrimaryText
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTabularMonoStyle
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge
import io.shiftpulse.contracts.models.AttendanceEventType
import java.util.Locale

@Composable
fun OutdoorCheckInScreen(
  shift: CachedShiftEntity?,
  deviceKey: DeviceKeyRecordEntity?,
  location: DeviceLocationSnapshot?,
  hasLocationPermission: Boolean,
  statusMessage: String?,
  onRequestLocationPermission: () -> Unit,
  onSlideConfirmed: (shiftId: String, eventType: AttendanceEventType, exceptionNote: String?) -> Unit,
  contentPadding: PaddingValues,
) {
  val extended = ShiftPulseTheme.colors
  var exceptionNote by rememberSaveable(shift?.shiftId) { mutableStateOf("") }

  val assessment = if (shift != null) {
    GeofenceMath.evaluateGeofence(
      siteLat = shift.geofenceLat,
      siteLng = shift.geofenceLng,
      radiusMeters = shift.geofenceRadiusMeters,
      workerLat = location?.lat,
      workerLng = location?.lng,
      accuracyMeters = location?.accuracyMeters,
    )
  } else {
    null
  }

  val isCheckOut = shift?.status == "IN_PROGRESS"
  val eventType = if (isCheckOut) AttendanceEventType.CHECK_OUT else AttendanceEventType.CHECK_IN

  Column(
    modifier = Modifier
      .fillMaxSize()
      .padding(contentPadding)
      .padding(horizontal = 16.dp, vertical = 14.dp),
    verticalArrangement = Arrangement.SpaceBetween,
  ) {
    Column(
      modifier = Modifier
        .weight(1f)
        .verticalScroll(rememberScrollState()),
      verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = if (isCheckOut) "Site Check-Out" else "Site Check-In",
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.onBackground,
          )
          Text(
            text = shift?.workSiteName ?: "Select an assigned shift",
            style = MaterialTheme.typography.bodySmall,
            color = extended.mutedInk,
          )
        }
        ShiftStatusBadge(
          status = if (deviceKey != null) SemanticStatus.CHECKED_IN else SemanticStatus.OFFLINE_PENDING,
          label = if (deviceKey != null) "Verified check-in" else "Sign-in needed",
        )
      }

      if (shift == null) {
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
            .background(extended.surfacePrimary)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(ShiftPulseDimens.CardRadius))
            .padding(16.dp),
        ) {
          Text(
            text = "No assigned shift is saved on this phone yet. Open My Shifts to claim or refresh your shifts.",
            style = MaterialTheme.typography.bodyMedium,
            color = extended.mutedInk,
          )
        }
      } else {
        // High-contrast outdoor geofence canvas + solid dark floating pill (M3a)
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .height(210.dp)
            .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
            .background(DaylightBackground)
            .border(ShiftPulseDimens.HairlineWidth, extended.borderStrong, RoundedCornerShape(ShiftPulseDimens.CardRadius)),
        ) {
          GeofenceRadarCanvas(
            radiusMeters = shift.geofenceRadiusMeters,
            distanceMeters = assessment?.distanceMeters,
            withinBoundary = assessment?.status == GeofenceAssessmentStatus.WITHIN_BOUNDARY,
            modifier = Modifier.fillMaxSize(),
          )

          // Solid dark floating pill for outdoor glare readability
          val pillText = when (assessment?.status) {
            GeofenceAssessmentStatus.WITHIN_BOUNDARY ->
              "● Within site boundary · ${assessment.distanceMeters?.roundToIntSafe()}m"
            GeofenceAssessmentStatus.OUTSIDE_BOUNDARY ->
              "▲ Outside boundary · ${assessment.distanceMeters?.roundToIntSafe()}m away"
            GeofenceAssessmentStatus.POOR_ACCURACY ->
              "▲ Low GPS accuracy (±${assessment.accuracyMeters?.roundToIntSafe()}m)"
            GeofenceAssessmentStatus.GPS_UNAVAILABLE, null ->
              "◷ Location unavailable · Offline check-in allowed"
          }

          Row(
            modifier = Modifier
              .align(Alignment.TopCenter)
              .padding(top = 12.dp, start = 12.dp, end = 12.dp)
              .clip(RoundedCornerShape(999.dp))
              .background(DaylightForeground)
              .padding(horizontal = 14.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Text(
              text = pillText,
              style = ShiftPulseTabularMonoStyle,
              color = Color.White,
              fontWeight = FontWeight.SemiBold,
            )
          }

          // Bottom boundary legend inside high-contrast card
          Row(
            modifier = Modifier
              .align(Alignment.BottomCenter)
              .fillMaxWidth()
              .background(Color.White.copy(alpha = 0.92f))
              .padding(horizontal = 14.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Text(
              text = "Boundary: ${shift.geofenceRadiusMeters.toInt()}m radius",
              style = ShiftPulseTabularMonoStyle,
              color = DaylightForeground,
            )
            Text(
              text = location?.accuracyMeters?.let {
                String.format(Locale.US, "GPS ±%dm", it.toInt())
              } ?: "GPS waiting",
              style = ShiftPulseTabularMonoStyle,
              color = DaylightMutedForeground,
            )
          }
        }

        // Location permission rationale (non-blocking)
        if (!hasLocationPermission) {
          Column(
            modifier = Modifier
              .fillMaxWidth()
              .clip(RoundedCornerShape(14.dp))
              .background(extended.surfacePrimary)
              .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(14.dp))
              .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            Text(
              text = "Location helps verify your arrival",
              style = MaterialTheme.typography.titleSmall,
              color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
              text = "ShiftPulse checks your distance to the work site boundary only when you check in or out. You can still record your check-in without location.",
              style = MaterialTheme.typography.bodySmall,
              color = extended.mutedInk,
            )
            OutlinedButton(
              onClick = onRequestLocationPermission,
              modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = ShiftPulseDimens.TouchTargetMin),
              shape = RoundedCornerShape(999.dp),
              border = BorderStroke(1.dp, extended.borderStrong),
            ) {
              Text(
                text = "Allow Location Access",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onBackground,
              )
            }
          }
        }

        // Non-blocking exception note whenever outside boundary, poor GPS accuracy, or GPS unavailable
        if (assessment?.needsExceptionNotePrompt == true) {
          Column(
            modifier = Modifier
              .fillMaxWidth()
              .clip(RoundedCornerShape(14.dp))
              .background(extended.surfacePrimary)
              .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(14.dp))
              .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            Text(
              text = "Optional note for your Site Manager",
              style = MaterialTheme.typography.titleSmall,
              color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
              text = "You can still check in now. Adding a quick note helps your Site Manager approve your hours faster.",
              style = MaterialTheme.typography.bodySmall,
              color = extended.mutedInk,
            )
            OutlinedTextField(
              value = exceptionNote,
              onValueChange = { exceptionNote = it },
              placeholder = { Text("Example: Inside basement stockroom, weak GPS") },
              singleLine = false,
              maxLines = 2,
              modifier = Modifier.fillMaxWidth(),
            )
          }
        }

        if (!statusMessage.isNullOrBlank()) {
          Text(
            text = statusMessage,
            style = MaterialTheme.typography.bodySmall,
            color = extended.primaryText,
          )
        }
      }
    }

    if (shift != null) {
      Column(
        modifier = Modifier.padding(top = 12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
      ) {
        Text(
          text = "Saved on phone first · Biometric confirmation required",
          style = MaterialTheme.typography.bodySmall,
          color = extended.mutedInk,
        )
        SlideToConfirmControl(
          label = if (isCheckOut) "Slide to Check Out" else "Slide to Check In",
          enabled = deviceKey != null,
          onConfirmed = {
            onSlideConfirmed(
              shift.shiftId,
              eventType,
              exceptionNote.trim().takeIf { it.isNotEmpty() },
            )
          },
        )
      }
    }
  }
}

@Composable
private fun GeofenceRadarCanvas(
  radiusMeters: Double,
  distanceMeters: Double?,
  withinBoundary: Boolean,
  modifier: Modifier = Modifier,
) {
  Canvas(modifier = modifier) {
    val center = Offset(size.width / 2f, size.height / 2f + 8f)
    val maxRadiusPx = (size.minDimension * 0.34f).coerceAtLeast(36f)

    // Subtle map grid lines for high-contrast outdoor clarity
    val gridColor = DaylightBorder
    val step = 36f
    var x = step
    while (x < size.width) {
      drawLine(gridColor, Offset(x, 0f), Offset(x, size.height), strokeWidth = 1f)
      x += step
    }
    var y = step
    while (y < size.height) {
      drawLine(gridColor, Offset(0f, y), Offset(size.width, y), strokeWidth = 1f)
      y += step
    }

    // Geofence circle
    drawCircle(
      color = DaylightPrimary.copy(alpha = 0.22f),
      radius = maxRadiusPx,
      center = center,
    )
    drawCircle(
      color = DaylightPrimaryText,
      radius = maxRadiusPx,
      center = center,
      style = Stroke(width = 3f),
    )

    // Work site center pin
    drawCircle(
      color = DaylightForeground,
      radius = 8f,
      center = center,
    )

    // Worker relative dot
    if (distanceMeters != null && radiusMeters > 0.0) {
      val ratio = (distanceMeters / radiusMeters).toFloat().coerceIn(0f, 1.45f)
      val workerPos = Offset(center.x + maxRadiusPx * ratio * 0.85f, center.y - maxRadiusPx * ratio * 0.25f)
      drawCircle(
        color = if (withinBoundary) DaylightExtendedColors.statusCheckedIn.foreground else DaylightDestructive,
        radius = 10f,
        center = workerPos,
      )
      drawCircle(
        color = Color.White,
        radius = 4f,
        center = workerPos,
      )
    }
  }
}

private fun Double.roundToIntSafe(): Int = kotlin.math.round(this).toInt()
