package io.shiftpulse.android.domain

import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

enum class GeofenceAssessmentStatus {
  WITHIN_BOUNDARY,
  OUTSIDE_BOUNDARY,
  POOR_ACCURACY,
  GPS_UNAVAILABLE,
}

data class GeofenceAssessment(
  val status: GeofenceAssessmentStatus,
  val distanceMeters: Double?,
  val accuracyMeters: Double?,
  val needsExceptionNotePrompt: Boolean,
)

object GeofenceMath {
  const val EARTH_RADIUS_METERS = 6_371_000.0
  const val MAX_GPS_ACCURACY_METERS = 100.0

  fun haversineDistanceMeters(
    lat1: Double,
    lng1: Double,
    lat2: Double,
    lng2: Double,
  ): Double {
    val phi1 = Math.toRadians(lat1)
    val phi2 = Math.toRadians(lat2)
    val deltaPhi = Math.toRadians(lat2 - lat1)
    val deltaLambda = Math.toRadians(lng2 - lng1)

    val a = sin(deltaPhi / 2.0).pow(2) +
      cos(phi1) * cos(phi2) * sin(deltaLambda / 2.0).pow(2)
    val c = 2.0 * asin(sqrt(a.coerceIn(0.0, 1.0)))
    return EARTH_RADIUS_METERS * c
  }

  fun evaluateGeofence(
    siteLat: Double,
    siteLng: Double,
    radiusMeters: Double,
    workerLat: Double?,
    workerLng: Double?,
    accuracyMeters: Double?,
  ): GeofenceAssessment {
    if (workerLat == null || workerLng == null) {
      return GeofenceAssessment(
        status = GeofenceAssessmentStatus.GPS_UNAVAILABLE,
        distanceMeters = null,
        accuracyMeters = accuracyMeters,
        needsExceptionNotePrompt = true,
      )
    }

    val distance = haversineDistanceMeters(siteLat, siteLng, workerLat, workerLng)

    if (accuracyMeters == null || accuracyMeters > MAX_GPS_ACCURACY_METERS) {
      return GeofenceAssessment(
        status = GeofenceAssessmentStatus.POOR_ACCURACY,
        distanceMeters = distance,
        accuracyMeters = accuracyMeters,
        needsExceptionNotePrompt = true,
      )
    }

    if (distance > radiusMeters) {
      return GeofenceAssessment(
        status = GeofenceAssessmentStatus.OUTSIDE_BOUNDARY,
        distanceMeters = distance,
        accuracyMeters = accuracyMeters,
        needsExceptionNotePrompt = true,
      )
    }

    return GeofenceAssessment(
      status = GeofenceAssessmentStatus.WITHIN_BOUNDARY,
      distanceMeters = distance,
      accuracyMeters = accuracyMeters,
      needsExceptionNotePrompt = false,
    )
  }
}
