import Foundation
import SwiftData

/// Symmetric offline outbox states shared between Android Room and iOS SwiftData.
public enum OutboxState: String, Codable, CaseIterable, Sendable {
    case pending = "PENDING"
    case syncing = "SYNCING"
    case accepted = "ACCEPTED"
    case conflictFlagged = "CONFLICT_FLAGGED"
    case authRequired = "AUTH_REQUIRED"
}

@Model
public final class CachedShift {
    @Attribute(.unique) public var shiftId: String
    public var orgId: String
    public var clientTenantId: String
    public var workSiteId: String
    public var workSiteName: String
    public var geofenceLat: Double
    public var geofenceLng: Double
    public var geofenceRadiusMeters: Double
    public var assignedWorkerId: String?
    public var roleRequired: String
    public var startsAtIso: String
    public var endsAtIso: String
    public var payRateCents: Int
    public var currency: String
    public var status: String
    public var version: Int
    public var cachedAtEpochMs: Int64

    public init(
        shiftId: String,
        orgId: String,
        clientTenantId: String,
        workSiteId: String,
        workSiteName: String,
        geofenceLat: Double,
        geofenceLng: Double,
        geofenceRadiusMeters: Double,
        assignedWorkerId: String?,
        roleRequired: String,
        startsAtIso: String,
        endsAtIso: String,
        payRateCents: Int,
        currency: String,
        status: String,
        version: Int,
        cachedAtEpochMs: Int64
    ) {
        self.shiftId = shiftId
        self.orgId = orgId
        self.clientTenantId = clientTenantId
        self.workSiteId = workSiteId
        self.workSiteName = workSiteName
        self.geofenceLat = geofenceLat
        self.geofenceLng = geofenceLng
        self.geofenceRadiusMeters = geofenceRadiusMeters
        self.assignedWorkerId = assignedWorkerId
        self.roleRequired = roleRequired
        self.startsAtIso = startsAtIso
        self.endsAtIso = endsAtIso
        self.payRateCents = payRateCents
        self.currency = currency
        self.status = status
        self.version = version
        self.cachedAtEpochMs = cachedAtEpochMs
    }
}

@Model
public final class DeviceKeyRecord {
    @Attribute(.unique) public var deviceId: String
    public var orgId: String
    public var userId: String
    public var deviceIdentifier: String
    public var keyTag: String
    public var publicKeyPem: String
    public var storageMode: String
    public var isActive: Bool
    public var enrolledAtIso: String

    public init(
        deviceId: String,
        orgId: String,
        userId: String,
        deviceIdentifier: String,
        keyTag: String,
        publicKeyPem: String,
        storageMode: String,
        isActive: Bool,
        enrolledAtIso: String
    ) {
        self.deviceId = deviceId
        self.orgId = orgId
        self.userId = userId
        self.deviceIdentifier = deviceIdentifier
        self.keyTag = keyTag
        self.publicKeyPem = publicKeyPem
        self.storageMode = storageMode
        self.isActive = isActive
        self.enrolledAtIso = enrolledAtIso
    }
}

@Model
public final class PendingAttendanceEvent {
    @Attribute(.unique) public var eventId: String
    public var shiftId: String
    public var eventType: String
    public var outboxStateRaw: String
    public var clientRecordedAtIso: String
    public var serverReceivedAtIso: String?
    public var monotonicUptimeMs: Int64
    public var lat: Double?
    public var lng: Double?
    public var accuracyMeters: Double?
    public var biometricVerified: Bool
    public var deviceId: String
    public var signatureBase64: String
    public var exceptionNote: String?
    public var conflictReasonsCsv: String?
    public var attemptCount: Int
    public var createdAtEpochMs: Int64

    public var outboxState: OutboxState {
        get { OutboxState(rawValue: outboxStateRaw) ?? .pending }
        set { outboxStateRaw = newValue.rawValue }
    }

