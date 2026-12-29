package io.shiftpulse.android.data.local

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Generates and stores a random 32-byte SQLCipher database passphrase wrapped by a
 * non-exportable Android Keystore AES-256-GCM key.
 */
class DatabasePassphraseProvider(
  context: Context,
  private val keyAlias: String = DEFAULT_KEY_ALIAS,
  prefsName: String = DEFAULT_PREFS_NAME,
) {
  private val prefs = context.applicationContext.getSharedPreferences(prefsName, Context.MODE_PRIVATE)

  fun getOrCreatePassphrase(): ByteArray {
    val existing = prefs.getString(KEY_WRAPPED_PASSPHRASE, null)
    if (existing != null) {
      val decrypted = runCatching { decrypt(existing) }.getOrNull()
      if (decrypted != null && decrypted.size == PASSPHRASE_BYTES) {
        return decrypted
      }
    }
    val fresh = ByteArray(PASSPHRASE_BYTES).also(SecureRandom()::nextBytes)
    prefs.edit().putString(KEY_WRAPPED_PASSPHRASE, encrypt(fresh)).apply()
    return fresh
  }

  private fun encrypt(plaintext: ByteArray): String {
    val cipher = Cipher.getInstance(TRANSFORMATION)
    cipher.init(Cipher.ENCRYPT_MODE, getOrCreateSecretKey())
    val iv = cipher.iv
    val ciphertext = cipher.doFinal(plaintext)
    val combined = ByteArray(iv.size + ciphertext.size)
    System.arraycopy(iv, 0, combined, 0, iv.size)
    System.arraycopy(ciphertext, 0, combined, iv.size, ciphertext.size)
    return Base64.getEncoder().encodeToString(combined)
  }

  private fun decrypt(encoded: String): ByteArray {
    val combined = Base64.getDecoder().decode(encoded)
    require(combined.size > GCM_IV_BYTES)
    val iv = combined.copyOfRange(0, GCM_IV_BYTES)
    val ciphertext = combined.copyOfRange(GCM_IV_BYTES, combined.size)
    val cipher = Cipher.getInstance(TRANSFORMATION)
    cipher.init(Cipher.DECRYPT_MODE, getOrCreateSecretKey(), GCMParameterSpec(GCM_TAG_BITS, iv))
    return cipher.doFinal(ciphertext)
  }

  private fun getOrCreateSecretKey(): SecretKey {
    val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
    val existing = keyStore.getKey(keyAlias, null) as? SecretKey
    if (existing != null) return existing

    val keyGenerator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
    val spec = KeyGenParameterSpec.Builder(
      keyAlias,
      KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
    )
      .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
      .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
      .setKeySize(256)
      .build()
    keyGenerator.init(spec)
    return keyGenerator.generateKey()
  }

  companion object {
    private const val ANDROID_KEYSTORE = "AndroidKeyStore"
    private const val DEFAULT_KEY_ALIAS = "shiftpulse_room_db_aes_v1"
    private const val DEFAULT_PREFS_NAME = "shiftpulse_db_security"
    private const val KEY_WRAPPED_PASSPHRASE = "wrapped_db_passphrase"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val GCM_IV_BYTES = 12
    private const val GCM_TAG_BITS = 128
    private const val PASSPHRASE_BYTES = 32
  }
}
