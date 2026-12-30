import SwiftUI

public struct BiometricUnlockView: View {
    @Environment(\.shiftPulsePalette) private var palette

    public let workerEmail: String?
    public let nextShift: CachedShift?
    public let biometricKind: BiometricKind
    public let gateState: BiometricGateState
    public let onUnlockBiometric: () -> Void
    public let onUsePasscode: () -> Void
    public let onUseCompanySignIn: () -> Void

    public init(
        workerEmail: String?,
        nextShift: CachedShift?,
        biometricKind: BiometricKind,
        gateState: BiometricGateState,
        onUnlockBiometric: @escaping () -> Void,
        onUsePasscode: @escaping () -> Void,
        onUseCompanySignIn: @escaping () -> Void
    ) {
        self.workerEmail = workerEmail
        self.nextShift = nextShift
        self.biometricKind = biometricKind
        self.gateState = gateState
        self.onUnlockBiometric = onUnlockBiometric
        self.onUsePasscode = onUsePasscode
        self.onUseCompanySignIn = onUseCompanySignIn
    }

    private var isFallbackRequired: Bool {
        if case .fallbackRequired = gateState { return true }
        return false
    }

    private var workerName: String {
        guard let email = workerEmail, let prefix = email.split(separator: "@").first else {
            return "Worker"
        }
        return prefix
            .replacingOccurrences(of: ".", with: " ")
            .split(separator: " ")
            .map { $0.capitalized }
            .joined(separator: " ")
    }

    private var statusBanner: String? {
        switch gateState {
        case let .locked(_, statusMessage):
            return statusMessage
        case let .fallbackRequired(_, reason):
            return reason
        case .unlocked:
            return nil
        }
    }

    public var body: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 24)

            VStack(spacing: 10) {
                ZStack {
                    Circle()
                        .fill(palette.primary.opacity(0.16))
                        .frame(width: 84, height: 84)
                        .overlay(Circle().strokeBorder(palette.primary, lineWidth: 2))

                    RoundedRectangle(cornerRadius: 14, style: .continuous)
                        .fill(Color(hex: 0x0B0F11))
                        .frame(width: 54, height: 54)
                        .overlay {
                            PhosphorIconView(.shieldCheck, filled: true, size: 28)
                                .foregroundStyle(palette.primary)
                        }
                }

                Text("Welcome back, \(workerName)")
                    .font(ShiftPulseTypography.headlineMedium)
                    .foregroundStyle(palette.foreground)
                    .multilineTextAlignment(.center)

                Text(
                    nextShift.map { "Next shift · \($0.workSiteName)" }
                        ?? "Confirm your identity to open your shifts"
                )
                .font(ShiftPulseTypography.bodyMedium)
                .foregroundStyle(palette.mutedInk)
                .multilineTextAlignment(.center)
            }

            Spacer(minLength: 24)

            VStack(spacing: 12) {
                if let shift = nextShift {
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(alignment: .center, spacing: 8) {
                            Text(shift.workSiteName)
                                .font(ShiftPulseTypography.titleMedium)
                                .foregroundStyle(palette.foreground)
                                .lineLimit(1)
                            Spacer(minLength: 8)
                            ShiftStatusBadge(status: .checkedIn, label: "Ready")
                        }
                        Text(
                            "\(formatShiftClock(shift.startsAtIso))–\(formatShiftClock(shift.endsAtIso)) · \(Int(shift.geofenceRadiusMeters))m site boundary"
                        )
                        .font(ShiftPulseTypography.tabularMono)
                        .foregroundStyle(palette.mutedInk)
                        .lineLimit(1)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(14)
                    .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
                    .overlay(
                        RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                            .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )
                }

                if let banner = statusBanner, !banner.isEmpty {
                    let conflict = palette.statusConflict
                    Text(banner)
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(conflict.foreground)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(12)
                        .background(conflict.background, in: RoundedRectangle(cornerRadius: 12))
                        .overlay(
                            RoundedRectangle(cornerRadius: 12)
                                .strokeBorder(conflict.border, lineWidth: ShiftPulseDimens.hairlineWidth)
                        )
                }
            }

            Spacer(minLength: 24)

            VStack(spacing: 10) {
                if !isFallbackRequired {
                    Button(action: onUnlockBiometric) {
                        Text(biometricKind.unlockButtonTitle)
                            .font(ShiftPulseTypography.labelLarge)
                            .foregroundStyle(palette.primaryForeground)
                            .frame(maxWidth: .infinity)
                            .frame(height: ShiftPulseDimens.primaryCtaHeight)
                            .background(palette.primary, in: Capsule())
                    }
                }

                if isFallbackRequired {
                    Button(action: onUsePasscode) {
                        Text("Use iPhone Passcode")
                            .font(ShiftPulseTypography.labelLarge)
                            .foregroundStyle(palette.primaryForeground)
                            .frame(maxWidth: .infinity)
                            .frame(height: ShiftPulseDimens.primaryCtaHeight)
                            .background(palette.primary, in: Capsule())
                    }
                } else {
                    Button(action: onUsePasscode) {
                        Text("Use iPhone Passcode")
                            .font(ShiftPulseTypography.labelLarge)
                            .foregroundStyle(palette.foreground)
                            .frame(maxWidth: .infinity)
                            .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                            .overlay(
                                Capsule()
                                    .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
                            )
                    }
                }

                Button(action: onUseCompanySignIn) {
                    Text("Use Company Sign-In")
                        .font(ShiftPulseTypography.labelLarge)
                        .foregroundStyle(palette.primaryText)
                        .frame(maxWidth: .infinity)
                        .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                }
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(palette.background.ignoresSafeArea())
    }
}
