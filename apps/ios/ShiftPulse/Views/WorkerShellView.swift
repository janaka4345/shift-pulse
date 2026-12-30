import SwiftUI

public struct WorkerShellView: View {
    @Environment(\.shiftPulsePalette) private var palette
    @Bindable public var viewModel: AppShellViewModel
    @State private var selectedOfflineEvent: PendingAttendanceEvent?

    public init(viewModel: AppShellViewModel) {
        self.viewModel = viewModel
    }

    public var body: some View {
        VStack(spacing: 0) {
            Group {
                switch viewModel.activeTab {
                case .shifts:
                    shiftsTab
                case .checkIn:
                    checkInTab
                case .offline:
                    offlineTab
                case .profile:
                    profileTab
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            Divider()
                .overlay(palette.borderHairline)

            bottomNavigationBar
        }
        .background(palette.background.ignoresSafeArea())
        .sheet(item: $selectedOfflineEvent) { event in
            OfflineEventDetailSheet(event: event)
                .environment(\.shiftPulsePalette, palette)
                .presentationDetents([.medium])
                .presentationCornerRadius(ShiftPulseDimens.sheetRadius)
        }
    }

    private var bottomNavigationBar: some View {
        HStack(spacing: 0) {
            ForEach(WorkerTab.allCases) { tab in
                let isSelected = viewModel.activeTab == tab
                Button {
                    viewModel.activeTab = tab
                } label: {
                    VStack(spacing: 4) {
                        PhosphorIconView(tab.iconKind, filled: isSelected, size: 22)
                            .foregroundStyle(isSelected ? palette.primaryText : palette.mutedInk)
                        Text(tab.label)
                            .font(isSelected ? ShiftPulseTypography.labelSmall : ShiftPulseTypography.bodySmall)
                            .foregroundStyle(isSelected ? palette.primaryText : palette.mutedInk)
                            .lineLimit(1)
                    }
                    .frame(maxWidth: .infinity)
                    .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                    .padding(.vertical, 6)
                }
                .accessibilityLabel(tab.label)
            }
        }
        .padding(.horizontal, 8)
        .background(palette.surfacePrimary.ignoresSafeArea(edges: .bottom))
    }

    // MARK: - My Shifts Tab

    private var shiftsTab: some View {
        let pendingCount = viewModel.pendingEvents.filter { $0.outboxState != .accepted }.count
        return ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                VStack(alignment: .leading, spacing: 2) {
                    HStack(alignment: .center, spacing: 8) {
                        Text("My Shifts")
                            .font(ShiftPulseTypography.headlineMedium)
                            .foregroundStyle(palette.foreground)
                            .lineLimit(1)
                        Spacer(minLength: 4)
                        if pendingCount > 0 {
                            ShiftStatusBadge(status: .offlinePending, label: "\(pendingCount) Waiting")
                        } else {
                            ShiftStatusBadge(status: .checkedIn, label: "All Synced")
                        }
                        Button {
                            viewModel.toggleDarkOps()
                        } label: {
                            Text(viewModel.isDarkOps ? "Daylight" : "Dark Ops")
                                .font(ShiftPulseTypography.labelMedium)
                                .foregroundStyle(palette.primaryText)
                                .padding(.horizontal, 8)
                                .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                        }
                    }
                    Text("Saved on phone for offline access")
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.mutedInk)
                        .lineLimit(1)
                }

                if let primaryShift = viewModel.cachedShifts.first {
                    VStack(alignment: .leading, spacing: 12) {
                        HStack {
                            Text(primaryShift.workSiteName)
                                .font(ShiftPulseTypography.titleMedium)
                                .foregroundStyle(palette.foreground)
                            Spacer()
                            ShiftStatusBadge(
                                status: .open,
                                label: formatShiftClock(primaryShift.startsAtIso)
                            )
                        }

                        HStack(spacing: 8) {
                            metricTile(
                                label: "Shift time",
                                value: "\(formatShiftClock(primaryShift.startsAtIso))–\(formatShiftClock(primaryShift.endsAtIso))",
                                accent: false
                            )
                            metricTile(
                                label: "Pay rate",
                                value: formatPayRate(
                                    cents: primaryShift.payRateCents,
                                    currency: primaryShift.currency
                                ),
                                accent: true
                            )
                        }

                        Button {
                            viewModel.activeTab = .checkIn
                        } label: {
                            Text("Open Check-In")
                                .font(ShiftPulseTypography.labelLarge)
                                .foregroundStyle(palette.primaryForeground)
                                .frame(maxWidth: .infinity)
                                .frame(height: ShiftPulseDimens.primaryCtaHeight)
                                .background(palette.primary, in: Capsule())
                        }
                    }
                    .padding(16)
                    .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 18))
                    .overlay(
                        RoundedRectangle(cornerRadius: 18)
                            .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
                }

                if viewModel.cachedShifts.count > 1 {
                    Text("Upcoming")
                        .font(ShiftPulseTypography.titleSmall)
                        .foregroundStyle(palette.mutedInk)
                        .padding(.top, 4)

                    ForEach(Array(viewModel.cachedShifts.dropFirst()), id: \.shiftId) { shift in
                        VStack(alignment: .leading, spacing: 4) {
                            HStack(alignment: .center, spacing: 8) {
                                Text(shift.workSiteName)
                                    .font(ShiftPulseTypography.titleSmall)
                                    .foregroundStyle(palette.foreground)
                                    .lineLimit(1)
                                Spacer(minLength: 8)
                                Text(formatPayRate(cents: shift.payRateCents, currency: shift.currency))
                                    .font(ShiftPulseTypography.tabularMonoSemiBold)
                                    .foregroundStyle(palette.primaryText)
                                    .lineLimit(1)
                            }
                            Text(
                                "\(formatShiftClock(shift.startsAtIso))–\(formatShiftClock(shift.endsAtIso)) · \(shift.roleRequired)"
                            )
                            .font(ShiftPulseTypography.tabularMono)
                            .foregroundStyle(palette.mutedInk)
                            .lineLimit(1)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(14)
                        .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 14))
                        .overlay(
                            RoundedRectangle(cornerRadius: 14)
                                .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                        )
                    }
                }
            }
            .padding(16)
        }
    }

    // MARK: - Check-In Tab

    private var checkInTab: some View {
        let nextShift = viewModel.cachedShifts.first
        return VStack(alignment: .leading, spacing: 12) {
            Text("Site Check-In")
                .font(ShiftPulseTypography.headlineMedium)
                .foregroundStyle(palette.foreground)

            VStack(alignment: .leading, spacing: 8) {
                Text(nextShift?.workSiteName ?? "No shift saved on this phone yet")
                    .font(ShiftPulseTypography.titleMedium)
                    .foregroundStyle(palette.foreground)

                Text(
                    nextShift.map {
                        "Site boundary: \(Int($0.geofenceRadiusMeters))m radius saved on this phone for offline check-in."
                    } ?? "Sign in while online to download your assigned shifts."
                )
                .font(ShiftPulseTypography.bodyMedium)
                .foregroundStyle(palette.mutedInk)

                ShiftStatusBadge(
                    status: viewModel.activeDeviceKey != nil ? .checkedIn : .offlinePending,
                    label: viewModel.activeDeviceKey != nil ? "Verified check-in ready" : "Sign-in needed"
                )
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
            .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
            .overlay(
                RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                    .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
            )

            Spacer()

            Button {
                viewModel.lockApp()
            } label: {
                Text("Confirm Identity to Check In")
                    .font(ShiftPulseTypography.labelLarge)
                    .foregroundStyle(palette.primaryForeground)
                    .frame(maxWidth: .infinity)
                    .frame(height: ShiftPulseDimens.primaryCtaHeight)
                    .background(palette.primary, in: Capsule())
            }
        }
        .padding(16)
    }

    // MARK: - Saved Offline Tab

    private var offlineTab: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("Saved Offline")
                        .font(ShiftPulseTypography.headlineMedium)
                        .foregroundStyle(palette.foreground)
                    Spacer()
                    ShiftStatusBadge(
                        status: viewModel.pendingEvents.isEmpty ? .checkedIn : .offlinePending,
                        label: viewModel.pendingEvents.isEmpty ? "All Synced" : "\(viewModel.pendingEvents.count) Saved"
                    )
                }

                if viewModel.pendingEvents.isEmpty {
                    Text(
                        "All check-ins are up to date. Any check-ins recorded without signal are stored safely here until uploaded."
                    )
                    .font(ShiftPulseTypography.bodyMedium)
                    .foregroundStyle(palette.mutedInk)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(16)
                    .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
                    .overlay(
                        RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                            .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
                } else {
                    ForEach(viewModel.pendingEvents, id: \.eventId) { event in
                        Button {
                            selectedOfflineEvent = event
                        } label: {
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(event.eventType == "CHECK_IN" ? "Check-In" : "Check-Out")
                                        .font(ShiftPulseTypography.titleSmall)
                                        .foregroundStyle(palette.foreground)
                                    Text("Recorded on phone: \(event.clientRecordedAtIso)")
                                        .font(ShiftPulseTypography.tabularMono)
                                        .foregroundStyle(palette.mutedInk)
                                        .lineLimit(1)
                                }
                                Spacer()
                                ShiftStatusBadge(status: badgeStatus(for: event.outboxState))
                            }
                            .padding(14)
                            .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                            .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 14))
                            .overlay(
                                RoundedRectangle(cornerRadius: 14)
                                    .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                            )
                        }
                    }
                }
            }
            .padding(16)
        }
    }

    // MARK: - Profile Tab

    private var profileTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Profile & Security")
                .font(ShiftPulseTypography.headlineMedium)
                .foregroundStyle(palette.foreground)

            VStack(alignment: .leading, spacing: 8) {
                Text(viewModel.workerEmail ?? "Worker")
                    .font(ShiftPulseTypography.titleMedium)
                    .foregroundStyle(palette.foreground)

                Text(
                    viewModel.activeDeviceKey != nil
                        ? "Verified check-in active on this phone"
                        : "Verified check-in ready after sign-in"
                )
                .font(ShiftPulseTypography.bodySmall)
                .foregroundStyle(palette.mutedInk)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
            .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
            .overlay(
                RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                    .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
            )

            Button {
                viewModel.toggleDarkOps()
            } label: {
                Text(viewModel.isDarkOps ? "Switch to Daylight Theme" : "Switch to Dark Ops Theme")
                    .font(ShiftPulseTypography.labelLarge)
                    .foregroundStyle(palette.foreground)
                    .frame(maxWidth: .infinity)
                    .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                    .overlay(
                        Capsule()
                            .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
            }

            Button {
                viewModel.lockApp()
            } label: {
                Text("Lock App Now")
                    .font(ShiftPulseTypography.labelLarge)
                    .foregroundStyle(palette.foreground)
                    .frame(maxWidth: .infinity)
                    .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                    .overlay(
                        Capsule()
                            .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
            }

            Button {
                viewModel.signOut()
            } label: {
                Text("Sign Out")
                    .font(ShiftPulseTypography.labelLarge)
                    .foregroundStyle(palette.destructive)
                    .frame(maxWidth: .infinity)
                    .frame(minHeight: ShiftPulseDimens.touchTargetMin)
            }

            Spacer()
        }
        .padding(16)
    }

    private func metricTile(label: String, value: String, accent: Bool) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label)
                .font(ShiftPulseTypography.bodySmall)
                .foregroundStyle(palette.mutedInk)
            Text(value)
                .font(ShiftPulseTypography.tabularMonoSemiBold)
                .foregroundStyle(accent ? palette.primaryText : palette.foreground)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(palette.cardInset, in: RoundedRectangle(cornerRadius: 10))
    }

    private func badgeStatus(for state: OutboxState) -> SemanticStatus {
        switch state {
        case .accepted: return .completed
        case .conflictFlagged, .authRequired: return .syncConflict
        case .pending, .syncing: return .offlinePending
        }
    }
}

