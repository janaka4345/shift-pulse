import Foundation
import ShiftPulse
import ShiftPulseContracts
import Testing

@Suite(.serialized)
struct WorkOsPkceAndApiClientTests {

    @Test("PKCE generator builds RFC 7636 S256 challenge and validates callback state")
    func pkceGeneratorAndCallbackValidation() throws {
        let pkce = PkceGenerator.generate()
        #expect(pkce.codeVerifier.count >= 43)
        #expect(PkceGenerator.computeCodeChallenge(codeVerifier: pkce.codeVerifier) == pkce.codeChallenge)

        let config = WorkOsPkceConfig(
            authorizeBaseURL: URL(string: "https://api.workos.com/user_management/authorize")!,
            tokenURL: URL(string: "https://auth.shiftpulse.test/user_management/authenticate")!,
            clientId: "client_shiftpulse_test",
            redirectURI: "shiftpulse://auth/callback"
        )
        let authURL = PkceGenerator.buildAuthorizationURL(
            config: config,
            pkce: pkce,
            emailHint: "mateo@northgate.example"
        )
        let components = try #require(URLComponents(url: authURL, resolvingAgainstBaseURL: false))
        let query = Dictionary(
            uniqueKeysWithValues: (components.queryItems ?? []).compactMap { item in
                item.value.map { (item.name, $0) }
            }
        )
        #expect(query["code_challenge_method"] == "S256")
        #expect(query["code_challenge"] == pkce.codeChallenge)
        #expect(query["state"] == pkce.state)
        #expect(query["login_hint"] == "mateo@northgate.example")

        let callbackURL = URL(string: "shiftpulse://auth/callback?code=auth_code_123&state=\(pkce.state)")!
        let validCode = PkceGenerator.parseCallbackURL(callbackURL, expectedState: pkce.state)
        #expect(validCode == .success("auth_code_123"))

        let tamperedURL = URL(string: "shiftpulse://auth/callback?code=auth_code_123&state=tampered")!
        let badState = PkceGenerator.parseCallbackURL(tamperedURL, expectedState: pkce.state)
        #expect(badState == .failure(.stateMismatch))
    }

    @Test("PKCE token exchange stores bearer token and URLSession client decodes CurrentPrincipalResponse")
    func tokenExchangeAndCurrentPrincipalDecoding() async throws {
        MockURLProtocol.reset()
        let userId = UUID(uuidString: "01960000-0000-7000-8000-000000000010")!
        let orgId = UUID(uuidString: "01960000-0000-7000-8000-000000000001")!

        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "access_token": "jwt-worker-token",
                  "refresh_token": "refresh-worker-token",
                  "expires_in": 600,
                  "user": { "email": "mateo@northgate.example" }
                }
                """
            )
        )
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 200,
                json: """
                {
                  "user_id": "\(userId.uuidString.lowercased())",
                  "org_id": "\(orgId.uuidString.lowercased())",
                  "role": "worker",
                  "permissions": ["attendance:write", "shifts:read"],
                  "email": "mateo@northgate.example"
                }
                """
            )
        )

        let session = MockURLProtocol.makeSession()
        let config = WorkOsPkceConfig(
            authorizeBaseURL: URL(string: "https://api.workos.com/user_management/authorize")!,
            tokenURL: URL(string: "https://auth.shiftpulse.test/user_management/authenticate")!,
            clientId: "client_shiftpulse_test",
            redirectURI: "shiftpulse://auth/callback"
        )
        let authClient = WorkOsAuthClient(
            config: config,
            urlSession: session,
            nowEpochSeconds: { 1_700_000_000 }
        )
        let tokenStore = InMemoryTokenStore()

        let tokens = try await authClient.exchangeAuthorizationCode(
            code: "auth_code_123",
            codeVerifier: "verifier_abc"
        )
        tokenStore.saveTokens(tokens)

        let api = URLSessionShiftPulseApi(
            baseURL: URL(string: "https://api.shiftpulse.test")!,
            tokenStore: tokenStore,
            urlSession: session
        )
        let principal = try await api.getCurrentPrincipal()

        #expect(principal.userId == userId)
        #expect(principal.orgId == orgId)
        #expect(principal.role == .worker)
        #expect(principal.email == "mateo@northgate.example")

        let requests = MockURLProtocol.capturedRequests()
        #expect(requests.count == 2)
        #expect(requests[0].url.path == "/user_management/authenticate")
        #expect(requests[1].url.path == "/api/v1/auth/me")
        #expect(requests[1].headers["Authorization"] == "Bearer jwt-worker-token")
    }

    @Test("refreshSession surfaces invalidGrant when WorkOS rejects expired refresh token")
    func refreshSessionInvalidGrant() async throws {
        MockURLProtocol.reset()
        MockURLProtocol.enqueue(
            StubHTTPResponse(
                statusCode: 400,
                json: #"{"error":"invalid_grant","error_description":"Refresh token revoked"}"#
            )
        )

        let session = MockURLProtocol.makeSession()
        let config = WorkOsPkceConfig(
            authorizeBaseURL: URL(string: "https://api.workos.com/user_management/authorize")!,
            tokenURL: URL(string: "https://auth.shiftpulse.test/user_management/authenticate")!,
            clientId: "client_shiftpulse_test",
            redirectURI: "shiftpulse://auth/callback"
        )
        let authClient = WorkOsAuthClient(config: config, urlSession: session)

        await #expect(throws: WorkOsAuthError.invalidGrant) {
            _ = try await authClient.refreshSession(refreshToken: "expired-refresh-token")
        }
    }
}
