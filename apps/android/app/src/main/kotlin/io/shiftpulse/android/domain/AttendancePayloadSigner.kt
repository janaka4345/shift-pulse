package io.shiftpulse.android.domain

import io.shiftpulse.android.security.DeviceKeySigner
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID

/**
 * Builds the exact canonical sorted compact UTF-8 JSON payload expected by the backend
 * `canonical_attendance_payload()` and signs it with the enrolled EC P-256 device key.
 */
object AttendancePayloadSigner {

  fun canonicalAttendancePayload(
    eventId: UUID,
    shiftId: UUID,
    eventType: String,
    clientRecordedAt: Instant,
    monotonicUptimeMs: Long,
    lat: Double?,
    lng: Double?,
    accuracyMeters: Double?,
    biometricVerified: Boolean,
    deviceId: UUID,
    exceptionNote: String?,
  ): ByteArray {
    val normalizedIso = DateTimeFormatter.ISO_INSTANT.format(clientRecordedAt.atOffset(ZoneOffset.UTC))

    // Keys MUST stay strictly sorted alphabetically to match Python `json.dumps(..., sort_keys=True, separators=(",", ":"))`
    val ordered = linkedMapOf(
      "accuracy_meters" to (accuracyMeters?.let { JsonPrimitive(it) } ?: JsonNull),
      "biometric_verified" to JsonPrimitive(biometricVerified),
      "client_recorded_at" to JsonPrimitive(normalizedIso),
      "device_id" to JsonPrimitive(deviceId.toString()),
      "event_id" to JsonPrimitive(eventId.toString()),
      "event_type" to JsonPrimitive(eventType),
      "exception_note" to (exceptionNote?.let { JsonPrimitive(it) } ?: JsonNull),
      "lat" to (lat?.let { JsonPrimitive(it) } ?: JsonNull),
      "lng" to (lng?.let { JsonPrimitive(it) } ?: JsonNull),
      "monotonic_uptime_ms" to JsonPrimitive(monotonicUptimeMs),
      "shift_id" to JsonPrimitive(shiftId.toString()),
    )

    return JsonObject(ordered).toString().toByteArray(Charsets.UTF_8)
  }

  fun signAttendanceEvent(
    signer: DeviceKeySigner,
    keyAlias: String,
    eventId: UUID,
    shiftId: UUID,
    eventType: String,
    clientRecordedAt: Instant,
    monotonicUptimeMs: Long,
    lat: Double?,
    lng: Double?,
    accuracyMeters: Double?,
    biometricVerified: Boolean,
    deviceId: UUID,
    exceptionNote: String?,
  ): String {
    val payload = canonicalAttendancePayload(
      eventId = eventId,
      shiftId = shiftId,
      eventType = eventType,
      clientRecordedAt = clientRecordedAt,
      monotonicUptimeMs = monotonicUptimeMs,
      lat = lat,
      lng = lng,
      accuracyMeters = accuracyMeters,
      biometricVerified = biometricVerified,
      deviceId = deviceId,
      exceptionNote = exceptionNote,
    )
    return signer.sign(keyAlias, payload)
  }
}
