package io.shiftpulse.android.auth

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import io.shiftpulse.android.network.ShiftPulseJson
import kotlinx.serialization.Serializable
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

@Serializable
data class AuthTokens(
  val accessToken: String,
  val refreshToken: String?,
  val expiresAtEpochSeconds: Long,
  val userEmail: String? = null,
)

interface TokenStore {
  fun readTokens(): AuthTokens?
  fun saveTokens(tokens: AuthTokens)
  fun clearTokens()
}

class InMemoryTokenStore(initial: AuthTokens? = null) : TokenStore {
  @Volatile
  private var cached: AuthTokens? = initial

  override fun readTokens(): AuthTokens? = cached

  override fun saveTokens(tokens: AuthTokens) {
    cached = tokens
  }

  override fun clearTokens() {
    cached = null
  }
}

/**
 * Encrypts WorkOS session tokens at rest using a non-exportable Android Keystore AES-256-GCM key.
 */
class AndroidKeystoreTokenStore(
  context: Context,
  private val keyAlias: String = DEFAULT_KEY_ALIAS,
  prefsName: String = DEFAULT_PREFS_NAME,
) : TokenStore {
  private val prefs = context.applicationContext.getSharedPreferences(prefsName, Context.MODE_PRIVATE)

  override fun readTokens(): AuthTokens? {
    val encoded = prefs.getString(KEY_PAYLOAD, null) ?: return null
    return runCatching {
      val combined = Base64.getDecoder().decode(encoded)
      if (combined.size <= GCM_IV_BYTES) return null
      val iv = combined.copyOfRange(0, GCM_IV_BYTES)
      val ciphertext = combined.copyOfRange(GCM_IV_BYTES, combined.size)
      val cipher = Cipher.getInstance(TRANSFORMATION)
      cipher.init(Cipher.DECRYPT_MODE, getOrCreateSecretKey(), GCMParameterSpec(GCM_TAG_BITS, iv))
      val plaintext = cipher.doFinal(ciphertext).toString(Charsets.UTF_8)
      ShiftPulseJson.decodeFromString(AuthTokens.serializer(), plaintext)
    }.getOrNull()
  }

  override fun saveTokens(tokens: AuthTokens) {
    val plaintext = ShiftPulseJson.encodeToString(AuthTokens.serializer(), tokens).toByteArray(Charsets.UTF_8)
    val cipher = Cipher.getInstance(TRANSFORMATION)
    cipher.init(Cipher.ENCRYPT_MODE, getOrCreateSecretKey())
    val iv = cipher.iv
    val ciphertext = cipher.doFinal(plaintext)
    val combined = ByteArray(iv.size + ciphertext.size)
    System.arraycopy(iv, 0, combined, 0, iv.size)
    System.arraycopy(ciphertext, 0, combined, iv.size, ciphertext.size)
    val encoded = Base64.getEncoder().encodeToString(combined)
    prefs.edit().putString(KEY_PAYLOAD, encoded).apply()
  }

  override fun clearTokens() {
    prefs.edit().remove(KEY_PAYLOAD).apply()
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
    private const val DEFAULT_KEY_ALIAS = "shiftpulse_token_store_aes_v1"
    private const val DEFAULT_PREFS_NAME = "shiftpulse_secure_tokens"
    private const val KEY_PAYLOAD = "encrypted_auth_tokens"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val GCM_IV_BYTES = 12
    private const val GCM_TAG_BITS = 128
  }
}

data class PkceChallenge(
  val codeVerifier: String,
  val codeChallenge: String,
  val state: String,
)

data class WorkOsPkceConfig(
  val authorizeBaseUrl: String,
  val tokenUrl: String,
  val clientId: String,
  val redirectUri: String,
)

object PkceGenerator {
  private val secureRandom = SecureRandom()
  private val urlEncoder = Base64.getUrlEncoder().withoutPadding()

  fun generate(): PkceChallenge {
    val verifierBytes = ByteArray(32).also(secureRandom::nextBytes)
    val stateBytes = ByteArray(24).also(secureRandom::nextBytes)
    val verifier = urlEncoder.encodeToString(verifierBytes)
    val challenge = computeCodeChallenge(verifier)
    val state = urlEncoder.encodeToString(stateBytes)
    return PkceChallenge(
      codeVerifier = verifier,
      codeChallenge = challenge,
      state = state,
    )
  }

  fun computeCodeChallenge(codeVerifier: String): String {
    val digest = MessageDigest.getInstance("SHA-256")
      .digest(codeVerifier.toByteArray(Charsets.US_ASCII))
    return urlEncoder.encodeToString(digest)
  }

  fun buildAuthorizationUrl(
    config: WorkOsPkceConfig,
    pkce: PkceChallenge,
    emailHint: String? = null,
  ): String {
    val params = linkedMapOf(
      "client_id" to config.clientId,
      "redirect_uri" to config.redirectUri,
      "response_type" to "code",
      "provider" to "authkit",
      "code_challenge" to pkce.codeChallenge,
      "code_challenge_method" to "S256",
      "state" to pkce.state,
    )
    if (!emailHint.isNullOrBlank()) {
      params["login_hint"] = emailHint.trim()
    }
    val query = params.entries.joinToString("&") { (k, v) ->
      "${java.net.URLEncoder.encode(k, "UTF-8")}=${java.net.URLEncoder.encode(v, "UTF-8")}"
    }
    val separator = if (config.authorizeBaseUrl.contains("?")) "&" else "?"
    return "${config.authorizeBaseUrl}$separator$query"
  }

  fun parseCallbackQuery(
    queryParameters: Map<String, String?>,
    expectedState: String,
  ): Result<String> {
    val error = queryParameters["error"]
    if (!error.isNullOrBlank()) {
      val description = queryParameters["error_description"] ?: "Sign-in could not be completed."
      return Result.failure(WorkOsAuthException.OAuthError(error, description))
    }
    val returnedState = queryParameters["state"]
    if (returnedState != expectedState) {
      return Result.failure(WorkOsAuthException.StateMismatch)
    }
    val code = queryParameters["code"]
    if (code.isNullOrBlank()) {
      return Result.failure(WorkOsAuthException.MissingAuthorizationCode)
    }
    return Result.success(code)
  }
}

sealed class WorkOsAuthException(message: String) : Exception(message) {
  data object StateMismatch : WorkOsAuthException("Sign-in session could not be verified. Please try again.")
  data object MissingAuthorizationCode : WorkOsAuthException("Sign-in did not return an authorization code.")
  data object InvalidGrant : WorkOsAuthException("Your sign-in session expired. Please sign in again.")
  data class OAuthError(val code: String, val detail: String) : WorkOsAuthException(detail)
  data class NetworkFailure(val statusCode: Int, val detail: String) : WorkOsAuthException(detail)
}
