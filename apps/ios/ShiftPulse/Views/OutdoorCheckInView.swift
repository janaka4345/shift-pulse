import ShiftPulseContracts
import SwiftUI

public struct OutdoorCheckInView: View {
    @Environment(\.shiftPulsePalette) private var palette
    public let shift: CachedShift?
    public let isCheckOut: Bool
    public let biometricKind: BiometricKind
    public let deviceKey: DeviceKeyRecord?
    public let location: DeviceLocationSnapshot?
    public let hasLocationPermission: Bool
    public let isBusy: Bool
    public let statusMessage: String?
    public let onRequestLocationPermission: () -> Void
    public let onSlideConfirmed: (_ shiftId: String, _ eventType: AttendanceEventType, _ exceptionNote: String?) -> Void

    @State private var exceptionNote: String = ""
    @FocusState private var isNoteFocused: Bool

    public init(
        shift: CachedShift?,
        isCheckOut: Bool = false,
        biometricKind: BiometricKind = .faceID,
        deviceKey: DeviceKeyRecord?,
        location: DeviceLocationSnapshot?,
        hasLocationPermission: Bool,
        isBusy: Bool,
        statusMessage: String?,
        onRequestLocationPermission: @escaping () -> Void,
        onSlideConfirmed: @escaping (_ shiftId: String, _ eventType: AttendanceEventType, _ exceptionNote: String?) -> Void
    ) {
        self.shift = shift
        self.isCheckOut = isCheckOut
        self.biometricKind = biometricKind
        self.deviceKey = deviceKey
        self.location = location
        self.hasLocationPermission = hasLocationPermission
        self.isBusy = isBusy
        self.statusMessage = statusMessage
        self.onRequestLocationPermission = onRequestLocationPermission
        self.onSlideConfirmed = onSlideConfirmed
    }

    public var body: some View {
        let assessment: GeofenceAssessment? = shift.map { currentShift in
            GeofenceMath.evaluateGeofence(
                siteLat: currentShift.geofenceLat,
                siteLng: currentShift.geofenceLng,
                radiusMeters: currentShift.geofenceRadiusMeters,
                workerLat: location?.lat,
                workerLng: location?.lng,
                accuracyMeters: location?.accuracyMeters
            )
        }
        let eventType: AttendanceEventType = isCheckOut ? .checkOut : .checkIn

        VStack(spacing: 0) {
            ScrollViewReader { scrollProxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        headerRow(isCheckOut: isCheckOut)

                        if let shift {
                            geofenceRadarCard(shift: shift, assessment: assessment)

                            if !hasLocationPermission {
                                locationRationaleCard
                            }

                            if assessment?.needsExceptionNotePrompt == true {
                                exceptionNoteCard
                                    .id("exceptionNoteCard")
                            }

                            if let statusMessage, !statusMessage.isEmpty {
                                Text(statusMessage)
                                    .font(ShiftPulseTypography.bodySmall)
                                    .foregroundStyle(palette.primaryText)
                                    .padding(.horizontal, 4)
                            }
                        } else {
                            Text(
                                "No assigned shift is saved on this phone yet. Open My Shifts to claim or refresh your shifts."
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
                                    .strokeBorder(
                                        palette.borderHairline,
                                        lineWidth: ShiftPulseDimens.hairlineWidth
                                    )
                            )
                        }
                    }
                    .padding(16)
                }
                .scrollDismissesKeyboard(.interactively)
                .onChange(of: isNoteFocused) { _, focused in
                    if focused {
                        withAnimation(.easeOut(duration: 0.2)) {
                            scrollProxy.scrollTo("exceptionNoteCard", anchor: .bottom)
                        }
                    }
                }
            }

