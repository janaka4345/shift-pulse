package io.shiftpulse.android.data.sync

import android.content.Context
import android.os.SystemClock
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import io.shiftpulse.android.auth.TokenStore
import io.shiftpulse.android.auth.WorkOsAuthClient
import io.shiftpulse.android.auth.WorkOsAuthException
import io.shiftpulse.android.data.local.CachedShiftDao
import io.shiftpulse.android.data.local.DeviceKeyDao
import io.shiftpulse.android.data.local.OutboxState
import io.shiftpulse.android.data.local.PendingAttendanceEventDao
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import io.shiftpulse.android.domain.AttendancePayloadSigner
import io.shiftpulse.android.domain.UuidV7Generator
import io.shiftpulse.android.network.ShiftPulseApi
import io.shiftpulse.android.security.DeviceKeySigner
import io.shiftpulse.contracts.models.AttendanceEventInput
import io.shiftpulse.contracts.models.AttendanceEventType
import io.shiftpulse.contracts.models.AttendanceSyncBatchRequest
import io.shiftpulse.contracts.models.SyncResultStatus
import retrofit2.HttpException
import java.io.IOException
import java.math.BigDecimal
import java.time.Instant
import java.util.UUID
import java.util.concurrent.TimeUnit

interface OutboxSyncScheduler {
  fun enqueueConnectedSync()
}

class WorkManagerOutboxScheduler(
  private val context: Context,
) : OutboxSyncScheduler {
  override fun enqueueConnectedSync() {
    val constraints = Constraints.Builder()
      .setRequiredNetworkType(NetworkType.CONNECTED)
      .build()

    val request = OneTimeWorkRequestBuilder<AttendanceSyncWorker>()
      .setConstraints(constraints)
      .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
      .addTag(SYNC_WORK_TAG)
      .build()

    WorkManager.getInstance(context).enqueueUniqueWork(
      SYNC_UNIQUE_WORK_NAME,
      ExistingWorkPolicy.KEEP,
      request,
    )
  }

  companion object {
    const val SYNC_UNIQUE_WORK_NAME = "shiftpulse_attendance_outbox_sync"
    const val SYNC_WORK_TAG = "attendance_outbox_sync"
  }
}

sealed interface OutboxFlushResult {
  data object NothingPending : OutboxFlushResult
  data class Completed(
    val acceptedCount: Int,
    val duplicateCount: Int,
    val conflictCount: Int,
  ) : OutboxFlushResult

  data class AuthRequired(val preservedCount: Int) : OutboxFlushResult
  data class RetryableFailure(val reason: String) : OutboxFlushResult
}

