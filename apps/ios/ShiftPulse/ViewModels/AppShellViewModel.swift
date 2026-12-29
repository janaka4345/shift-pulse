import Foundation
import Observation
import ShiftPulseContracts
import UIKit

public enum WorkerTab: String, CaseIterable, Identifiable, Sendable {
    case shifts = "My Shifts"
    case checkIn = "Check-In"
    case offline = "Saved Offline"
    case profile = "Profile"

    public var id: String { rawValue }
    public var label: String { rawValue }

    public var iconKind: PhosphorIconKind {
        switch self {
        case .shifts: return .calendarBlank
        case .checkIn: return .mapPin
        case .offline: return .cloudArrowUp
        case .profile: return .user
        }
    }
}

@Observable
@MainActor
public final class AppShellViewModel {
    public var isDarkOps: Bool = false
    public var isAuthenticated: Bool
    public var isBusy: Bool = false
    public var workerEmail: String?
    public var biometricKind: BiometricKind
    public var biometricGateState: BiometricGateState
    public var activeDeviceKey: DeviceKeyRecord?
    public var cachedShifts: [CachedShift] = []
    public var pendingEvents: [PendingAttendanceEvent] = []
    public var activeTab: WorkerTab = .shifts
    public var statusMessage: String?

    private let pkceConfig: WorkOsPkceConfig
    private let tokenStore: TokenStore
    private let authClient: WorkOsAuthServicing
    private let api: ShiftPulseApi
    private let deviceKeySigner: DeviceKeySigner
    private let enrollmentManager: DeviceEnrollmentManager
    private let biometricAuthenticator: BiometricAuthenticating
    private let localStore: ShiftPulseLocalStore
    private let biometricPolicy: BiometricUnlockPolicy
    private var pendingPkce: PkceChallenge?

    public init(
        pkceConfig: WorkOsPkceConfig,
        tokenStore: TokenStore,
        authClient: WorkOsAuthServicing,
        api: ShiftPulseApi,
        deviceKeySigner: DeviceKeySigner,
        enrollmentManager: DeviceEnrollmentManager,
        biometricAuthenticator: BiometricAuthenticating,
        localStore: ShiftPulseLocalStore,
        biometricPolicy: BiometricUnlockPolicy = BiometricUnlockPolicy()
    ) {
        self.pkceConfig = pkceConfig
        self.tokenStore = tokenStore
        self.authClient = authClient
        self.api = api
        self.deviceKeySigner = deviceKeySigner
        self.enrollmentManager = enrollmentManager
        self.biometricAuthenticator = biometricAuthenticator
        self.localStore = localStore
        self.biometricPolicy = biometricPolicy

        let existingTokens = tokenStore.readTokens()
        self.isAuthenticated = existingTokens != nil
        self.workerEmail = existingTokens?.userEmail
        let detectedBiometricKind = biometricAuthenticator.availableBiometricKind()
        self.biometricKind = detectedBiometricKind
        if detectedBiometricKind == .none {
            self.biometricGateState = biometricPolicy.onBiometricUnavailable(
                reason: "Biometrics are not set up on this iPhone. Use your Passcode or Company Sign-In."
            )
        } else {
            self.biometricGateState = biometricPolicy.state
        }

        reloadLocalCache()
    }

    public func reloadLocalCache() {
        cachedShifts = (try? localStore.listShifts()) ?? []
        activeDeviceKey = try? localStore.findAnyActiveDeviceKey()
        pendingEvents = (try? localStore.listPendingEvents()) ?? []
    }

    public func beginCompanySignIn(emailHint: String?) -> URL {
        let pkce = PkceGenerator.generate()
        pendingPkce = pkce
        statusMessage = nil
        return PkceGenerator.buildAuthorizationURL(
            config: pkceConfig,
            pkce: pkce,
            emailHint: emailHint
        )
    }

    public func handleAuthCallback(url: URL) async {
        guard let expected = pendingPkce else {
            statusMessage = "Please start sign-in from the app screen."
            return
        }
        let codeResult = PkceGenerator.parseCallbackURL(url, expectedState: expected.state)
        switch codeResult {
        case let .failure(error):
            statusMessage = error.localizedDescription
        case let .success(code):
            await completeSignIn(code: code, codeVerifier: expected.codeVerifier)
        }
    }

