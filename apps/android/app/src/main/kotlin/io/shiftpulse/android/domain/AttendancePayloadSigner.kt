package io.shiftpulse.android.domain

import io.shiftpulse.android.security.DeviceKeySigner
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.UUID

/**
 * Builds the exact canonical sorted compact ASCII UTF-8 JSON payload expected by the backend
 * `canonical_attendance_payload()` (`json.dumps(..., sort_keys=True, separators=(",", ":"))`)
 * and signs it with the enrolled EC P-256 device key.
 */
object AttendancePayloadSigner {

  /**
   * Truncates timestamps to whole seconds in UTC (`YYYY-MM-DDTHH:MM:SSZ`) so Kotlin and Python
   * `datetime.astimezone(UTC).isoformat().replace("+00:00", "Z")` serialize identically.
   */
  fun normalizeRecordedAt(instant: Instant): Instant = instant.truncatedTo(ChronoUnit.SECONDS)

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
    val normalizedIso = DateTimeFormatter.ISO_INSTANT.format(
      normalizeRecordedAt(clientRecordedAt).atOffset(ZoneOffset.UTC),
    )

    // Keys MUST stay strictly sorted alphabetically to match Python `json.dumps(..., sort_keys=True, separators=(",", ":"))`
    val json = buildString {
      append('{')
      append("\"accuracy_meters\":"); append(accuracyMeters?.toString() ?: "null"); append(',')
      append("\"biometric_verified\":"); append(biometricVerified); append(',')
      append("\"client_recorded_at\":"); appendJsonAsciiString(normalizedIso); append(',')
      append("\"device_id\":"); appendJsonAsciiString(deviceId.toString()); append(',')
      append("\"event_id\":"); appendJsonAsciiString(eventId.toString()); append(',')
      append("\"event_type\":"); appendJsonAsciiString(eventType); append(',')
      append("\"exception_note\":")
      if (exceptionNote == null) append("null") else appendJsonAsciiString(exceptionNote)
      append(',')
      append("\"lat\":"); append(lat?.toString() ?: "null"); append(',')
      append("\"lng\":"); append(lng?.toString() ?: "null"); append(',')
      append("\"monotonic_uptime_ms\":"); append(monotonicUptimeMs); append(',')
      append("\"shift_id\":"); appendJsonAsciiString(shiftId.toString())
      append('}')
    }

    return json.toByteArray(Charsets.UTF_8)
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

  private fun StringBuilder.appendJsonAsciiString(value: String) {
    append('"')
    for (ch in value) {
      when (ch) {
        '"' -> append("\\\"")
        '\\' -> append("\\\\")
        '\b' -> append("\\b")
        '\u000C' -> append("\\f")
        '\n' -> append("\\n")
        '\r' -> append("\\r")
        '\t' -> append("\\t")
        else -> {
          if (ch.code in 0x20..0x7E) {
            append(ch)
          } else {
            append(String.format("\\u%04x", ch.code))
          }
        }
      }
    }
    append('"')
  }
}
