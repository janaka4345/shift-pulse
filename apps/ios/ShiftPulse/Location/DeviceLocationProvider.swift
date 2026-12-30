import CoreLocation
import Foundation

public struct DeviceLocationSnapshot: Equatable, Sendable {
    public let lat: Double
    public let lng: Double
    public let accuracyMeters: Double?
    public let capturedAtEpochMs: Int64

    public init(
        lat: Double,
        lng: Double,
        accuracyMeters: Double?,
        capturedAtEpochMs: Int64 = Int64(Date().timeIntervalSince1970 * 1000)
    ) {
        self.lat = lat
        self.lng = lng
        self.accuracyMeters = accuracyMeters
        self.capturedAtEpochMs = capturedAtEpochMs
    }
}

@MainActor
public protocol LocationProviding: AnyObject {
    var hasLocationPermission: Bool { get }
    var currentLocation: DeviceLocationSnapshot? { get }
    var onUpdate: ((Bool, DeviceLocationSnapshot?) -> Void)? { get set }
    func requestWhenInUseAuthorization()
    func startUpdating()
    func stopUpdating()
}

/// CoreLocation "When In Use" bridge providing non-blocking live coordinates for outdoor geofence evaluation.
@MainActor
public final class CoreLocationDeviceProvider: NSObject, LocationProviding, CLLocationManagerDelegate {
    private let manager: CLLocationManager
    public private(set) var hasLocationPermission: Bool = false
    public private(set) var currentLocation: DeviceLocationSnapshot?
    public var onUpdate: ((Bool, DeviceLocationSnapshot?) -> Void)?

    public override init() {
        self.manager = CLLocationManager()
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBest
        manager.distanceFilter = 5
        refreshAuthorizationState()
    }

    public func requestWhenInUseAuthorization() {
        manager.requestWhenInUseAuthorization()
    }

    public func startUpdating() {
        refreshAuthorizationState()
        guard hasLocationPermission else { return }
        manager.startUpdatingLocation()
        manager.requestLocation()
    }

    public func stopUpdating() {
        manager.stopUpdatingLocation()
    }

    private func refreshAuthorizationState() {
        let status = manager.authorizationStatus
        hasLocationPermission = (status == .authorizedWhenInUse || status == .authorizedAlways)
        onUpdate?(hasLocationPermission, currentLocation)
    }

    nonisolated public func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        Task { @MainActor in
            self.refreshAuthorizationState()
            if self.hasLocationPermission {
                self.manager.startUpdatingLocation()
                self.manager.requestLocation()
            }
        }
    }

    nonisolated public func locationManager(
        _ manager: CLLocationManager,
        didUpdateLocations locations: [CLLocation]
    ) {
        guard let latest = locations.last else { return }
        let accuracy: Double? = latest.horizontalAccuracy >= 0 ? latest.horizontalAccuracy : nil
        let snapshot = DeviceLocationSnapshot(
            lat: latest.coordinate.latitude,
            lng: latest.coordinate.longitude,
            accuracyMeters: accuracy,
            capturedAtEpochMs: Int64(latest.timestamp.timeIntervalSince1970 * 1000)
        )
        Task { @MainActor in
            self.currentLocation = snapshot
            self.onUpdate?(self.hasLocationPermission, snapshot)
        }
    }

    nonisolated public func locationManager(
        _ manager: CLLocationManager,
        didFailWithError error: Error
    ) {
        // Non-blocking: keep existing location or nil so offline/indoor check-in remains allowed.
    }
}
