import CryptoKit
import Foundation
import ShiftPulse
import ShiftPulseContracts

/// Injectable software EC P-256 signer for iOS simulator and `macos-15` CI tests.
/// Lives exclusively in `ShiftPulseTests` so software-key signing is never compiled into production `.ipa` builds.
final class SoftwareDeviceKeySigner: DeviceKeySigner {
    let storageMode: DeviceKeyStorageMode = .softwareTest
    private let lock = NSLock()
    private var keys: [String: P256.Signing.PrivateKey] = [:]

    func getOrCreatePublicKeyPem(tag: String) throws -> String {
        lock.lock()
        defer { lock.unlock() }
        let key: P256.Signing.PrivateKey
        if let existing = keys[tag] {
            key = existing
        } else {
            key = P256.Signing.PrivateKey()
            keys[tag] = key
        }
        return key.publicKey.pemRepresentation
    }

    func sign(tag: String, payload: Data) throws -> String {
        lock.lock()
        let key = keys[tag]
        lock.unlock()
        guard let key else {
            throw DeviceKeySignerError.keyNotFound(tag)
        }
        let signature = try key.signature(for: payload)
        return signature.derRepresentation.base64EncodedString()
    }

    func hasKey(tag: String) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return keys[tag] != nil
    }

    func deleteKey(tag: String) {
        lock.lock()
        defer { lock.unlock() }
        keys.removeValue(forKey: tag)
    }

    func publicKey(for tag: String) -> P256.Signing.PublicKey? {
        lock.lock()
        defer { lock.unlock() }
        return keys[tag]?.publicKey
    }
}
