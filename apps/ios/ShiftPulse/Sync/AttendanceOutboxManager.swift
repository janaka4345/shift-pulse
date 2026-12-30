import Foundation
import ShiftPulseContracts

public protocol OutboxSyncScheduling: Sendable {
    func scheduleBackgroundSync()
}

public struct NoOpOutboxSyncScheduler: OutboxSyncScheduling {
    public init() {}
    public func scheduleBackgroundSync() {}
}

public enum OutboxFlushResult: Equatable, Sendable {
    case nothingPending
    case completed(acceptedCount: Int, duplicateCount: Int, conflictCount: Int)
    case authRequired(preservedCount: Int)
    case retryableFailure(reason: String)
}

public enum AttendanceOutboxError: Error, LocalizedError, Equatable {
    case biometricConfirmationRequired
    case deviceNotEnrolled
    case invalidIdentifier

    public var errorDescription: String? {
        switch self {
        case .biometricConfirmationRequired:
            return "Face ID, Touch ID, or iPhone Passcode confirmation is required before check-in."
        case .deviceNotEnrolled:
            return "This phone isn't verified for check-ins yet. Sign in while online to finish setup."
        case .invalidIdentifier:
            return "Unable to prepare this check-in record right now. Please refresh your shifts."
        }
    }
}

@MainActor
public final class AttendanceOutboxManager {
    public static let maxBatchSize = 100

    private let api: ShiftPulseApi
    private let authClient: WorkOsAuthServicing
    private let tokenStore: TokenStore
    private let deviceKeySigner: DeviceKeySigner
    private let localStore: ShiftPulseLocalStore
    private let scheduler: OutboxSyncScheduling
    private let nowDate: () -> Date
    private let monotonicUptimeMs: () -> Int64

    public init(
        api: ShiftPulseApi,
        authClient: WorkOsAuthServicing,
        tokenStore: TokenStore,
        deviceKeySigner: DeviceKeySigner,
        localStore: ShiftPulseLocalStore,
        scheduler: OutboxSyncScheduling,
        nowDate: @escaping () -> Date = { Date() },
        monotonicUptimeMs: @escaping () -> Int64 = { Int64(ProcessInfo.processInfo.systemUptime * 1000) }
    ) {
        self.api = api
        self.authClient = authClient
        self.tokenStore = tokenStore
        self.deviceKeySigner = deviceKeySigner
        self.localStore = localStore
        self.scheduler = scheduler
        self.nowDate = nowDate
        self.monotonicUptimeMs = monotonicUptimeMs
    }

