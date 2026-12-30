import CryptoKit
import Foundation
import ShiftPulse
import ShiftPulseContracts
import SwiftData
import XCTest

@MainActor
final class AttendanceOutboxAndSyncTests: XCTestCase {
    private var container: ModelContainer!
    private var localStore: ShiftPulseLocalStore!
    private var tokenStore: InMemoryTokenStore!
    private var authClient: WorkOsAuthClient!
    private var api: URLSessionShiftPulseApi!
    private var signer: SoftwareDeviceKeySigner!
    private var scheduler: RecordingOutboxScheduler!
    private var outboxManager: AttendanceOutboxManager!

    private let deviceId = "01960000-0000-7000-8000-000000000099"
    private let shiftId = "01960000-0000-7000-8000-000000000101"

    override func setUp() async throws {
        MockURLProtocol.reset()
        container = try ShiftPulseModelContainerFactory.makeContainer(inMemory: true)
        localStore = ShiftPulseLocalStore(context: container.mainContext)
        tokenStore = InMemoryTokenStore(
            initial: AuthTokens(
                accessToken: "worker-jwt-123",
                refreshToken: "refresh-token-123",
                expiresAtEpochSeconds: 1_900_000_000,
                userEmail: "mateo@northgate.example"
            )
        )
        let session = MockURLProtocol.makeSession()
        authClient = WorkOsAuthClient(config: .default, urlSession: session)
        api = URLSessionShiftPulseApi(
            baseURL: URL(string: "https://api.shiftpulse.test")!,
            tokenStore: tokenStore,
            urlSession: session
        )
        signer = SoftwareDeviceKeySigner()
        scheduler = RecordingOutboxScheduler()

        let pem = try signer.getOrCreatePublicKeyPem(tag: DeviceEnrollmentManager.defaultKeyTag)
        try localStore.upsertDeviceKey(
            DeviceKeyRecord(
                deviceId: deviceId,
                orgId: "01960000-0000-7000-8000-000000000001",
                userId: "01960000-0000-7000-8000-000000000010",
                deviceIdentifier: "ios-test-device",
                keyTag: DeviceEnrollmentManager.defaultKeyTag,
                publicKeyPem: pem,
                storageMode: "software_test",
                isActive: true,
                enrolledAtIso: "2026-12-29T07:00:00Z"
            )
        )
        try localStore.upsertShifts([
            CachedShift(
                shiftId: shiftId,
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
            ),
        ])

        outboxManager = AttendanceOutboxManager(
            api: api,
            authClient: authClient,
            tokenStore: tokenStore,
            deviceKeySigner: signer,
            localStore: localStore,
            scheduler: scheduler,
            nowDate: { Date(timeIntervalSince1970: 1_798_531_200.456) },
            monotonicUptimeMs: { 92_400 }
        )
    }

    override func tearDown() async throws {
        outboxManager = nil
        scheduler = nil
        signer = nil
        api = nil
        authClient = nil
        tokenStore = nil
        localStore = nil
        container = nil
        MockURLProtocol.reset()
    }

    func testRecordAttendanceEventCommitsToSwiftDataBeforeAnyNetworkCall() throws {
        let recorded = try outboxManager.recordAttendanceEvent(
            shiftId: shiftId,
            eventType: .checkIn,
            biometricVerified: true,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 12.0,
            exceptionNote: "  Basement stockroom  "
        )

        // Zero network calls were made during local-first commit
        XCTAssertTrue(MockURLProtocol.capturedRequests().isEmpty)
        XCTAssertEqual(scheduler.scheduleCount, 1)
        XCTAssertEqual(recorded.outboxState, .pending)
        XCTAssertEqual(recorded.exceptionNote, "Basement stockroom")
        XCTAssertEqual(recorded.clientRecordedAtIso, "2026-12-29T08:00:00Z")

        let persisted = try XCTUnwrap(try localStore.findPendingEvent(eventId: recorded.eventId))
        XCTAssertEqual(persisted.outboxState, .pending)

        // Verify signature against enrolled public key
        let activeDevice = try XCTUnwrap(try localStore.findAnyActiveDeviceKey())
        let payload = AttendancePayloadSigner.canonicalAttendancePayload(
            eventId: try XCTUnwrap(UUID(uuidString: recorded.eventId)),
            shiftId: try XCTUnwrap(UUID(uuidString: shiftId)),
            eventType: "CHECK_IN",
            clientRecordedAt: Date(timeIntervalSince1970: 1_798_531_200),
            monotonicUptimeMs: 92_400,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 12.0,
            biometricVerified: true,
            deviceId: try XCTUnwrap(UUID(uuidString: deviceId)),
            exceptionNote: "Basement stockroom"
        )
        let derData = try XCTUnwrap(Data(base64Encoded: recorded.signatureBase64))
        let signature = try P256.Signing.ECDSASignature(derRepresentation: derData)
        let publicKey = try P256.Signing.PublicKey(pemRepresentation: activeDevice.publicKeyPem)
        XCTAssertTrue(publicKey.isValidSignature(signature, for: payload))
    }