    private func completeSignIn(code: String, codeVerifier: String) async {
        isBusy = true
        statusMessage = nil
        defer { isBusy = false }

        var savedTokens = false
        do {
            let tokens = try await authClient.exchangeAuthorizationCode(
                code: code,
                codeVerifier: codeVerifier
            )
            tokenStore.saveTokens(tokens)
            savedTokens = true
            let principal = try await api.getCurrentPrincipal()
            _ = try await enrollmentManager.ensureDeviceEnrolled(
                userId: principal.userId,
                orgId: principal.orgId,
                deviceIdentifier: currentDeviceIdentifier()
            )
            pendingPkce = nil
            biometricGateState = biometricPolicy.onCompanySignInFallbackSucceeded()
            isAuthenticated = true
            workerEmail = principal.email ?? tokens.userEmail
            reloadLocalCache()
            statusMessage = "Signed in and device verified."
        } catch {
            if savedTokens {
                tokenStore.clearTokens()
            }
            statusMessage = plainLanguageErrorMessage(for: error)
        }
    }

    #if DEBUG
    /// Initializes local SwiftData cache and Secure Enclave / fallback key for offline preview in DEBUG builds.
    public func initializeOfflinePreviewSession(emailInput: String) {
        let trimmed = emailInput.trimmingCharacters(in: .whitespacesAndNewlines)
        let email = trimmed.isEmpty ? "mateo.silva@northgate.example" : trimmed
        isBusy = true
        statusMessage = nil
        defer { isBusy = false }

        do {
            let publicKeyPem = (try? deviceKeySigner.getOrCreatePublicKeyPem(
                tag: DeviceEnrollmentManager.defaultKeyTag
            )) ?? "-----BEGIN PUBLIC KEY-----\nOFFLINE_PREVIEW_KEY\n-----END PUBLIC KEY-----\n"

            tokenStore.saveTokens(
                AuthTokens(
                    accessToken: "local-verification-session",
                    refreshToken: "local-verification-refresh",
                    expiresAtEpochSeconds: Int64(Date().timeIntervalSince1970) + 3600,
                    userEmail: email
                )
            )

            let nowIso = ISO8601DateFormatter().string(from: Date())
            try localStore.upsertDeviceKey(
                DeviceKeyRecord(
                    deviceId: "01960000-0000-7000-8000-000000000099",
                    orgId: "01960000-0000-7000-8000-000000000001",
                    userId: "01960000-0000-7000-8000-000000000010",
                    deviceIdentifier: currentDeviceIdentifier(),
                    keyTag: DeviceEnrollmentManager.defaultKeyTag,
                    publicKeyPem: publicKeyPem,
                    storageMode: deviceKeySigner.storageMode.rawValue,
                    isActive: true,
                    enrolledAtIso: nowIso
                )
            )

            let nowMs = Int64(Date().timeIntervalSince1970 * 1000)
            try localStore.upsertShifts([
                CachedShift(
                    shiftId: "01960000-0000-7000-8000-000000000101",
                    orgId: "01960000-0000-7000-8000-000000000001",
                    clientTenantId: "01960000-0000-7000-8000-000000000020",
                    workSiteId: "01960000-0000-7000-8000-000000000030",
                    workSiteName: "Northgate Dock A",
                    geofenceLat: 37.7749,
                    geofenceLng: -122.4194,
                    geofenceRadiusMeters: 100.0,
                    assignedWorkerId: "01960000-0000-7000-8000-000000000010",
                    roleRequired: "Warehouse Associate",
                    startsAtIso: "2026-12-29T08:00:00Z",
                    endsAtIso: "2026-12-29T16:00:00Z",
                    payRateCents: 2450,
                    currency: "USD",
                    status: "ASSIGNED",
                    version: 1,
                    cachedAtEpochMs: nowMs
                ),
                CachedShift(
                    shiftId: "01960000-0000-7000-8000-000000000102",
                    orgId: "01960000-0000-7000-8000-000000000001",
                    clientTenantId: "01960000-0000-7000-8000-000000000020",
                    workSiteId: "01960000-0000-7000-8000-000000000031",
                    workSiteName: "Metro Depot B2",
                    geofenceLat: 37.7810,
                    geofenceLng: -122.4110,
                    geofenceRadiusMeters: 120.0,
                    assignedWorkerId: "01960000-0000-7000-8000-000000000010",
                    roleRequired: "Inventory Specialist",
                    startsAtIso: "2026-12-30T08:00:00Z",
                    endsAtIso: "2026-12-30T16:00:00Z",
                    payRateCents: 2600,
                    currency: "USD",
                    status: "PUBLISHED",
                    version: 1,
                    cachedAtEpochMs: nowMs
                ),
            ])

            biometricKind = biometricAuthenticator.availableBiometricKind()
            biometricGateState = biometricPolicy.lock()
            isAuthenticated = true
            workerEmail = email
            reloadLocalCache()
            statusMessage = "Phone ready for offline shifts and verified check-ins."
        } catch {
            statusMessage = "Unable to prepare offline storage right now."
        }
    }
    #endif

