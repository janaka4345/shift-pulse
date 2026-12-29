import Foundation

private struct PkceTokenExchangeRequest: Encodable {
    let clientId: String
    let grantType: String
    let code: String?
    let codeVerifier: String?
    let refreshToken: String?

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case grantType = "grant_type"
        case code
        case codeVerifier = "code_verifier"
        case refreshToken = "refresh_token"
    }
}

private struct WorkOsTokenResponse: Decodable {
    let accessToken: String
    let refreshToken: String?
    let expiresIn: Int64?
    let user: WorkOsUserSummary?

    enum CodingKeys: String, CodingKey {
        case accessToken = "access_token"
        case refreshToken = "refresh_token"
        case expiresIn = "expires_in"
        case user
    }
}

private struct WorkOsUserSummary: Decodable {
    let email: String?
}

private struct WorkOsErrorBody: Decodable {
    let error: String?
    let errorDescription: String?

    enum CodingKeys: String, CodingKey {
        case error
        case errorDescription = "error_description"
    }
}

public protocol WorkOsAuthServicing {
    func exchangeAuthorizationCode(code: String, codeVerifier: String) async throws -> AuthTokens
    func refreshSession(refreshToken: String) async throws -> AuthTokens
}

public final class WorkOsAuthClient: WorkOsAuthServicing {
    private let config: WorkOsPkceConfig
    private let urlSession: URLSession
    private let nowEpochSeconds: () -> Int64

    public init(
        config: WorkOsPkceConfig,
        urlSession: URLSession = .shared,
        nowEpochSeconds: @escaping () -> Int64 = { Int64(Date().timeIntervalSince1970) }
    ) {
        self.config = config
        self.urlSession = urlSession
        self.nowEpochSeconds = nowEpochSeconds
    }

    public func exchangeAuthorizationCode(
        code: String,
        codeVerifier: String
    ) async throws -> AuthTokens {
        try await executeTokenRequest(
            PkceTokenExchangeRequest(
                clientId: config.clientId,
                grantType: "authorization_code",
                code: code,
                codeVerifier: codeVerifier,
                refreshToken: nil
            )
        )
    }

    public func refreshSession(refreshToken: String) async throws -> AuthTokens {
        try await executeTokenRequest(
            PkceTokenExchangeRequest(
                clientId: config.clientId,
                grantType: "refresh_token",
                code: nil,
                codeVerifier: nil,
                refreshToken: refreshToken
            )
        )
    }

    private func executeTokenRequest(_ payload: PkceTokenExchangeRequest) async throws -> AuthTokens {
        var request = URLRequest(url: config.tokenURL)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.httpBody = try JSONEncoder().encode(payload)

        let (data, response) = try await urlSession.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw WorkOsAuthError.networkFailure(
                statusCode: 0,
                detail: "Unable to complete sign-in right now. Please try again."
            )
        }

        guard (200 ..< 300).contains(http.statusCode) else {
            let parsedError = try? JSONDecoder().decode(WorkOsErrorBody.self, from: data)
            if parsedError?.error == "invalid_grant" {
                throw WorkOsAuthError.invalidGrant
            }
            throw WorkOsAuthError.networkFailure(
                statusCode: http.statusCode,
                detail: parsedError?.errorDescription
                    ?? "Unable to complete sign-in right now. Please try again."
            )
        }

        let tokenResponse = try JSONDecoder().decode(WorkOsTokenResponse.self, from: data)
        let expiresIn = tokenResponse.expiresIn ?? 600
        return AuthTokens(
            accessToken: tokenResponse.accessToken,
            refreshToken: tokenResponse.refreshToken,
            expiresAtEpochSeconds: nowEpochSeconds() + expiresIn,
            userEmail: tokenResponse.user?.email
        )
    }
}
