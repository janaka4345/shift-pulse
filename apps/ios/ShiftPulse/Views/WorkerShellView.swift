import ShiftPulseContracts
import SwiftUI

public struct WorkerShellView: View {
    @Environment(\.shiftPulsePalette) private var palette
    @Bindable public var viewModel: AppShellViewModel
    public let onSignInToResumeSync: () -> Void

    public init(
        viewModel: AppShellViewModel,
        onSignInToResumeSync: @escaping () -> Void = {}
    ) {
        self.viewModel = viewModel
        self.onSignInToResumeSync = onSignInToResumeSync
    }

    public var body: some View {
        VStack(spacing: 0) {
            Group {
                switch viewModel.activeTab {
                case .shifts:
                    shiftsHubTab
                case .checkIn:
                    OutdoorCheckInView(
                        shift: viewModel.activeCheckInShift,
                        isCheckOut: viewModel.isShiftCheckedIn(viewModel.activeCheckInShift),
                        biometricKind: viewModel.biometricKind,
                        deviceKey: viewModel.activeDeviceKey,
                        location: viewModel.currentLocation,
                        hasLocationPermission: viewModel.hasLocationPermission,
                        isBusy: viewModel.isBusy,
                        statusMessage: viewModel.statusMessage,
                        onRequestLocationPermission: {
                            viewModel.requestLocationPermission()
                        },
                        onSlideConfirmed: { shiftId, eventType, exceptionNote in
                            Task {
                                let committed = await viewModel.submitBiometricallyConfirmedAttendance(
                                    shiftId: shiftId,
                                    eventType: eventType,
                                    exceptionNote: exceptionNote
                                )
                                if committed {
                                    await viewModel.retryOutboxSync(isOnlineSubmission: true)
                                }
                            }
                        }
                    )
                    .onAppear {
                        viewModel.startLocationUpdatesIfAuthorized()
                    }
                    .onDisappear {
                        viewModel.stopLocationUpdates()
                    }
                case .offline:
                    OfflineOutboxView(
                        events: viewModel.pendingEvents,
                        shiftsById: Dictionary(
                            uniqueKeysWithValues: viewModel.cachedShifts.map { ($0.shiftId, $0) }
                        ),
                        syncBanner: viewModel.syncBanner,
                        statusMessage: viewModel.statusMessage,
                        onRetrySync: {
                            Task { await viewModel.retryOutboxSync() }
                        },
                        onSignInToResume: onSignInToResumeSync
                    )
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
    }

    private var bottomNavigationBar: some View {
        HStack(spacing: 0) {
            ForEach(WorkerTab.allCases) { tab in
                let isSelected = viewModel.activeTab == tab
                Button {
                    viewModel.selectTab(tab)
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

    // MARK: - My Shifts Hub Tab (Assigned | Open Shifts | Timesheets)

    private var shiftsHubTab: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .center, spacing: 8) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("My Shifts")
                            .font(ShiftPulseTypography.headlineMedium)
                            .foregroundStyle(palette.foreground)
                            .lineLimit(1)
                        Text("Saved on phone for offline access")
                            .font(ShiftPulseTypography.bodySmall)
                            .foregroundStyle(palette.mutedInk)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 4)
                    Button {
                        Task { await viewModel.refreshWorkerData() }
                    } label: {
                        Text(viewModel.isBusy ? "Updating..." : "Refresh")
                            .font(ShiftPulseTypography.labelMedium)
                            .foregroundStyle(palette.primaryText)
                            .padding(.horizontal, 8)
                            .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                    }
                    .disabled(viewModel.isBusy)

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

                SyncStatusBanner(
                    summary: viewModel.syncBanner,
                    onBannerTap: {
                        viewModel.activeTab = .offline
                    }
                )

                segmentedSubTabs

                if let statusMessage = viewModel.statusMessage, !statusMessage.isEmpty {
                    Text(statusMessage)
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.foreground)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 10)
                        .background(palette.cardInset, in: RoundedRectangle(cornerRadius: 12))
                        .overlay(
                            RoundedRectangle(cornerRadius: 12)
                                .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                        )
                }

                switch viewModel.shiftsSubTab {
                case .assigned:
                    assignedShiftsSection
                case .open:
                    openShiftsSection
                case .timesheets:
                    timesheetsSection
                }
            }
            .padding(16)
        }
    }

