import Foundation
import Security
import ShiftPulseContracts

public enum DeviceKeySignerError: Error, LocalizedError {
    case keyGenerationFailed(String)
    case keyNotFound(String)
    case publicKeyExportFailed
    case signingFailed(String)

    public var errorDescription: String? {
        switch self {
        case .keyGenerationFailed:
            return "Unable to set up verified check-in on this phone. Please try again."
        case .keyNotFound:
            return "Please sign in again to activate verified check-in on this phone."
        case .publicKeyExportFailed:
            return "Unable to verify this phone for check-ins. Please try again."
        case .signingFailed:
            return "Unable to verify your check-in right now. Please try again."
        }
    }
}

/// EC P-256 (SECP256R1) device key signer.
/// Production uses `SecureEnclaveDeviceKeySigner` (non-exportable hardware-backed Secure Enclave key);
/// CI tests inject `SoftwareDeviceKeySigner` from the `ShiftPulseTests` target.
public protocol DeviceKeySigner {
    var storageMode: DeviceKeyStorageMode { get }
    func getOrCreatePublicKeyPem(tag: String) throws -> String
    func sign(tag: String, payload: Data) throws -> String
    func hasKey(tag: String) -> Bool
    func deleteKey(tag: String)
}

/// Encodes a 65-byte ANSI X9.63 uncompressed EC P-256 public key into standard SPKI PEM format.
public enum EcP256PemEncoder {
    private static let spkiHeader: [UInt8] = [
        0x30, 0x59, 0x30, 0x13, 0x06, 0x07, 0x2A, 0x86,
        0x48, 0xCE, 0x3D, 0x02, 0x01, 0x06, 0x08, 0x2A,
        0x86, 0x48, 0xCE, 0x3D, 0x03, 0x01, 0x07, 0x03,
        0x42, 0x00,
    ]

    public static func encodeX963PublicKeyToPem(_ x963Data: Data) -> String {
        var der = Data(spkiHeader)
        der.append(x963Data)
        let base64 = der.base64EncodedString(options: [.lineLength64Characters, .endLineWithLineFeed])
        return "-----BEGIN PUBLIC KEY-----\n\(base64)\n-----END PUBLIC KEY-----\n"
    }
}

/// Hardware-backed non-exportable EC P-256 signer backed by Apple's Secure Enclave.
public final class SecureEnclaveDeviceKeySigner: DeviceKeySigner {
    public let storageMode: DeviceKeyStorageMode = .hardware

    public init() {}

    public func getOrCreatePublicKeyPem(tag: String) throws -> String {
        let privateKey: SecKey
        if let existing = copyPrivateKey(tag: tag) {
            privateKey = existing
        } else {
            privateKey = try createSecureEnclaveKey(tag: tag)
        }
        return try exportPublicKeyPem(from: privateKey)
    }

    public func sign(tag: String, payload: Data) throws -> String {
        guard let privateKey = copyPrivateKey(tag: tag) else {
            throw DeviceKeySignerError.keyNotFound(tag)
        }
        var error: Unmanaged<CFError>?
        guard let signature = SecKeyCreateSignature(
            privateKey,
            .ecdsaSignatureMessageX962SHA256,
            payload as CFData,
            &error
        ) as Data? else {
            let detail = error?.takeRetainedValue().localizedDescription ?? "unknown error"
            throw DeviceKeySignerError.signingFailed(detail)
        }
        return signature.base64EncodedString()
    }

    public func hasKey(tag: String) -> Bool {
        copyPrivateKey(tag: tag) != nil
    }

    public func deleteKey(tag: String) {
        let query: [String: Any] = [
            kSecClass as String: kSecClassKey,
            kSecAttrApplicationTag as String: Data(tag.utf8),
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
        ]
        SecItemDelete(query as CFDictionary)
    }

    private func copyPrivateKey(tag: String) -> SecKey? {
        let query: [String: Any] = [
            kSecClass as String: kSecClassKey,
            kSecAttrApplicationTag as String: Data(tag.utf8),
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
            kSecReturnRef as String: true,
        ]
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        guard status == errSecSuccess, let key = item else { return nil }
        return (key as! SecKey)
    }

    private func createSecureEnclaveKey(tag: String) throws -> SecKey {
        var accessError: Unmanaged<CFError>?
        guard let accessControl = SecAccessControlCreateWithFlags(
            kCFAllocatorDefault,
            kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
            .privateKeyUsage,
            &accessError
        ) else {
            let detail = accessError?.takeRetainedValue().localizedDescription ?? "access control error"
            throw DeviceKeySignerError.keyGenerationFailed(detail)
        }

        let attributes: [String: Any] = [
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
            kSecAttrKeySizeInBits as String: 256,
            kSecAttrTokenID as String: kSecAttrTokenIDSecureEnclave,
            kSecPrivateKeyAttrs as String: [
                kSecAttrIsPermanent as String: true,
                kSecAttrApplicationTag as String: Data(tag.utf8),
                kSecAttrAccessControl as String: accessControl,
            ],
        ]

        var keyError: Unmanaged<CFError>?
        guard let privateKey = SecKeyCreateRandomKey(attributes as CFDictionary, &keyError) else {
            let detail = keyError?.takeRetainedValue().localizedDescription ?? "Secure Enclave unavailable"
            throw DeviceKeySignerError.keyGenerationFailed(detail)
        }
        return privateKey
    }

    private func exportPublicKeyPem(from privateKey: SecKey) throws -> String {
        guard let publicKey = SecKeyCopyPublicKey(privateKey) else {
            throw DeviceKeySignerError.publicKeyExportFailed
        }
        var exportError: Unmanaged<CFError>?
        guard let x963Data = SecKeyCopyExternalRepresentation(publicKey, &exportError) as Data? else {
            throw DeviceKeySignerError.publicKeyExportFailed
        }
        return EcP256PemEncoder.encodeX963PublicKeyToPem(x963Data)
    }
}
