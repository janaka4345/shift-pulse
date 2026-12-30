import SwiftUI

/// Tri-state offline sync banner: `Needs Attention`, `Uploading`, or `All Synced`.
public struct SyncStatusBanner: View {
    @Environment(\.shiftPulsePalette) private var palette
    public let summary: SyncBannerSummary
    public let actionLabel: String?
    public let onAction: (() -> Void)?
    public let onBannerTap: (() -> Void)?

    public init(
        summary: SyncBannerSummary,
        actionLabel: String? = nil,
        onAction: (() -> Void)? = nil,
        onBannerTap: (() -> Void)? = nil
    ) {
        self.summary = summary
        self.actionLabel = actionLabel
        self.onAction = onAction
        self.onBannerTap = onBannerTap
    }

    public var body: some View {
        let semanticStatus = statusForBanner()
        let triplet = semanticStatus.colors(in: palette)
        let isSynced = summary.level == .allSynced

        let content = HStack(alignment: .center, spacing: 10) {
            VStack(alignment: .leading, spacing: 4) {
                ShiftStatusBadge(status: semanticStatus, label: summary.label)
                Text(summary.detail)
                    .font(ShiftPulseTypography.bodySmall)
                    .foregroundStyle(isSynced ? palette.mutedInk : triplet.foreground)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            if let actionLabel, let onAction {
                Button(action: onAction) {
                    Text(actionLabel)
                        .font(ShiftPulseTypography.labelLarge)
                        .foregroundStyle(isSynced ? palette.primaryText : triplet.foreground)
                        .lineLimit(1)
                        .padding(.horizontal, 10)
                        .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .background(
            isSynced ? palette.surfacePrimary : triplet.background,
            in: RoundedRectangle(cornerRadius: 14)
        )
        .overlay(
            RoundedRectangle(cornerRadius: 14)
                .strokeBorder(
                    isSynced ? palette.borderHairline : triplet.border,
                    lineWidth: ShiftPulseDimens.hairlineWidth
                )
        )

        if let onBannerTap {
            Button(action: onBannerTap) {
                content
            }
            .buttonStyle(.plain)
        } else {
            content
        }
    }

    private func statusForBanner() -> SemanticStatus {
        switch summary.level {
        case .needsAttention:
            if summary.conflictCount > 0 || summary.authRequiredCount > 0 {
                return .syncConflict
            }
            return .offlinePending
        case .uploading:
            return .backfillActive
        case .allSynced:
            return .checkedIn
        }
    }
}
