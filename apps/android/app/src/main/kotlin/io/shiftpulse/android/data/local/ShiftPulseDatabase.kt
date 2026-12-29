package io.shiftpulse.android.data.local

import androidx.room.ColumnInfo
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.RoomDatabase
import androidx.room.TypeConverter
import androidx.room.TypeConverters
import androidx.room.Upsert
import kotlinx.coroutines.flow.Flow

/**
 * Symmetric offline outbox states shared between Android Room and iOS SwiftData.
 */
enum class OutboxState {
  PENDING,
  SYNCING,
  ACCEPTED,
  CONFLICT_FLAGGED,
  AUTH_REQUIRED,
}

@Entity(
  tableName = "cached_shifts",
  indices = [Index(value = ["starts_at_iso"]), Index(value = ["status"])],
)
data class CachedShiftEntity(
  @PrimaryKey
  @ColumnInfo(name = "shift_id")
  val shiftId: String,
  @ColumnInfo(name = "org_id")
  val orgId: String,
  @ColumnInfo(name = "client_tenant_id")
  val clientTenantId: String,
  @ColumnInfo(name = "work_site_id")
  val workSiteId: String,
  @ColumnInfo(name = "work_site_name")
  val workSiteName: String,
  @ColumnInfo(name = "geofence_lat")
  val geofenceLat: Double,
  @ColumnInfo(name = "geofence_lng")
  val geofenceLng: Double,
  @ColumnInfo(name = "geofence_radius_meters")
  val geofenceRadiusMeters: Double,
  @ColumnInfo(name = "assigned_worker_id")
  val assignedWorkerId: String?,
  @ColumnInfo(name = "role_required")
  val roleRequired: String,
  @ColumnInfo(name = "starts_at_iso")
  val startsAtIso: String,
  @ColumnInfo(name = "ends_at_iso")
  val endsAtIso: String,
  @ColumnInfo(name = "pay_rate_cents")
  val payRateCents: Int,
  @ColumnInfo(name = "currency")
  val currency: String,
  @ColumnInfo(name = "status")
  val status: String,
  @ColumnInfo(name = "version")
  val version: Int,
  @ColumnInfo(name = "cached_at_epoch_ms")
  val cachedAtEpochMs: Long,
)

@Entity(
  tableName = "device_key_records",
  indices = [Index(value = ["user_id", "org_id"])],
)
data class DeviceKeyRecordEntity(
  @PrimaryKey
  @ColumnInfo(name = "device_id")
  val deviceId: String,
  @ColumnInfo(name = "org_id")
  val orgId: String,
  @ColumnInfo(name = "user_id")
  val userId: String,
  @ColumnInfo(name = "device_identifier")
  val deviceIdentifier: String,
  @ColumnInfo(name = "key_alias")
  val keyAlias: String,
  @ColumnInfo(name = "public_key_pem")
  val publicKeyPem: String,
  @ColumnInfo(name = "storage_mode")
  val storageMode: String,
  @ColumnInfo(name = "is_active")
  val isActive: Boolean,
  @ColumnInfo(name = "enrolled_at_iso")
  val enrolledAtIso: String,
)

@Entity(
  tableName = "pending_attendance_events",
  indices = [Index(value = ["outbox_state"]), Index(value = ["shift_id"])],
)
data class PendingAttendanceEventEntity(
  @PrimaryKey
  @ColumnInfo(name = "event_id")
  val eventId: String,
  @ColumnInfo(name = "shift_id")
  val shiftId: String,
  @ColumnInfo(name = "event_type")
  val eventType: String,
  @ColumnInfo(name = "outbox_state")
  val outboxState: OutboxState,
  @ColumnInfo(name = "client_recorded_at_iso")
  val clientRecordedAtIso: String,
  @ColumnInfo(name = "server_received_at_iso")
  val serverReceivedAtIso: String? = null,
  @ColumnInfo(name = "monotonic_uptime_ms")
  val monotonicUptimeMs: Long,
  @ColumnInfo(name = "lat")
  val lat: Double? = null,
  @ColumnInfo(name = "lng")
  val lng: Double? = null,
  @ColumnInfo(name = "accuracy_meters")
  val accuracyMeters: Double? = null,
  @ColumnInfo(name = "biometric_verified")
  val biometricVerified: Boolean,
  @ColumnInfo(name = "device_id")
  val deviceId: String,
  @ColumnInfo(name = "signature_base64")
  val signatureBase64: String,
  @ColumnInfo(name = "exception_note")
  val exceptionNote: String? = null,
  @ColumnInfo(name = "conflict_reasons_csv")
  val conflictReasonsCsv: String? = null,
  @ColumnInfo(name = "attempt_count")
  val attemptCount: Int = 0,
  @ColumnInfo(name = "created_at_epoch_ms")
  val createdAtEpochMs: Long,
)

