package io.shiftpulse.android.security

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import io.shiftpulse.contracts.models.DeviceKeyStorageMode
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.PublicKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap

/**
 * EC P-256 (SECP256R1) device key signer.
 * Production uses [AndroidKeystoreDeviceKeySigner] (non-exportable hardware-backed key);
 * JVM/CI tests inject [SoftwareDeviceKeySigner].
 */
interface DeviceKeySigner {
  val storageMode: DeviceKeyStorageMode
  fun getOrCreatePublicKeyPem(alias: String): String
  fun sign(alias: String, payload: ByteArray): String
  fun hasKey(alias: String): Boolean
  fun deleteKey(alias: String)
}

internal fun PublicKey.toPem(): String {
  val base64 = Base64.getMimeEncoder(64, "\n".toByteArray(Charsets.US_ASCII))
    .encodeToString(encoded)
  return "-----BEGIN PUBLIC KEY-----\n$base64\n-----END PUBLIC KEY-----\n"
}

class AndroidKeystoreDeviceKeySigner : DeviceKeySigner {
  override val storageMode: DeviceKeyStorageMode = DeviceKeyStorageMode.HARDWARE

  override fun getOrCreatePublicKeyPem(alias: String): String {
    val keyStore = loadKeyStore()
    val existingCert = keyStore.getCertificate(alias)
    if (existingCert != null) {
      return existingCert.publicKey.toPem()
    }

    val generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, ANDROID_KEYSTORE)
    val spec = KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_SIGN)
      .setAlgorithmParameterSpec(ECGenParameterSpec(CURVE_SECP256R1))
      .setDigests(KeyProperties.DIGEST_SHA256)
      .build()
    generator.initialize(spec)
    val keyPair = generator.generateKeyPair()
    return keyPair.public.toPem()
  }

  override fun sign(alias: String, payload: ByteArray): String {
    val keyStore = loadKeyStore()
    val privateKey = keyStore.getKey(alias, null) as? PrivateKey
      ?: error("Device signing key '$alias' is not enrolled in Android Keystore.")
    val signature = Signature.getInstance(SIGNATURE_ALGORITHM).apply {
      initSign(privateKey)
      update(payload)
    }.sign()
    return Base64.getEncoder().encodeToString(signature)
  }

  override fun hasKey(alias: String): Boolean = loadKeyStore().containsAlias(alias)

  override fun deleteKey(alias: String) {
    val keyStore = loadKeyStore()
    if (keyStore.containsAlias(alias)) {
      keyStore.deleteEntry(alias)
    }
  }

  private fun loadKeyStore(): KeyStore =
    KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }

  companion object {
    private const val ANDROID_KEYSTORE = "AndroidKeyStore"
    private const val CURVE_SECP256R1 = "secp256r1"
    private const val SIGNATURE_ALGORITHM = "SHA256withECDSA"
  }
}

/**
 * Injectable pure-JVM EC P-256 signer for unit and CI integration tests.
 * Never used in production builds.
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
