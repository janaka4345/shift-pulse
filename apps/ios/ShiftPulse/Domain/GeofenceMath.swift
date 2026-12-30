import Foundation

public enum GeofenceAssessmentStatus: String, Equatable, Sendable {
    case withinBoundary = "WITHIN_BOUNDARY"
    case outsideBoundary = "OUTSIDE_BOUNDARY"
    case poorAccuracy = "POOR_ACCURACY"
    case gpsUnavailable = "GPS_UNAVAILABLE"
}

public struct GeofenceAssessment: Equatable, Sendable {
    public let status: GeofenceAssessmentStatus
    public let distanceMeters: Double?
    public let accuracyMeters: Double?
    public let needsExceptionNotePrompt: Bool

    public init(
        status: GeofenceAssessmentStatus,
        distanceMeters: Double?,
        accuracyMeters: Double?,
        needsExceptionNotePrompt: Bool
    ) {
        self.status = status
        self.distanceMeters = distanceMeters
        self.accuracyMeters = accuracyMeters
        self.needsExceptionNotePrompt = needsExceptionNotePrompt
    }
}

/// Pure Haversine geofence math matching backend `shiftpulse_api.slices.tenancy.domain.haversine_distance_meters`.
public enum GeofenceMath {
    public static let earthRadiusMeters: Double = 6_371_000.0
    public static let maxGpsAccuracyMeters: Double = 100.0

    public static func haversineDistanceMeters(
        lat1: Double,
        lng1: Double,
        lat2: Double,
        lng2: Double
    ) -> Double {
        let phi1 = lat1 * .pi / 180.0
        let phi2 = lat2 * .pi / 180.0
        let deltaPhi = (lat2 - lat1) * .pi / 180.0
        let deltaLambda = (lng2 - lng1) * .pi / 180.0

        let sinHalfPhi = sin(deltaPhi / 2.0)
        let sinHalfLambda = sin(deltaLambda / 2.0)
        let a = sinHalfPhi * sinHalfPhi + cos(phi1) * cos(phi2) * sinHalfLambda * sinHalfLambda
        let clampedA = min(max(a, 0.0), 1.0)
        let c = 2.0 * asin(sqrt(clampedA))
        return earthRadiusMeters * c
    }

    public static func evaluateGeofence(
        siteLat: Double,
        siteLng: Double,
        radiusMeters: Double,
        workerLat: Double?,
        workerLng: Double?,
        accuracyMeters: Double?
    ) -> GeofenceAssessment {
        guard let workerLat, let workerLng else {
            return GeofenceAssessment(
                status: .gpsUnavailable,
                distanceMeters: nil,
                accuracyMeters: accuracyMeters,
                needsExceptionNotePrompt: true
            )
        }

        let distance = haversineDistanceMeters(
            lat1: siteLat,
            lng1: siteLng,
            lat2: workerLat,
            lng2: workerLng
        )

        guard let accuracyMeters, accuracyMeters >= 0, accuracyMeters <= maxGpsAccuracyMeters else {
            return GeofenceAssessment(
                status: .poorAccuracy,
                distanceMeters: distance,
                accuracyMeters: accuracyMeters,
                needsExceptionNotePrompt: true
            )
        }

        if distance > radiusMeters {
            return GeofenceAssessment(
                status: .outsideBoundary,
                distanceMeters: distance,
                accuracyMeters: accuracyMeters,
                needsExceptionNotePrompt: true
            )
        }

        return GeofenceAssessment(
            status: .withinBoundary,
            distanceMeters: distance,
            accuracyMeters: accuracyMeters,
            needsExceptionNotePrompt: false
        )
    }
}