            if let shift, !isNoteFocused {
                let authLabel = biometricKind == .none ? "iPhone Passcode" : biometricKind.displayName
                VStack(alignment: .leading, spacing: 6) {
                    Text("Saved on phone first · \(authLabel) confirmation required")
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.mutedInk)

                    SlideToConfirmControl(
                        label: isCheckOut ? "Slide to Check Out" : "Slide to Check In",
                        enabled: deviceKey != nil && !isBusy
                    ) {
                        isNoteFocused = false
                        let trimmed = exceptionNote.trimmingCharacters(in: .whitespacesAndNewlines)
                        onSlideConfirmed(shift.shiftId, eventType, trimmed.isEmpty ? nil : trimmed)
                    }
                }
                .padding(.horizontal, 16)
                .padding(.top, 8)
                .padding(.bottom, 14)
                .background(palette.background)
            }
        }
        .toolbar {
            ToolbarItemGroup(placement: .keyboard) {
                Spacer()
                Button("Done") {
                    isNoteFocused = false
                }
                .font(ShiftPulseTypography.labelMedium)
            }
        }
        .onChange(of: shift?.shiftId) { _, _ in
            isNoteFocused = false
            exceptionNote = ""
        }
    }

    private func headerRow(isCheckOut: Bool) -> some View {
        HStack(alignment: .center, spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                Text(isCheckOut ? "Site Check-Out" : "Site Check-In")
                    .font(ShiftPulseTypography.headlineMedium)
                    .foregroundStyle(palette.foreground)
                    .lineLimit(1)
                Text(shift?.workSiteName ?? "Select an assigned shift")
                    .font(ShiftPulseTypography.bodySmall)
                    .foregroundStyle(palette.mutedInk)
                    .lineLimit(1)
            }
            Spacer(minLength: 8)
            ShiftStatusBadge(
                status: deviceKey != nil ? .checkedIn : .offlinePending,
                label: deviceKey != nil ? "Verified check-in" : "Sign-in needed"
            )
        }
    }

    private func geofenceRadarCard(
        shift: CachedShift,
        assessment: GeofenceAssessment?
    ) -> some View {
        let daylight = ShiftPulsePalette.daylight
        let pillText: String
        switch assessment?.status {
        case .withinBoundary:
            let meters = Int((assessment?.distanceMeters ?? 0).rounded())
            pillText = "● Within site boundary · \(meters)m"
        case .outsideBoundary:
            let meters = Int((assessment?.distanceMeters ?? 0).rounded())
            pillText = "▲ Outside boundary · \(meters)m away"
        case .poorAccuracy:
            let acc = Int((assessment?.accuracyMeters ?? 0).rounded())
            pillText = "▲ Low GPS accuracy (±\(acc)m)"
        case .gpsUnavailable, .none:
            pillText = "◷ Location unavailable · Offline allowed"
        }

        return ZStack {
            GeofenceRadarCanvas(
                radiusMeters: shift.geofenceRadiusMeters,
                distanceMeters: assessment?.distanceMeters,
                withinBoundary: assessment?.status == .withinBoundary
            )

            VStack {
                // High-contrast solid dark pill for outdoor sunlight readability
                Text(pillText)
                    .font(ShiftPulseTypography.tabularMonoSemiBold)
                    .foregroundStyle(Color.white)
                    .lineLimit(2)
                    .minimumScaleFactor(0.8)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .background(daylight.foreground, in: Capsule())
                    .padding(.top, 12)
                    .padding(.horizontal, 10)

                Spacer()

                HStack {
                    Text("Boundary: \(Int(shift.geofenceRadiusMeters))m radius")
                        .font(ShiftPulseTypography.tabularMono)
                        .foregroundStyle(daylight.foreground)
                    Spacer()
                    Text(
                        location?.accuracyMeters.map { "GPS ±\(Int($0.rounded()))m" }
                            ?? "GPS waiting"
                    )
                    .font(ShiftPulseTypography.tabularMono)
                    .foregroundStyle(daylight.mutedInk)
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 8)
                .background(Color.white.opacity(0.92))
            }
        }
        .frame(height: 210)
        .background(daylight.background)
        .clipShape(RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
        .overlay(
            RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
        )
    }

    private var locationRationaleCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Location helps verify your arrival")
                .font(ShiftPulseTypography.titleSmall)
                .foregroundStyle(palette.foreground)
            Text(
                "ShiftPulse checks your distance to the work site boundary only when you check in or out. You can still record your check-in without location."
            )
            .font(ShiftPulseTypography.bodySmall)
            .foregroundStyle(palette.mutedInk)

            Button(action: onRequestLocationPermission) {
                Text("Allow Location Access")
                    .font(ShiftPulseTypography.labelLarge)
                    .foregroundStyle(palette.foreground)
                    .frame(maxWidth: .infinity)
                    .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                    .overlay(
                        Capsule()
                            .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
            }
            .buttonStyle(.plain)
        }
        .padding(14)
        .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 14))
        .overlay(
            RoundedRectangle(cornerRadius: 14)
                .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
        )
    }

    private var exceptionNoteCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Optional note for your Site Manager")
                .font(ShiftPulseTypography.titleSmall)
                .foregroundStyle(palette.foreground)
            Text(
                "You can still check in now. Adding a quick note helps your Site Manager approve your hours faster."
            )
            .font(ShiftPulseTypography.bodySmall)
            .foregroundStyle(palette.mutedInk)

            TextField(
                "Example: Inside basement stockroom, weak GPS",
                text: $exceptionNote,
                axis: .vertical
            )
            .focused($isNoteFocused)
            .lineLimit(2 ... 3)
            .font(ShiftPulseTypography.bodyMedium)
            .foregroundStyle(palette.foreground)
            .padding(12)
            .background(palette.cardInset, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.controlRadius))
            .overlay(
                RoundedRectangle(cornerRadius: ShiftPulseDimens.controlRadius)
                    .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
            )
        }
        .padding(14)
        .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: 14))
        .overlay(
            RoundedRectangle(cornerRadius: 14)
                .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
        )
    }
}