class AttendanceOutboxManager(
  private val api: ShiftPulseApi,
  private val authClient: WorkOsAuthClient,
  private val tokenStore: TokenStore,
  private val deviceKeySigner: DeviceKeySigner,
  private val deviceKeyDao: DeviceKeyDao,
  private val cachedShiftDao: CachedShiftDao,
  private val outboxDao: PendingAttendanceEventDao,
  private val scheduler: OutboxSyncScheduler,
  private val nowInstant: () -> Instant = { Instant.now() },
  private val monotonicUptimeMs: () -> Long = { SystemClock.elapsedRealtime() },
) {

  /**
   * Signs the attendance event with the enrolled EC P-256 device key, generates a UUIDv7 `event_id`,
   * and commits it to Room BEFORE any network call or WorkManager job is scheduled.
   */
  suspend fun recordAttendanceEvent(
    shiftId: String,
    eventType: AttendanceEventType,
    biometricVerified: Boolean,
    lat: Double?,
    lng: Double?,
    accuracyMeters: Double?,
    exceptionNote: String?,
  ): PendingAttendanceEventEntity {
    require(biometricVerified) { "Biometric or device PIN confirmation is required before check-in." }

    val activeDevice = deviceKeyDao.findActiveForUserOrAny()
      ?: error("No enrolled device key found. Please sign in while online to verify this phone.")

    val recordedAt = nowInstant()
    val eventUuid = UuidV7Generator.generate(recordedAt.toEpochMilli())
    val shiftUuid = UUID.fromString(shiftId)
    val deviceUuid = UUID.fromString(activeDevice.deviceId)
    val uptime = monotonicUptimeMs().coerceAtLeast(0L)
    val trimmedNote = exceptionNote?.trim()?.takeIf { it.isNotEmpty() }

    val signatureB64 = AttendancePayloadSigner.signAttendanceEvent(
      signer = deviceKeySigner,
      keyAlias = activeDevice.keyAlias,
      eventId = eventUuid,
      shiftId = shiftUuid,
      eventType = eventType.value,
      clientRecordedAt = recordedAt,
      monotonicUptimeMs = uptime,
      lat = lat,
      lng = lng,
      accuracyMeters = accuracyMeters,
      biometricVerified = true,
      deviceId = deviceUuid,
      exceptionNote = trimmedNote,
    )

    val entity = PendingAttendanceEventEntity(
      eventId = eventUuid.toString(),
      shiftId = shiftId,
      eventType = eventType.value,
      outboxState = OutboxState.PENDING,
      clientRecordedAtIso = recordedAt.toString(),
      serverReceivedAtIso = null,
      monotonicUptimeMs = uptime,
      lat = lat,
      lng = lng,
      accuracyMeters = accuracyMeters,
      biometricVerified = true,
      deviceId = activeDevice.deviceId,
      signatureBase64 = signatureB64,
      exceptionNote = trimmedNote,
      conflictReasonsCsv = null,
      attemptCount = 0,
      createdAtEpochMs = recordedAt.toEpochMilli(),
    )

    // Durable local commit BEFORE any network attempt
    outboxDao.upsert(entity)
    scheduler.enqueueConnectedSync()
    return entity
  }

  /**
   * Flushes all PENDING/SYNCING events to `POST /api/v1/sync/attendance`.
   * Never enters infinite retry loops on `CONFLICT_FLAGGED`, `DUPLICATE`, or `invalid_grant`.
   */
  suspend fun flushOutbox(isOnlineSubmission: Boolean = true): OutboxFlushResult {
    val batch = outboxDao.listByStates(listOf(OutboxState.PENDING, OutboxState.SYNCING))
    if (batch.isEmpty()) {
      return OutboxFlushResult.NothingPending
    }

    batch.forEach { item ->
      outboxDao.updateState(
        eventId = item.eventId,
        newState = OutboxState.SYNCING,
        incrementAttempts = 1,
      )
    }

    val request = AttendanceSyncBatchRequest(
      events = batch.map { it.toApiInput(isOnline = isOnlineSubmission) },
    )

    return try {
      val response = executeWithRefreshRetry(request)
      var accepted = 0
      var duplicate = 0
      var conflicted = 0

      response.results.forEach { result ->
        val eventId = result.eventId.toString()
        when (result.status) {
          SyncResultStatus.ACCEPTED -> {
            accepted++
            outboxDao.updateState(
              eventId = eventId,
              newState = OutboxState.ACCEPTED,
              serverReceivedAtIso = result.serverReceivedAt,
            )
          }
          SyncResultStatus.DUPLICATE -> {
            duplicate++
            outboxDao.updateState(
              eventId = eventId,
              newState = OutboxState.ACCEPTED,
              serverReceivedAtIso = result.serverReceivedAt,
            )
          }
          SyncResultStatus.CONFLICT_FLAGGED -> {
            conflicted++
            val reasonsCsv = result.reasons.joinToString(",") { it.value }
            outboxDao.updateState(
              eventId = eventId,
              newState = OutboxState.CONFLICT_FLAGGED,
              serverReceivedAtIso = result.serverReceivedAt,
              conflictReasonsCsv = reasonsCsv,
            )
          }
        }

        cachedShiftDao.updateShiftStatus(
          shiftId = result.shiftId.toString(),
          status = result.shiftStatus.value,
        )
      }

      OutboxFlushResult.Completed(
        acceptedCount = accepted,
        duplicateCount = duplicate,
        conflictCount = conflicted,
      )
    } catch (_: WorkOsAuthException.InvalidGrant) {
      outboxDao.markPendingAsAuthRequired()
      OutboxFlushResult.AuthRequired(preservedCount = batch.size)
    } catch (http: HttpException) {
      if (http.code() == 401) {
        outboxDao.markPendingAsAuthRequired()
        OutboxFlushResult.AuthRequired(preservedCount = batch.size)
      } else {
        outboxDao.revertSyncingToPending()
        OutboxFlushResult.RetryableFailure("Server returned ${http.code()}")
      }
    } catch (io: IOException) {
      outboxDao.revertSyncingToPending()
      OutboxFlushResult.RetryableFailure(io.message ?: "Network unavailable")
    }
  }

  /**
   * Called after the Worker re-authenticates so preserved AUTH_REQUIRED events resume uploading.
   */
  suspend fun resumeAfterReauth() {
    outboxDao.requeueAuthRequiredAsPending()
    scheduler.enqueueConnectedSync()
  }

  private suspend fun executeWithRefreshRetry(request: AttendanceSyncBatchRequest) =
    try {
      api.syncAttendance(request)
    } catch (http: HttpException) {
      if (http.code() != 401) throw http
      val refreshToken = tokenStore.readTokens()?.refreshToken
        ?: throw WorkOsAuthException.InvalidGrant
      val refreshed = authClient.refreshSession(refreshToken)
      tokenStore.saveTokens(refreshed)
      api.syncAttendance(request)
    }

  private suspend fun DeviceKeyDao.findActiveForUserOrAny() =
    findActiveAny()

  private fun PendingAttendanceEventEntity.toApiInput(isOnline: Boolean): AttendanceEventInput =
    AttendanceEventInput(
      biometricVerified = biometricVerified,
      clientRecordedAt = clientRecordedAtIso,
      deviceId = UUID.fromString(deviceId),
      eventId = UUID.fromString(eventId),
      eventType = AttendanceEventType.valueOf(eventType),
      monotonicUptimeMs = monotonicUptimeMs.coerceAtMost(Int.MAX_VALUE.toLong()).toInt(),
      shiftId = UUID.fromString(shiftId),
      signature = signatureBase64,
      accuracyMeters = accuracyMeters?.let { BigDecimal.valueOf(it) },
      exceptionNote = exceptionNote,
      isOnline = isOnline,
      lat = lat?.let { BigDecimal.valueOf(it) },
      lng = lng?.let { BigDecimal.valueOf(it) },
    )
}
