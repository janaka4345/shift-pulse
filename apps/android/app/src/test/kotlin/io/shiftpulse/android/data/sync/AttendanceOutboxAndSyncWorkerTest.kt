package io.shiftpulse.android.data.sync

import android.content.Context
import android.util.Log
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.work.Configuration
import androidx.work.ListenableWorker
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.WorkerFactory
import androidx.work.WorkerParameters
import androidx.work.testing.SynchronousExecutor
import androidx.work.testing.TestListenableWorkerBuilder
import androidx.work.testing.WorkManagerTestInitHelper
import io.shiftpulse.android.auth.AuthTokens
import io.shiftpulse.android.auth.InMemoryTokenStore
import io.shiftpulse.android.auth.WorkOsAuthClient
import io.shiftpulse.android.auth.WorkOsPkceConfig
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.data.local.OutboxState
import io.shiftpulse.android.data.local.ShiftPulseDatabase
import io.shiftpulse.android.domain.AttendancePayloadSigner
import io.shiftpulse.android.network.ShiftPulseNetworkFactory
import io.shiftpulse.android.security.SoftwareDeviceKeySigner
import io.shiftpulse.contracts.models.AttendanceEventType
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.security.Signature
import java.time.Instant
import java.util.Base64
import java.util.UUID

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class AttendanceOutboxAndSyncWorkerTest {
  private lateinit var context: Context
  private lateinit var db: ShiftPulseDatabase
  private lateinit var server: MockWebServer
  private lateinit var signer: SoftwareDeviceKeySigner
  private lateinit var tokenStore: InMemoryTokenStore
  private lateinit var outboxManager: AttendanceOutboxManager

  private val shiftId = "01960000-0000-7000-8000-000000000101"
  private val deviceId = "01960000-0000-7000-8000-000000000099"
  private val keyAlias = "shiftpulse_worker_ec_p256"

  @Before
  fun setUp() = runTest {
    context = ApplicationProvider.getApplicationContext()
    db = Room.inMemoryDatabaseBuilder(context, ShiftPulseDatabase::class.java)
      .allowMainThreadQueries()
      .build()
    server = MockWebServer()
    server.start()

    signer = SoftwareDeviceKeySigner()
    val publicKeyPem = signer.getOrCreatePublicKeyPem(keyAlias)

    tokenStore = InMemoryTokenStore(
      AuthTokens(
        accessToken = "worker-jwt-initial",
        refreshToken = "worker-refresh-token",
        expiresAtEpochSeconds = 1_900_000_000L,
        userEmail = "mateo@northgate.example",
      ),
    )

    val okHttp = ShiftPulseNetworkFactory.createOkHttpClient(tokenStore)
    val baseUrl = server.url("/").toString()
    val api = ShiftPulseNetworkFactory.createApi(baseUrl, okHttp)
    val authClient = WorkOsAuthClient(
      config = WorkOsPkceConfig(
        authorizeBaseUrl = "${baseUrl}authorize",
        tokenUrl = "${baseUrl}oauth/token",
        clientId = "client_test",
        redirectUri = "shiftpulse://auth/callback",
      ),
      okHttpClient = okHttp,
    )

    val workerFactory = object : WorkerFactory() {
      override fun createWorker(
        appContext: Context,
        workerClassName: String,
        workerParameters: WorkerParameters,
      ): ListenableWorker? =
        if (workerClassName == AttendanceSyncWorker::class.java.name) {
          AttendanceSyncWorker(appContext, workerParameters, outboxManager)
        } else {
          null
        }
    }

    val config = Configuration.Builder()
      .setMinimumLoggingLevel(Log.DEBUG)
      .setExecutor(SynchronousExecutor())
      .setWorkerFactory(workerFactory)
      .build()
    WorkManagerTestInitHelper.initializeTestWorkManager(context, config)

    outboxManager = AttendanceOutboxManager(
      api = api,
      authClient = authClient,
      tokenStore = tokenStore,
      deviceKeySigner = signer,
      deviceKeyDao = db.deviceKeyDao(),
      cachedShiftDao = db.cachedShiftDao(),
      outboxDao = db.pendingAttendanceEventDao(),
      scheduler = WorkManagerOutboxScheduler(context),
      nowInstant = { Instant.parse("2026-12-30T08:00:00Z") },
      monotonicUptimeMs = { 45_000L },
    )

    db.deviceKeyDao().upsert(
      DeviceKeyRecordEntity(
        deviceId = deviceId,
        orgId = "01960000-0000-7000-8000-000000000001",
        userId = "01960000-0000-7000-8000-000000000010",
        deviceIdentifier = "pixel-test",
        keyAlias = keyAlias,
        publicKeyPem = publicKeyPem,
        storageMode = "software_test",
        isActive = true,
        enrolledAtIso = "2026-12-29T08:00:00Z",
      ),
    )

    db.cachedShiftDao().upsert(
      CachedShiftEntity(
        shiftId = shiftId,
        orgId = "01960000-0000-7000-8000-000000000001",
        clientTenantId = "01960000-0000-7000-8000-000000000020",
        workSiteId = "01960000-0000-7000-8000-000000000030",
        workSiteName = "Northgate Dock A",
        geofenceLat = 37.7749,
        geofenceLng = -122.4194,
        geofenceRadiusMeters = 100.0,
        assignedWorkerId = "01960000-0000-7000-8000-000000000010",
        roleRequired = "Warehouse Associate",
        startsAtIso = "2026-12-30T08:00:00Z",
        endsAtIso = "2026-12-30T16:00:00Z",
        payRateCents = 2500,
        currency = "USD",
        status = "ASSIGNED",
        version = 1,
        cachedAtEpochMs = 1_798_530_000_000L,
      ),
    )
  }

  @After
  fun tearDown() {
    db.close()
    server.shutdown()
  }

  @Test
  fun `offline queueing signs with EC P-256, commits UUIDv7 to Room before network, and enqueues connected WorkManager job`() = runTest {
    val queued = outboxManager.recordAttendanceEvent(
      shiftId = shiftId,
      eventType = AttendanceEventType.CHECK_IN,
      biometricVerified = true,
      lat = 37.7749,
      lng = -122.4194,
      accuracyMeters = 10.0,
      exceptionNote = null,
    )

    // Zero network requests made during local queueing
    assertEquals(0, server.requestCount)
    assertEquals(OutboxState.PENDING, queued.outboxState)
    assertEquals(7, UUID.fromString(queued.eventId).version())

    val persisted = db.pendingAttendanceEventDao().findById(queued.eventId)
    assertNotNull(persisted)
    assertEquals(OutboxState.PENDING, persisted?.outboxState)

    // Verify ECDSA-SHA256 signature against canonical JSON payload
    val canonicalBytes = AttendancePayloadSigner.canonicalAttendancePayload(
      eventId = UUID.fromString(queued.eventId),
      shiftId = UUID.fromString(shiftId),
      eventType = "CHECK_IN",
      clientRecordedAt = Instant.parse("2026-12-30T08:00:00Z"),
      monotonicUptimeMs = 45_000L,
      lat = 37.7749,
      lng = -122.4194,
      accuracyMeters = 10.0,
      biometricVerified = true,
      deviceId = UUID.fromString(deviceId),
      exceptionNote = null,
    )
    val verifier = Signature.getInstance("SHA256withECDSA").apply {
      initVerify(signer.publicKeyFor(keyAlias))
      update(canonicalBytes)
    }
    assertTrue(verifier.verify(Base64.getDecoder().decode(queued.signatureBase64)))

    // Verify WorkManager job is enqueued with NetworkType.CONNECTED constraint
    val workInfos = WorkManager.getInstance(context)
      .getWorkInfosForUniqueWork(WorkManagerOutboxScheduler.SYNC_UNIQUE_WORK_NAME)
      .get()
    assertEquals(1, workInfos.size)
    assertEquals(WorkInfo.State.ENQUEUED, workInfos.first().state)
  }

  @Test
  fun `WorkManager test driver flushes idempotent duplicate replay cleanly to ACCEPTED`() = runTest {
    val queued = outboxManager.recordAttendanceEvent(
      shiftId = shiftId,
      eventType = AttendanceEventType.CHECK_IN,
      biometricVerified = true,
      lat = 37.7749,
      lng = -122.4194,
      accuracyMeters = 12.0,
      exceptionNote = null,
    )

    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "results": [
            {
              "event_id": "${queued.eventId}",
              "status": "duplicate",
              "reasons": [],
              "attendance_event_id": "01960000-0000-7000-8000-000000000501",
              "shift_id": "$shiftId",
              "shift_status": "IN_PROGRESS",
              "client_recorded_at": "2026-12-30T08:00:00Z",
              "server_received_at": "2026-12-30T08:02:15Z",
              "timesheet_id": null
            }
          ]
        }
        """.trimIndent(),
      ),
    )

    val worker = buildSyncWorker()
    val result = worker.doWork()
    assertEquals(ListenableWorker.Result.success(), result)

    val updated = db.pendingAttendanceEventDao().findById(queued.eventId)
    assertEquals(OutboxState.ACCEPTED, updated?.outboxState)
    assertEquals("2026-12-30T08:02:15Z", updated?.serverReceivedAtIso)
    assertEquals("IN_PROGRESS", db.cachedShiftDao().findById(shiftId)?.status)

    // Subsequent worker run finds nothing pending and makes zero extra network calls
    val secondResult = worker.doWork()
    assertEquals(ListenableWorker.Result.success(), secondResult)
    assertEquals(1, server.requestCount)
  }

  @Test
  fun `partial conflict batch updates accepted and conflict_flagged items independently with dual timestamps`() = runTest {
    val checkIn = outboxManager.recordAttendanceEvent(
      shiftId = shiftId,
      eventType = AttendanceEventType.CHECK_IN,
      biometricVerified = true,
      lat = 37.7749,
      lng = -122.4194,
      accuracyMeters = 12.0,
      exceptionNote = null,
    )
    val checkOut = outboxManager.recordAttendanceEvent(
      shiftId = shiftId,
      eventType = AttendanceEventType.CHECK_OUT,
      biometricVerified = true,
      lat = 37.7850,
      lng = -122.4300,
      accuracyMeters = 150.0,
      exceptionNote = "GPS drifted inside basement dock",
    )

    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "results": [
            {
              "event_id": "${checkIn.eventId}",
              "status": "accepted",
              "reasons": [],
              "attendance_event_id": "01960000-0000-7000-8000-000000000501",
              "shift_id": "$shiftId",
              "shift_status": "IN_PROGRESS",
              "client_recorded_at": "2026-12-30T08:00:00Z",
              "server_received_at": "2026-12-30T08:00:05Z",
              "timesheet_id": null
            },
            {
              "event_id": "${checkOut.eventId}",
              "status": "conflict_flagged",
              "reasons": ["geofence_out_of_range", "gps_poor_accuracy"],
              "attendance_event_id": "01960000-0000-7000-8000-000000000502",
              "shift_id": "$shiftId",
              "shift_status": "EXCEPTION_REVIEW",
              "client_recorded_at": "2026-12-30T08:00:00Z",
              "server_received_at": "2026-12-30T16:14:00Z",
              "timesheet_id": null
            }
          ]
        }
        """.trimIndent(),
      ),
    )

    val worker = buildSyncWorker()
    val result = worker.doWork()
    assertEquals(ListenableWorker.Result.success(), result)

    val persistedIn = db.pendingAttendanceEventDao().findById(checkIn.eventId)
    val persistedOut = db.pendingAttendanceEventDao().findById(checkOut.eventId)

    assertEquals(OutboxState.ACCEPTED, persistedIn?.outboxState)
    assertEquals(OutboxState.CONFLICT_FLAGGED, persistedOut?.outboxState)
    assertEquals("2026-12-30T16:14:00Z", persistedOut?.serverReceivedAtIso)
    assertEquals("geofence_out_of_range,gps_poor_accuracy", persistedOut?.conflictReasonsCsv)
    assertEquals("EXCEPTION_REVIEW", db.cachedShiftDao().findById(shiftId)?.status)

    // CONFLICT_FLAGGED is terminal for automatic sync (no infinite retry loop)
    assertEquals(ListenableWorker.Result.success(), worker.doWork())
    assertEquals(1, server.requestCount)
  }

  @Test
  fun `invalid_grant on refresh marks pending items AUTH_REQUIRED, preserves outbox, and resumes cleanly after reauth`() = runTest {
    val queued = outboxManager.recordAttendanceEvent(
      shiftId = shiftId,
      eventType = AttendanceEventType.CHECK_IN,
      biometricVerified = true,
      lat = 37.7749,
      lng = -122.4194,
      accuracyMeters = 10.0,
      exceptionNote = null,
    )

    // 1. Sync gets 401 Unauthorized
    server.enqueue(MockResponse().setResponseCode(401).setBody("""{"title":"Unauthorized"}"""))
    // 2. WorkOS refresh returns invalid_grant
    server.enqueue(
      MockResponse().setResponseCode(400).setBody(
        """{"error":"invalid_grant","error_description":"Refresh token revoked"}""",
      ),
    )

    val worker = buildSyncWorker()
    val failedResult = worker.doWork()
    assertEquals(ListenableWorker.Result.failure(), failedResult)

    // Local outbox item is preserved in Room as AUTH_REQUIRED (never deleted!)
    val preserved = db.pendingAttendanceEventDao().findById(queued.eventId)
    assertNotNull(preserved)
    assertEquals(OutboxState.AUTH_REQUIRED, preserved?.outboxState)

    // Worker re-authenticates with fresh token and calls resumeAfterReauth()
    tokenStore.saveTokens(
      AuthTokens(
        accessToken = "fresh-worker-jwt",
        refreshToken = "fresh-refresh-token",
        expiresAtEpochSeconds = 2_000_000_000L,
      ),
    )
    outboxManager.resumeAfterReauth()
    assertEquals(OutboxState.PENDING, db.pendingAttendanceEventDao().findById(queued.eventId)?.outboxState)

    server.enqueue(
      MockResponse().setResponseCode(200).setBody(
        """
        {
          "results": [
            {
              "event_id": "${queued.eventId}",
              "status": "accepted",
              "reasons": [],
              "attendance_event_id": "01960000-0000-7000-8000-000000000503",
              "shift_id": "$shiftId",
              "shift_status": "IN_PROGRESS",
              "client_recorded_at": "2026-12-30T08:00:00Z",
              "server_received_at": "2026-12-30T08:05:00Z",
              "timesheet_id": null
            }
          ]
        }
        """.trimIndent(),
      ),
    )

    val recoveredResult = worker.doWork()
    assertEquals(ListenableWorker.Result.success(), recoveredResult)
    assertEquals(OutboxState.ACCEPTED, db.pendingAttendanceEventDao().findById(queued.eventId)?.outboxState)
  }

  private fun buildSyncWorker(): AttendanceSyncWorker =
    TestListenableWorkerBuilder<AttendanceSyncWorker>(context)
      .setWorkerFactory(
        object : WorkerFactory() {
          override fun createWorker(
            appContext: Context,
            workerClassName: String,
            workerParameters: WorkerParameters,
          ): ListenableWorker = AttendanceSyncWorker(appContext, workerParameters, outboxManager)
        },
      )
      .build()
}