    func testFlushOutboxHandlesIdempotentReplayAndPartialConflictBatchWithoutInfiniteRetries() async throws {
        let e1 = try outboxManager.recordAttendanceEvent(
            shiftId: shiftId,
            eventType: .checkIn,
            biometricVerified: true,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 10.0,
            exceptionNote: nil
        )
        let e2 = try outboxManager.recordAttendanceEvent(
            shiftId: shiftId,
            eventType: .checkIn,
            biometricVerified: true,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 10.0,
            exceptionNote: nil
        )
        let e3 = try outboxManager.recordAttendanceEvent(
            shiftId: shiftId,
            eventType: .checkOut,
            biometricVerified: true,
            lat: 37.7850,
            lng: -122.4250,
            accuracyMeters: 15.0,
            exceptionNote: "GPS drifted inside dock"
        )

        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "results": [
                    {
                      "event_id": "\(e1.eventId)",
                      "attendance_event_id": "01960000-0000-7000-8000-000000000501",
                      "shift_id": "\(shiftId)",
                      "status": "accepted",
                      "reasons": [],
                      "client_recorded_at": "2026-12-29T08:00:00Z",
                      "server_received_at": "2026-12-29T08:00:05Z",
                      "shift_status": "IN_PROGRESS",
                      "timesheet_id": null
                    },
                    {
                      "event_id": "\(e2.eventId)",
                      "attendance_event_id": "01960000-0000-7000-8000-000000000501",
                      "shift_id": "\(shiftId)",
                      "status": "duplicate",
                      "reasons": [],
                      "client_recorded_at": "2026-12-29T08:00:00Z",
                      "server_received_at": "2026-12-29T08:00:05Z",
                      "shift_status": "IN_PROGRESS",
                      "timesheet_id": null
                    },
                    {
                      "event_id": "\(e3.eventId)",
                      "attendance_event_id": "01960000-0000-7000-8000-000000000502",
                      "shift_id": "\(shiftId)",
                      "status": "conflict_flagged",
                      "reasons": ["geofence_out_of_range", "clock_skew_online_drift"],
                      "client_recorded_at": "2026-12-29T08:00:00Z",
                      "server_received_at": "2026-12-29T08:15:30Z",
                      "shift_status": "EXCEPTION_REVIEW",
                      "timesheet_id": null
                    }
                  ]
                }
                """
            )
        )

        let outcome = await outboxManager.flushOutbox(isOnlineSubmission: false)
        XCTAssertEqual(outcome, .completed(acceptedCount: 1, duplicateCount: 1, conflictCount: 1))

        XCTAssertEqual(try localStore.findPendingEvent(eventId: e1.eventId)?.outboxState, .accepted)
        XCTAssertEqual(try localStore.findPendingEvent(eventId: e2.eventId)?.outboxState, .accepted)

        let conflicted = try XCTUnwrap(try localStore.findPendingEvent(eventId: e3.eventId))
        XCTAssertEqual(conflicted.outboxState, .conflictFlagged)
        XCTAssertEqual(conflicted.serverReceivedAtIso, "2026-12-29T08:15:30Z")
        XCTAssertEqual(conflicted.conflictReasonsCsv, "geofence_out_of_range,clock_skew_online_drift")

        // Cached shift updated to server's shift_status
        XCTAssertEqual(try localStore.findShift(shiftId: shiftId)?.status, "EXCEPTION_REVIEW")

        // Second flush must NOT re-send accepted or conflict_flagged events
        let secondOutcome = await outboxManager.flushOutbox(isOnlineSubmission: false)
        XCTAssertEqual(secondOutcome, .nothingPending)
        XCTAssertEqual(MockURLProtocol.capturedRequests().count, 1)
    }

    func testInvalidGrantMarksOutboxAsAuthRequiredPreservingEventsUntilReauth() async throws {
        let queued = try outboxManager.recordAttendanceEvent(
            shiftId: shiftId,
            eventType: .checkIn,
            biometricVerified: true,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 12.0,
            exceptionNote: nil
        )

        // Sync returns 401 -> refresh returns invalid_grant
        MockURLProtocol.enqueue(StubHTTPResponse(statusCode: 401, json: #"{"detail":"Expired token"}"#))
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 400,
                json: #"{"error":"invalid_grant","error_description":"Refresh token revoked"}"#
            )
        )

        let outcome = await outboxManager.flushOutbox(isOnlineSubmission: false)
        XCTAssertEqual(outcome, .authRequired(preservedCount: 1))

        // Local outbox event is preserved in AUTH_REQUIRED (not deleted)
        let preserved = try XCTUnwrap(try localStore.findPendingEvent(eventId: queued.eventId))
        XCTAssertEqual(preserved.outboxState, .authRequired)

        // Simulate Worker re-authenticating and resuming outbox sync
        tokenStore.saveTokens(
            AuthTokens(
                accessToken: "fresh-jwt-456",
                refreshToken: "fresh-refresh-456",
                expiresAtEpochSeconds: 1_950_000_000
            )
        )
        try outboxManager.resumeAfterReauth()
        XCTAssertEqual(try localStore.findPendingEvent(eventId: queued.eventId)?.outboxState, .pending)

        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "results": [
                    {
                      "event_id": "\(queued.eventId)",
                      "attendance_event_id": "01960000-0000-7000-8000-000000000509",
                      "shift_id": "\(shiftId)",
                      "status": "accepted",
                      "reasons": [],
                      "client_recorded_at": "2026-12-29T08:00:00Z",
                      "server_received_at": "2026-12-29T09:00:00Z",
                      "shift_status": "IN_PROGRESS",
                      "timesheet_id": null
                    }
                  ]
                }
                """
            )
        )

        let resumedOutcome = await outboxManager.flushOutbox(isOnlineSubmission: false)
        XCTAssertEqual(resumedOutcome, .completed(acceptedCount: 1, duplicateCount: 0, conflictCount: 0))
        XCTAssertEqual(try localStore.findPendingEvent(eventId: queued.eventId)?.outboxState, .accepted)
    }

    func testBiometricTwoStrikeFallbackCommitsAttendanceEventOffline() async throws {
        let authenticator = SequencedBiometricAuthenticator(
            kind: .faceID,
            biometricOutcomes: [.failedAttempt, .failedAttempt],
            passcodeResult: .success(())
        )
        let enrollmentManager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )
        let viewModel = AppShellViewModel(
            pkceConfig: .default,
            tokenStore: tokenStore,
            authClient: authClient,
            api: api,
            deviceKeySigner: signer,
            enrollmentManager: enrollmentManager,
            biometricAuthenticator: authenticator,
            localStore: localStore,
            outboxManager: outboxManager
        )
        viewModel.updateLocation(
            DeviceLocationSnapshot(lat: 37.7749, lng: -122.4194, accuracyMeters: 15.0),
            permissionGranted: true
        )

        await viewModel.submitBiometricallyConfirmedAttendance(
            shiftId: shiftId,
            eventType: .checkIn,
            exceptionNote: nil
        )

        XCTAssertEqual(authenticator.biometricCalls, 2)
        XCTAssertEqual(authenticator.passcodeCalls, 1)
        XCTAssertTrue(MockURLProtocol.capturedRequests().isEmpty)
        XCTAssertEqual(viewModel.activeTab, .offline)
        XCTAssertEqual(viewModel.pendingEvents.count, 1)
        XCTAssertEqual(viewModel.pendingEvents[0].outboxState, .pending)
        XCTAssertTrue(viewModel.pendingEvents[0].biometricVerified)

        // Worker can immediately check out offline while the Check-In is still PENDING
        let cachedShift = try XCTUnwrap(try localStore.findShift(shiftId: shiftId))
        XCTAssertTrue(viewModel.isShiftCheckedIn(cachedShift))
    }

    func testTokenRefreshPreservesExistingRefreshTokenAndUserEmailWhenOmitted() async throws {
        let queued = try outboxManager.recordAttendanceEvent(
            shiftId: shiftId,
            eventType: .checkIn,
            biometricVerified: true,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 10.0,
            exceptionNote: nil
        )

        MockURLProtocol.enqueue(StubHTTPResponse(statusCode: 401, json: #"{"detail":"Expired access token"}"#))
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: #"{"access_token":"refreshed-jwt-999","expires_in":600}"#
            )
        )
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "results": [
                    {
                      "event_id": "\(queued.eventId)",
                      "attendance_event_id": "01960000-0000-7000-8000-000000000510",
                      "shift_id": "\(shiftId)",
                      "status": "accepted",
                      "reasons": [],
                      "client_recorded_at": "2026-12-29T08:00:00Z",
                      "server_received_at": "2026-12-29T08:00:02Z",
                      "shift_status": "IN_PROGRESS",
                      "timesheet_id": null
                    }
                  ]
                }
                """
            )
        )

        let outcome = await outboxManager.flushOutbox(isOnlineSubmission: true)
        XCTAssertEqual(outcome, .completed(acceptedCount: 1, duplicateCount: 0, conflictCount: 0))
        let saved = try XCTUnwrap(tokenStore.readTokens())
        XCTAssertEqual(saved.accessToken, "refreshed-jwt-999")
        XCTAssertEqual(saved.refreshToken, "refresh-token-123")
        XCTAssertEqual(saved.userEmail, "mateo@northgate.example")
    }

    func testSelectingSubTabOrTabClearsStaleStatusMessage() {
        let enrollmentManager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )
        let viewModel = AppShellViewModel(
            pkceConfig: .default,
            tokenStore: tokenStore,
            authClient: authClient,
            api: api,
            deviceKeySigner: signer,
            enrollmentManager: enrollmentManager,
            biometricAuthenticator: SequencedBiometricAuthenticator(
                kind: .faceID,
                biometricOutcomes: [],
                passcodeResult: .success(())
            ),
            localStore: localStore,
            outboxManager: outboxManager
        )

        viewModel.statusMessage = "No connection. Connect to the internet to claim open shifts."
        viewModel.selectShiftsSubTab(.open)
        XCTAssertEqual(viewModel.shiftsSubTab, .open)
        XCTAssertNil(viewModel.statusMessage)

        viewModel.statusMessage = "Stale tab message"
        viewModel.selectTab(.offline)
        XCTAssertEqual(viewModel.activeTab, .offline)
        XCTAssertNil(viewModel.statusMessage)
    }

    #if DEBUG
    func testUpgradedOfflinePreviewSessionSeedsMissingTimesheetFixture() {
        tokenStore.saveTokens(
            AuthTokens(
                accessToken: "local-verification-session",
                refreshToken: "local-verification-refresh",
                expiresAtEpochSeconds: 1_950_000_000,
                userEmail: "mateo.silva@northgate.example"
            )
        )
        let enrollmentManager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )
        let viewModel = AppShellViewModel(
            pkceConfig: .default,
            tokenStore: tokenStore,
            authClient: authClient,
            api: api,
            deviceKeySigner: signer,
            enrollmentManager: enrollmentManager,
            biometricAuthenticator: SequencedBiometricAuthenticator(
                kind: .faceID,
                biometricOutcomes: [],
                passcodeResult: .success(())
            ),
            localStore: localStore,
            outboxManager: outboxManager
        )

        XCTAssertEqual(viewModel.cachedTimesheets.count, 1)
        XCTAssertEqual(viewModel.cachedTimesheets.first?.workSiteName, "Northgate Dock A")
        XCTAssertEqual(viewModel.cachedTimesheets.first?.status, "APPROVED")
    }
    #endif
}

private final class RecordingOutboxScheduler: OutboxSyncScheduling, @unchecked Sendable {
    private let lock = NSLock()
    private var _scheduleCount = 0

    var scheduleCount: Int {
        lock.lock()
        defer { lock.unlock() }
        return _scheduleCount
    }

    func scheduleBackgroundSync() {
        lock.lock()
        _scheduleCount += 1
        lock.unlock()
    }
}

private final class SequencedBiometricAuthenticator: BiometricAuthenticating {
    let kind: BiometricKind
    var biometricOutcomes: [BiometricAuthOutcome]
    let passcodeResult: Result<Void, Error>
    var biometricCalls = 0
    var passcodeCalls = 0

    init(
        kind: BiometricKind,
        biometricOutcomes: [BiometricAuthOutcome],
        passcodeResult: Result<Void, Error>
    ) {
        self.kind = kind
        self.biometricOutcomes = biometricOutcomes
        self.passcodeResult = passcodeResult
    }

    func availableBiometricKind() -> BiometricKind { kind }

    func authenticateBiometric(reason: String) async -> BiometricAuthOutcome {
        biometricCalls += 1
        guard !biometricOutcomes.isEmpty else { return .failedAttempt }
        return biometricOutcomes.removeFirst()
    }

    func authenticateDevicePasscode(reason: String) async -> Result<Void, Error> {
        passcodeCalls += 1
        return passcodeResult
    }
}