    public func unlockWithBiometrics() async {
        biometricKind = biometricAuthenticator.availableBiometricKind()
        let outcome = await biometricAuthenticator.authenticateBiometric(
            reason: "Unlock ShiftPulse to view your shifts and confirm check-ins."
        )
        switch outcome {
        case .succeeded:
            biometricGateState = biometricPolicy.onBiometricSucceeded()
            statusMessage = nil
        case .failedAttempt:
            biometricGateState = biometricPolicy.onBiometricFailed(biometricKind: biometricKind)
        case .cancelled:
            break
        case let .fallbackRequested(reason):
            biometricGateState = biometricPolicy.onBiometricUnavailable(reason: reason)
        }
    }

    public func unlockWithDevicePasscode() async {
        let result = await biometricAuthenticator.authenticateDevicePasscode(
            reason: "Enter your iPhone Passcode to unlock ShiftPulse."
        )
        switch result {
        case .success:
            biometricGateState = biometricPolicy.onPasscodeFallbackSucceeded()
            statusMessage = nil
        case .failure:
            biometricGateState = biometricPolicy.onBiometricUnavailable(
                reason: "Passcode could not be verified. Try again or use Company Sign-In."
            )
        }
    }

    public func handleExpiredRefreshToken() {
        try? localStore.markPendingAsAuthRequired()
        reloadLocalCache()
        tokenStore.clearTokens()
        biometricGateState = biometricPolicy.lock()
        isAuthenticated = false
        statusMessage = "Your sign-in session expired. Saved offline check-ins are kept safe until you sign in again."
    }

    public func lockApp() {
        biometricKind = biometricAuthenticator.availableBiometricKind()
        if biometricKind == .none {
            biometricGateState = biometricPolicy.onBiometricUnavailable(
                reason: "Biometrics are not set up on this iPhone. Use your Passcode or Company Sign-In."
            )
        } else {
            biometricGateState = biometricPolicy.lock()
        }
    }

    public func signOut() {
        tokenStore.clearTokens()
        biometricGateState = biometricPolicy.lock()
        isAuthenticated = false
        workerEmail = nil
        statusMessage = "Signed out. Offline records remain safely saved on this phone."
    }

    public func toggleDarkOps() {
        isDarkOps.toggle()
    }

    private func currentDeviceIdentifier() -> String {
        let model = UIDevice.current.model.lowercased().replacingOccurrences(of: " ", with: "-")
        if let vendorId = UIDevice.current.identifierForVendor?.uuidString.lowercased() {
            return "ios-\(model)-\(vendorId)"
        }
        return "ios-\(model)"
    }

    private func plainLanguageErrorMessage(for error: Error) -> String {
        if let authError = error as? WorkOsAuthError {
            return authError.localizedDescription
        }
        if let signerError = error as? DeviceKeySignerError {
            return signerError.localizedDescription
        }
        if let apiError = error as? ShiftPulseApiError {
            return apiError.localizedDescription
        }
        return "Unable to complete sign-in right now. Please try again."
    }
}
