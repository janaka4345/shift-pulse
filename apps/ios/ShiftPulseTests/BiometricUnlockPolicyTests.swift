import ShiftPulse
import Testing

@Suite
struct BiometricUnlockPolicyTests {

    @Test("Falls back cleanly to iPhone Passcode after two failed Face ID attempts")
    func twoStrikeFallbackToPasscode() {
        let policy = BiometricUnlockPolicy()
        #expect(policy.state == .locked(failedAttempts: 0, statusMessage: nil))

        let firstFailure = policy.onBiometricFailed(biometricKind: .faceID)
        if case let .locked(failedAttempts, statusMessage) = firstFailure {
            #expect(failedAttempts == 1)
            #expect(statusMessage?.contains("Face ID") == true)
        } else {
            Issue.record("Expected .locked after 1 failed attempt, got \(firstFailure)")
        }

        let secondFailure = policy.onBiometricFailed(biometricKind: .faceID)
        if case let .fallbackRequired(failedAttempts, reason) = secondFailure {
            #expect(failedAttempts == 2)
            #expect(reason.contains("Face ID"))
        } else {
            Issue.record("Expected .fallbackRequired after 2 failed attempts, got \(secondFailure)")
        }

        let unlocked = policy.onPasscodeFallbackSucceeded()
        #expect(unlocked == .unlocked(method: .devicePasscode))
    }

    @Test("Dynamically formats Face ID and Touch ID unlock labels")
    func dynamicBiometricLabels() {
        #expect(BiometricKind.faceID.unlockButtonTitle == "Unlock with Face ID")
        #expect(BiometricKind.touchID.unlockButtonTitle == "Unlock with Touch ID")
        #expect(BiometricKind.none.unlockButtonTitle == "Unlock with Biometrics")
    }

    @Test("Biometric success unlocks immediately and lock resets failure counter")
    func successUnlocksAndLockResets() {
        let policy = BiometricUnlockPolicy()
        _ = policy.onBiometricFailed(biometricKind: .touchID)

        let unlocked = policy.onBiometricSucceeded()
        #expect(unlocked == .unlocked(method: .biometric))

        let relocked = policy.lock()
        #expect(relocked == .locked(failedAttempts: 0, statusMessage: nil))
    }

    @Test("Company Sign-In fallback unlocks cleanly when biometrics are unavailable")
    func companySignInFallback() {
        let policy = BiometricUnlockPolicy()
        let fallback = policy.onBiometricUnavailable(reason: "Biometrics are not set up on this iPhone.")
        if case .fallbackRequired = fallback {
            // expected
        } else {
            Issue.record("Expected .fallbackRequired, got \(fallback)")
        }

        let unlocked = policy.onCompanySignInFallbackSucceeded()
        #expect(unlocked == .unlocked(method: .companySignIn))
    }
}
