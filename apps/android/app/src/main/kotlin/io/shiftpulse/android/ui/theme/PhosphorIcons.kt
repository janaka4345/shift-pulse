package io.shiftpulse.android.ui.theme

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.unit.dp

/**
 * Canonical Phase 1 Phosphor Icons with `regular` (inactive) and `fill` (active) parity.
 * Matches `docs/design/README.md` (CalendarBlank, MapPin, CloudArrowUp, User, ShieldCheck, WarningDiamond).
 */
object PhosphorIcons {

  fun calendarBlank(filled: Boolean): ImageVector = if (filled) CalendarBlankFill else CalendarBlankRegular
  fun mapPin(filled: Boolean): ImageVector = if (filled) MapPinFill else MapPinRegular
  fun cloudArrowUp(filled: Boolean): ImageVector = if (filled) CloudArrowUpFill else CloudArrowUpRegular
  fun user(filled: Boolean): ImageVector = if (filled) UserFill else UserRegular
  fun shieldCheck(filled: Boolean): ImageVector = if (filled) ShieldCheckFill else ShieldCheckRegular
  fun warningDiamond(filled: Boolean): ImageVector = if (filled) WarningDiamondFill else WarningDiamondRegular

  val CalendarBlankRegular: ImageVector by lazy {
    ImageVector.Builder("CalendarBlankRegular", 24.dp, 24.dp, 24f, 24f).apply {
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
      ) {
        moveTo(4f, 6f); lineTo(20f, 6f); lineTo(20f, 20f); lineTo(4f, 20f); close()
        moveTo(16f, 3f); lineTo(16f, 6f)
        moveTo(8f, 3f); lineTo(8f, 6f)
        moveTo(4f, 10f); lineTo(20f, 10f)
      }
    }.build()
  }

  val CalendarBlankFill: ImageVector by lazy {
    ImageVector.Builder("CalendarBlankFill", 24.dp, 24.dp, 24f, 24f).apply {
      path(fill = SolidColor(Color.Black), pathFillType = PathFillType.EvenOdd) {
        moveTo(16f, 3f); horizontalLineTo(17.5f); verticalLineTo(5.5f); horizontalLineTo(20f)
        verticalLineTo(20f); horizontalLineTo(4f); verticalLineTo(5.5f); horizontalLineTo(6.5f)
        verticalLineTo(3f); horizontalLineTo(8f); verticalLineTo(5.5f); horizontalLineTo(16f); close()
        moveTo(5.5f, 10f); horizontalLineTo(18.5f); verticalLineTo(11.5f); horizontalLineTo(5.5f); close()
      }
    }.build()
  }

  val MapPinRegular: ImageVector by lazy {
    ImageVector.Builder("MapPinRegular", 24.dp, 24.dp, 24f, 24f).apply {
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
      ) {
        moveTo(12f, 21f)
        curveTo(12f, 21f, 19f, 15.2f, 19f, 10f)
        curveTo(19f, 6.13f, 15.87f, 3f, 12f, 3f)
        curveTo(8.13f, 3f, 5f, 6.13f, 5f, 10f)
        curveTo(5f, 15.2f, 12f, 21f, 12f, 21f)
        close()
      }
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
      ) {
        moveTo(12f, 7.5f)
        arcTo(2.5f, 2.5f, 0f, true, true, 11.99f, 7.5f)
        close()
      }
    }.build()
  }

  val MapPinFill: ImageVector by lazy {
    ImageVector.Builder("MapPinFill", 24.dp, 24.dp, 24f, 24f).apply {
      path(fill = SolidColor(Color.Black), pathFillType = PathFillType.EvenOdd) {
        moveTo(12f, 2.5f)
        curveTo(7.86f, 2.5f, 4.5f, 5.86f, 4.5f, 10f)
        curveTo(4.5f, 15.5f, 12f, 21.5f, 12f, 21.5f)
        curveTo(12f, 21.5f, 19.5f, 15.5f, 19.5f, 10f)
        curveTo(19.5f, 5.86f, 16.14f, 2.5f, 12f, 2.5f)
        close()
        moveTo(12f, 7.25f)
        arcTo(2.75f, 2.75f, 0f, true, false, 12.01f, 7.25f)
        close()
      }
    }.build()
  }

  val CloudArrowUpRegular: ImageVector by lazy {
    ImageVector.Builder("CloudArrowUpRegular", 24.dp, 24.dp, 24f, 24f).apply {
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
      ) {
        moveTo(7.5f, 18f); horizontalLineTo(17.5f)
        curveTo(19.99f, 18f, 22f, 15.99f, 22f, 13.5f)
        curveTo(22f, 11.25f, 20.34f, 9.39f, 18.17f, 9.06f)
        curveTo(17.48f, 6.17f, 14.89f, 4f, 11.8f, 4f)
        curveTo(8.35f, 4f, 5.5f, 6.72f, 5.31f, 10.13f)
        curveTo(3.43f, 10.67f, 2f, 12.41f, 2f, 14.5f)
        curveTo(2f, 16.43f, 3.57f, 18f, 5.5f, 18f)
        moveTo(12f, 19f); lineTo(12f, 11.5f)
        moveTo(9f, 14f); lineTo(12f, 11f); lineTo(15f, 14f)
      }
    }.build()
  }

  val CloudArrowUpFill: ImageVector by lazy {
    ImageVector.Builder("CloudArrowUpFill", 24.dp, 24.dp, 24f, 24f).apply {
      path(fill = SolidColor(Color.Black), pathFillType = PathFillType.EvenOdd) {
        moveTo(11.8f, 4f)
        curveTo(14.89f, 4f, 17.48f, 6.17f, 18.17f, 9.06f)
        curveTo(20.34f, 9.39f, 22f, 11.25f, 22f, 13.5f)
        curveTo(22f, 15.99f, 19.99f, 18f, 17.5f, 18f)
        horizontalLineTo(5.5f)
        curveTo(3.57f, 18f, 2f, 16.43f, 2f, 14.5f)
        curveTo(2f, 12.41f, 3.43f, 10.67f, 5.31f, 10.13f)
        curveTo(5.5f, 6.72f, 8.35f, 4f, 11.8f, 4f)
        close()
        // Inner up-arrow cutout
        moveTo(12f, 9.5f)
        lineTo(15.25f, 12.75f); lineTo(14.1f, 13.9f); lineTo(12.8f, 12.6f)
        verticalLineTo(16.25f); horizontalLineTo(11.2f); verticalLineTo(12.6f)
        lineTo(9.9f, 13.9f); lineTo(8.75f, 12.75f); close()
      }
    }.build()
  }

  val UserRegular: ImageVector by lazy {
    ImageVector.Builder("UserRegular", 24.dp, 24.dp, 24f, 24f).apply {
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
      ) {
        moveTo(12f, 4f)
        arcTo(4f, 4f, 0f, true, true, 11.99f, 4f)
        close()
        moveTo(4f, 20f)
        curveTo(4.8f, 16.5f, 8f, 14.5f, 12f, 14.5f)
        curveTo(16f, 14.5f, 19.2f, 16.5f, 20f, 20f)
      }
    }.build()
  }

  val UserFill: ImageVector by lazy {
    ImageVector.Builder("UserFill", 24.dp, 24.dp, 24f, 24f).apply {
      path(fill = SolidColor(Color.Black)) {
        moveTo(12f, 3.5f)
        arcTo(4.25f, 4.25f, 0f, true, true, 11.99f, 3.5f)
        close()
        moveTo(4f, 20.5f)
        curveTo(4.7f, 16.4f, 8f, 14f, 12f, 14f)
        curveTo(16f, 14f, 19.3f, 16.4f, 20f, 20.5f)
        close()
      }
    }.build()
  }

  val ShieldCheckRegular: ImageVector by lazy {
    ImageVector.Builder("ShieldCheckRegular", 24.dp, 24.dp, 24f, 24f).apply {
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
      ) {
        moveTo(12f, 3f); lineTo(19f, 6f); lineTo(19f, 12f)
        curveTo(19f, 16.5f, 15.8f, 19.6f, 12f, 21f)
        curveTo(8.2f, 19.6f, 5f, 16.5f, 5f, 12f)
        lineTo(5f, 6f); close()
        moveTo(9f, 12f); lineTo(11f, 14f); lineTo(15.5f, 9.5f)
      }
    }.build()
  }

  val ShieldCheckFill: ImageVector by lazy {
    ImageVector.Builder("ShieldCheckFill", 24.dp, 24.dp, 24f, 24f).apply {
      path(fill = SolidColor(Color.Black), pathFillType = PathFillType.EvenOdd) {
        moveTo(12f, 2.5f); lineTo(19.5f, 5.7f); lineTo(19.5f, 12f)
        curveTo(19.5f, 16.8f, 16.1f, 20f, 12f, 21.5f)
        curveTo(7.9f, 20f, 4.5f, 16.8f, 4.5f, 12f)
        lineTo(4.5f, 5.7f); close()
        // Inner checkmark cutout
        moveTo(15.6f, 8.7f); lineTo(16.7f, 9.8f); lineTo(11.1f, 15.4f)
        lineTo(8.1f, 12.4f); lineTo(9.2f, 11.3f); lineTo(11.1f, 13.2f); close()
      }
    }.build()
  }

  val WarningDiamondRegular: ImageVector by lazy {
    ImageVector.Builder("WarningDiamondRegular", 24.dp, 24.dp, 24f, 24f).apply {
      path(
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.75f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
      ) {
        moveTo(12f, 3f); lineTo(21f, 12f); lineTo(12f, 21f); lineTo(3f, 12f); close()
        moveTo(12f, 8.5f); lineTo(12f, 13f)
        moveTo(12f, 16f); lineTo(12.01f, 16f)
      }
    }.build()
  }

  val WarningDiamondFill: ImageVector by lazy {
    ImageVector.Builder("WarningDiamondFill", 24.dp, 24.dp, 24f, 24f).apply {
      path(fill = SolidColor(Color.Black), pathFillType = PathFillType.EvenOdd) {
        moveTo(12f, 2.5f); lineTo(21.5f, 12f); lineTo(12f, 21.5f); lineTo(2.5f, 12f); close()
        // Inner exclamation bar + dot cutout
        moveTo(11.15f, 7.8f); horizontalLineTo(12.85f); verticalLineTo(13.2f); horizontalLineTo(11.15f); close()
        moveTo(11.15f, 14.8f); horizontalLineTo(12.85f); verticalLineTo(16.5f); horizontalLineTo(11.15f); close()
      }
    }.build()
  }
}