    /// Signs the attendance event with the enrolled EC P-256 device key, generates a UUIDv7 `event_id`,
    /// and commits it to SwiftData BEFORE any network call or background sync task is scheduled.
    @discardableResult
    public func recordAttendanceEvent(
        shiftId: String,
        eventType: AttendanceEventType,
        biometricVerified: Bool,
        lat: Double?,
        lng: Double?,
        accuracyMeters: Double?,
        exceptionNote: String?
    ) throws -> PendingAttendanceEvent {
        guard biometricVerified else {
            throw AttendanceOutboxError.biometricConfirmationRequired
        }
        guard let activeDevice = try localStore.findAnyActiveDeviceKey() else {
            throw AttendanceOutboxError.deviceNotEnrolled
        }
        guard
            let shiftUuid = UUID(uuidString: shiftId),
            let deviceUuid = UUID(uuidString: activeDevice.deviceId)
        else {
            throw AttendanceOutboxError.invalidIdentifier
        }

        let recordedAt = AttendancePayloadSigner.normalizeRecordedAt(nowDate())
        let recordedAtEpochMs = Int64(recordedAt.timeIntervalSince1970 * 1000)
        let recordedAtIso = AttendancePayloadSigner.formatUtcIsoSeconds(recordedAt)
        let eventUuid = UuidV7Generator.generate(nowEpochMs: recordedAtEpochMs)
        let clampedUptime = min(max(monotonicUptimeMs(), 0), Int64(Int.max))
        let trimmedNote = exceptionNote?.trimmingCharacters(in: .whitespacesAndNewlines)
        let normalizedNote = (trimmedNote?.isEmpty == false) ? trimmedNote : nil

        let signatureB64 = try AttendancePayloadSigner.signAttendanceEvent(
            signer: deviceKeySigner,
            keyTag: activeDevice.keyTag,
            eventId: eventUuid,
            shiftId: shiftUuid,
            eventType: eventType.rawValue,
            clientRecordedAt: recordedAt,
            monotonicUptimeMs: clampedUptime,
            lat: lat,
            lng: lng,
            accuracyMeters: accuracyMeters,
            biometricVerified: true,
            deviceId: deviceUuid,
            exceptionNote: normalizedNote
        )

        let entity = PendingAttendanceEvent(
            eventId: eventUuid.uuidString.lowercased(),
            shiftId: shiftId.lowercased(),
            eventType: eventType.rawValue,
            outboxState: .pending,
            clientRecordedAtIso: recordedAtIso,
            serverReceivedAtIso: nil,
            monotonicUptimeMs: clampedUptime,
            lat: lat,
            lng: lng,
            accuracyMeters: accuracyMeters,
            biometricVerified: true,
            deviceId: activeDevice.deviceId.lowercased(),
            signatureBase64: signatureB64,
            exceptionNote: normalizedNote,
            conflictReasonsCsv: nil,
            attemptCount: 0,
            createdAtEpochMs: recordedAtEpochMs
        )

        // Durable local SwiftData commit BEFORE any network attempt or background sync scheduling
        try localStore.upsertPendingEvent(entity)
        scheduler.scheduleBackgroundSync()
        return entity
    }

    /// Flushes all PENDING/SYNCING events to `POST /api/v1/sync/attendance`.
    /// Never enters infinite retry loops on `CONFLICT_FLAGGED`, `DUPLICATE`, or `invalid_grant`.
    public func flushOutbox(isOnlineSubmission: Bool = false) async -> OutboxFlushResult {
        let batch: [PendingAttendanceEvent]
        do {
            batch = try localStore.listPendingEvents(states: [.pending, .syncing])
        } catch {
            return .retryableFailure(reason: "Unable to read saved offline check-ins.")
        }

        if batch.isEmpty {
            return .nothingPending
        }

        for item in batch {
            try? localStore.updatePendingEventState(
                eventId: item.eventId,
                newState: .syncing,
                incrementAttempts: 1
            )
        }

        do {
            var accepted = 0
            var duplicate = 0
            var conflicted = 0

            let chunks = stride(from: 0, to: batch.count, by: Self.maxBatchSize).map { start in
                Array(batch[start ..< min(start + Self.maxBatchSize, batch.count)])
            }

            for chunk in chunks {
                try Task.checkCancellation()
                let inputs = try chunk.map { try makeApiInput(from: $0, isOnline: isOnlineSubmission) }
                let request = AttendanceSyncBatchRequest(events: inputs)
                let response = try await executeWithRefreshRetry(request)

                for result in response.results {
                    let eventId = result.eventId.uuidString.lowercased()
                    let serverReceivedIso = AttendancePayloadSigner.formatUtcIsoSeconds(result.serverReceivedAt)

                    switch result.status {
                    case .accepted:
                        accepted += 1
                        try localStore.updatePendingEventState(
                            eventId: eventId,
                            newState: .accepted,
                            serverReceivedAtIso: serverReceivedIso
                        )
                    case .duplicate:
                        duplicate += 1
                        try localStore.updatePendingEventState(
                            eventId: eventId,
                            newState: .accepted,
                            serverReceivedAtIso: serverReceivedIso
                        )
                    case .conflictFlagged:
                        conflicted += 1
                        let reasonsCsv = result.reasons.map(\.rawValue).joined(separator: ",")
                        try localStore.updatePendingEventState(
                            eventId: eventId,
                            newState: .conflictFlagged,
                            serverReceivedAtIso: serverReceivedIso,
                            conflictReasonsCsv: reasonsCsv
                        )
                    }

                    try? localStore.updateShiftStatus(
                        shiftId: result.shiftId.uuidString.lowercased(),
                        status: result.shiftStatus.rawValue
                    )
                }
            }

            return .completed(
                acceptedCount: accepted,
                duplicateCount: duplicate,
                conflictCount: conflicted
            )
        } catch is CancellationError {
            try? localStore.revertSyncingToPending()
            return .retryableFailure(reason: "Sync cancelled")
        } catch let authError where (authError as? WorkOsAuthError) == .invalidGrant
            || (authError as? ShiftPulseApiError) == .unauthorized
        {
            try? localStore.markPendingAsAuthRequired()
            let preserved = (try? localStore.listPendingEvents(states: [.authRequired]).count) ?? batch.count
            return .authRequired(preservedCount: preserved)
        } catch let WorkOsAuthError.networkFailure(_, detail) {
            try? localStore.revertSyncingToPending()
            return .retryableFailure(reason: detail)
        } catch let ShiftPulseApiError.httpStatus(code, _) {
            try? localStore.revertSyncingToPending()
            return .retryableFailure(reason: "Server returned \(code)")
        } catch {
            try? localStore.revertSyncingToPending()
            return .retryableFailure(reason: "Network unavailable")
        }
    }

