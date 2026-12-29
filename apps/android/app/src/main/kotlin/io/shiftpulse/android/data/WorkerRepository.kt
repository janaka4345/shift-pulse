package io.shiftpulse.android.data

import io.shiftpulse.android.data.local.CachedShiftDao
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.CachedTimesheetDao
import io.shiftpulse.android.data.local.CachedTimesheetEntity
import io.shiftpulse.android.network.ShiftPulseApi
import io.shiftpulse.contracts.models.ShiftResponse
import io.shiftpulse.contracts.models.WorkSiteResponse
import retrofit2.HttpException
import java.io.IOException

sealed interface ShiftClaimResult {
  data class Claimed(val shift: CachedShiftEntity) : ShiftClaimResult
  data class AlreadyClaimedConflict(val message: String) : ShiftClaimResult
  data class AuthExpired(val message: String) : ShiftClaimResult
  data class NetworkError(val message: String) : ShiftClaimResult
}

class WorkerRepository(
  private val api: ShiftPulseApi,
  private val cachedShiftDao: CachedShiftDao,
  private val cachedTimesheetDao: CachedTimesheetDao,
  private val nowEpochMs: () -> Long = { System.currentTimeMillis() },
) {

  suspend fun refreshShiftsAndWorkSites(): Result<List<CachedShiftEntity>> = runCatching {
    val shiftsResponse = api.listShifts()
    val existingById = cachedShiftDao.listAll().associateBy { it.shiftId }
    val sitesById: Map<String, WorkSiteResponse> = runCatching {
      api.listWorkSites().items.associateBy { it.id.toString() }
    }.getOrDefault(emptyMap())

    val now = nowEpochMs()
    val mapped = shiftsResponse.items.map { dto ->
      val existing = existingById[dto.id.toString()]
      val site = sitesById[dto.workSiteId.toString()]
      dto.toCachedEntity(site = site, existing = existing, cachedAtMs = now)
    }

    if (mapped.isEmpty()) {
      cachedShiftDao.clearAll()
    } else {
      cachedShiftDao.upsertAll(mapped)
      cachedShiftDao.deleteNotIn(mapped.map { it.shiftId })
    }
    mapped
  }

  suspend fun claimOpenShift(shiftId: String): ShiftClaimResult {
    return try {
      val claimedDto = api.claimShift(shiftId)
      val existing = cachedShiftDao.findById(shiftId)
      val entity = claimedDto.toCachedEntity(
        site = null,
        existing = existing,
        cachedAtMs = nowEpochMs(),
      )
      cachedShiftDao.upsert(entity)
      ShiftClaimResult.Claimed(entity)
    } catch (http: HttpException) {
      when (http.code()) {
        409 -> ShiftClaimResult.AlreadyClaimedConflict(
          "This shift was just claimed by another worker.",
        )
        401 -> ShiftClaimResult.AuthExpired(
          "Your session expired. Sign in again to claim open shifts.",
        )
        else -> ShiftClaimResult.NetworkError(
          "Unable to claim this shift right now. Please try again shortly.",
        )
      }
    } catch (_: IOException) {
      ShiftClaimResult.NetworkError(
        "No connection. Connect to the internet to claim open shifts.",
      )
    }
  }

  suspend fun refreshTimesheets(): Result<List<CachedTimesheetEntity>> = runCatching {
    val response = api.listTimesheets()
    val shiftsById = cachedShiftDao.listAll().associateBy { it.shiftId }
    val now = nowEpochMs()
    val mapped = response.items.map { ts ->
      val siteName = shiftsById[ts.shiftId.toString()]?.workSiteName
        ?: "Work Site"
      CachedTimesheetEntity(
        timesheetId = ts.id.toString(),
        shiftId = ts.shiftId.toString(),
        workSiteId = ts.workSiteId.toString(),
        workSiteName = siteName,
        status = ts.status.value,
        checkInAtIso = ts.checkInAt,
        checkOutAtIso = ts.checkOutAt,
        scheduledMinutes = ts.scheduledMinutes,
        workedMinutes = ts.workedMinutes,
        payableMinutes = ts.payableMinutes,
        payableHours = ts.payableHours,
        payRateCents = ts.payRateCents,
        grossPayCents = ts.grossPayCents,
        currency = ts.currency,
        resolutionNote = ts.resolutionNote,
        approvedAtIso = ts.approvedAt,
        cachedAtEpochMs = now,
      )
    }
    cachedTimesheetDao.upsertAll(mapped)
    mapped
  }

  private fun ShiftResponse.toCachedEntity(
    site: WorkSiteResponse?,
    existing: CachedShiftEntity?,
    cachedAtMs: Long,
  ): CachedShiftEntity = CachedShiftEntity(
    shiftId = id.toString(),
    orgId = orgId.toString(),
    clientTenantId = clientTenantId.toString(),
    workSiteId = workSiteId.toString(),
    workSiteName = site?.name ?: existing?.workSiteName ?: "Work Site",
    geofenceLat = site?.latitude?.toDouble() ?: existing?.geofenceLat ?: 0.0,
    geofenceLng = site?.longitude?.toDouble() ?: existing?.geofenceLng ?: 0.0,
    geofenceRadiusMeters = site?.radiusMeters?.toDouble() ?: existing?.geofenceRadiusMeters ?: 100.0,
    assignedWorkerId = assignedWorkerId?.toString(),
    roleRequired = roleRequired,
    startsAtIso = startsAt,
    endsAtIso = endsAt,
    payRateCents = payRateCents,
    currency = currency,
    status = status.value,
    version = version,
    cachedAtEpochMs = cachedAtMs,
  )
}
