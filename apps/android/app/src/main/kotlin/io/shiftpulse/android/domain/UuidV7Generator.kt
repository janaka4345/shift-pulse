package io.shiftpulse.android.domain

import java.security.SecureRandom
import java.util.UUID

/**
 * RFC 9562 UUIDv7 generator: 48-bit Unix epoch milliseconds + version 7 + variant 2 + 74 random bits.
 */
object UuidV7Generator {
  private val random = SecureRandom()

  fun generate(nowEpochMs: Long = System.currentTimeMillis()): UUID {
    val randBytes = ByteArray(10)
    random.nextBytes(randBytes)

    // 48-bit timestamp in bits 63..16, version 0x7 in bits 15..12, 12 random bits in 11..0
    val randA = ((randBytes[0].toLong() and 0x0F) shl 8) or (randBytes[1].toLong() and 0xFF)
    val msb = ((nowEpochMs and 0xFFFFFFFFFFFFL) shl 16) or (0x7L shl 12) or randA

    // Variant 0b10 in bits 63..62, 62 random bits in 61..0
    var lsb = 0L
    for (i in 2 until 10) {
      lsb = (lsb shl 8) or (randBytes[i].toLong() and 0xFF)
    }
    lsb = (lsb and 0x3FFFFFFFFFFFFFFFL) or Long.MIN_VALUE

    return UUID(msb, lsb)
  }
}
