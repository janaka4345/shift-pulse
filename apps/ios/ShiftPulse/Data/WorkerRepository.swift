import Foundation
import ShiftPulseContracts

public enum ShiftClaimResult: Equatable {
    case claimed(CachedShift)
    case alreadyClaimedConflict(String)
    case authExpired(String)
    case networkError(String)
}

@MainActor
public final class WorkerRepository {
    private let api: ShiftPulseApi
    private let localStore: ShiftPulseLocalStore
    private let nowEpochMs: () -> Int64

    public init(
        api: ShiftPulseApi,
        localStore: ShiftPulseLocalStore,
        nowEpochMs: @escaping () -> Int64 = { Int64(Date().timeIntervalSince1970 * 1000) }
    ) {
        self.api = api
        self.localStore = localStore
        self.nowEpochMs = nowEpochMs
    }

    public func refreshShiftsAndWorkSites() async -> Result<[CachedShift], Error> {
        do {
            let shiftsResponse = try await api.listShifts()
            let existingShifts = (try? localStore.listShifts()) ?? []
            let existingById = Dictionary(uniqueKeysWithValues: existingShifts.map { ($0.shiftId, $0) })

            let sitesById: [String: WorkSiteResponse]
            if let siteList = try? await api.listWorkSites() {
                sitesById = Dictionary(
                    uniqueKeysWithValues: siteList.items.map { ($0.id.uuidString.lowercased(), $0) }
                )
            } else {
                sitesById = [:]
            }

            let now = nowEpochMs()
            let mapped = shiftsResponse.items.map { dto in
                let shiftId = dto.id.uuidString.lowercased()
                let siteId = dto.workSiteId.uuidString.lowercased()
                return mapShift(
                    dto,
                    site: sitesById[siteId],
                    existing: existingById[shiftId],
                    cachedAtMs: now
                )
            }

            if mapped.isEmpty {
                try localStore.clearAllShifts()
            } else {
                try localStore.upsertShifts(mapped)
                try localStore.deleteShiftsNotIn(Set(mapped.map(\.shiftId)))
            }
            return .success(mapped)
        } catch {
            return .failure(error)
        }
    }

    public func claimOpenShift(shiftId: String) async -> ShiftClaimResult {
        do {
            let claimedDto = try await api.claimShift(shiftId: shiftId)
            let existing = try? localStore.findShift(shiftId: shiftId)
            let entity = mapShift(
                claimedDto,
                site: nil,
                existing: existing,
                cachedAtMs: nowEpochMs()
            )
            try localStore.upsertShifts([entity])
            return .claimed(entity)
        } catch let apiError as ShiftPulseApiError {
            switch apiError {
            case .httpStatus(code: 409, _):
                return .alreadyClaimedConflict(
                    "This shift was just claimed by another worker."
                )
            case .unauthorized:
                return .authExpired(
                    "Your session expired. Sign in again to claim open shifts."
                )
            case .invalidResponse, .httpStatus:
                return .networkError(
                    "Unable to claim this shift right now. Please try again shortly."
                )
            }
        } catch {
            return .networkError(
                "No connection. Connect to the internet to claim open shifts."
            )
        }
    }

    public func refreshTimesheets() async -> Result<[CachedTimesheet], Error> {
        do {
            let response = try await api.listTimesheets()
            let shifts = (try? localStore.listShifts()) ?? []
            let shiftsById = Dictionary(uniqueKeysWithValues: shifts.map { ($0.shiftId, $0) })
            let now = nowEpochMs()

            let mapped = response.items.map { dto -> CachedTimesheet in
                let shiftId = dto.shiftId.uuidString.lowercased()
                let siteName = shiftsById[shiftId]?.workSiteName ?? "Work Site"
                return CachedTimesheet(
                    timesheetId: dto.id.uuidString.lowercased(),
                    shiftId: shiftId,
                    workSiteId: dto.workSiteId.uuidString.lowercased(),
                    workSiteName: siteName,
                    status: dto.status.rawValue,
                    checkInAtIso: AttendancePayloadSigner.formatUtcIsoSeconds(dto.checkInAt),
                    checkOutAtIso: AttendancePayloadSigner.formatUtcIsoSeconds(dto.checkOutAt),
                    scheduledMinutes: dto.scheduledMinutes,
                    workedMinutes: dto.workedMinutes,
                    payableMinutes: dto.payableMinutes,
                    payableHours: dto.payableHours,
                    payRateCents: dto.payRateCents,
                    grossPayCents: dto.grossPayCents,
                    currency: dto.currency,
                    resolutionNote: dto.resolutionNote,
                    approvedAtIso: dto.approvedAt.map(AttendancePayloadSigner.formatUtcIsoSeconds),
                    cachedAtEpochMs: now
                )
            }

            try localStore.upsertTimesheets(mapped)
            try localStore.deleteTimesheetsNotIn(Set(mapped.map(\.timesheetId)))
            return .success(mapped)
        } catch {
            return .failure(error)
        }
    }

    private func mapShift(
        _ dto: ShiftResponse,
        site: WorkSiteResponse?,
        existing: CachedShift?,
        cachedAtMs: Int64
    ) -> CachedShift {
        CachedShift(
            shiftId: dto.id.uuidString.lowercased(),
            orgId: dto.orgId.uuidString.lowercased(),
            clientTenantId: dto.clientTenantId.uuidString.lowercased(),
            workSiteId: dto.workSiteId.uuidString.lowercased(),
            workSiteName: site?.name ?? existing?.workSiteName ?? "Work Site",
            geofenceLat: site?.latitude ?? existing?.geofenceLat ?? 0.0,
            geofenceLng: site?.longitude ?? existing?.geofenceLng ?? 0.0,
            geofenceRadiusMeters: site.map { Double($0.radiusMeters) } ?? existing?.geofenceRadiusMeters ?? 100.0,
            assignedWorkerId: dto.assignedWorkerId?.uuidString.lowercased(),
            roleRequired: dto.roleRequired,
            startsAtIso: AttendancePayloadSigner.formatUtcIsoSeconds(dto.startsAt),
            endsAtIso: AttendancePayloadSigner.formatUtcIsoSeconds(dto.endsAt),
            payRateCents: dto.payRateCents,
            currency: dto.currency,
            status: dto.status.rawValue,
            version: dto.version,
            cachedAtEpochMs: cachedAtMs
        )
    }
}
