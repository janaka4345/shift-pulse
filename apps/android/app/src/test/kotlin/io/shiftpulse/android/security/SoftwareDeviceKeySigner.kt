package io.shiftpulse.android.security

import io.shiftpulse.contracts.models.DeviceKeyStorageMode
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.PublicKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap

/**
 * Injectable pure-JVM EC P-256 signer for unit and CI integration tests.
 * Lives exclusively in `src/test` so software-key signing is never compiled into production APKs.
 */
class SoftwareDeviceKeySigner : DeviceKeySigner {
  override val storageMode: DeviceKeyStorageMode = DeviceKeyStorageMode.SOFTWARE_TEST
  private val keyPairs = ConcurrentHashMap<String, KeyPair>()

  override fun getOrCreatePublicKeyPem(alias: String): String {
    val pair = keyPairs.computeIfAbsent(alias) { generateEcP256KeyPair() }
    return pair.public.toPem()
  }

  override fun sign(alias: String, payload: ByteArray): String {
    val pair = keyPairs[alias] ?: error("Software test key '$alias' has not been generated.")
    val signature = Signature.getInstance("SHA256withECDSA").apply {
      initSign(pair.private)
      update(payload)
    }.sign()
    return Base64.getEncoder().encodeToString(signature)
  }

  override fun hasKey(alias: String): Boolean = keyPairs.containsKey(alias)

  override fun deleteKey(alias: String) {
    keyPairs.remove(alias)
  }

  fun publicKeyFor(alias: String): PublicKey? = keyPairs[alias]?.public

  private fun generateEcP256KeyPair(): KeyPair {
    val generator = KeyPairGenerator.getInstance("EC")
    generator.initialize(ECGenParameterSpec("secp256r1"))
    return generator.generateKeyPair()
  }
}