    public init(
        eventId: String,
        shiftId: String,
        eventType: String,
        outboxState: OutboxState,
        clientRecordedAtIso: String,
        serverReceivedAtIso: String? = nil,
        monotonicUptimeMs: Int64,
        lat: Double? = nil,
        lng: Double? = nil,
        accuracyMeters: Double? = nil,
        biometricVerified: Bool,
        deviceId: String,
        signatureBase64: String,
        exceptionNote: String? = nil,
        conflictReasonsCsv: String? = nil,
        attemptCount: Int = 0,
        createdAtEpochMs: Int64
    ) {
        self.eventId = eventId
        self.shiftId = shiftId
        self.eventType = eventType
        self.outboxStateRaw = outboxState.rawValue
        self.clientRecordedAtIso = clientRecordedAtIso
        self.serverReceivedAtIso = serverReceivedAtIso
        self.monotonicUptimeMs = monotonicUptimeMs
        self.lat = lat
        self.lng = lng
        self.accuracyMeters = accuracyMeters
        self.biometricVerified = biometricVerified
        self.deviceId = deviceId
        self.signatureBase64 = signatureBase64
        self.exceptionNote = exceptionNote
        self.conflictReasonsCsv = conflictReasonsCsv
        self.attemptCount = attemptCount
        self.createdAtEpochMs = createdAtEpochMs
    }
}

@Model
public final class CachedTimesheet {
    @Attribute(.unique) public var timesheetId: String
    public var shiftId: String
    public var workSiteId: String
    public var workSiteName: String
    public var status: String
    public var checkInAtIso: String
    public var checkOutAtIso: String
    public var scheduledMinutes: Int
    public var workedMinutes: Int
    public var payableMinutes: Int
    public var payableHours: String
    public var payRateCents: Int
    public var grossPayCents: Int
    public var currency: String
    public var resolutionNote: String?
    public var approvedAtIso: String?
    public var cachedAtEpochMs: Int64

    public init(
        timesheetId: String,
        shiftId: String,
        workSiteId: String,
        workSiteName: String,
        status: String,
        checkInAtIso: String,
        checkOutAtIso: String,
        scheduledMinutes: Int,
        workedMinutes: Int,
        payableMinutes: Int,
        payableHours: String,
        payRateCents: Int,
        grossPayCents: Int,
        currency: String,
        resolutionNote: String? = nil,
        approvedAtIso: String? = nil,
        cachedAtEpochMs: Int64
    ) {
        self.timesheetId = timesheetId
        self.shiftId = shiftId
        self.workSiteId = workSiteId
        self.workSiteName = workSiteName
        self.status = status
        self.checkInAtIso = checkInAtIso
        self.checkOutAtIso = checkOutAtIso
        self.scheduledMinutes = scheduledMinutes
        self.workedMinutes = workedMinutes
        self.payableMinutes = payableMinutes
        self.payableHours = payableHours
        self.payRateCents = payRateCents
        self.grossPayCents = grossPayCents
        self.currency = currency
        self.resolutionNote = resolutionNote
        self.approvedAtIso = approvedAtIso
        self.cachedAtEpochMs = cachedAtEpochMs
    }
}

public enum ShiftPulseModelContainerFactory {
    public static var schema: Schema {
        Schema([
            CachedShift.self,
            CachedTimesheet.self,
            DeviceKeyRecord.self,
            PendingAttendanceEvent.self,
        ])
    }

    public static func makeContainer(inMemory: Bool = false) throws -> ModelContainer {
        let config = ModelConfiguration(schema: schema, isStoredInMemoryOnly: inMemory)
        return try ModelContainer(for: schema, configurations: [config])
    }
}

@MainActor
public final class ShiftPulseLocalStore {
    public let context: ModelContext

    public init(context: ModelContext) {
        self.context = context
    }

    // MARK: - CachedShift

    public func listShifts() throws -> [CachedShift] {
        let descriptor = FetchDescriptor<CachedShift>(
            sortBy: [SortDescriptor(\.startsAtIso, order: .forward)]
        )
        return try context.fetch(descriptor)
    }

    public func findShift(shiftId: String) throws -> CachedShift? {
        let descriptor = FetchDescriptor<CachedShift>(
            predicate: #Predicate { $0.shiftId == shiftId }
        )
        return try context.fetch(descriptor).first
    }

