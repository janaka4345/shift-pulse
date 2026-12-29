package io.shiftpulse.android.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import io.shiftpulse.android.R

/**
 * ShiftPulse typography scale (`IBM Plex Sans` UI + `IBM Plex Mono` tabular numeric data).
 * Uses `fontFeatureSettings = "tnum"` on all numeric, schedule, distance, and timestamp styles.
 */
val IbmPlexSansFamily: FontFamily = FontFamily(
  Font(R.font.ibm_plex_sans_regular, FontWeight.Normal),
  Font(R.font.ibm_plex_sans_medium, FontWeight.Medium),
  Font(R.font.ibm_plex_sans_semibold, FontWeight.SemiBold),
  Font(R.font.ibm_plex_sans_bold, FontWeight.Bold),
)

val IbmPlexMonoFamily: FontFamily = FontFamily(
  Font(R.font.ibm_plex_mono_regular, FontWeight.Normal),
  Font(R.font.ibm_plex_mono_medium, FontWeight.Medium),
  Font(R.font.ibm_plex_mono_semibold, FontWeight.SemiBold),
)

val ShiftPulseTabularMonoStyle = TextStyle(
  fontFamily = IbmPlexMonoFamily,
  fontWeight = FontWeight.Medium,
  fontSize = 13.sp,
  lineHeight = 18.sp,
  fontFeatureSettings = "tnum",
)

val ShiftPulseTypography = Typography(
  headlineMedium = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.Bold,
    fontSize = 22.sp,
    lineHeight = 28.sp,
    letterSpacing = (-0.3).sp,
  ),
  headlineSmall = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.Bold,
    fontSize = 18.sp,
    lineHeight = 24.sp,
    letterSpacing = (-0.2).sp,
  ),
  titleMedium = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.SemiBold,
    fontSize = 15.sp,
    lineHeight = 20.sp,
  ),
  titleSmall = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.SemiBold,
    fontSize = 13.sp,
    lineHeight = 18.sp,
  ),
  bodyLarge = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.Normal,
    fontSize = 15.sp,
    lineHeight = 22.sp,
  ),
  bodyMedium = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.Normal,
    fontSize = 13.sp,
    lineHeight = 19.sp,
  ),
  bodySmall = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.Normal,
    fontSize = 12.sp,
    lineHeight = 16.sp,
  ),
  labelLarge = TextStyle(
    fontFamily = IbmPlexSansFamily,
    fontWeight = FontWeight.SemiBold,
    fontSize = 14.sp,
    lineHeight = 20.sp,
  ),
  labelMedium = TextStyle(
    fontFamily = IbmPlexMonoFamily,
    fontWeight = FontWeight.SemiBold,
    fontSize = 12.sp,
    lineHeight = 16.sp,
    fontFeatureSettings = "tnum",
  ),
  labelSmall = TextStyle(
    fontFamily = IbmPlexMonoFamily,
    fontWeight = FontWeight.Medium,
    fontSize = 11.sp,
    lineHeight = 14.sp,
    fontFeatureSettings = "tnum",
  ),
)
