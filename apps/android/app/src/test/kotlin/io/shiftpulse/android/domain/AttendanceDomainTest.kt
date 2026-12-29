package io.shiftpulse.android.domain

import io.shiftpulse.android.data.local.OutboxState
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.util.UUID

class AttendanceDomainTest {

  @Test
  fun `haversine distance matches known coordinates and evaluates within vs outside boundary`() {
    // Same point -> 0m
    val zero = GeofenceMath.haversineDistanceMeters(37.7749, -122.4194, 37.7749, -122.4194)
    assertEquals(0.0, zero, 0.01)

    // ~111m north (0.001 deg latitude)
    val approx111m = GeofenceMath.haversineDistanceMeters(37.7749, -122.4194, 37.7759, -122.4194)
    assertTrue("Expected ~111m, got $approx111m", approx111m in 110.0..112.5)

    val inside = GeofenceMath.evaluateGeofence(
      siteLat = 37.7749,
      siteLng = -122.4194,
      radiusMeters = 100.0,
      workerLat = 37.7751,
      workerLng = -122.4194,
      accuracyMeters = 15.0,
    )
    assertEquals(GeofenceAssessmentStatus.WITHIN_BOUNDARY, inside.status)
    assertFalse(inside.needsExceptionNotePrompt)

    val outside = GeofenceMath.evaluateGeofence(
      siteLat = 37.7749,
      siteLng = -122.4194,
      radiusMeters = 100.0,
      workerLat = 37.7765,
      workerLng = -122.4194,
      accuracyMeters = 15.0,
    )
    assertEquals(GeofenceAssessmentStatus.OUTSIDE_BOUNDARY, outside.status)
    assertTrue(outside.needsExceptionNotePrompt)

    val poorAccuracy = GeofenceMath.evaluateGeofence(
      siteLat = 37.7749,
      siteLng = -122.4194,
      radiusMeters = 100.0,
      workerLat = 37.7749,
      workerLng = -122.4194,
      accuracyMeters = 145.0,
    )
    assertEquals(GeofenceAssessmentStatus.POOR_ACCURACY, poorAccuracy.status)
    assertTrue(poorAccuracy.needsExceptionNotePrompt)

    val unavailable = GeofenceMath.evaluateGeofence(
      siteLat = 37.7749,
      siteLng = -122.4194,
      radiusMeters = 100.0,
      workerLat = null,
      workerLng = null,
      accuracyMeters = null,
    )
    assertEquals(GeofenceAssessmentStatus.GPS_UNAVAILABLE, unavailable.status)
    assertNull(unavailable.distanceMeters)
    assertTrue(unavailable.needsExceptionNotePrompt)
  }

  @Test
  fun `UuidV7Generator produces RFC 9562 version 7 variant 2 monotonically ordered UUIDs`() {
    val first = UuidV7Generator.generate(nowEpochMs = 1_798_530_000_000L)
    val second = UuidV7Generator.generate(nowEpochMs = 1_798_530_000_500L)

    assertEquals(7, first.version())
    assertEquals(2, first.variant())
    assertEquals(7, second.version())
    assertEquals(2, second.variant())
    assertTrue("Later timestamp UUIDv7 should sort after earlier one", second.toString() > first.toString())
  }

  @Test
  fun `canonicalAttendancePayload matches backend sorted compact JSON byte-for-byte`() {
    val eventId = UUID.fromString("01960000-0000-7000-8000-000000000201")
    val shiftId = UUID.fromString("01960000-0000-7000-8000-000000000101")
    val deviceId = UUID.fromString("01960000-0000-7000-8000-000000000099")

    val payload = AttendancePayloadSigner.canonicalAttendancePayload(
      eventId = eventId,
      shiftId = shiftId,
      eventType = "CHECK_IN",
      clientRecordedAt = Instant.parse("2026-12-29T08:00:00Z"),
      monotonicUptimeMs = 12345L,
      lat = 37.7749,
      lng = -122.4194,
      accuracyMeters = 12.5,
      biometricVerified = true,
      deviceId = deviceId,
      exceptionNote = null,
    )

    val expected = """{"accuracy_meters":12.5,"biometric_verified":true,"client_recorded_at":"2026-12-29T08:00:00Z","device_id":"01960000-0000-7000-8000-000000000099","event_id":"01960000-0000-7000-8000-000000000201","event_type":"CHECK_IN","exception_note":null,"lat":37.7749,"lng":-122.4194,"monotonic_uptime_ms":12345,"shift_id":"01960000-0000-7000-8000-000000000101"}"""
    assertEquals(expected, payload.toString(Charsets.UTF_8))

    // Sub-second Instants truncate cleanly to whole seconds and non-ASCII notes escape to \uXXXX
    val nonAsciiPayload = AttendancePayloadSigner.canonicalAttendancePayload(
      eventId = eventId,
      shiftId = shiftId,
      eventType = "CHECK_IN",
      clientRecordedAt = Instant.parse("2026-12-29T08:00:00.987654321Z"),
      monotonicUptimeMs = 12345L,
      lat = null,
      lng = null,
      accuracyMeters = null,
      biometricVerified = true,
      deviceId = deviceId,
      exceptionNote = "Café dock",
    ).toString(Charsets.UTF_8)
    assertTrue(nonAsciiPayload.contains("\"client_recorded_at\":\"2026-12-29T08:00:00Z\""))
    assertTrue(nonAsciiPayload.contains("\"exception_note\":\"Caf\\u00e9 dock\""))
  }

  @Test
  fun `computeSyncBanner classifies Needs Attention, Uploading, and All Synced accurately`() {
    val allSynced = SyncBannerPolicy.compute(emptyList())
    assertEquals(SyncBannerLevel.ALL_SYNCED, allSynced.level)
    assertEquals("All Synced", allSynced.label)

    val uploading = SyncBannerPolicy.compute(
      listOf(sampleEvent(OutboxState.SYNCING)),
    )
    assertEquals(SyncBannerLevel.UPLOADING, uploading.level)
    assertEquals("Uploading", uploading.label)

    val pendingOffline = SyncBannerPolicy.compute(
      listOf(sampleEvent(OutboxState.PENDING)),
    )
    assertEquals(SyncBannerLevel.NEEDS_ATTENTION, pendingOffline.level)
    assertEquals("Needs Attention", pendingOffline.label)

    val conflict = SyncBannerPolicy.compute(
      listOf(sampleEvent(OutboxState.CONFLICT_FLAGGED)),
    )
    assertEquals(SyncBannerLevel.NEEDS_ATTENTION, conflict.level)
    assertEquals(1, conflict.conflictCount)

    val authRequired = SyncBannerPolicy.compute(
      listOf(sampleEvent(OutboxState.AUTH_REQUIRED)),
    )
    assertEquals(SyncBannerLevel.NEEDS_ATTENTION, authRequired.level)
    assertEquals(1, authRequired.authRequiredCount)
  }

  private fun sampleEvent(state: OutboxState) = PendingAttendanceEventEntity(
    eventId = UUID.randomUUID().toString(),
    shiftId = "01960000-0000-7000-8000-000000000101",
    eventType = "CHECK_IN",
    outboxState = state,
    clientRecordedAtIso = "2026-12-29T08:00:00Z",
    monotonicUptimeMs = 1000L,
    biometricVerified = true,
    deviceId = "01960000-0000-7000-8000-000000000099",
    signatureBase64 = "sig",
    createdAtEpochMs = 1_798_530_000_000L,
  )
}
