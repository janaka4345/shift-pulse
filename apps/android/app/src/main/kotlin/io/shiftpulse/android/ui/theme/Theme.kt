package io.shiftpulse.android.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf

private val DaylightMaterialColorScheme = lightColorScheme(
  primary = DaylightPrimary,
  onPrimary = DaylightPrimaryForeground,
  primaryContainer = DaylightMuted,
  onPrimaryContainer = DaylightForeground,
  secondary = DaylightSecondary,
  onSecondary = DaylightSecondaryForeground,
  background = DaylightBackground,
  onBackground = DaylightForeground,
  surface = DaylightSurface,
  onSurface = DaylightForeground,
  surfaceVariant = DaylightCard,
  onSurfaceVariant = DaylightMutedForeground,
  outline = DaylightBorderStrong,
  outlineVariant = DaylightBorder,
  error = DaylightDestructive,
  onError = DaylightDestructiveForeground,
)

private val DarkOpsMaterialColorScheme = darkColorScheme(
  primary = DarkOpsPrimary,
  onPrimary = DarkOpsPrimaryForeground,
  primaryContainer = DarkOpsMuted,
  onPrimaryContainer = DarkOpsForeground,
  secondary = DarkOpsSecondary,
  onSecondary = DarkOpsSecondaryForeground,
  background = DarkOpsBackground,
  onBackground = DarkOpsForeground,
  surface = DarkOpsSurface,
  onSurface = DarkOpsForeground,
  surfaceVariant = DarkOpsPopover,
  onSurfaceVariant = DarkOpsMutedForeground,
  outline = DarkOpsBorderStrong,
  outlineVariant = DarkOpsBorder,
  error = DarkOpsDestructive,
  onError = DarkOpsDestructiveForeground,
)

val LocalShiftPulseColors = staticCompositionLocalOf { DaylightExtendedColors }

object ShiftPulseTheme {
  val colors: ShiftPulseExtendedColors
    @Composable
    @ReadOnlyComposable
    get() = LocalShiftPulseColors.current
}

@Composable
fun ShiftPulseTheme(
  darkTheme: Boolean = isSystemInDarkTheme(),
  content: @Composable () -> Unit,
) {
  val materialScheme = if (darkTheme) DarkOpsMaterialColorScheme else DaylightMaterialColorScheme
  val extendedColors = if (darkTheme) DarkOpsExtendedColors else DaylightExtendedColors

  CompositionLocalProvider(LocalShiftPulseColors provides extendedColors) {
    MaterialTheme(
      colorScheme = materialScheme,
      typography = ShiftPulseTypography,
      content = content,
    )
  }
}