private struct OfflineEventDetailSheet: View {
    @Environment(\.shiftPulsePalette) private var palette
    @Environment(\.dismiss) private var dismiss
    let event: PendingAttendanceEvent

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Check-In Details")
                .font(ShiftPulseTypography.headlineMedium)
                .foregroundStyle(palette.foreground)

            VStack(alignment: .leading, spacing: 8) {
                Text("Recorded on phone")
                    .font(ShiftPulseTypography.bodySmall)
                    .foregroundStyle(palette.mutedInk)
                Text(event.clientRecordedAtIso)
                    .font(ShiftPulseTypography.tabularMonoSemiBold)
                    .foregroundStyle(palette.foreground)

                if let received = event.serverReceivedAtIso {
                    Text("Received by system")
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.mutedInk)
                        .padding(.top, 4)
                    Text(received)
                        .font(ShiftPulseTypography.tabularMonoSemiBold)
                        .foregroundStyle(palette.foreground)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(14)
            .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
            .overlay(
                RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                    .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
            )

            Spacer()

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
        }
        .padding(20)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(palette.background.ignoresSafeArea())
    }
}

internal func formatShiftClock(_ isoOrClock: String) -> String {
    guard let tIndex = isoOrClock.firstIndex(of: "T") else {
        return isoOrClock
    }
    let start = isoOrClock.index(after: tIndex)
    guard let end = isoOrClock.index(start, offsetBy: 5, limitedBy: isoOrClock.endIndex) else {
        return isoOrClock
    }
    return String(isoOrClock[start ..< end])
}

internal func formatPayRate(cents: Int, currency: String) -> String {
    let dollars = Double(cents) / 100.0
    let symbol = currency.uppercased() == "USD" ? "$" : "\(currency) "
    return String(format: "%@%.2f/hr", symbol, dollars)
}
