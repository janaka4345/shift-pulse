package io.shiftpulse.android.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

/**
 * ShiftPulse v2 — Cyan Ops Design System tokens.
 *
 * Grounded in `docs/design/shiftpulse-theme.css` (90/8/2 neutral-hairline-cyan ratio,
 * 100% sRGB gamut-safe, WCAG 2.2 AA / SC 1.4.1 / SC 1.4.11 verified).
 */
object ShiftPulseDimens {
  val TouchTargetMin = 48.dp
  val PrimaryCtaHeight = 56.dp
  val SheetRadius = 28.dp
  val CardRadius = 16.dp
  val ControlRadius = 8.dp
  val HairlineWidth = 1.dp
}

@Immutable
data class StatusColorTriplet(
  val foreground: Color,
  val background: Color,
  val border: Color,
)

@Immutable
data class ShiftPulseExtendedColors(
  val surfacePrimary: Color,
  val cardInset: Color,
  val borderHairline: Color,
  val borderStrong: Color,
  val primaryHover: Color,
  val primaryText: Color,
  val focusRing: Color,
  val mutedSurface: Color,
  val mutedInk: Color,
  val statusCheckedIn: StatusColorTriplet,
  val statusLate: StatusColorTriplet,
  val statusBackfill: StatusColorTriplet,
  val statusOpen: StatusColorTriplet,
  val statusOffline: StatusColorTriplet,
  val statusConflict: StatusColorTriplet,
  val statusCompleted: StatusColorTriplet,
)

// Daylight-first palette (#F8FBFB canvas, #FFFFFF panels, #0B0F11 ink, #58D3DB cyan)
val DaylightBackground = Color(0xFFF8FBFB)
val DaylightForeground = Color(0xFF0B0F11)
val DaylightSurface = Color(0xFFFFFFFF)
val DaylightCard = Color(0xFFF5F8F8)
val DaylightPrimary = Color(0xFF58D3DB)
val DaylightPrimaryHover = Color(0xFF35C2CA)
val DaylightPrimaryForeground = Color(0xFF010708)
val DaylightPrimaryText = Color(0xFF0B696E)
val DaylightRing = Color(0xFF11848B)
val DaylightSecondary = Color(0xFF1A2024)
val DaylightSecondaryForeground = Color(0xFFF8FBFB)
val DaylightMuted = Color(0xFFECF1F4)
val DaylightMutedForeground = Color(0xFF4D555C)
val DaylightDestructive = Color(0xFFC22029)
val DaylightDestructiveForeground = Color(0xFFFFFFFF)
val DaylightBorder = Color(0xFFDBE4E9)
val DaylightBorderStrong = Color(0xFF7C868D)

// Dark Ops palette (#0B0E0F canvas, #121518 surface, #1A1F22 popover, #EAEDEF ink)
val DarkOpsBackground = Color(0xFF0B0E0F)
val DarkOpsForeground = Color(0xFFEAEDEF)
val DarkOpsSurface = Color(0xFF121518)
val DarkOpsPopover = Color(0xFF1A1F22)
val DarkOpsPrimary = Color(0xFF58D3DB)
val DarkOpsPrimaryHover = Color(0xFF74DFE6)
val DarkOpsPrimaryForeground = Color(0xFF010708)
val DarkOpsPrimaryText = Color(0xFF58D3DB)
val DarkOpsSecondary = Color(0xFFDCE2E6)
val DarkOpsSecondaryForeground = Color(0xFF0B0E0F)
val DarkOpsMuted = Color(0xFF1D2225)
val DarkOpsMutedForeground = Color(0xFF9BA6AD)
val DarkOpsDestructive = Color(0xFFEB4C4E)
val DarkOpsDestructiveForeground = Color(0xFF120606)
val DarkOpsBorder = Color(0xFF2B3236)
val DarkOpsBorderStrong = Color(0xFF626C72)

val DaylightExtendedColors = ShiftPulseExtendedColors(
  surfacePrimary = DaylightSurface,
  cardInset = DaylightCard,
  borderHairline = DaylightBorder,
  borderStrong = DaylightBorderStrong,
  primaryHover = DaylightPrimaryHover,
  primaryText = DaylightPrimaryText,
  focusRing = DaylightRing,
  mutedSurface = DaylightMuted,
  mutedInk = DaylightMutedForeground,
  statusCheckedIn = StatusColorTriplet(
    foreground = Color(0xFF0A5B33),
    background = Color(0xFFE0F7E7),
    border = Color(0xFF9DDAB2),
  ),
  statusLate = StatusColorTriplet(
    foreground = Color(0xFF85420D),
    background = Color(0xFFFFECDA),
    border = Color(0xFFEBB685),
  ),
  statusBackfill = StatusColorTriplet(
    foreground = Color(0xFF065A69),
    background = Color(0xFFD5F4F7),
    border = Color(0xFF8FD3DC),
  ),
  statusOpen = StatusColorTriplet(
    foreground = Color(0xFF384149),
    background = Color(0xFFEDF1F4),
    border = Color(0xFFC4CCD3),
  ),
  statusOffline = StatusColorTriplet(
    foreground = Color(0xFF704E03),
    background = Color(0xFFFDF2D2),
    border = Color(0xFFE5CA7B),
  ),
  statusConflict = StatusColorTriplet(
    foreground = Color(0xFF971922),
    background = Color(0xFFFCEAEA),
    border = Color(0xFFE8A6AA),
  ),
  statusCompleted = StatusColorTriplet(
    foreground = Color(0xFF424549),
    background = Color(0xFFEDEFF0),
    border = Color(0xFFCFD3D6),
  ),
)

val DarkOpsExtendedColors = ShiftPulseExtendedColors(
  surfacePrimary = DarkOpsSurface,
  cardInset = DarkOpsPopover,
  borderHairline = DarkOpsBorder,
  borderStrong = DarkOpsBorderStrong,
  primaryHover = DarkOpsPrimaryHover,
  primaryText = DarkOpsPrimaryText,
  focusRing = DarkOpsPrimary,
  mutedSurface = DarkOpsMuted,
  mutedInk = DarkOpsMutedForeground,
  statusCheckedIn = StatusColorTriplet(
    foreground = Color(0xFF89DFA8),
    background = Color(0xFF0C2A18),
    border = Color(0xFF286942),
  ),
  statusLate = StatusColorTriplet(
    foreground = Color(0xFFFEBE77),
    background = Color(0xFF381E08),
    border = Color(0xFF7D491B),
  ),
  statusBackfill = StatusColorTriplet(
    foreground = Color(0xFF6BD9E5),
    background = Color(0xFF08292D),
    border = Color(0xFF216A73),
  ),
  statusOpen = StatusColorTriplet(
    foreground = Color(0xFFBBC6CE),
    background = Color(0xFF202528),
    border = Color(0xFF4B555C),
  ),
  statusOffline = StatusColorTriplet(
    foreground = Color(0xFFF1CF7B),
    background = Color(0xFF312406),
    border = Color(0xFF765A1A),
  ),
  statusConflict = StatusColorTriplet(
    foreground = Color(0xFFF8A9A5),
    background = Color(0xFF401516),
    border = Color(0xFF913438),
  ),
  statusCompleted = StatusColorTriplet(
    foreground = Color(0xFFB4B8BB),
    background = Color(0xFF1F2123),
    border = Color(0xFF45494C),
  ),
)
