import SwiftUI

/// Bundled `IBM Plex Sans` + `IBM Plex Mono` typography with `tabular-nums` (`.monospacedDigit()`).
/// PostScript names match the bundled TTF `name` table entries in `Resources/Fonts/`.
public enum ShiftPulseTypography {
    public static let sansRegular = "IBMPlexSans"
    public static let sansMedium = "IBMPlexSans-Medm"
    public static let sansSemiBold = "IBMPlexSans-SmBld"
    public static let sansBold = "IBMPlexSans-Bold"

    public static let monoRegular = "IBMPlexMono-Regular"
    public static let monoMedium = "IBMPlexMono-Medium"
    public static let monoSemiBold = "IBMPlexMono-SemiBold"

    public static var headlineMedium: Font {
        .custom(sansSemiBold, size: 22, relativeTo: .title2)
    }

    public static var titleMedium: Font {
        .custom(sansSemiBold, size: 16, relativeTo: .headline)
    }

    public static var titleSmall: Font {
        .custom(sansSemiBold, size: 14, relativeTo: .subheadline)
    }

    public static var bodyMedium: Font {
        .custom(sansRegular, size: 14, relativeTo: .body)
    }

    public static var bodySmall: Font {
        .custom(sansRegular, size: 12, relativeTo: .footnote)
    }

    public static var labelLarge: Font {
        .custom(sansSemiBold, size: 15, relativeTo: .callout)
    }

    public static var labelMedium: Font {
        .custom(sansMedium, size: 13, relativeTo: .footnote)
    }

    public static var labelSmall: Font {
        .custom(sansSemiBold, size: 11, relativeTo: .caption2)
    }

    /// Monospace font for shift windows, geofence distances, timers, and pay rates.
    public static var tabularMono: Font {
        .custom(monoMedium, size: 13, relativeTo: .footnote).monospacedDigit()
    }

    public static var tabularMonoSemiBold: Font {
        .custom(monoSemiBold, size: 13, relativeTo: .footnote).monospacedDigit()
    }
}
