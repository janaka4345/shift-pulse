package io.shiftpulse.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.security.BiometricGateState
import io.shiftpulse.android.ui.theme.PhosphorIcons
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTabularMonoStyle
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge

@Composable
fun BiometricUnlockScreen(
  workerEmail: String?,
  nextShift: CachedShiftEntity?,
  gateState: BiometricGateState,
  onUnlockBiometric: () -> Unit,
  onUseDevicePin: () -> Unit,
  onUseCompanySignIn: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val extended = ShiftPulseTheme.colors
  val isFallbackRequired = gateState is BiometricGateState.FallbackRequired
  val workerName = workerEmail?.substringBefore("@")?.replace(".", " ")
    ?.split(" ")
    ?.joinToString(" ") { part -> part.replaceFirstChar { it.uppercase() } }
    ?: "Worker"

  Column(
    modifier = modifier
      .fillMaxSize()
      .background(MaterialTheme.colorScheme.background)
      .padding(horizontal = 20.dp, vertical = 28.dp),
    verticalArrangement = Arrangement.SpaceBetween,
    horizontalAlignment = Alignment.CenterHorizontally,
  ) {
    Column(
      modifier = Modifier.padding(top = 24.dp),
      horizontalAlignment = Alignment.CenterHorizontally,
      verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      Box(
        modifier = Modifier
          .size(84.dp)
          .clip(CircleShape)
          .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.16f))
          .border(2.dp, MaterialTheme.colorScheme.primary, CircleShape),
        contentAlignment = Alignment.Center,
      ) {
        Box(
          modifier = Modifier
            .size(54.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(Color(0xFF0B0F11)),
          contentAlignment = Alignment.Center,
        ) {
          Icon(
            imageVector = PhosphorIcons.shieldCheck(filled = true),
            contentDescription = "Unlock ShiftPulse",
            tint = MaterialTheme.colorScheme.primary,
            modifier = Modifier.size(28.dp),
          )
        }
      }

      Text(
        text = "Welcome back, $workerName",
        style = MaterialTheme.typography.headlineMedium,
        color = MaterialTheme.colorScheme.onBackground,
        textAlign = TextAlign.Center,
      )
      Text(
        text = if (nextShift != null) {
          "Next shift · ${nextShift.workSiteName}"
        } else {
          "Confirm your identity to open your shifts"
        },
        style = MaterialTheme.typography.bodyMedium,
        color = extended.mutedInk,
        textAlign = TextAlign.Center,
      )
    }

    Column(
      modifier = Modifier.fillMaxWidth(),
      verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      if (nextShift != null) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
            .background(extended.surfacePrimary)
            .border(
              ShiftPulseDimens.HairlineWidth,
              extended.borderHairline,
              RoundedCornerShape(ShiftPulseDimens.CardRadius),
            )
            .padding(14.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column(
            modifier = Modifier
              .weight(1f)
              .padding(end = 12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
          ) {
            Text(
              text = nextShift.workSiteName,
              style = MaterialTheme.typography.titleMedium,
              color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
              text = "${formatShiftClock(nextShift.startsAtIso)}–${formatShiftClock(nextShift.endsAtIso)} · ${nextShift.geofenceRadiusMeters.toInt()}m site boundary",
              style = ShiftPulseTabularMonoStyle,
              color = extended.mutedInk,
            )
          }
          ShiftStatusBadge(status = SemanticStatus.CHECKED_IN, label = "Ready")
        }
      }

      val statusBanner = when (gateState) {
        is BiometricGateState.Locked -> gateState.statusMessage
        is BiometricGateState.FallbackRequired -> gateState.reason
        is BiometricGateState.Unlocked -> null
      }
      if (!statusBanner.isNullOrBlank()) {
        val conflictColors = extended.statusConflict
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(conflictColors.background)
            .border(1.dp, conflictColors.border, RoundedCornerShape(12.dp))
            .padding(12.dp),
        ) {
          Text(
            text = statusBanner,
            style = MaterialTheme.typography.bodySmall,
            color = conflictColors.foreground,
          )
        }
      }
    }

    Column(
      modifier = Modifier.fillMaxWidth(),
      verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      if (!isFallbackRequired) {
        Button(
          onClick = onUnlockBiometric,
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
            text = "Unlock with Biometrics",
            style = MaterialTheme.typography.labelLarge,
            fontWeight = FontWeight.Bold,
          )
        }
      }

      if (isFallbackRequired) {
        Button(
          onClick = onUseDevicePin,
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
            text = "Use Device PIN",
            style = MaterialTheme.typography.labelLarge,
            fontWeight = FontWeight.Bold,
          )
        }
      } else {
        OutlinedButton(
          onClick = onUseDevicePin,
          modifier = Modifier
            .fillMaxWidth()
            .height(ShiftPulseDimens.TouchTargetMin),
          shape = RoundedCornerShape(999.dp),
          border = BorderStroke(1.dp, extended.borderStrong),
        ) {
          Text(
            text = "Use Device PIN",
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onBackground,
          )
        }
      }

      TextButton(
        onClick = onUseCompanySignIn,
        modifier = Modifier
          .fillMaxWidth()
          .heightIn(min = ShiftPulseDimens.TouchTargetMin),
      ) {
        Text(
          text = "Use Company Sign-In",
          style = MaterialTheme.typography.labelLarge,
          color = extended.primaryText,
        )
      }
    }
  }
}
