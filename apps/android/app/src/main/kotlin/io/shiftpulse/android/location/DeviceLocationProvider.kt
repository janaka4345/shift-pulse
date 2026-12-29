package io.shiftpulse.android.location

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Looper
import androidx.core.content.ContextCompat
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow

data class DeviceLocationSnapshot(
  val lat: Double,
  val lng: Double,
  val accuracyMeters: Double?,
  val capturedAtEpochMs: Long,
)

object DeviceLocationProvider {

  fun hasLocationPermission(context: Context): Boolean {
    val fine = ContextCompat.checkSelfPermission(
      context,
      Manifest.permission.ACCESS_FINE_LOCATION,
    ) == PackageManager.PERMISSION_GRANTED
    val coarse = ContextCompat.checkSelfPermission(
      context,
      Manifest.permission.ACCESS_COARSE_LOCATION,
    ) == PackageManager.PERMISSION_GRANTED
    return fine || coarse
  }

  @SuppressLint("MissingPermission")
  fun observeLocation(context: Context): Flow<DeviceLocationSnapshot?> = callbackFlow {
    if (!hasLocationPermission(context)) {
      trySend(null)
      awaitClose { }
      return@callbackFlow
    }

    val manager = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager
    if (manager == null) {
      trySend(null)
      awaitClose { }
      return@callbackFlow
    }

    fun emitLocation(location: Location) {
      trySend(
        DeviceLocationSnapshot(
          lat = location.latitude,
          lng = location.longitude,
          accuracyMeters = if (location.hasAccuracy()) location.accuracy.toDouble() else null,
          capturedAtEpochMs = location.time,
        ),
      )
    }

    val providers = listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
      .filter { runCatching { manager.isProviderEnabled(it) }.getOrDefault(false) }

    val bestLastKnown = providers
      .mapNotNull { provider -> runCatching { manager.getLastKnownLocation(provider) }.getOrNull() }
      .maxByOrNull { it.time }

    if (bestLastKnown != null) {
      emitLocation(bestLastKnown)
    } else {
      trySend(null)
    }

    val listener = LocationListener { location -> emitLocation(location) }

    providers.forEach { provider ->
      runCatching {
        manager.requestLocationUpdates(
          provider,
          3_000L,
          5f,
          listener,
          Looper.getMainLooper(),
        )
      }
    }

    awaitClose {
      runCatching { manager.removeUpdates(listener) }
    }
  }
}
