import SwiftUI

public struct OfflineOutboxView: View {
    @Environment(\.shiftPulsePalette) private var palette
    public let events: [PendingAttendanceEvent]
    public let shiftsById: [String: CachedShift]
    public let syncBanner: SyncBannerSummary
    public let statusMessage: String?
    public let onRetrySync: () -> Void
    public let onSignInToResume: () -> Void

    @State private var selectedEvent: PendingAttendanceEvent?

    public init(
        events: [PendingAttendanceEvent],
        shiftsById: [String: CachedShift],
        syncBanner: SyncBannerSummary,
        statusMessage: String?,
        onRetrySync: @escaping () -> Void,
        onSignInToResume: @escaping () -> Void
    ) {
        self.events = events
        self.shiftsById = shiftsById
        self.syncBanner = syncBanner
        self.statusMessage = statusMessage
        self.onRetrySync = onRetrySync
        self.onSignInToResume = onSignInToResume
    }

    public var body: some View {
        let bannerActionLabel: String? = {
            if syncBanner.level == .uploading { return nil }
            if syncBanner.authRequiredCount > 0 { return "Sign In Again" }
            if syncBanner.pendingCount > 0 { return "Retry Sync" }
            return nil
        }()
        let bannerAction: (() -> Void)? = {
            if syncBanner.level == .uploading { return nil }
            if syncBanner.authRequiredCount > 0 { return onSignInToResume }
            if syncBanner.pendingCount > 0 { return onRetrySync }
            return nil
        }()

        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("Saved Offline")
                    .font(ShiftPulseTypography.headlineMedium)
                    .foregroundStyle(palette.foreground)

                SyncStatusBanner(
                    summary: syncBanner,
                    actionLabel: bannerActionLabel,
                    onAction: bannerAction
                )

                if let statusMessage, !statusMessage.isEmpty {
                    Text(statusMessage)
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.primaryText)
                        .padding(.horizontal, 4)
                }

                if events.isEmpty {
                    Text(
                        "All check-ins are up to date. Any check-ins recorded without signal are stored safely on this phone until uploaded."
                    )
                    .font(ShiftPulseTypography.bodyMedium)
                    .foregroundStyle(palette.mutedInk)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(16)
                    .background(
                        palette.surfacePrimary,
                        in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                    )
                    .overlay(
                        RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                            .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
                } else {
                    ForEach(events, id: \.eventId) { event in
                        let siteName = shiftsById[event.shiftId]?.workSiteName ?? "Work Site"
                        let badge = outboxBadge(for: event.outboxState)

                        Button {
                            selectedEvent = event
                        } label: {
                            VStack(alignment: .leading, spacing: 6) {
                                HStack(alignment: .top, spacing: 8) {
                                    Text("\(event.eventType == "CHECK_IN" ? "Check-In" : "Check-Out") · \(siteName)")
                                        .font(ShiftPulseTypography.titleSmall)
                                        .foregroundStyle(palette.foreground)
                                        .lineLimit(2)
                                        .multilineTextAlignment(.leading)
                                    Spacer(minLength: 8)
                                    ShiftStatusBadge(status: badge.status, label: badge.label)
                                        .fixedSize(horizontal: true, vertical: false)
                                }

                                Text("Recorded on phone: \(formatCompactIso(event.clientRecordedAtIso))")
                                    .font(ShiftPulseTypography.tabularMono)
                                    .foregroundStyle(palette.mutedInk)
                                    .lineLimit(1)
                                    .minimumScaleFactor(0.85)

                                if event.outboxState == .conflictFlagged {
                                    Text("Tap to inspect review details & timestamps")
                                        .font(ShiftPulseTypography.bodySmall)
                                        .foregroundStyle(palette.primaryText)
                                }
                            }
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(14)
                            .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                            .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 14))
                            .overlay(
                                RoundedRectangle(cornerRadius: 14)
                                    .strokeBorder(
                                        palette.borderHairline,
                                        lineWidth: ShiftPulseDimens.hairlineWidth
                                    )
                            )
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .padding(16)
        }
        .sheet(item: $selectedEvent) { event in
            ConflictDetailSheet(
                event: event,
                workSiteName: shiftsById[event.shiftId]?.workSiteName ?? "Work Site"
            )
            .environment(\.shiftPulsePalette, palette)
            .presentationDetents([.medium, .large])
            .presentationCornerRadius(ShiftPulseDimens.sheetRadius)
            .presentationBackgroundInteraction(.disabled)
        }
    }
}

