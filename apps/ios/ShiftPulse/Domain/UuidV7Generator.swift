import Foundation
import Security

/// RFC 9562 UUIDv7 generator: 48-bit Unix epoch milliseconds + version 7 + variant 2 + 74 random bits.
public enum UuidV7Generator {
    public static func generate(
        nowEpochMs: Int64 = Int64(Date().timeIntervalSince1970 * 1000)
    ) -> UUID {
        var randBytes = [UInt8](repeating: 0, count: 10)
        let status = SecRandomCopyBytes(kSecRandomDefault, randBytes.count, &randBytes)
        if status != errSecSuccess {
            var rng = SystemRandomNumberGenerator()
            for index in randBytes.indices {
                randBytes[index] = UInt8.random(in: UInt8.min ... UInt8.max, using: &rng)
            }
        }

        let ts = UInt64(bitPattern: max(0, nowEpochMs))
        let b0 = UInt8((ts >> 40) & 0xFF)
        let b1 = UInt8((ts >> 32) & 0xFF)
        let b2 = UInt8((ts >> 24) & 0xFF)
        let b3 = UInt8((ts >> 16) & 0xFF)
        let b4 = UInt8((ts >> 8) & 0xFF)
        let b5 = UInt8(ts & 0xFF)

        // Version 0x7 in upper nibble of byte 6
        let b6 = 0x70 | (randBytes[0] & 0x0F)
        let b7 = randBytes[1]

        // RFC 9562 variant 0b10 in top two bits of byte 8
        let b8 = 0x80 | (randBytes[2] & 0x3F)
        let b9 = randBytes[3]
        let b10 = randBytes[4]
        let b11 = randBytes[5]
        let b12 = randBytes[6]
        let b13 = randBytes[7]
        let b14 = randBytes[8]
        let b15 = randBytes[9]

        return UUID(uuid: (b0, b1, b2, b3, b4, b5, b6, b7, b8, b9, b10, b11, b12, b13, b14, b15))
    }
}
