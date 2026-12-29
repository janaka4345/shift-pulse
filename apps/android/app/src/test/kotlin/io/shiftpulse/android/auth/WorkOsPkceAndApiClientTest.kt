package io.shiftpulse.android.auth

import io.shiftpulse.android.network.ShiftPulseNetworkFactory
import io.shiftpulse.contracts.models.Role
import kotlinx.coroutines.test.runTest
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.UUID

class WorkOsPkceAndApiClientTest {
  private lateinit var server: MockWebServer

  @Before
  fun setUp() {
    server = MockWebServer()
    server.start()
  }

  @After
  fun tearDown() {
    server.shutdown()
  }

  @Test
  fun `pkce generator builds S256 challenge and validates callback state`() {
    val pkce = PkceGenerator.generate()
    assertTrue(pkce.codeVerifier.length >= 43)
    assertEquals(PkceGenerator.computeCodeChallenge(pkce.codeVerifier), pkce.codeChallenge)

    val config = WorkOsPkceConfig(
      authorizeBaseUrl = "https://api.workos.com/user_management/authorize",
      tokenUrl = server.url("/user_management/authenticate").toString(),
      clientId = "client_shiftpulse_test",
      redirectUri = "shiftpulse://auth/callback",
    )
    val url = PkceGenerator.buildAuthorizationUrl(config, pkce, emailHint = "mateo@northgate.example")
    assertTrue(url.contains("code_challenge_method=S256"))
    assertTrue(url.contains("code_challenge=${pkce.codeChallenge}"))
    assertTrue(url.contains("state=${pkce.state}"))
    assertTrue(url.contains("login_hint=mateo%40northgate.example"))

    val validCode = PkceGenerator.parseCallbackQuery(
      mapOf("code" to "auth_code_123", "state" to pkce.state),
      expectedState = pkce.state,
    )
    assertEquals("auth_code_123", validCode.getOrThrow())

    val badState = PkceGenerator.parseCallbackQuery(
      mapOf("code" to "auth_code_123", "state" to "tampered"),
      expectedState = pkce.state,
    )
    assertTrue(badState.exceptionOrNull() is WorkOsAuthException.StateMismatch)
  }

  @Test
  fun `pkce token exchange stores bearer token and Retrofit consumes generated CurrentPrincipalResponse`() = runTest {
    val userId = UUID.fromString("01960000-0000-7000-8000-000000000010")
    val orgId = UUID.fromString("01960000-0000-7000-8000-000000000001")

    server.enqueue(
      MockResponse()
        .setResponseCode(200)
        .setBody(
          """
          {
            "access_token": "jwt-worker-token",
            "refresh_token": "refresh-worker-token",
            "expires_in": 600,
            "user": { "email": "mateo@northgate.example" }
          }
          """.trimIndent(),
        ),
    )
    server.enqueue(
      MockResponse()
        .setResponseCode(200)
        .setBody(
          """
          {
            "user_id": "$userId",
            "org_id": "$orgId",
            "role": "worker",
            "permissions": ["attendance:write", "shifts:read"],
            "email": "mateo@northgate.example"
          }
          """.trimIndent(),
        ),
    )

    val config = WorkOsPkceConfig(
      authorizeBaseUrl = "https://api.workos.com/user_management/authorize",
      tokenUrl = server.url("/user_management/authenticate").toString(),
      clientId = "client_shiftpulse_test",
      redirectUri = "shiftpulse://auth/callback",
    )
    val authClient = WorkOsAuthClient(config, OkHttpClient(), nowEpochSeconds = { 1_700_000_000L })
    val tokenStore = InMemoryTokenStore()

    val tokens = authClient.exchangeAuthorizationCode(code = "auth_code_123", codeVerifier = "verifier_abc")
    tokenStore.saveTokens(tokens)

    val api = ShiftPulseNetworkFactory.createApi(
      baseUrl = server.url("/").toString(),
      okHttpClient = ShiftPulseNetworkFactory.createOkHttpClient(tokenStore),
    )
    val principal = api.getCurrentPrincipal()

    assertEquals(userId, principal.userId)
    assertEquals(orgId, principal.orgId)
    assertEquals(Role.WORKER, principal.role)
    assertEquals("mateo@northgate.example", principal.email)

    val tokenRequest = server.takeRequest()
    assertEquals("/user_management/authenticate", tokenRequest.path)
    val meRequest = server.takeRequest()
    assertEquals("/api/v1/auth/me", meRequest.path)
    assertEquals("Bearer jwt-worker-token", meRequest.getHeader("Authorization"))
  }

  @Test
  fun `refreshSession surfaces InvalidGrant when WorkOS rejects expired refresh token`() = runTest {
    server.enqueue(
      MockResponse()
        .setResponseCode(400)
        .setBody("""{"error":"invalid_grant","error_description":"Refresh token revoked"}"""),
    )
    val config = WorkOsPkceConfig(
      authorizeBaseUrl = "https://api.workos.com/user_management/authorize",
      tokenUrl = server.url("/user_management/authenticate").toString(),
      clientId = "client_shiftpulse_test",
      redirectUri = "shiftpulse://auth/callback",
    )
    val authClient = WorkOsAuthClient(config, OkHttpClient())

    val failure = runCatching { authClient.refreshSession("expired-refresh-token") }.exceptionOrNull()
    assertTrue(failure is WorkOsAuthException.InvalidGrant)
  }
}
