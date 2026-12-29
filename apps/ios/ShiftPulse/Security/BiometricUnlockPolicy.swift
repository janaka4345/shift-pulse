import Foundation
import LocalAuthentication

public enum BiometricKind: Equatable, Sendable {
    case faceID
    case touchID
    case opticID
    case none

    public var displayName: String {
        switch self {
        case .faceID:
            return "Face ID"
        case .touchID:
            return "Touch ID"
        case .opticID:
            return "Optic ID"
        case .none:
            return "Biometrics"
        }
    }

    public var unlockButtonTitle: String {
        "Unlock with \(displayName)"
    }
}

public enum UnlockMethod: Equatable, Sendable {
    case biometric
    case devicePasscode
    case companySignIn
}

public enum BiometricGateState: Equatable, Sendable {
    case locked(failedAttempts: Int = 0, statusMessage: String? = nil)
    case fallbackRequired(failedAttempts: Int, reason: String)
    case unlocked(method: UnlockMethod)
}

/// Pure state machine governing Face ID / Touch ID unlock and automatic fallback
/// to device passcode or Company Sign-In after two failed biometric attempts.
public final class BiometricUnlockPolicy {
    public static let defaultMaxFailedAttempts = 2

    private let maxFailedAttempts: Int
    public private(set) var state: BiometricGateState = .locked()

    public init(maxFailedAttempts: Int = BiometricUnlockPolicy.defaultMaxFailedAttempts) {
        self.maxFailedAttempts = maxFailedAttempts
    }

    @discardableResult
    public func onBiometricSucceeded() -> BiometricGateState {
        state = .unlocked(method: .biometric)
        return state
    }

    @discardableResult
    public func onBiometricFailed(biometricKind: BiometricKind = .faceID) -> BiometricGateState {
        let nextFailures: Int
        switch state {
        case let .locked(failedAttempts, _):
            nextFailures = failedAttempts + 1
        case let .fallbackRequired(failedAttempts, _):
            nextFailures = failedAttempts + 1
        case .unlocked:
            nextFailures = 1
        }

        if nextFailures >= maxFailedAttempts {
            state = .fallbackRequired(
                failedAttempts: nextFailures,
                reason: "\(biometricKind.displayName) did not match twice. Use your iPhone Passcode or Company Sign-In."
            )
        } else {
            state = .locked(
                failedAttempts: nextFailures,
                statusMessage: "\(biometricKind.displayName) did not match. Try again or use your iPhone Passcode."
            )
        }
        return state
    }

    @discardableResult
    public func onBiometricUnavailable(reason: String) -> BiometricGateState {
        let existingFailures: Int
        if case let .locked(failedAttempts, _) = state {
            existingFailures = failedAttempts
        } else {
            existingFailures = 0
        }
        state = .fallbackRequired(failedAttempts: existingFailures, reason: reason)
        return state
    }

    @discardableResult
    public func onPasscodeFallbackSucceeded() -> BiometricGateState {
        state = .unlocked(method: .devicePasscode)
        return state
    }

    @discardableResult
    public func onCompanySignInFallbackSucceeded() -> BiometricGateState {
        state = .unlocked(method: .companySignIn)
        return state
    }

    @discardableResult
    public func lock() -> BiometricGateState {
        state = .locked(failedAttempts: 0, statusMessage: nil)
        return state
    }
}

public enum BiometricAuthOutcome: Equatable, Sendable {
    case succeeded
    case failedAttempt
    case cancelled
    case fallbackRequested(String)
}

public protocol BiometricAuthenticating {
    func availableBiometricKind() -> BiometricKind
    func authenticateBiometric(reason: String) async -> BiometricAuthOutcome
    func authenticateDevicePasscode(reason: String) async -> Result<Void, Error>
}

/// Native `LocalAuthentication` (`LAContext`) bridge that dynamically surfaces Face ID / Touch ID
/// and supports clean passcode fallback.
public final class LocalAuthenticationAuthenticator: BiometricAuthenticating {
    public init() {}

    public func availableBiometricKind() -> BiometricKind {
        let context = LAContext()
        var error: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &error) else {
            return .none
        }
        switch context.biometryType {
        case .faceID:
            return .faceID
        case .touchID:
            return .touchID
        case .opticID:
            return .opticID
        case .none:
            return .none
        @unknown default:
            return .none
        }
    }

    public func authenticateBiometric(reason: String) async -> BiometricAuthOutcome {
        let context = LAContext()
        context.localizedFallbackTitle = "Use Passcode"
        var canError: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &canError) else {
            return .fallbackRequested("Biometrics are not set up on this iPhone. Use your Passcode or Company Sign-In.")
        }

        do {
            let success = try await context.evaluatePolicy(
                .deviceOwnerAuthenticationWithBiometrics,
                localizedReason: reason
            )
            return success ? .succeeded : .failedAttempt
        } catch let laError as LAError {
            switch laError.code {
            case .authenticationFailed:
                return .failedAttempt
            case .biometryLockout, .biometryNotAvailable, .biometryNotEnrolled:
                return .fallbackRequested("Biometrics are unavailable right now. Use your iPhone Passcode or Company Sign-In.")
            case .userFallback:
                return .fallbackRequested("Use your iPhone Passcode or Company Sign-In to continue.")
            case .userCancel, .systemCancel, .appCancel:
                return .cancelled
            default:
                return .fallbackRequested("Biometrics could not be verified. Use your iPhone Passcode or Company Sign-In.")
            }
        } catch {
            return .fallbackRequested("Biometrics could not be verified. Use your iPhone Passcode or Company Sign-In.")
        }
    }

    public func authenticateDevicePasscode(reason: String) async -> Result<Void, Error> {
        let context = LAContext()
        do {
            let success = try await context.evaluatePolicy(
                .deviceOwnerAuthentication,
                localizedReason: reason
            )
            if success {
                return .success(())
            }
            return .failure(LAError(.authenticationFailed))
        } catch {
            return .failure(error)
        }
    }
}