    private var segmentedSubTabs: some View {
        HStack(spacing: 4) {
            ForEach(ShiftsSubTab.allCases) { subTab in
                let isSelected = viewModel.shiftsSubTab == subTab
                let countSuffix: String = {
                    switch subTab {
                    case .assigned:
                        return viewModel.assignedShifts.isEmpty ? "" : " (\(viewModel.assignedShifts.count))"
                    case .open:
                        return viewModel.openShifts.isEmpty ? "" : " (\(viewModel.openShifts.count))"
                    case .timesheets:
                        return viewModel.cachedTimesheets.isEmpty ? "" : " (\(viewModel.cachedTimesheets.count))"
                    }
                }()

                Button {
                    viewModel.selectShiftsSubTab(subTab)
                } label: {
                    Text("\(subTab.label)\(countSuffix)")
                        .font(isSelected ? ShiftPulseTypography.labelSmall : ShiftPulseTypography.bodySmall)
                        .foregroundStyle(isSelected ? palette.foreground : palette.mutedInk)
                        .lineLimit(1)
                        .minimumScaleFactor(0.85)
                        .frame(maxWidth: .infinity)
                        .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                        .padding(.horizontal, 4)
                        .background(
                            isSelected ? palette.surfacePrimary : Color.clear,
                            in: RoundedRectangle(cornerRadius: 9)
                        )
                        .overlay(
                            RoundedRectangle(cornerRadius: 9)
                                .strokeBorder(
                                    isSelected ? palette.borderHairline : Color.clear,
                                    lineWidth: ShiftPulseDimens.hairlineWidth
                                )
                        )
                }
                .buttonStyle(.plain)
            }
        }
        .padding(4)
        .background(palette.mutedSurface, in: RoundedRectangle(cornerRadius: 12))
    }

