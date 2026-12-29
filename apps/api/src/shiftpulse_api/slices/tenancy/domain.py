"""Pure-Python tenancy domain types: circular Geofence validation and Haversine math."""

from __future__ import annotations

import math
from dataclasses import dataclass

EARTH_RADIUS_METERS = 6_371_000.0
MIN_GEOFENCE_RADIUS_METERS = 1
MAX_GEOFENCE_RADIUS_METERS = 50_000


class GeofenceValidationError(ValueError):
    """Raised when circular Geofence coordinates or radius violate bounds."""


@dataclass(frozen=True, slots=True)
class Geofence:
    """Circular geographic boundary around a Work Site."""

    latitude: float
    longitude: float
    radius_meters: int

    def __post_init__(self) -> None:
        if not math.isfinite(self.latitude) or not (-90.0 <= self.latitude <= 90.0):
            raise GeofenceValidationError("latitude must be between -90 and 90 degrees.")
        if not math.isfinite(self.longitude) or not (-180.0 <= self.longitude <= 180.0):
            raise GeofenceValidationError("longitude must be between -180 and 180 degrees.")
        if not (MIN_GEOFENCE_RADIUS_METERS <= self.radius_meters <= MAX_GEOFENCE_RADIUS_METERS):
            raise GeofenceValidationError(
                f"radius_meters must be between {MIN_GEOFENCE_RADIUS_METERS} "
                f"and {MAX_GEOFENCE_RADIUS_METERS}."
            )


def haversine_distance_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def is_within_geofence(geofence: Geofence, *, latitude: float, longitude: float) -> bool:
    """Return True if `(latitude, longitude)` lies on or inside `geofence.radius_meters`."""
    return (
        haversine_distance_meters(geofence.latitude, geofence.longitude, latitude, longitude)
        <= geofence.radius_meters
    )
