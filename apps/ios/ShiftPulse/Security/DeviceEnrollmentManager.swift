import Foundation
import ShiftPulseContracts

@MainActor
public final class DeviceEnrollmentManager {
    public nonisolated static let defaultKeyTag = "io.shiftpulse.worker.ec.p256.v1"
    public nonisolated static let platformIOS = "ios"

    private let api: ShiftPulseApi
    private let deviceKeySigner: DeviceKeySigner
    private let localStore: ShiftPulseLocalStore

    public init(
        api: ShiftPulseApi,
        deviceKeySigner: DeviceKeySigner,
        localStore: ShiftPulseLocalStore
    ) {
        self.api = api
        self.deviceKeySigner = deviceKeySigner
        self.localStore = localStore
    }

    /// Ensures the signed-in Worker has a non-exportable EC P-256 key enrolled via `POST /api/v1/devices`
    /// and persisted in SwiftData as `DeviceKeyRecord`.
    public func ensureDeviceEnrolled(
        userId: UUID,
        orgId: UUID,
        deviceIdentifier: String,
        keyTag: String = DeviceEnrollmentManager.defaultKeyTag
    ) async throws -> DeviceKeyRecord {
        if let existing = try localStore.findActiveDeviceKey(
            userId: userId.uuidString.lowercased(),
            orgId: orgId.uuidString.lowercased()
        ), deviceKeySigner.hasKey(tag: existing.keyTag) {
            return existing
        }

        let publicKeyPem = try deviceKeySigner.getOrCreatePublicKeyPem(tag: keyTag)
        let response = try await api.registerDevice(
            DeviceRegisterRequest(
                deviceIdentifier: deviceIdentifier,
                platform: Self.platformIOS,
                publicKeyPem: publicKeyPem,
                storageMode: deviceKeySigner.storageMode
            )
        )

        let isoFormatter = ISO8601DateFormatter()
        isoFormatter.formatOptions = [.withInternetDateTime]

        let record = DeviceKeyRecord(
            deviceId: response.id.uuidString.lowercased(),
            orgId: response.orgId.uuidString.lowercased(),
            userId: response.userId.uuidString.lowercased(),
            deviceIdentifier: response.deviceIdentifier,
            keyTag: keyTag,
            publicKeyPem: publicKeyPem,
            storageMode: response.storageMode.rawValue,
            isActive: response.isActive,
            enrolledAtIso: isoFormatter.string(from: response.enrolledAt)
        )

        try localStore.deactivateDeviceKeys(forUserId: response.userId.uuidString.lowercased())
        try localStore.upsertDeviceKey(record)
        return record
    }
}