    @ViewBuilder
    private var assignedShiftsSection: some View {
        let assigned = viewModel.assignedShifts
        if assigned.isEmpty {
            emptyStateCard("No assigned shifts saved on this phone yet. Check Open Shifts to pick up available work.")
        } else {
            if let primaryShift = assigned.first {
                let isInProgress = viewModel.isShiftCheckedIn(primaryShift)
                VStack(alignment: .leading, spacing: 12) {
                    HStack(alignment: .center, spacing: 8) {
                        Text(primaryShift.workSiteName)
                            .font(ShiftPulseTypography.titleMedium)
                            .foregroundStyle(palette.foreground)
                            .lineLimit(1)
                        Spacer(minLength: 8)
                        ShiftStatusBadge(
                            status: shiftBadgeStatus(primaryShift.status),
                            label: shiftBadgeLabel(primaryShift.status)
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
                        viewModel.openCheckInForShift(shiftId: primaryShift.shiftId)
                    } label: {
                        Text(isInProgress ? "Open Check-Out" : "Open Check-In")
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

            if assigned.count > 1 {
                Text("Upcoming")
                    .font(ShiftPulseTypography.titleSmall)
                    .foregroundStyle(palette.mutedInk)
                    .padding(.top, 4)

                ForEach(Array(assigned.dropFirst()), id: \.shiftId) { shift in
                    Button {
                        viewModel.openCheckInForShift(shiftId: shift.shiftId)
                    } label: {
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
                    .buttonStyle(.plain)
                }
            }
        }
    }

    @ViewBuilder
    private var openShiftsSection: some View {
        let open = viewModel.openShifts
        if open.isEmpty {
            emptyStateCard("No open shifts available right now. Pull or tap Refresh when back online.")
        } else {
            ForEach(open, id: \.shiftId) { shift in
                VStack(alignment: .leading, spacing: 10) {
                    HStack(alignment: .center, spacing: 8) {
                        Text(shift.workSiteName)
                            .font(ShiftPulseTypography.titleSmall)
                            .foregroundStyle(palette.foreground)
                            .lineLimit(1)
                        Spacer(minLength: 8)
                        ShiftStatusBadge(status: .open, label: "Open")
                    }

                    HStack(spacing: 8) {
                        metricTile(
                            label: "Shift time",
                            value: "\(formatShiftClock(shift.startsAtIso))–\(formatShiftClock(shift.endsAtIso))",
                            accent: false
                        )
                        metricTile(
                            label: "Pay rate",
                            value: formatPayRate(cents: shift.payRateCents, currency: shift.currency),
                            accent: true
                        )
                    }

                    Text(shift.roleRequired)
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.mutedInk)

                    Button {
                        Task { await viewModel.claimOpenShift(shiftId: shift.shiftId) }
                    } label: {
                        Text(viewModel.isBusy ? "Claiming..." : "Claim Shift")
                            .font(ShiftPulseTypography.labelLarge)
                            .foregroundStyle(palette.primaryForeground)
                            .frame(maxWidth: .infinity)
                            .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                            .background(palette.primary, in: Capsule())
                    }
                    .disabled(viewModel.isBusy)
                }
                .padding(14)
                .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 16))
                .overlay(
                    RoundedRectangle(cornerRadius: 16)
                        .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                )
            }
        }
    }

    @ViewBuilder
    private var timesheetsSection: some View {
        let timesheets = viewModel.cachedTimesheets
        if timesheets.isEmpty {
            emptyStateCard("No completed timesheets yet. Your hours appear here automatically after you check out.")
        } else {
            ForEach(timesheets, id: \.timesheetId) { item in
                let badge = timesheetBadge(for: item.status)
                VStack(alignment: .leading, spacing: 10) {
                    HStack(alignment: .center, spacing: 8) {
                        Text(item.workSiteName)
                            .font(ShiftPulseTypography.titleSmall)
                            .foregroundStyle(palette.foreground)
                            .lineLimit(1)
                        Spacer(minLength: 8)
                        ShiftStatusBadge(status: badge.status, label: badge.label)
                    }

                    HStack(spacing: 8) {
                        metricTile(
                            label: "Payable hours",
                            value: "\(item.payableHours) hrs",
                            accent: false
                        )
                        metricTile(
                            label: "Estimated pay",
                            value: formatCurrencyCents(cents: item.grossPayCents, currency: item.currency),
                            accent: true
                        )
                    }

                    Text(
                        "\(formatCompactIso(item.checkInAtIso)) → \(formatShiftClock(item.checkOutAtIso))"
                    )
                    .font(ShiftPulseTypography.tabularMono)
                    .foregroundStyle(palette.mutedInk)
                    .lineLimit(1)

                    if let note = item.resolutionNote, !note.isEmpty {
                        Text("Site Manager note: \(note)")
                            .font(ShiftPulseTypography.bodySmall)
                            .foregroundStyle(palette.mutedInk)
                    }
                }
                .padding(14)
                .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 16))
                .overlay(
                    RoundedRectangle(cornerRadius: 16)
                        .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                )
            }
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

    private func emptyStateCard(_ message: String) -> some View {
        Text(message)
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

    private func shiftBadgeStatus(_ status: String) -> SemanticStatus {
        switch status {
        case "IN_PROGRESS": return .checkedIn
        case "COMPLETED", "APPROVED", "LOCKED_FOR_PAYROLL": return .completed
        case "EXCEPTION_REVIEW", "DISPUTED": return .syncConflict
        case "NO_SHOW_RISK": return .late
        case "BACKFILL_IN_PROGRESS": return .backfillActive
        default: return .open
        }
    }

    private func shiftBadgeLabel(_ status: String) -> String {
        switch status {
        case "IN_PROGRESS": return "Checked In"
        case "ASSIGNED": return "Assigned"
        case "COMPLETED": return "Completed"
        case "APPROVED": return "Approved"
        case "LOCKED_FOR_PAYROLL": return "Payroll Ready"
        case "EXCEPTION_REVIEW": return "Needs Review"
        case "NO_SHOW_RISK": return "Late"
        case "BACKFILL_IN_PROGRESS": return "Finding Replacement"
        default: return "Open"
        }
    }

    private func timesheetBadge(for status: String) -> (status: SemanticStatus, label: String) {
        switch status {
        case "APPROVED": return (.checkedIn, "Approved")
        case "LOCKED_FOR_PAYROLL": return (.completed, "Payroll Locked")
        default: return (.offlinePending, "Pending Approval")
        }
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
    "\(formatCurrencyCents(cents: cents, currency: currency))/hr"
}

internal func formatCurrencyCents(cents: Int, currency: String) -> String {
    let dollars = Double(cents) / 100.0
    let symbol = currency.uppercased() == "USD" ? "$" : "\(currency) "
    return String(format: "%@%.2f", symbol, dollars)
}