    public func upsertShifts(_ shifts: [CachedShift]) throws {
        for shift in shifts {
            if let existing = try findShift(shiftId: shift.shiftId) {
                existing.orgId = shift.orgId
                existing.clientTenantId = shift.clientTenantId
                existing.workSiteId = shift.workSiteId
                existing.workSiteName = shift.workSiteName
                existing.geofenceLat = shift.geofenceLat
                existing.geofenceLng = shift.geofenceLng
                existing.geofenceRadiusMeters = shift.geofenceRadiusMeters
                existing.assignedWorkerId = shift.assignedWorkerId
                existing.roleRequired = shift.roleRequired
                existing.startsAtIso = shift.startsAtIso
                existing.endsAtIso = shift.endsAtIso
                existing.payRateCents = shift.payRateCents
                existing.currency = shift.currency
                existing.status = shift.status
                existing.version = shift.version
                existing.cachedAtEpochMs = shift.cachedAtEpochMs
            } else {
                context.insert(shift)
            }
        }
        try context.save()
    }

    public func deleteShiftsNotIn(_ shiftIds: Set<String>) throws {
        let all = try listShifts()
        for shift in all where !shiftIds.contains(shift.shiftId) {
            context.delete(shift)
        }
        try context.save()
    }

    public func clearAllShifts() throws {
        for shift in try listShifts() {
            context.delete(shift)
        }
        try context.save()
    }

    public func updateShiftStatus(shiftId: String, status: String) throws {
        guard let existing = try findShift(shiftId: shiftId) else { return }
        existing.status = status
        try context.save()
    }

    // MARK: - CachedTimesheet

    public func listTimesheets() throws -> [CachedTimesheet] {
        let descriptor = FetchDescriptor<CachedTimesheet>(
            sortBy: [SortDescriptor(\.checkInAtIso, order: .reverse)]
        )
        return try context.fetch(descriptor)
    }

    public func findTimesheet(timesheetId: String) throws -> CachedTimesheet? {
        let descriptor = FetchDescriptor<CachedTimesheet>(
            predicate: #Predicate { $0.timesheetId == timesheetId }
        )
        return try context.fetch(descriptor).first
    }

    public func upsertTimesheets(_ timesheets: [CachedTimesheet]) throws {
        for item in timesheets {
            if let existing = try findTimesheet(timesheetId: item.timesheetId) {
                existing.shiftId = item.shiftId
                existing.workSiteId = item.workSiteId
                existing.workSiteName = item.workSiteName
                existing.status = item.status
                existing.checkInAtIso = item.checkInAtIso
                existing.checkOutAtIso = item.checkOutAtIso
                existing.scheduledMinutes = item.scheduledMinutes
                existing.workedMinutes = item.workedMinutes
                existing.payableMinutes = item.payableMinutes
                existing.payableHours = item.payableHours
                existing.payRateCents = item.payRateCents
                existing.grossPayCents = item.grossPayCents
                existing.currency = item.currency
                existing.resolutionNote = item.resolutionNote
                existing.approvedAtIso = item.approvedAtIso
                existing.cachedAtEpochMs = item.cachedAtEpochMs
            } else {
                context.insert(item)
            }
        }
        try context.save()
    }

    public func deleteTimesheetsNotIn(_ timesheetIds: Set<String>) throws {
        let all = try listTimesheets()
        for item in all where !timesheetIds.contains(item.timesheetId) {
            context.delete(item)
        }
        try context.save()
    }

    // MARK: - DeviceKeyRecord

    public func findActiveDeviceKey(userId: String, orgId: String) throws -> DeviceKeyRecord? {
        let descriptor = FetchDescriptor<DeviceKeyRecord>(
            predicate: #Predicate { $0.userId == userId && $0.orgId == orgId && $0.isActive }
        )
        return try context.fetch(descriptor).first
    }

    public func findAnyActiveDeviceKey() throws -> DeviceKeyRecord? {
        let descriptor = FetchDescriptor<DeviceKeyRecord>(
            predicate: #Predicate { $0.isActive }
        )
        return try context.fetch(descriptor).first
    }

    public func deactivateDeviceKeys(forUserId userId: String) throws {
        let descriptor = FetchDescriptor<DeviceKeyRecord>(
            predicate: #Predicate { $0.userId == userId }
        )
        for record in try context.fetch(descriptor) {
            record.isActive = false
        }
        try context.save()
    }

