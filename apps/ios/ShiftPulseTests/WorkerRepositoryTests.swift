import Foundation
import ShiftPulse
import SwiftData
import XCTest

@MainActor
final class WorkerRepositoryTests: XCTestCase {
    private var container: ModelContainer!
    private var localStore: ShiftPulseLocalStore!
    private var repository: WorkerRepository!

    override func setUp() async throws {
        MockURLProtocol.reset()
        container = try ShiftPulseModelContainerFactory.makeContainer(inMemory: true)
        localStore = ShiftPulseLocalStore(context: container.mainContext)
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
        repository = WorkerRepository(
            api: api,
            localStore: localStore,
            nowEpochMs: { 1_798_531_200_000 }
        )
    }

    override func tearDown() async throws {
        repository = nil
        localStore = nil
        container = nil
        MockURLProtocol.reset()
    }

    func testRefreshShiftsAndWorkSitesCachesGeofencesAndCleansStaleShifts() async throws {
        // Seed a stale shift that should be removed once server returns the fresh list
        try localStore.upsertShifts([
            CachedShift(
                shiftId: "01960000-0000-7000-8000-000000000999",
                orgId: "01960000-0000-7000-8000-000000000001",
                clientTenantId: "01960000-0000-7000-8000-000000000020",
                workSiteId: "01960000-0000-7000-8000-000000000030",
                workSiteName: "Stale Site",
                geofenceLat: 0.0,
                geofenceLng: 0.0,
                geofenceRadiusMeters: 50.0,
                assignedWorkerId: nil,
                roleRequired: "Old Role",
                startsAtIso: "2026-12-20T08:00:00Z",
                endsAtIso: "2026-12-20T16:00:00Z",
                payRateCents: 2000,
                currency: "USD",
                status: "PUBLISHED",
                version: 1,
                cachedAtEpochMs: 1_798_000_000_000
            ),
        ])

        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "items": [
                    {
                      "id": "01960000-0000-7000-8000-000000000101",
                      "org_id": "01960000-0000-7000-8000-000000000001",
                      "client_tenant_id": "01960000-0000-7000-8000-000000000020",
                      "work_site_id": "01960000-0000-7000-8000-000000000030",
                      "assigned_worker_id": "01960000-0000-7000-8000-000000000010",
                      "role_required": "Warehouse Associate",
                      "starts_at": "2026-12-30T08:00:00Z",
                      "ends_at": "2026-12-30T16:00:00Z",
                      "pay_rate_cents": 2450,
                      "currency": "USD",
                      "status": "ASSIGNED",
                      "notes": null,
                      "version": 2,
                      "created_at": "2026-12-28T08:00:00Z",
                      "updated_at": "2026-12-28T08:00:00Z"
                    }
                  ]
                }
                """
            )
        )
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "items": [
                    {
                      "id": "01960000-0000-7000-8000-000000000030",
                      "org_id": "01960000-0000-7000-8000-000000000001",
                      "client_tenant_id": "01960000-0000-7000-8000-000000000020",
                      "name": "Northgate Dock A",
                      "address": "100 Harbor Way",
                      "latitude": 37.7749,
                      "longitude": -122.4194,
                      "radius_meters": 125,
                      "timezone": "America/Los_Angeles",
                      "is_active": true,
                      "created_at": "2026-12-28T08:00:00Z",
                      "updated_at": "2026-12-28T08:00:00Z"
                    }
                  ]
                }
                """
            )
        )

        let result = await repository.refreshShiftsAndWorkSites()
        let shifts = try result.get()
        XCTAssertEqual(shifts.count, 1)
        XCTAssertEqual(shifts[0].workSiteName, "Northgate Dock A")
        XCTAssertEqual(shifts[0].geofenceLat, 37.7749, accuracy: 0.0001)
        XCTAssertEqual(shifts[0].geofenceRadiusMeters, 125.0, accuracy: 0.01)

        let persisted = try localStore.listShifts()
        XCTAssertEqual(persisted.count, 1)
        XCTAssertNil(try localStore.findShift(shiftId: "01960000-0000-7000-8000-000000000999"))
    }

    func testClaimOpenShiftSucceedsAndHandles409ConflictGracefully() async throws {
        let shiftId = "01960000-0000-7000-8000-000000000102"
        try localStore.upsertShifts([
            CachedShift(
                shiftId: shiftId,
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
                cachedAtEpochMs: 1_798_530_000_000
            ),
        ])

        // First test 409 Conflict when another worker wins the race
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 409,
                json: """
                {
                  "type": "https://shiftpulse.io/problems/shift-conflict",
                  "title": "Shift already claimed",
                  "status": 409,
                  "detail": "Shift is no longer available to claim."
                }
                """
            )
        )

        let conflictResult = await repository.claimOpenShift(shiftId: shiftId)
        if case let .alreadyClaimedConflict(message) = conflictResult {
            XCTAssertTrue(message.contains("another worker"))
        } else {
            XCTFail("Expected .alreadyClaimedConflict, got \(conflictResult)")
        }

        // Next test successful claim
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "id": "\(shiftId)",
                  "org_id": "01960000-0000-7000-8000-000000000001",
                  "client_tenant_id": "01960000-0000-7000-8000-000000000020",
                  "work_site_id": "01960000-0000-7000-8000-000000000031",
                  "assigned_worker_id": "01960000-0000-7000-8000-000000000010",
                  "role_required": "Inventory Specialist",
                  "starts_at": "2026-12-31T08:00:00Z",
                  "ends_at": "2026-12-31T16:00:00Z",
                  "pay_rate_cents": 2600,
                  "currency": "USD",
                  "status": "ASSIGNED",
                  "notes": null,
                  "version": 2,
                  "created_at": "2026-12-28T08:00:00Z",
                  "updated_at": "2026-12-29T08:00:00Z"
                }
                """
            )
        )

        let claimedResult = await repository.claimOpenShift(shiftId: shiftId)
        if case let .claimed(shift) = claimedResult {
            XCTAssertEqual(shift.status, "ASSIGNED")
            XCTAssertEqual(shift.workSiteName, "Metro Depot B2")
            XCTAssertEqual(shift.geofenceRadiusMeters, 120.0, accuracy: 0.01)
        } else {
            XCTFail("Expected .claimed, got \(claimedResult)")
        }
    }

    func testRefreshTimesheetsCachesWorkerTimesheetsAndApprovalStatus() async throws {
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
                startsAtIso: "2026-12-28T08:00:00Z",
                endsAtIso: "2026-12-28T16:00:00Z",
                payRateCents: 2450,
                currency: "USD",
                status: "APPROVED",
                version: 3,
                cachedAtEpochMs: 1_798_530_000_000
            ),
        ])

        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "items": [
                    {
                      "id": "01960000-0000-7000-8000-000000000301",
                      "org_id": "01960000-0000-7000-8000-000000000001",
                      "client_tenant_id": "01960000-0000-7000-8000-000000000020",
                      "work_site_id": "01960000-0000-7000-8000-000000000030",
                      "shift_id": "01960000-0000-7000-8000-000000000101",
                      "worker_id": "01960000-0000-7000-8000-000000000010",
                      "status": "APPROVED",
                      "check_in_at": "2026-12-28T08:00:00Z",
                      "check_out_at": "2026-12-28T16:00:00Z",
                      "scheduled_minutes": 480,
                      "worked_minutes": 480,
                      "unpaid_break_minutes": 30,
                      "payable_minutes": 450,
                      "payable_hours": "7.50",
                      "pay_rate_cents": 2450,
                      "gross_pay_cents": 18375,
                      "currency": "USD",
                      "resolution_note": "Verified on site",
                      "approved_by_user_id": "01960000-0000-7000-8000-000000000005",
                      "approved_at": "2026-12-28T18:15:00Z",
                      "version": 2,
                      "created_at": "2026-12-28T16:01:00Z",
                      "updated_at": "2026-12-28T18:15:00Z"
                    }
                  ]
                }
                """
            )
        )

        let timesheets = try await repository.refreshTimesheets().get()
        XCTAssertEqual(timesheets.count, 1)
        XCTAssertEqual(timesheets[0].workSiteName, "Northgate Dock A")
        XCTAssertEqual(timesheets[0].payableHours, "7.50")
        XCTAssertEqual(timesheets[0].grossPayCents, 18375)
        XCTAssertEqual(timesheets[0].status, "APPROVED")
        XCTAssertEqual(try localStore.listTimesheets().count, 1)
    }
}
