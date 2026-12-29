import SwiftUI

public struct SignInView: View {
    @Environment(\.shiftPulsePalette) private var palette
    @State private var email: String = ""

    public let isBusy: Bool
    public let statusMessage: String?
    public let showOfflinePreviewButton: Bool
    public let onCompanySignIn: (String) -> Void
    public let onInitializeOfflinePreview: (String) -> Void

    public init(
        isBusy: Bool,
        statusMessage: String?,
        showOfflinePreviewButton: Bool,
        onCompanySignIn: @escaping (String) -> Void,
        onInitializeOfflinePreview: @escaping (String) -> Void
    ) {
        self.isBusy = isBusy
        self.statusMessage = statusMessage
        self.showOfflinePreviewButton = showOfflinePreviewButton
        self.onCompanySignIn = onCompanySignIn
        self.onInitializeOfflinePreview = onInitializeOfflinePreview
    }

    public var body: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 24)

            VStack(spacing: 12) {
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

                Text("ShiftPulse Worker")
                    .font(ShiftPulseTypography.headlineMedium)
                    .foregroundStyle(palette.foreground)

                Text("Sign in once to view your shifts and record verified check-ins, even without signal.")
                    .font(ShiftPulseTypography.bodyMedium)
                    .foregroundStyle(palette.mutedInk)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 12)

                ShiftStatusBadge(
                    status: .checkedIn,
                    label: "Tamper-proof check-in ready"
                )
            }

            Spacer(minLength: 24)

            VStack(alignment: .leading, spacing: 12) {
                Text("Work Email")
                    .font(ShiftPulseTypography.titleSmall)
                    .foregroundStyle(palette.foreground)

                TextField("name@company.com", text: $email)
                    .textInputAutocapitalization(.never)
                    .keyboardType(.emailAddress)
                    .autocorrectionDisabled()
                    .font(ShiftPulseTypography.bodyMedium)
                    .foregroundStyle(palette.foreground)
                    .padding(.horizontal, 14)
                    .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                    .background(palette.background, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.controlRadius))
                    .overlay(
                        RoundedRectangle(cornerRadius: ShiftPulseDimens.controlRadius)
                            .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
                    )

                if let statusMessage, !statusMessage.isEmpty {
                    Text(statusMessage)
                        .font(ShiftPulseTypography.bodySmall)
                        .foregroundStyle(palette.primaryText)
                }
            }
            .padding(16)
            .background(palette.surfacePrimary, in: RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius))
            .overlay(
                RoundedRectangle(cornerRadius: ShiftPulseDimens.cardRadius)
                    .strokeBorder(palette.borderHairline, lineWidth: ShiftPulseDimens.hairlineWidth)
            )

            Spacer(minLength: 24)

            VStack(spacing: 10) {
                Button {
                    onCompanySignIn(email)
                } label: {
                    Group {
                        if isBusy {
                            ProgressView()
                                .tint(palette.primaryForeground)
                        } else {
                            Text("Continue with Company Sign-In")
                                .font(ShiftPulseTypography.labelLarge)
                                .foregroundStyle(palette.primaryForeground)
                        }
                    }
                    .frame(maxWidth: .infinity)
                    .frame(height: ShiftPulseDimens.primaryCtaHeight)
                    .background(palette.primary, in: Capsule())
                }
                .disabled(isBusy)

                if showOfflinePreviewButton {
                    Button {
                        onInitializeOfflinePreview(email)
                    } label: {
                        Text("Preview Offline Worker Mode")
                            .font(ShiftPulseTypography.labelLarge)
                            .foregroundStyle(palette.foreground)
                            .frame(maxWidth: .infinity)
                            .frame(minHeight: ShiftPulseDimens.touchTargetMin)
                            .overlay(
                                Capsule()
                                    .strokeBorder(palette.borderStrong, lineWidth: ShiftPulseDimens.hairlineWidth)
                            )
                    }
                    .disabled(isBusy)
                }
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(palette.background.ignoresSafeArea())
    }
}
