package io.shiftpulse.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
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
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import io.shiftpulse.android.ui.theme.PhosphorIcons
import io.shiftpulse.android.ui.theme.SemanticStatus
import io.shiftpulse.android.ui.theme.ShiftPulseDimens
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.android.ui.theme.ShiftStatusBadge

@Composable
fun SignInScreen(
  isBusy: Boolean,
  statusMessage: String?,
  showOfflinePreviewButton: Boolean,
  onCompanySignIn: (String) -> Unit,
  onInitializeOfflinePreview: (String) -> Unit,
  modifier: Modifier = Modifier,
) {
  var email by rememberSaveable { mutableStateOf("") }
  val extended = ShiftPulseTheme.colors

  Column(
    modifier = modifier
      .fillMaxSize()
      .background(MaterialTheme.colorScheme.background)
      .padding(horizontal = 20.dp, vertical = 28.dp),
    verticalArrangement = Arrangement.SpaceBetween,
    horizontalAlignment = Alignment.CenterHorizontally,
  ) {
    Column(
      horizontalAlignment = Alignment.CenterHorizontally,
      verticalArrangement = Arrangement.spacedBy(12.dp),
      modifier = Modifier.padding(top = 24.dp),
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
            contentDescription = "ShiftPulse verified sign-in",
            tint = MaterialTheme.colorScheme.primary,
            modifier = Modifier.size(28.dp),
          )
        }
      }

      Text(
        text = "ShiftPulse Worker",
        style = MaterialTheme.typography.headlineMedium,
        color = MaterialTheme.colorScheme.onBackground,
      )
      Text(
        text = "Sign in once to view your shifts and record verified check-ins, even without signal.",
        style = MaterialTheme.typography.bodyMedium,
        color = extended.mutedInk,
        textAlign = TextAlign.Center,
      )
      ShiftStatusBadge(
        status = SemanticStatus.CHECKED_IN,
        label = "Tamper-proof check-in ready",
      )
    }

    Column(
      modifier = Modifier
        .fillMaxWidth()
        .clip(RoundedCornerShape(ShiftPulseDimens.CardRadius))
        .background(extended.surfacePrimary)
        .border(ShiftPulseDimens.HairlineWidth, extended.borderHairline, RoundedCornerShape(ShiftPulseDimens.CardRadius))
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      Text(
        text = "Work Email",
        style = MaterialTheme.typography.titleSmall,
        color = MaterialTheme.colorScheme.onSurface,
      )
      OutlinedTextField(
        value = email,
        onValueChange = { email = it },
        modifier = Modifier.fillMaxWidth(),
        placeholder = { Text("name@company.com") },
        singleLine = true,
        shape = RoundedCornerShape(ShiftPulseDimens.ControlRadius),
        colors = OutlinedTextFieldDefaults.colors(
          focusedBorderColor = extended.focusRing,
          unfocusedBorderColor = extended.borderStrong,
        ),
      )

      if (!statusMessage.isNullOrBlank()) {
        Text(
          text = statusMessage,
          style = MaterialTheme.typography.bodySmall,
          color = extended.primaryText,
        )
      }
    }

    Column(
      modifier = Modifier.fillMaxWidth(),
      verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      Button(
        onClick = { onCompanySignIn(email) },
        enabled = !isBusy,
        modifier = Modifier
          .fillMaxWidth()
          .height(ShiftPulseDimens.PrimaryCtaHeight),
        shape = RoundedCornerShape(999.dp),
        colors = ButtonDefaults.buttonColors(
          containerColor = MaterialTheme.colorScheme.primary,
          contentColor = MaterialTheme.colorScheme.onPrimary,
        ),
      ) {
        if (isBusy) {
          CircularProgressIndicator(
            modifier = Modifier.size(20.dp),
            strokeWidth = 2.dp,
            color = MaterialTheme.colorScheme.onPrimary,
          )
        } else {
          Text(
            text = "Continue with Company Sign-In",
            style = MaterialTheme.typography.labelLarge,
            fontWeight = FontWeight.Bold,
          )
        }
      }

      if (showOfflinePreviewButton) {
        OutlinedButton(
          onClick = { onInitializeOfflinePreview(email) },
          enabled = !isBusy,
          modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = ShiftPulseDimens.TouchTargetMin),
          shape = RoundedCornerShape(999.dp),
          border = BorderStroke(1.dp, extended.borderStrong),
        ) {
          Text(
            text = "Preview Offline Worker Mode",
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onBackground,
          )
        }
      }
      Spacer(modifier = Modifier.height(4.dp))
    }
  }
}
