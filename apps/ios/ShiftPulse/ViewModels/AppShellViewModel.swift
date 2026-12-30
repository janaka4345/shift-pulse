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

public enum ShiftsSubTab: String, CaseIterable, Identifiable, Sendable {
    case assigned = "Assigned"
    case open = "Open Shifts"
    case timesheets = "Timesheets"

    public var id: String { rawValue }
    public var label: String { rawValue }
}

@Observable
@MainActor
public final class AppShellViewModel {
    public var isDarkOps: Bool = false
    public var isAuthenticated: Bool
    public var isBusy: Bool = false
    public var isSyncingOutbox: Bool = false
    public var workerEmail: String?
    public var biometricKind: BiometricKind
    public var biometricGateState: BiometricGateState
    public var activeDeviceKey: DeviceKeyRecord?
    public var cachedShifts: [CachedShift] = []
    public var cachedTimesheets: [CachedTimesheet] = []
    public var pendingEvents: [PendingAttendanceEvent] = []
    public var activeTab: WorkerTab = .shifts
    public var shiftsSubTab: ShiftsSubTab = .assigned
    public var selectedShiftId: String?
    public var currentLocation: DeviceLocationSnapshot?
    public var hasLocationPermission: Bool = false
    public var statusMessage: String?

    public var assignedShifts: [CachedShift] {
        cachedShifts.filter { $0.status != "PUBLISHED" }
    }

    public var openShifts: [CachedShift] {
        cachedShifts.filter { $0.status == "PUBLISHED" }
    }

    public var activeCheckInShift: CachedShift? {
        if let selectedShiftId, let match = cachedShifts.first(where: { $0.shiftId == selectedShiftId }) {
            return match
        }
        return assignedShifts.first(where: { $0.status == "IN_PROGRESS" })
            ?? assignedShifts.first(where: { $0.status == "ASSIGNED" })
            ?? assignedShifts.first
    }

    public var syncBanner: SyncBannerSummary {
        SyncBannerPolicy.compute(events: pendingEvents, isSyncingNow: isSyncingOutbox)
    }

    /// True if the shift is already `IN_PROGRESS` on the server OR has an unsynced local `CHECK_IN`
    /// without a subsequent local `CHECK_OUT`, enabling fully offline check-out.
    public func isShiftCheckedIn(_ shift: CachedShift?) -> Bool {
        guard let shift else { return false }
        if shift.status == "IN_PROGRESS" {
            return true
        }
        let shiftEvents = pendingEvents
            .filter { $0.shiftId == shift.shiftId && $0.outboxState != .conflictFlagged }
            .sorted { $0.createdAtEpochMs < $1.createdAtEpochMs }
        return shiftEvents.last?.eventType == AttendanceEventType.checkIn.rawValue
    }

    private let pkceConfig: WorkOsPkceConfig
    private let tokenStore: TokenStore
    private let authClient: WorkOsAuthServicing
    private let api: ShiftPulseApi
    private let deviceKeySigner: DeviceKeySigner
    private let enrollmentManager: DeviceEnrollmentManager
    private let biometricAuthenticator: BiometricAuthenticating
    private let localStore: ShiftPulseLocalStore
    private let biometricPolicy: BiometricUnlockPolicy
    private let workerRepository: WorkerRepository
    public let outboxManager: AttendanceOutboxManager
    private let locationProvider: LocationProviding?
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
        biometricPolicy: BiometricUnlockPolicy = BiometricUnlockPolicy(),
        workerRepository: WorkerRepository? = nil,
        outboxManager: AttendanceOutboxManager? = nil,
        syncScheduler: OutboxSyncScheduling = NoOpOutboxSyncScheduler(),
        locationProvider: LocationProviding? = nil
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
        self.workerRepository = workerRepository ?? WorkerRepository(api: api, localStore: localStore)
        self.outboxManager = outboxManager ?? AttendanceOutboxManager(
            api: api,
            authClient: authClient,
            tokenStore: tokenStore,
            deviceKeySigner: deviceKeySigner,
            localStore: localStore,
            scheduler: syncScheduler
        )
        self.locationProvider = locationProvider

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

        if let locationProvider {
            self.hasLocationPermission = locationProvider.hasLocationPermission
            self.currentLocation = locationProvider.currentLocation
            locationProvider.onUpdate = { [weak self] granted, snapshot in
                self?.hasLocationPermission = granted
                self?.currentLocation = snapshot
            }
        }