class ShiftPulseTypeConverters {
  @TypeConverter
  fun fromOutboxState(value: OutboxState): String = value.name

  @TypeConverter
  fun toOutboxState(value: String): OutboxState = OutboxState.valueOf(value)
}

@Dao
interface CachedShiftDao {
  @Query("SELECT * FROM cached_shifts ORDER BY starts_at_iso ASC")
  fun observeAll(): Flow<List<CachedShiftEntity>>

  @Query("SELECT * FROM cached_shifts ORDER BY starts_at_iso ASC")
  suspend fun listAll(): List<CachedShiftEntity>

  @Query("SELECT * FROM cached_shifts WHERE shift_id = :shiftId LIMIT 1")
  suspend fun findById(shiftId: String): CachedShiftEntity?

  @Upsert
  suspend fun upsertAll(shifts: List<CachedShiftEntity>)

  @Query("DELETE FROM cached_shifts")
  suspend fun clearAll()
}

@Dao
interface DeviceKeyDao {
  @Query("SELECT * FROM device_key_records WHERE user_id = :userId AND org_id = :orgId AND is_active = 1 LIMIT 1")
  suspend fun findActiveForUser(userId: String, orgId: String): DeviceKeyRecordEntity?

  @Query("SELECT * FROM device_key_records WHERE is_active = 1 LIMIT 1")
  fun observeActive(): Flow<DeviceKeyRecordEntity?>

  @Upsert
  suspend fun upsert(record: DeviceKeyRecordEntity)

  @Query("UPDATE device_key_records SET is_active = 0 WHERE user_id = :userId")
  suspend fun deactivateAllForUser(userId: String)
}

@Dao
interface PendingAttendanceEventDao {
  @Query("SELECT * FROM pending_attendance_events ORDER BY created_at_epoch_ms DESC")
  fun observeAll(): Flow<List<PendingAttendanceEventEntity>>

  @Query("SELECT * FROM pending_attendance_events WHERE outbox_state IN (:states) ORDER BY created_at_epoch_ms ASC")
  suspend fun listByStates(states: List<OutboxState>): List<PendingAttendanceEventEntity>

  @Query("SELECT * FROM pending_attendance_events WHERE event_id = :eventId LIMIT 1")
  suspend fun findById(eventId: String): PendingAttendanceEventEntity?

  @Upsert
  suspend fun upsert(event: PendingAttendanceEventEntity)

  @Query(
    """
    UPDATE pending_attendance_events
    SET outbox_state = :newState,
        server_received_at_iso = COALESCE(:serverReceivedAtIso, server_received_at_iso),
        conflict_reasons_csv = COALESCE(:conflictReasonsCsv, conflict_reasons_csv),
        attempt_count = attempt_count + :incrementAttempts
    WHERE event_id = :eventId
    """,
  )
  suspend fun updateState(
    eventId: String,
    newState: OutboxState,
    serverReceivedAtIso: String? = null,
    conflictReasonsCsv: String? = null,
    incrementAttempts: Int = 0,
  )

  @Query(
    """
    UPDATE pending_attendance_events
    SET outbox_state = 'AUTH_REQUIRED'
    WHERE outbox_state IN ('PENDING', 'SYNCING')
    """,
  )
  suspend fun markPendingAsAuthRequired()
}

@Database(
  entities = [
    CachedShiftEntity::class,
    DeviceKeyRecordEntity::class,
    PendingAttendanceEventEntity::class,
  ],
  version = 1,
  exportSchema = false,
)
@TypeConverters(ShiftPulseTypeConverters::class)
abstract class ShiftPulseDatabase : RoomDatabase() {
  abstract fun cachedShiftDao(): CachedShiftDao
  abstract fun deviceKeyDao(): DeviceKeyDao
  abstract fun pendingAttendanceEventDao(): PendingAttendanceEventDao
}
