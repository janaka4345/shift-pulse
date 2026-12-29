import SwiftUI

/// ShiftPulse v2 — Cyan Ops Design System tokens.
/// Grounded in `docs/design/shiftpulse-theme.css` (90/8/2 neutral-hairline-cyan ratio,
/// WCAG 2.2 AA / SC 1.4.1 / SC 1.4.11 verified).
public enum ShiftPulseDimens {
    public static let touchTargetMin: CGFloat = 48
    public static let primaryCtaHeight: CGFloat = 56
    public static let sheetRadius: CGFloat = 28
    public static let cardRadius: CGFloat = 16
    public static let controlRadius: CGFloat = 8
    public static let hairlineWidth: CGFloat = 1
}

public struct StatusColorTriplet: Equatable, Sendable {
    public let foreground: Color
    public let background: Color
    public let border: Color
}

public struct ShiftPulsePalette: Equatable, Sendable {
    public let background: Color
    public let foreground: Color
    public let surfacePrimary: Color
    public let cardInset: Color
    public let primary: Color
    public let primaryHover: Color
    public let primaryForeground: Color
    public let primaryText: Color
    public let focusRing: Color
    public let mutedSurface: Color
    public let mutedInk: Color
    public let destructive: Color
    public let destructiveForeground: Color
    public let borderHairline: Color
    public let borderStrong: Color

    public let statusCheckedIn: StatusColorTriplet
    public let statusLate: StatusColorTriplet
    public let statusBackfill: StatusColorTriplet
    public let statusOpen: StatusColorTriplet
    public let statusOffline: StatusColorTriplet
    public let statusConflict: StatusColorTriplet
    public let statusCompleted: StatusColorTriplet

    public static let daylight = ShiftPulsePalette(
        background: Color(hex: 0xF8FBFB),
        foreground: Color(hex: 0x0B0F11),
        surfacePrimary: Color(hex: 0xFFFFFF),
        cardInset: Color(hex: 0xF5F8F8),
        primary: Color(hex: 0x58D3DB),
        primaryHover: Color(hex: 0x35C2CA),
        primaryForeground: Color(hex: 0x010708),
        primaryText: Color(hex: 0x0B696E),
        focusRing: Color(hex: 0x11848B),
        mutedSurface: Color(hex: 0xECF1F4),
        mutedInk: Color(hex: 0x4D555C),
        destructive: Color(hex: 0xC22029),
        destructiveForeground: Color(hex: 0xFFFFFF),
        borderHairline: Color(hex: 0xDBE4E9),
        borderStrong: Color(hex: 0x7C868D),
        statusCheckedIn: StatusColorTriplet(
            foreground: Color(hex: 0x0A5B33),
            background: Color(hex: 0xE0F7E7),
            border: Color(hex: 0x9DDAB2)
        ),
        statusLate: StatusColorTriplet(
            foreground: Color(hex: 0x85420D),
            background: Color(hex: 0xFFECDA),
            border: Color(hex: 0xEBB685)
        ),
        statusBackfill: StatusColorTriplet(
            foreground: Color(hex: 0x065A69),
            background: Color(hex: 0xD5F4F7),
            border: Color(hex: 0x8FD3DC)
        ),
        statusOpen: StatusColorTriplet(
            foreground: Color(hex: 0x384149),
            background: Color(hex: 0xEDF1F4),
            border: Color(hex: 0xC4CCD3)
        ),
        statusOffline: StatusColorTriplet(
            foreground: Color(hex: 0x704E03),
            background: Color(hex: 0xFDF2D2),
            border: Color(hex: 0xE5CA7B)
        ),
        statusConflict: StatusColorTriplet(
            foreground: Color(hex: 0x971922),
            background: Color(hex: 0xFCEAEA),
            border: Color(hex: 0xE8A6AA)
        ),
        statusCompleted: StatusColorTriplet(
            foreground: Color(hex: 0x424549),
            background: Color(hex: 0xEDEFF0),
            border: Color(hex: 0xCFD3D6)
        )
    )

    public static let darkOps = ShiftPulsePalette(
        background: Color(hex: 0x0B0E0F),
        foreground: Color(hex: 0xEAEDEF),
        surfacePrimary: Color(hex: 0x121518),
        cardInset: Color(hex: 0x1A1F22),
        primary: Color(hex: 0x58D3DB),
        primaryHover: Color(hex: 0x74DFE6),
        primaryForeground: Color(hex: 0x010708),
        primaryText: Color(hex: 0x58D3DB),
        focusRing: Color(hex: 0x58D3DB),
        mutedSurface: Color(hex: 0x1D2225),
        mutedInk: Color(hex: 0x9BA6AD),
        destructive: Color(hex: 0xEB4C4E),
        destructiveForeground: Color(hex: 0x120606),
        borderHairline: Color(hex: 0x2B3236),
        borderStrong: Color(hex: 0x626C72),
        statusCheckedIn: StatusColorTriplet(
            foreground: Color(hex: 0x89DFA8),
            background: Color(hex: 0x0C2A18),
            border: Color(hex: 0x286942)
        ),
        statusLate: StatusColorTriplet(
            foreground: Color(hex: 0xFEBE77),
            background: Color(hex: 0x381E08),
            border: Color(hex: 0x7D491B)
        ),
        statusBackfill: StatusColorTriplet(
            foreground: Color(hex: 0x6BD9E5),
            background: Color(hex: 0x08292D),
            border: Color(hex: 0x216A73)
        ),
        statusOpen: StatusColorTriplet(
            foreground: Color(hex: 0xBBC6CE),
            background: Color(hex: 0x202528),
            border: Color(hex: 0x4B555C)
        ),
        statusOffline: StatusColorTriplet(
            foreground: Color(hex: 0xF1CF7B),
            background: Color(hex: 0x312406),
            border: Color(hex: 0x765A1A)
        ),
        statusConflict: StatusColorTriplet(
            foreground: Color(hex: 0xF8A9A5),
            background: Color(hex: 0x401516),
            border: Color(hex: 0x913438)
        ),
        statusCompleted: StatusColorTriplet(
            foreground: Color(hex: 0xB4B8BB),
            background: Color(hex: 0x1F2123),
            border: Color(hex: 0x45494C)
        )
    )
}

private struct ShiftPulsePaletteKey: EnvironmentKey {
    static let defaultValue: ShiftPulsePalette = .daylight
}

public extension EnvironmentValues {
    var shiftPulsePalette: ShiftPulsePalette {
        get { self[ShiftPulsePaletteKey.self] }
        set { self[ShiftPulsePaletteKey.self] = newValue }
    }
}

public extension Color {
    init(hex: UInt32, alpha: Double = 1.0) {
        let red = Double((hex >> 16) & 0xFF) / 255.0
        let green = Double((hex >> 8) & 0xFF) / 255.0
        let blue = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: red, green: green, blue: blue, opacity: alpha)
    }
}
