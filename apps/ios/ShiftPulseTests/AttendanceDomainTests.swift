import CryptoKit
import Foundation
import ShiftPulse
import XCTest

final class AttendanceDomainTests: XCTestCase {
    func testGeofenceMathEvaluatesWithinOutsidePoorAccuracyAndUnavailable() {
        let within = GeofenceMath.evaluateGeofence(
            siteLat: 37.7749,
            siteLng: -122.4194,
            radiusMeters: 100.0,
            workerLat: 37.7751,
            workerLng: -122.4194,
            accuracyMeters: 12.0
        )
        XCTAssertEqual(within.status, .withinBoundary)
        XCTAssertFalse(within.needsExceptionNotePrompt)
        XCTAssertLessThan(within.distanceMeters ?? 999.0, 30.0)

        let outside = GeofenceMath.evaluateGeofence(
            siteLat: 37.7749,
            siteLng: -122.4194,
            radiusMeters: 100.0,
            workerLat: 37.7780,
            workerLng: -122.4194,
            accuracyMeters: 10.0
        )
        XCTAssertEqual(outside.status, .outsideBoundary)
        XCTAssertTrue(outside.needsExceptionNotePrompt)
        XCTAssertGreaterThan(outside.distanceMeters ?? 0.0, 300.0)

        let poorAccuracy = GeofenceMath.evaluateGeofence(
            siteLat: 37.7749,
            siteLng: -122.4194,
            radiusMeters: 100.0,
            workerLat: 37.7749,
            workerLng: -122.4194,
            accuracyMeters: 145.0
        )
        XCTAssertEqual(poorAccuracy.status, .poorAccuracy)
        XCTAssertTrue(poorAccuracy.needsExceptionNotePrompt)

        let negativeAccuracy = GeofenceMath.evaluateGeofence(
            siteLat: 37.7749,
            siteLng: -122.4194,
            radiusMeters: 100.0,
            workerLat: 37.7749,
            workerLng: -122.4194,
            accuracyMeters: -1.0
        )
        XCTAssertEqual(negativeAccuracy.status, .poorAccuracy)
        XCTAssertTrue(negativeAccuracy.needsExceptionNotePrompt)

        let unavailable = GeofenceMath.evaluateGeofence(
            siteLat: 37.7749,
            siteLng: -122.4194,
            radiusMeters: 100.0,
            workerLat: nil,
            workerLng: nil,
            accuracyMeters: nil
        )
        XCTAssertEqual(unavailable.status, .gpsUnavailable)
        XCTAssertTrue(unavailable.needsExceptionNotePrompt)
        XCTAssertNil(unavailable.distanceMeters)
    }

    func testUuidV7GeneratorProducesValidVersion7AndVariant2() {
        let timestampMs: Int64 = 1_798_530_000_123
        let first = UuidV7Generator.generate(nowEpochMs: timestampMs)
        let second = UuidV7Generator.generate(nowEpochMs: timestampMs + 5)

        let bytes = withUnsafeBytes(of: first.uuid) { Array($0) }
        XCTAssertEqual(bytes[6] & 0xF0, 0x70, "Expected UUID version 7")
        XCTAssertEqual(bytes[8] & 0xC0, 0x80, "Expected RFC 9562 variant 2")
        XCTAssertNotEqual(first, second)
        XCTAssertLessThan(first.uuidString.lowercased(), second.uuidString.lowercased())
    }

