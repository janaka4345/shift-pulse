import SwiftUI

public struct RootContentView: View {
    @Bindable public var viewModel: AppShellViewModel
    @State private var webAuthPresenter = WebAuthSessionPresenter()

    public init(viewModel: AppShellViewModel) {
        self.viewModel = viewModel
    }

    public var body: some View {
        let palette: ShiftPulsePalette = viewModel.isDarkOps ? .darkOps : .daylight

        Group {
            if !viewModel.isAuthenticated {
                SignInView(
                    isBusy: viewModel.isBusy,
                    statusMessage: viewModel.statusMessage,
                    showOfflinePreviewButton: isDebugBuild,
                    onCompanySignIn: { email in
                        launchCompanySignIn(emailHint: email)
                    },
                    onInitializeOfflinePreview: { email in
                        #if DEBUG
                        viewModel.initializeOfflinePreviewSession(emailInput: email)
                        #endif
                    }
                )
            } else if case .unlocked = viewModel.biometricGateState {
                WorkerShellView(
                    viewModel: viewModel,
                    onSignInToResumeSync: {
                        launchCompanySignIn(emailHint: viewModel.workerEmail)
                    }
                )
            } else {
                BiometricUnlockView(
                    workerEmail: viewModel.workerEmail,
                    nextShift: viewModel.cachedShifts.first,
                    biometricKind: viewModel.biometricKind,
                    gateState: viewModel.biometricGateState,
                    onUnlockBiometric: {
                        Task { await viewModel.unlockWithBiometrics() }
                    },
                    onUsePasscode: {
                        Task { await viewModel.unlockWithDevicePasscode() }
                    },
                    onUseCompanySignIn: {
                        launchCompanySignIn(emailHint: viewModel.workerEmail)
                    }
                )
            }
        }
        .environment(\.shiftPulsePalette, palette)
        .preferredColorScheme(viewModel.isDarkOps ? .dark : .light)
        .onOpenURL { url in
            Task { await viewModel.handleAuthCallback(url: url) }
        }
    }

    private var isDebugBuild: Bool {
        #if DEBUG
        return true
        #else
        return false
        #endif
    }

    private func launchCompanySignIn(emailHint: String?) {
        let authURL = viewModel.beginCompanySignIn(emailHint: emailHint)
        webAuthPresenter.start(url: authURL, callbackURLScheme: "shiftpulse") { result in
            Task { @MainActor in
                switch result {
                case let .success(callbackURL):
                    await viewModel.handleAuthCallback(url: callbackURL)
                case .failure:
                    viewModel.statusMessage = "Sign-in was cancelled. You can try again anytime."
                }
            }
        }
    }
}