    /// Requeues preserved `AUTH_REQUIRED` events back to `PENDING` after the Worker re-authenticates.
    public func resumeAfterReauth() throws {
        try localStore.requeueAuthRequiredAsPending()
        scheduler.scheduleBackgroundSync()
    }

    private func executeWithRefreshRetry(
        _ request: AttendanceSyncBatchRequest
    ) async throws -> AttendanceSyncBatchResponse {
        do {
            return try await api.syncAttendance(request)
        } catch ShiftPulseApiError.unauthorized {
            let existing = tokenStore.readTokens()
            guard let refreshToken = existing?.refreshToken, !refreshToken.isEmpty else {
                throw WorkOsAuthError.invalidGrant
            }
            let refreshed = try await authClient.refreshSession(refreshToken: refreshToken)
            let mergedTokens = AuthTokens(
                accessToken: refreshed.accessToken,
                refreshToken: refreshed.refreshToken ?? existing?.refreshToken,
                expiresAtEpochSeconds: refreshed.expiresAtEpochSeconds,
                userEmail: refreshed.userEmail ?? existing?.userEmail
            )
            tokenStore.saveTokens(mergedTokens)
            return try await api.syncAttendance(request)
        }
    }

    private func makeApiInput(
        from event: PendingAttendanceEvent,
        isOnline: Bool
    ) throws -> AttendanceEventInput {
        guard
            let eventUuid = UUID(uuidString: event.eventId),
            let shiftUuid = UUID(uuidString: event.shiftId),
            let deviceUuid = UUID(uuidString: event.deviceId),
            let eventType = AttendanceEventType(rawValue: event.eventType),
            let recordedDate = parseIsoDate(event.clientRecordedAtIso)
        else {
            throw AttendanceOutboxError.invalidIdentifier
        }

        return AttendanceEventInput(
            accuracyMeters: event.accuracyMeters,
            biometricVerified: event.biometricVerified,
            clientRecordedAt: recordedDate,
            deviceId: deviceUuid,
            eventId: eventUuid,
            eventType: eventType,
            exceptionNote: event.exceptionNote,
            isOnline: isOnline,
            lat: event.lat,
            lng: event.lng,
            monotonicUptimeMs: Int(min(max(event.monotonicUptimeMs, 0), Int64(Int.max))),
            shiftId: shiftUuid,
            signature: event.signatureBase64
        )
    }

    private func parseIsoDate(_ raw: String) -> Date? {
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = fractional.date(from: raw) {
            return date
        }
        let standard = ISO8601DateFormatter()
        standard.formatOptions = [.withInternetDateTime]
        return standard.date(from: raw)
    }
}