private struct ConflictDetailSheet: View {
    @Environment(\.shiftPulsePalette) private var palette
    @Environment(\.dismiss) private var dismiss
    let event: PendingAttendanceEvent
    let workSiteName: String

    var body: some View {
        let reasons = (event.conflictReasonsCsv ?? "")
            .split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        let badge = outboxBadge(for: event.outboxState)

        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                HStack(alignment: .center, spacing: 8) {
                    Text(
                        event.outboxState == .conflictFlagged
                            ? "Check-In Needs Review"
                            : "Check-In Details"
                    )
                    .font(ShiftPulseTypography.headlineMedium)
                    .foregroundStyle(palette.foreground)
                    Spacer()
                    ShiftStatusBadge(status: badge.status, label: badge.label)
                }

                Text("\(event.eventType == "CHECK_IN" ? "Check-In" : "Check-Out") at \(workSiteName)")
                    .font(ShiftPulseTypography.bodyMedium)
                    .foregroundStyle(palette.mutedInk)

                // Dual timestamps block ("Recorded on phone" vs "Received by system")
                VStack(alignment: .leading, spacing: 10) {
                    dualTimestampRow(
                        label: "Recorded on phone",
                        value: formatCompactIso(event.clientRecordedAtIso)
                    )
                    Divider()
                        .overlay(palette.borderHairline)
                    dualTimestampRow(
                        label: "Received by system",
                        value: event.serverReceivedAtIso.map(formatCompactIso) ?? "Waiting for upload"
                    )
                }
                .padding(14)
                .background(palette.cardInset, in: RoundedRectangle(cornerRadius: 12))
                .overlay(
                    RoundedRectangle(cornerRadius: 12)
                        .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                )

                if !reasons.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Reason flagged")
                            .font(ShiftPulseTypography.titleSmall)
                            .foregroundStyle(palette.foreground)
                        ForEach(reasons, id: \.self) { code in
                            Text("• \(SyncBannerPolicy.plainLanguageReason(code))")
                                .font(ShiftPulseTypography.bodyMedium)
                                .foregroundStyle(palette.foreground)
                        }
                    }
                }

                if let note = event.exceptionNote, !note.isEmpty {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Your note")
                            .font(ShiftPulseTypography.titleSmall)
                            .foregroundStyle(palette.foreground)
                        Text(note)
                            .font(ShiftPulseTypography.bodyMedium)
                            .foregroundStyle(palette.mutedInk)
                    }
                }

                Text(
                    "Your check-in is saved safely. Your Site Manager sees both timestamps before approving your timesheet."
                )
                .font(ShiftPulseTypography.bodySmall)
                .foregroundStyle(palette.mutedInk)

                Button {
                    dismiss()
                } label: {
                    Text("Done")
                        .font(ShiftPulseTypography.labelLarge)
                        .foregroundStyle(palette.primaryForeground)
                        .frame(maxWidth: .infinity)
                        .frame(height: ShiftPulseDimens.primaryCtaHeight)
                        .background(palette.primary, in: Capsule())
                }
                .padding(.top, 4)
            }
            .padding(20)
        }
        .background(palette.surfacePrimary.ignoresSafeArea())
    }

    private func dualTimestampRow(label: String, value: String) -> some View {
        HStack {
            Text(label)
                .font(ShiftPulseTypography.bodySmall)
                .foregroundStyle(palette.mutedInk)
            Spacer(minLength: 8)
            Text(value)
                .font(ShiftPulseTypography.tabularMonoSemiBold)
                .foregroundStyle(palette.foreground)
                .lineLimit(1)
        }
    }
}

private func outboxBadge(for state: OutboxState) -> (status: SemanticStatus, label: String) {
    switch state {
    case .accepted:
        return (.completed, "Synced")
    case .conflictFlagged:
        return (.syncConflict, "Needs Review")
    case .authRequired:
        return (.syncConflict, "Sign-In Needed")
    case .syncing:
        return (.backfillActive, "Uploading")
    case .pending:
        return (.offlinePending, "Saved Offline")
    }
}

internal func formatCompactIso(_ iso: String) -> String {
    guard let tIndex = iso.firstIndex(of: "T") else { return iso }
    let datePart = String(iso[..<tIndex])
    let afterT = iso[iso.index(after: tIndex)...]
    let trimmed = afterT.hasSuffix("Z") ? String(afterT.dropLast()) : String(afterT)
    let timePart = String(trimmed.prefix(8))
    return "\(datePart) \(timePart)"
}
