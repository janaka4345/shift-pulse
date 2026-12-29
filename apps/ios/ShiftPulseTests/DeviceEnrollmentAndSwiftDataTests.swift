import CryptoKit
import Foundation
import ShiftPulse
import ShiftPulseContracts
import SwiftData
import XCTest

@MainActor
final class DeviceEnrollmentAndSwiftDataTests: XCTestCase {
    private var container: ModelContainer!
    private var localStore: ShiftPulseLocalStore!

    override func setUp() async throws {
        MockURLProtocol.reset()
        container = try ShiftPulseModelContainerFactory.makeContainer(inMemory: true)
        localStore = ShiftPulseLocalStore(context: container.mainContext)
    }

    override func tearDown() async throws {
        localStore = nil
        container = nil
        MockURLProtocol.reset()
    }

    func testDeviceEnrollmentRegistersEcP256KeyAndPersistsDeviceKeyRecord() async throws {
        let deviceId = UUID(uuidString: "01960000-0000-7000-8000-000000000099")!
        let orgId = UUID(uuidString: "01960000-0000-7000-8000-000000000001")!
        let userId = UUID(uuidString: "01960000-0000-7000-8000-000000000010")!

        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 201,
                json: """
                {
                  "id": "\(deviceId.uuidString.lowercased())",
                  "org_id": "\(orgId.uuidString.lowercased())",
                  "user_id": "\(userId.uuidString.lowercased())",
                  "device_identifier": "iphone-16-worker-01",
                  "platform": "ios",
                  "storage_mode": "software_test",
                  "is_active": true,
                  "enrolled_at": "2026-12-29T09:00:00Z"
                }
                """
            )
        )

        let tokenStore = InMemoryTokenStore(
            initial: AuthTokens(
                accessToken: "worker-jwt-123",
                refreshToken: "refresh-123",
                expiresAtEpochSeconds: 1_900_000_000
            )
        )
        let api = URLSessionShiftPulseApi(
            baseURL: URL(string: "https://api.shiftpulse.test")!,
            tokenStore: tokenStore,
            urlSession: MockURLProtocol.makeSession()
        )
        let signer = SoftwareDeviceKeySigner()
        let manager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )

        let enrolled = try await manager.ensureDeviceEnrolled(
            userId: userId,
            orgId: orgId,
            deviceIdentifier: "iphone-16-worker-01"
        )

        XCTAssertEqual(enrolled.deviceId, deviceId.uuidString.lowercased())
        XCTAssertEqual(enrolled.storageMode, "software_test")
        XCTAssertTrue(enrolled.publicKeyPem.hasPrefix("-----BEGIN PUBLIC KEY-----"))

        let requests = MockURLProtocol.capturedRequests()
        XCTAssertEqual(requests.count, 1)
        XCTAssertEqual(requests[0].method, "POST")
        XCTAssertEqual(requests[0].url.path, "/api/v1/devices")
        XCTAssertEqual(requests[0].headers["Authorization"], "Bearer worker-jwt-123")
        let bodyText = String(decoding: requests[0].body, as: UTF8.self)
        XCTAssertTrue(bodyText.contains("BEGIN PUBLIC KEY"))
        XCTAssertTrue(bodyText.contains("\"platform\":\"ios\""))

        // Second call reuses persisted SwiftData record without hitting the network again
        let cached = try await manager.ensureDeviceEnrolled(
            userId: userId,
            orgId: orgId,
            deviceIdentifier: "iphone-16-worker-01"
        )
        XCTAssertEqual(cached.deviceId, enrolled.deviceId)
        XCTAssertEqual(MockURLProtocol.capturedRequests().count, 1)

        // Verify ECDSA-SHA256 DER signature using the enrolled PEM public key
        let payload = Data(#"{"event_type":"CHECK_IN"}"#.utf8)
        let signatureB64 = try signer.sign(tag: enrolled.keyTag, payload: payload)
        let derData = try XCTUnwrap(Data(base64Encoded: signatureB64))
        let signature = try P256.Signing.ECDSASignature(derRepresentation: derData)
        let publicKey = try P256.Signing.PublicKey(pemRepresentation: enrolled.publicKeyPem)
        XCTAssertTrue(publicKey.isValidSignature(signature, for: payload))
    }

    func testSwiftDataPersistsCachedShiftAndAllFiveOutboxStates() throws {
        let shift = CachedShift(
            shiftId: "01960000-0000-7000-8000-000000000100",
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
            cachedAtEpochMs: 1_798_530_000_000
        )
        try localStore.upsertShifts([shift])

        let loadedShift = try localStore.findShift(shiftId: shift.shiftId)
        XCTAssertEqual(loadedShift?.workSiteName, "Northgate Dock A")

        let event = PendingAttendanceEvent(
            eventId: "01960000-0000-7000-8000-000000000200",
            shiftId: shift.shiftId,
            eventType: "CHECK_IN",
            outboxState: .pending,
            clientRecordedAtIso: "2026-12-29T07:59:12Z",
            monotonicUptimeMs: 92_400,
            lat: 37.7750,
            lng: -122.4193,
            accuracyMeters: 12.0,
            biometricVerified: true,
            deviceId: "01960000-0000-7000-8000-000000000099",
            signatureBase64: "MEUCIQDummySig==",
            createdAtEpochMs: 1_798_530_001_000
        )
        try localStore.upsertPendingEvent(event)

        // Verify all 5 symmetric outbox states: PENDING -> SYNCING -> AUTH_REQUIRED -> CONFLICT_FLAGGED -> ACCEPTED
        try localStore.updatePendingEventState(
            eventId: event.eventId,
            newState: .syncing,
            incrementAttempts: 1
        )
        XCTAssertEqual(try localStore.findPendingEvent(eventId: event.eventId)?.outboxState, .syncing)
        XCTAssertEqual(try localStore.findPendingEvent(eventId: event.eventId)?.attemptCount, 1)

        try localStore.markPendingAsAuthRequired()
        XCTAssertEqual(try localStore.findPendingEvent(eventId: event.eventId)?.outboxState, .authRequired)

        try localStore.updatePendingEventState(
            eventId: event.eventId,
            newState: .conflictFlagged,
            serverReceivedAtIso: "2026-12-29T08:13:30Z",
            conflictReasonsCsv: "clock_skew_online_drift"
        )
        let conflicted = try localStore.findPendingEvent(eventId: event.eventId)
        XCTAssertEqual(conflicted?.outboxState, .conflictFlagged)
        XCTAssertEqual(conflicted?.serverReceivedAtIso, "2026-12-29T08:13:30Z")
        XCTAssertEqual(conflicted?.conflictReasonsCsv, "clock_skew_online_drift")

        try localStore.updatePendingEventState(eventId: event.eventId, newState: .accepted)
        XCTAssertEqual(try localStore.findPendingEvent(eventId: event.eventId)?.outboxState, .accepted)
    }

    func testExpiredRefreshTokenPreservesOutboxAsAuthRequired() throws {
        let tokenStore = InMemoryTokenStore(
            initial: AuthTokens(
                accessToken: "worker-jwt-123",
                refreshToken: "expired-refresh",
                expiresAtEpochSeconds: 1_700_000_000,
                userEmail: "mateo@northgate.example"
            )
        )
        let session = MockURLProtocol.makeSession()
        let pkceConfig = WorkOsPkceConfig.default
        let authClient = WorkOsAuthClient(config: pkceConfig, urlSession: session)
        let api = URLSessionShiftPulseApi(
            baseURL: URL(string: "https://api.shiftpulse.test")!,
            tokenStore: tokenStore,
            urlSession: session
        )
        let signer = SoftwareDeviceKeySigner()
        let enrollmentManager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )
        let viewModel = AppShellViewModel(
            pkceConfig: pkceConfig,
            tokenStore: tokenStore,
            authClient: authClient,
            api: api,
            deviceKeySigner: signer,
            enrollmentManager: enrollmentManager,
            biometricAuthenticator: StubBiometricAuthenticator(kind: .faceID, nextOutcome: .succeeded),
            localStore: localStore
        )

        let event = PendingAttendanceEvent(
            eventId: "01960000-0000-7000-8000-000000000201",
            shiftId: "01960000-0000-7000-8000-000000000101",
            eventType: "CHECK_IN",
            outboxState: .pending,
            clientRecordedAtIso: "2026-12-29T08:01:00Z",
            monotonicUptimeMs: 120_000,
            biometricVerified: true,
            deviceId: "01960000-0000-7000-8000-000000000099",
            signatureBase64: "MEUCIQDummySig==",
            createdAtEpochMs: 1_798_530_002_000
        )
        try localStore.upsertPendingEvent(event)

        viewModel.handleExpiredRefreshToken()

        XCTAssertFalse(viewModel.isAuthenticated)
        XCTAssertNil(tokenStore.readTokens())
        let preserved = try localStore.findPendingEvent(eventId: event.eventId)
        XCTAssertEqual(preserved?.outboxState, .authRequired)
    }

    func testUnavailableBiometricsStartsInFallbackRequired() {
        let tokenStore = InMemoryTokenStore(
            initial: AuthTokens(
                accessToken: "worker-jwt-123",
                refreshToken: "refresh-123",
                expiresAtEpochSeconds: 1_900_000_000,
                userEmail: "mateo@northgate.example"
            )
        )
        let session = MockURLProtocol.makeSession()
        let pkceConfig = WorkOsPkceConfig.default
        let authClient = WorkOsAuthClient(config: pkceConfig, urlSession: session)
        let api = URLSessionShiftPulseApi(
            baseURL: URL(string: "https://api.shiftpulse.test")!,
            tokenStore: tokenStore,
            urlSession: session
        )
        let signer = SoftwareDeviceKeySigner()
        let enrollmentManager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )
        let viewModel = AppShellViewModel(
            pkceConfig: pkceConfig,
            tokenStore: tokenStore,
            authClient: authClient,
            api: api,
            deviceKeySigner: signer,
            enrollmentManager: enrollmentManager,
            biometricAuthenticator: StubBiometricAuthenticator(kind: .none, nextOutcome: .cancelled),
            localStore: localStore
        )

        if case .fallbackRequired = viewModel.biometricGateState {
            // expected
        } else {
            XCTFail("Expected .fallbackRequired when biometrics are unavailable, got \(viewModel.biometricGateState)")
        }
    }
}

private final class StubBiometricAuthenticator: BiometricAuthenticating {
    let kind: BiometricKind
    let nextOutcome: BiometricAuthOutcome

    init(kind: BiometricKind, nextOutcome: BiometricAuthOutcome) {
        self.kind = kind
        self.nextOutcome = nextOutcome
    }

    func availableBiometricKind() -> BiometricKind { kind }

    func authenticateBiometric(reason: String) async -> BiometricAuthOutcome {
        nextOutcome
    }

    func authenticateDevicePasscode(reason: String) async -> Result<Void, Error> {
        .success(())
    }
}
