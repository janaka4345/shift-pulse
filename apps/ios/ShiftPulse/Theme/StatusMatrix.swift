import SwiftUI

/// 7-State Semantic Shift & Sync Matrix (WCAG 2.2 SC 1.4.1).
/// Every state pairs a distinct geometric glyph, semantic color triplet, and plain-language label.
public enum SemanticStatus: String, CaseIterable, Sendable {
    case checkedIn
    case late
    case backfillActive
    case open
    case offlinePending
    case syncConflict
    case completed

    public var glyph: String {
        switch self {
        case .checkedIn: return "●"
        case .late: return "▲"
        case .backfillActive: return "◎"
        case .open: return "◌"
        case .offlinePending: return "◷"
        case .syncConflict: return "◆"
        case .completed: return "✓"
        }
    }

    public var defaultLabel: String {
        switch self {
        case .checkedIn: return "Checked In"
        case .late: return "Late"
        case .backfillActive: return "Finding Replacement"
        case .open: return "Open"
        case .offlinePending: return "Saved Offline"
        case .syncConflict: return "Needs Review"
        case .completed: return "Completed"
        }
    }

    public func colors(in palette: ShiftPulsePalette) -> StatusColorTriplet {
        switch self {
        case .checkedIn: return palette.statusCheckedIn
        case .late: return palette.statusLate
        case .backfillActive: return palette.statusBackfill
        case .open: return palette.statusOpen
        case .offlinePending: return palette.statusOffline
        case .syncConflict: return palette.statusConflict
        case .completed: return palette.statusCompleted
        }
    }
}

public struct ShiftStatusBadge: View {
    @Environment(\.shiftPulsePalette) private var palette
    public let status: SemanticStatus
    public let label: String

    public init(status: SemanticStatus, label: String? = nil) {
        self.status = status
        self.label = label ?? status.defaultLabel
    }

    public var body: some View {
        let triplet = status.colors(in: palette)
        HStack(spacing: 5) {
            Text(status.glyph)
                .font(.system(size: 11, weight: .bold))
                .foregroundStyle(triplet.foreground)
            Text(label)
                .font(ShiftPulseTypography.labelSmall)
                .foregroundStyle(triplet.foreground)
                .lineLimit(1)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 5)
        .background(triplet.background, in: Capsule())
        .overlay(
            Capsule()
                .strokeBorder(triplet.border, lineWidth: ShiftPulseDimens.hairlineWidth)
        )
        .accessibilityElement(children: .combine)
        .accessibilityLabel(label)
    }
}