        reloadLocalCache()
        #if DEBUG
        ensurePreviewFixturesForUpgradedSessionIfNeeded(existingTokens: existingTokens)
        #endif
    }

    public func reloadLocalCache() {
        cachedShifts = (try? localStore.listShifts()) ?? []
        cachedTimesheets = (try? localStore.listTimesheets()) ?? []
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
            try? outboxManager.resumeAfterReauth()
            _ = await outboxManager.flushOutbox(isOnlineSubmission: false)
            _ = await workerRepository.refreshShiftsAndWorkSites()
            _ = await workerRepository.refreshTimesheets()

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

    public func refreshWorkerData() async {
        isBusy = true
        statusMessage = nil
        defer { isBusy = false }

        let shiftResult = await workerRepository.refreshShiftsAndWorkSites()
        let tsResult = await workerRepository.refreshTimesheets()
        reloadLocalCache()

        switch (shiftResult, tsResult) {
        case (.success, .success):
            statusMessage = "Shifts and timesheets updated."
        case (.failure, _):
            statusMessage = "Showing shifts saved on this phone."
        case (.success, .failure):
            statusMessage = "Shifts updated."
        }
    }

    public func claimOpenShift(shiftId: String) async {
        isBusy = true
        statusMessage = nil
        defer { isBusy = false }

        let result = await workerRepository.claimOpenShift(shiftId: shiftId)
        switch result {
        case let .claimed(shift):
            selectedShiftId = shift.shiftId
            shiftsSubTab = .assigned
            reloadLocalCache()
            statusMessage = "Shift claimed and added to your assigned shifts."
        case let .alreadyClaimedConflict(message):
            _ = await workerRepository.refreshShiftsAndWorkSites()
            reloadLocalCache()
            statusMessage = message
        case let .authExpired(message):
            statusMessage = message
        case let .networkError(message):
            statusMessage = message
        }
    }

    public func openCheckInForShift(shiftId: String) {
        selectedShiftId = shiftId
        activeTab = .checkIn
        statusMessage = nil
        locationProvider?.startUpdating()
    }

    public func selectTab(_ tab: WorkerTab) {
        guard activeTab != tab else { return }
        activeTab = tab
        statusMessage = nil
    }

    public func selectShiftsSubTab(_ subTab: ShiftsSubTab) {
        guard shiftsSubTab != subTab else { return }
        shiftsSubTab = subTab
        statusMessage = nil
    }

    public func requestLocationPermission() {
        locationProvider?.requestWhenInUseAuthorization()
    }

    public func startLocationUpdatesIfAuthorized() {
        locationProvider?.startUpdating()
    }

    public func stopLocationUpdates() {
        locationProvider?.stopUpdating()
    }

    public func updateLocation(_ snapshot: DeviceLocationSnapshot?, permissionGranted: Bool? = nil) {
        currentLocation = snapshot
        if let permissionGranted {
            hasLocationPermission = permissionGranted
        }
    }

    /// Prompts Face ID / Touch ID (with 2-strike fallback to iPhone Passcode), signs the event with
    /// the enrolled EC P-256 device key, generates a UUIDv7 `event_id`, and commits to SwiftData
    /// BEFORE any network call is attempted.
    @discardableResult
    public func submitBiometricallyConfirmedAttendance(
        shiftId: String,
        eventType: AttendanceEventType,
        exceptionNote: String?
    ) async -> Bool {
        isBusy = true
        statusMessage = nil
        defer { isBusy = false }

        let actionWord = eventType == .checkIn ? "Check-in" : "Check-out"
        let verified = await confirmIdentityForAttendance(actionWord: actionWord)
        guard verified else {
            return false
        }

        do {
            try outboxManager.recordAttendanceEvent(
                shiftId: shiftId,
                eventType: eventType,
                biometricVerified: true,
                lat: currentLocation?.lat,
                lng: currentLocation?.lng,
                accuracyMeters: currentLocation?.accuracyMeters,
                exceptionNote: exceptionNote
            )
            reloadLocalCache()
            activeTab = .offline
            statusMessage = "\(actionWord) saved on phone and queued for upload."
            return true
        } catch {
            statusMessage = plainLanguageErrorMessage(for: error)
            return false
        }
    }

    public func retryOutboxSync(isOnlineSubmission: Bool = false) async {
        guard !isSyncingOutbox else { return }
        isSyncingOutbox = true
        statusMessage = nil
        defer { isSyncingOutbox = false }

        let outcome = await outboxManager.flushOutbox(isOnlineSubmission: isOnlineSubmission)
        if case .completed = outcome {
            _ = await workerRepository.refreshTimesheets()
        }
        reloadLocalCache()

        switch outcome {
        case .nothingPending:
            statusMessage = "All check-ins are already synced."
        case let .completed(_, _, conflictCount):
            if conflictCount > 0 {
                let suffix = conflictCount == 1 ? "" : "s"
                statusMessage = "Uploaded. \(conflictCount) record\(suffix) flagged for Site Manager review."
            } else {
                statusMessage = "All saved check-ins uploaded."
            }
        case let .authRequired(preservedCount):
            let suffix = preservedCount == 1 ? "" : "s"
            statusMessage = "Sign in again to upload \(preservedCount) saved record\(suffix)."
        case .retryableFailure:
            statusMessage = "Still offline. Your check-ins stay safely saved on this phone."
        }
    }

    public func handleConnectivityRestored() async {
        guard isAuthenticated else { return }
        let hasPending = pendingEvents.contains { $0.outboxState == .pending || $0.outboxState == .syncing }
        guard hasPending else { return }
        await retryOutboxSync()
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
                    startsAtIso: "2026-12-30T08:00:00Z",
                    endsAtIso: "2026-12-30T16:00:00Z",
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
                    assignedWorkerId: nil,
                    roleRequired: "Inventory Specialist",
                    startsAtIso: "2026-12-31T08:00:00Z",
                    endsAtIso: "2026-12-31T16:00:00Z",
                    payRateCents: 2600,
                    currency: "USD",
                    status: "PUBLISHED",
                    version: 1,
                    cachedAtEpochMs: nowMs
                ),
            ])

            try localStore.upsertTimesheets([Self.previewTimesheetFixture(cachedAtEpochMs: nowMs)])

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

    /// Ensures in-place upgrades over an older preview session receive the preview timesheet fixture.
    private func ensurePreviewFixturesForUpgradedSessionIfNeeded(existingTokens: AuthTokens?) {
        guard existingTokens?.accessToken == "local-verification-session" else { return }
        guard cachedTimesheets.isEmpty else { return }
        let nowMs = Int64(Date().timeIntervalSince1970 * 1000)
        try? localStore.upsertTimesheets([Self.previewTimesheetFixture(cachedAtEpochMs: nowMs)])
        reloadLocalCache()
    }

    private static func previewTimesheetFixture(cachedAtEpochMs: Int64) -> CachedTimesheet {
        CachedTimesheet(
            timesheetId: "01960000-0000-7000-8000-000000000301",
            shiftId: "01960000-0000-7000-8000-000000000100",
            workSiteId: "01960000-0000-7000-8000-000000000030",
            workSiteName: "Northgate Dock A",
            status: "APPROVED",
            checkInAtIso: "2026-12-28T08:00:00Z",
            checkOutAtIso: "2026-12-28T16:00:00Z",
            scheduledMinutes: 480,
            workedMinutes: 480,
            payableMinutes: 450,
            payableHours: "7.50",
            payRateCents: 2450,
            grossPayCents: 18375,
            currency: "USD",
            resolutionNote: nil,
            approvedAtIso: "2026-12-28T18:15:00Z",
            cachedAtEpochMs: cachedAtEpochMs
        )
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

    private func confirmIdentityForAttendance(actionWord: String) async -> Bool {
        biometricKind = biometricAuthenticator.availableBiometricKind()
        let reason = "Confirm your identity to record \(actionWord.lowercased())."

        if biometricKind != .none {
            var failedAttempts = 0
            while failedAttempts < BiometricUnlockPolicy.defaultMaxFailedAttempts {
                let outcome = await biometricAuthenticator.authenticateBiometric(reason: reason)
                switch outcome {
                case .succeeded:
                    return true
                case .cancelled:
                    statusMessage = "\(actionWord) cancelled."
                    return false
                case .fallbackRequested:
                    failedAttempts = BiometricUnlockPolicy.defaultMaxFailedAttempts
                case .failedAttempt:
                    failedAttempts += 1
                }
            }
        }

        let passcodeResult = await biometricAuthenticator.authenticateDevicePasscode(
            reason: "Enter your iPhone Passcode to confirm \(actionWord.lowercased())."
        )
        switch passcodeResult {
        case .success:
            return true
        case .failure:
            statusMessage = "Identity could not be verified. Please try again."
            return false
        }
    }

    private func currentDeviceIdentifier() -> String {
        let model = UIDevice.current.model.lowercased().replacingOccurrences(of: " ", with: "-")
        if let vendorId = UIDevice.current.identifierForVendor?.uuidString.lowercased() {
            return "ios-\(model)-\(vendorId)"
        }
        return "ios-\(model)"
    }

    private func plainLanguageErrorMessage(for error: Error) -> String {
        if let outboxError = error as? AttendanceOutboxError {
            return outboxError.localizedDescription
        }
        if let authError = error as? WorkOsAuthError {
            return authError.localizedDescription
        }
        if let signerError = error as? DeviceKeySignerError {
            return signerError.localizedDescription
        }
        if let apiError = error as? ShiftPulseApiError {
            return apiError.localizedDescription
        }
        return "Unable to complete your request right now. Please try again."
    }
}