private struct GeofenceRadarCanvas: View {
    let radiusMeters: Double
    let distanceMeters: Double?
    let withinBoundary: Bool

    var body: some View {
        let daylight = ShiftPulsePalette.daylight
        Canvas { context, size in
            let center = CGPoint(x: size.width / 2.0, y: size.height / 2.0 + 6.0)
            let maxRadius = max(36.0, min(size.width, size.height) * 0.34)

            // Subtle outdoor map grid
            let step: CGFloat = 32
            var gridPath = Path()
            var x = step
            while x < size.width {
                gridPath.move(to: CGPoint(x: x, y: 0))
                gridPath.addLine(to: CGPoint(x: x, y: size.height))
                x += step
            }
            var y = step
            while y < size.height {
                gridPath.move(to: CGPoint(x: 0, y: y))
                gridPath.addLine(to: CGPoint(x: size.width, y: y))
                y += step
            }
            context.stroke(gridPath, with: .color(daylight.borderHairline), lineWidth: 1)

            // Geofence boundary circle
            let geofenceRect = CGRect(
                x: center.x - maxRadius,
                y: center.y - maxRadius,
                width: maxRadius * 2,
                height: maxRadius * 2
            )
            let circlePath = Path(ellipseIn: geofenceRect)
            context.fill(circlePath, with: .color(daylight.primary.opacity(0.22)))
            context.stroke(circlePath, with: .color(daylight.primaryText), lineWidth: 2.5)

            // Site center pin
            let pinRect = CGRect(x: center.x - 6, y: center.y - 6, width: 12, height: 12)
            context.fill(Path(ellipseIn: pinRect), with: .color(daylight.foreground))

            // Worker relative position indicator
            if let distanceMeters, radiusMeters > 0 {
                let ratio = CGFloat(min(max(distanceMeters / radiusMeters, 0.0), 1.45))
                let workerPoint = CGPoint(
                    x: center.x + maxRadius * ratio * 0.85,
                    y: center.y - maxRadius * ratio * 0.25
                )
                let outerRect = CGRect(x: workerPoint.x - 9, y: workerPoint.y - 9, width: 18, height: 18)
                let innerRect = CGRect(x: workerPoint.x - 4, y: workerPoint.y - 4, width: 8, height: 8)
                let dotColor = withinBoundary ? daylight.statusCheckedIn.foreground : daylight.destructive
                context.fill(Path(ellipseIn: outerRect), with: .color(dotColor))
                context.fill(Path(ellipseIn: innerRect), with: .color(.white))
            }
        }
    }
}
