package io.shiftpulse.android.auth

import io.shiftpulse.android.network.ShiftPulseJson
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

@Serializable
private data class PkceTokenExchangeRequest(
  @SerialName("client_id") val clientId: String,
  @SerialName("grant_type") val grantType: String,
  val code: String? = null,
  @SerialName("code_verifier") val codeVerifier: String? = null,
  @SerialName("refresh_token") val refreshToken: String? = null,
)

@Serializable
private data class WorkOsTokenResponse(
  @SerialName("access_token") val accessToken: String,
  @SerialName("refresh_token") val refreshToken: String? = null,
  @SerialName("expires_in") val expiresIn: Long = 600L,
  val user: WorkOsUserSummary? = null,
)

@Serializable
private data class WorkOsUserSummary(
  val email: String? = null,
)

@Serializable
private data class WorkOsErrorBody(
  val error: String? = null,
  @SerialName("error_description") val errorDescription: String? = null,
)

class WorkOsAuthClient(
  private val config: WorkOsPkceConfig,
  private val okHttpClient: OkHttpClient,
  private val nowEpochSeconds: () -> Long = { System.currentTimeMillis() / 1000L },
) {
  suspend fun exchangeAuthorizationCode(
    code: String,
    codeVerifier: String,
  ): AuthTokens = executeTokenRequest(
    PkceTokenExchangeRequest(
      clientId = config.clientId,
      grantType = "authorization_code",
      code = code,
      codeVerifier = codeVerifier,
    ),
  )

  suspend fun refreshSession(refreshToken: String): AuthTokens = executeTokenRequest(
    PkceTokenExchangeRequest(
      clientId = config.clientId,
      grantType = "refresh_token",
      refreshToken = refreshToken,
    ),
  )

  private suspend fun executeTokenRequest(payload: PkceTokenExchangeRequest): AuthTokens =
    withContext(Dispatchers.IO) {
      val jsonBody = ShiftPulseJson.encodeToString(PkceTokenExchangeRequest.serializer(), payload)
      val request = Request.Builder()
        .url(config.tokenUrl)
        .post(jsonBody.toRequestBody("application/json".toMediaType()))
        .build()

      okHttpClient.newCall(request).execute().use { response ->
        val rawBody = response.body?.string().orEmpty()
        if (!response.isSuccessful) {
          val parsedError = runCatching {
            ShiftPulseJson.decodeFromString(WorkOsErrorBody.serializer(), rawBody)
          }.getOrNull()
          if (parsedError?.error == "invalid_grant") {
            throw WorkOsAuthException.InvalidGrant
          }
          throw WorkOsAuthException.NetworkFailure(
            statusCode = response.code,
            detail = parsedError?.errorDescription ?: "Unable to complete sign-in right now. Please try again.",
          )
        }

        val tokenResponse = ShiftPulseJson.decodeFromString(WorkOsTokenResponse.serializer(), rawBody)
        AuthTokens(
          accessToken = tokenResponse.accessToken,
          refreshToken = tokenResponse.refreshToken,
          expiresAtEpochSeconds = nowEpochSeconds() + tokenResponse.expiresIn,
          userEmail = tokenResponse.user?.email,
        )
      }
    }
}