    func testCanonicalAttendancePayloadMatchesBackendSortedCompactAsciiJsonAndVerifiesSignature() throws {
        let eventId = UUID(uuidString: "01960000-0000-7000-8000-000000000200")!
        let shiftId = UUID(uuidString: "01960000-0000-7000-8000-000000000101")!
        let deviceId = UUID(uuidString: "01960000-0000-7000-8000-000000000099")!
        let recordedAt = Date(timeIntervalSince1970: 1_798_531_200.789) // 2026-12-29T08:00:00Z after truncation

        let payload = AttendancePayloadSigner.canonicalAttendancePayload(
            eventId: eventId,
            shiftId: shiftId,
            eventType: "CHECK_IN",
            clientRecordedAt: recordedAt,
            monotonicUptimeMs: 92_400,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 12.5,
            biometricVerified: true,
            deviceId: deviceId,
            exceptionNote: "Dock café"
        )

        let expected =
            #"{"accuracy_meters":12.5,"biometric_verified":true,"client_recorded_at":"2026-12-29T08:00:00Z","device_id":"01960000-0000-7000-8000-000000000099","event_id":"01960000-0000-7000-8000-000000000200","event_type":"CHECK_IN","exception_note":"Dock caf\u00e9","lat":37.7749,"lng":-122.4194,"monotonic_uptime_ms":92400,"shift_id":"01960000-0000-7000-8000-000000000101"}"#

        XCTAssertEqual(String(decoding: payload, as: UTF8.self), expected)

        let signer = SoftwareDeviceKeySigner()
        let pem = try signer.getOrCreatePublicKeyPem(tag: "test-signing-key")
        let signatureB64 = try AttendancePayloadSigner.signAttendanceEvent(
            signer: signer,
            keyTag: "test-signing-key",
            eventId: eventId,
            shiftId: shiftId,
            eventType: "CHECK_IN",
            clientRecordedAt: recordedAt,
            monotonicUptimeMs: 92_400,
            lat: 37.7749,
            lng: -122.4194,
            accuracyMeters: 12.5,
            biometricVerified: true,
            deviceId: deviceId,
            exceptionNote: "Dock café"
        )
        let derData = try XCTUnwrap(Data(base64Encoded: signatureB64))
        let signature = try P256.Signing.ECDSASignature(derRepresentation: derData)
        let publicKey = try P256.Signing.PublicKey(pemRepresentation: pem)
        XCTAssertTrue(publicKey.isValidSignature(signature, for: payload))
    }

    func testSyncBannerPolicyTriStatePrecedenceAndPlainLanguageReasons() {
        let synced = SyncBannerPolicy.compute(events: [])
        XCTAssertEqual(synced.level, .allSynced)
        XCTAssertEqual(synced.label, "All Synced")

        let pendingEvent = PendingAttendanceEvent(
            eventId: "01960000-0000-7000-8000-000000000210",
            shiftId: "01960000-0000-7000-8000-000000000101",
            eventType: "CHECK_IN",
            outboxState: .pending,
            clientRecordedAtIso: "2026-12-29T08:00:00Z",
            monotonicUptimeMs: 1_000,
            biometricVerified: true,
            deviceId: "01960000-0000-7000-8000-000000000099",
            signatureBase64: "sig",
            createdAtEpochMs: 1_798_531_200_000
        )
        let uploading = SyncBannerPolicy.compute(events: [pendingEvent], isSyncingNow: true)
        XCTAssertEqual(uploading.level, .uploading)
        XCTAssertEqual(uploading.label, "Uploading")

        let waiting = SyncBannerPolicy.compute(events: [pendingEvent], isSyncingNow: false)
        XCTAssertEqual(waiting.level, .needsAttention)
        XCTAssertEqual(waiting.label, "Needs Attention")
        XCTAssertEqual(waiting.pendingCount, 1)

        let authEvent = PendingAttendanceEvent(
            eventId: "01960000-0000-7000-8000-000000000211",
            shiftId: "01960000-0000-7000-8000-000000000101",
            eventType: "CHECK_OUT",
            outboxState: .authRequired,
            clientRecordedAtIso: "2026-12-29T16:00:00Z",
            monotonicUptimeMs: 2_000,
            biometricVerified: true,
            deviceId: "01960000-0000-7000-8000-000000000099",
            signatureBase64: "sig",
            createdAtEpochMs: 1_798_560_000_000
        )
        let authNeeded = SyncBannerPolicy.compute(events: [pendingEvent, authEvent])
        XCTAssertEqual(authNeeded.level, .needsAttention)
        XCTAssertEqual(authNeeded.authRequiredCount, 1)
        XCTAssertTrue(authNeeded.detail.contains("Sign in again"))

        XCTAssertEqual(
            SyncBannerPolicy.plainLanguageReason("geofence_out_of_range"),
            "Recorded outside the site boundary"
        )
        XCTAssertEqual(
            SyncBannerPolicy.plainLanguageReason("clock_skew_online_drift"),
            "Time mismatch between phone and system"
        )
    }
}
