package io.shiftpulse.android.data

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import io.shiftpulse.android.auth.AuthTokens
import io.shiftpulse.android.auth.InMemoryTokenStore
import io.shiftpulse.android.data.local.ShiftPulseDatabase
import io.shiftpulse.android.network.ShiftPulseNetworkFactory
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class WorkerRepositoryTest {
  private lateinit var db: ShiftPulseDatabase
  private lateinit var server: MockWebServer
  private lateinit var repository: WorkerRepository

  @Before
  fun setUp() {
    val context = ApplicationProvider.getApplicationContext<Context>()
    db = Room.inMemoryDatabaseBuilder(context, ShiftPulseDatabase::class.java)
      .allowMainThreadQueries()
      .build()
    server = MockWebServer()
    server.start()

    val tokenStore = InMemoryTokenStore(
      AuthTokens(
        accessToken = "worker-token",
        refreshToken = "refresh-token",
        expiresAtEpochSeconds = 1_900_000_000L,
      ),
    )
    val api = ShiftPulseNetworkFactory.createApi(
      baseUrl = server.url("/").toString(),
      okHttpClient = ShiftPulseNetworkFactory.createOkHttpClient(tokenStore),
    )
    repository = WorkerRepository(
      api = api,
      cachedShiftDao = db.cachedShiftDao(),
      cachedTimesheetDao = db.cachedTimesheetDao(),
    )
  }

  @After
  fun tearDown() {
    db.close()
    server.shutdown()
  }

  @Test
  fun `refreshShiftsAndWorkSites caches shifts with Work Site geofence coordinates for offline access`() = runTest {
    val shiftId = "01960000-0000-7000-8000-000000000101"
    val siteId = "01960000-0000-7000-8000-000000000030"
    val orgId = "01960000-0000-7000-8000-000000000001"
    val tenantId = "01960000-0000-7000-8000-000000000020"
    val workerId = "01960000-0000-7000-8000-000000000010"

    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "items": [
            {
              "id": "$shiftId",
              "org_id": "$orgId",
              "client_tenant_id": "$tenantId",
              "work_site_id": "$siteId",
              "assigned_worker_id": "$workerId",
              "status": "ASSIGNED",
              "role_required": "Warehouse Associate",
              "starts_at": "2026-12-30T08:00:00Z",
              "ends_at": "2026-12-30T16:00:00Z",
              "pay_rate_cents": 2500,
              "currency": "USD",
              "notes": null,
              "version": 1,
              "created_at": "2026-12-29T08:00:00Z",
              "updated_at": "2026-12-29T08:00:00Z"
            }
          ]
        }
        """.trimIndent(),
      ),
    )
    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "items": [
            {
              "id": "$siteId",
              "org_id": "$orgId",
              "client_tenant_id": "$tenantId",
              "name": "Northgate Dock A",
              "address": "100 Harbor Way",
              "timezone": "UTC",
              "latitude": 37.7749,
              "longitude": -122.4194,
              "radius_meters": 125,
              "is_active": true,
              "created_at": "2026-12-29T08:00:00Z",
              "updated_at": "2026-12-29T08:00:00Z"
            }
          ]
        }
        """.trimIndent(),
      ),
    )

    val result = repository.refreshShiftsAndWorkSites()
    assertTrue(result.isSuccess)

    val cached = db.cachedShiftDao().findById(shiftId)
    assertEquals("Northgate Dock A", cached?.workSiteName)
    assertEquals(37.7749, cached?.geofenceLat ?: 0.0, 0.0001)
    assertEquals(-122.4194, cached?.geofenceLng ?: 0.0, 0.0001)
    assertEquals(125.0, cached?.geofenceRadiusMeters ?: 0.0, 0.01)
  }

  @Test
  fun `claimOpenShift handles 200 success and 409 Conflict gracefully`() = runTest {
    val shiftId = "01960000-0000-7000-8000-000000000102"
    val siteId = "01960000-0000-7000-8000-000000000031"
    val orgId = "01960000-0000-7000-8000-000000000001"
    val tenantId = "01960000-0000-7000-8000-000000000020"
    val workerId = "01960000-0000-7000-8000-000000000010"

    // First attempt: 409 Conflict (another Worker won the atomic claim)
    server.enqueue(
      MockResponse().setResponseCode(409).setBody(
        """{"title":"Shift already claimed","status":409,"detail":"Shift is no longer PUBLISHED."}""",
      ),
    )
    val conflict = repository.claimOpenShift(shiftId)
    assertTrue(conflict is ShiftClaimResult.AlreadyClaimedConflict)
    assertEquals("POST", server.takeRequest().method)

    // Second attempt: 200 OK claim succeeded
    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "id": "$shiftId",
          "org_id": "$orgId",
          "client_tenant_id": "$tenantId",
          "work_site_id": "$siteId",
          "assigned_worker_id": "$workerId",
          "status": "ASSIGNED",
          "role_required": "Inventory Specialist",
          "starts_at": "2026-12-30T08:00:00Z",
          "ends_at": "2026-12-30T16:00:00Z",
          "pay_rate_cents": 2600,
          "currency": "USD",
          "notes": null,
          "version": 2,
          "created_at": "2026-12-29T08:00:00Z",
          "updated_at": "2026-12-29T09:00:00Z"
        }
        """.trimIndent(),
      ),
    )
    val claimed = repository.claimOpenShift(shiftId)
    assertTrue(claimed is ShiftClaimResult.Claimed)
    val persisted = db.cachedShiftDao().findById(shiftId)
    assertEquals("ASSIGNED", persisted?.status)
    assertEquals(workerId, persisted?.assignedWorkerId)
    assertEquals(2, persisted?.version)
  }

  @Test
  fun `refreshTimesheets fetches and caches Worker Timesheets and approval status`() = runTest {
    val tsId = "01960000-0000-7000-8000-000000000301"
    val shiftId = "01960000-0000-7000-8000-000000000101"
    val siteId = "01960000-0000-7000-8000-000000000030"
    val orgId = "01960000-0000-7000-8000-000000000001"
    val tenantId = "01960000-0000-7000-8000-000000000020"
    val workerId = "01960000-0000-7000-8000-000000000010"

    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "items": [
            {
              "id": "$tsId",
              "org_id": "$orgId",
              "client_tenant_id": "$tenantId",
              "work_site_id": "$siteId",
              "shift_id": "$shiftId",
              "worker_id": "$workerId",
              "status": "APPROVED",
              "check_in_at": "2026-12-29T08:00:00Z",
              "check_out_at": "2026-12-29T16:00:00Z",
              "scheduled_minutes": 480,
              "worked_minutes": 480,
              "unpaid_break_minutes": 30,
              "payable_minutes": 450,
              "payable_hours": "7.50",
              "pay_rate_cents": 2500,
              "gross_pay_cents": 18750,
              "currency": "USD",
              "resolution_note": "Approved cleanly",
              "approved_by_user_id": null,
              "approved_at": "2026-12-29T17:00:00Z",
              "version": 2,
              "created_at": "2026-12-29T16:01:00Z",
              "updated_at": "2026-12-29T17:00:00Z"
            }
          ]
        }
        """.trimIndent(),
      ),
    )

    val result = repository.refreshTimesheets()
    assertTrue(result.isSuccess)
    val timesheets = db.cachedTimesheetDao().listAll()
    assertEquals(1, timesheets.size)
    assertEquals("APPROVED", timesheets.first().status)
    assertEquals("7.50", timesheets.first().payableHours)
    assertEquals(18750, timesheets.first().grossPayCents)
  }
}