    public func upsertDeviceKey(_ record: DeviceKeyRecord) throws {
        let targetId = record.deviceId
        let descriptor = FetchDescriptor<DeviceKeyRecord>(
            predicate: #Predicate { $0.deviceId == targetId }
        )
        if let existing = try context.fetch(descriptor).first {
            existing.orgId = record.orgId
            existing.userId = record.userId
            existing.deviceIdentifier = record.deviceIdentifier
            existing.keyTag = record.keyTag
            existing.publicKeyPem = record.publicKeyPem
            existing.storageMode = record.storageMode
            existing.isActive = record.isActive
            existing.enrolledAtIso = record.enrolledAtIso
        } else {
            context.insert(record)
        }
        try context.save()
    }

    // MARK: - PendingAttendanceEvent

    public func listPendingEvents() throws -> [PendingAttendanceEvent] {
        let descriptor = FetchDescriptor<PendingAttendanceEvent>(
            sortBy: [SortDescriptor(\.createdAtEpochMs, order: .reverse)]
        )
        return try context.fetch(descriptor)
    }

    public func findPendingEvent(eventId: String) throws -> PendingAttendanceEvent? {
        let descriptor = FetchDescriptor<PendingAttendanceEvent>(
            predicate: #Predicate { $0.eventId == eventId }
        )
        return try context.fetch(descriptor).first
    }

    public func upsertPendingEvent(_ event: PendingAttendanceEvent) throws {
        if let existing = try findPendingEvent(eventId: event.eventId) {
            existing.shiftId = event.shiftId
            existing.eventType = event.eventType
            existing.outboxStateRaw = event.outboxStateRaw
            existing.clientRecordedAtIso = event.clientRecordedAtIso
            existing.serverReceivedAtIso = event.serverReceivedAtIso
            existing.monotonicUptimeMs = event.monotonicUptimeMs
            existing.lat = event.lat
            existing.lng = event.lng
            existing.accuracyMeters = event.accuracyMeters
            existing.biometricVerified = event.biometricVerified
            existing.deviceId = event.deviceId
            existing.signatureBase64 = event.signatureBase64
            existing.exceptionNote = event.exceptionNote
            existing.conflictReasonsCsv = event.conflictReasonsCsv
            existing.attemptCount = event.attemptCount
            existing.createdAtEpochMs = event.createdAtEpochMs
        } else {
            context.insert(event)
        }
        try context.save()
    }

    public func updatePendingEventState(
        eventId: String,
        newState: OutboxState,
        serverReceivedAtIso: String? = nil,
        conflictReasonsCsv: String? = nil,
        incrementAttempts: Int = 0
    ) throws {
        guard let existing = try findPendingEvent(eventId: eventId) else { return }
        existing.outboxState = newState
        if let serverReceivedAtIso {
            existing.serverReceivedAtIso = serverReceivedAtIso
        }
        if let conflictReasonsCsv {
            existing.conflictReasonsCsv = conflictReasonsCsv
        }
        existing.attemptCount += incrementAttempts
        try context.save()
    }

    public func listPendingEvents(states: [OutboxState]) throws -> [PendingAttendanceEvent] {
        let allowed = Set(states.map(\.rawValue))
        let descriptor = FetchDescriptor<PendingAttendanceEvent>(
            sortBy: [SortDescriptor(\.createdAtEpochMs, order: .forward)]
        )
        return try context.fetch(descriptor).filter { allowed.contains($0.outboxStateRaw) }
    }

    public func markPendingAsAuthRequired() throws {
        let all = try listPendingEvents()
        for event in all where event.outboxState == .pending || event.outboxState == .syncing {
            event.outboxState = .authRequired
        }
        try context.save()
    }

    public func revertSyncingToPending() throws {
        let all = try listPendingEvents()
        for event in all where event.outboxState == .syncing {
            event.outboxState = .pending
        }
        try context.save()
    }

    public func requeueAuthRequiredAsPending() throws {
        let all = try listPendingEvents()
        for event in all where event.outboxState == .authRequired {
            event.outboxState = .pending
        }
        try context.save()
    }
}
