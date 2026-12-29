import CryptoKit
import Foundation
import Security

public struct AuthTokens: Codable, Equatable, Sendable {
    public let accessToken: String
    public let refreshToken: String?
    public let expiresAtEpochSeconds: Int64
    public let userEmail: String?

    public init(
        accessToken: String,
        refreshToken: String?,
        expiresAtEpochSeconds: Int64,
        userEmail: String? = nil
    ) {
        self.accessToken = accessToken
        self.refreshToken = refreshToken
        self.expiresAtEpochSeconds = expiresAtEpochSeconds
        self.userEmail = userEmail
    }
}

public protocol TokenStore: AnyObject {
    func readTokens() -> AuthTokens?
    func saveTokens(_ tokens: AuthTokens)
    func clearTokens()
}

public final class InMemoryTokenStore: TokenStore {
    private let lock = NSLock()
    private var cached: AuthTokens?

    public init(initial: AuthTokens? = nil) {
        self.cached = initial
    }

    public func readTokens() -> AuthTokens? {
        lock.lock()
        defer { lock.unlock() }
        return cached
    }

    public func saveTokens(_ tokens: AuthTokens) {
        lock.lock()
        defer { lock.unlock() }
        cached = tokens
    }

    public func clearTokens() {
        lock.lock()
        defer { lock.unlock() }
        cached = nil
    }
}

/// Stores WorkOS session tokens securely in the iOS Keychain (never in UserDefaults).
public final class KeychainTokenStore: TokenStore {
    private let service: String
    private let account: String

    public init(
        service: String = "io.shiftpulse.worker.auth",
        account: String = "workos_session_tokens_v1"
    ) {
        self.service = service
        self.account = account
    }

    public func readTokens() -> AuthTokens? {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        guard status == errSecSuccess, let data = item as? Data else {
            return nil
        }
        return try? JSONDecoder().decode(AuthTokens.self, from: data)
    }

    public func saveTokens(_ tokens: AuthTokens) {
        guard let data = try? JSONEncoder().encode(tokens) else { return }
        clearTokens()
        let attributes: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]
        SecItemAdd(attributes as CFDictionary, nil)
    }

    public func clearTokens() {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
        ]
        SecItemDelete(query as CFDictionary)
    }
}

public struct PkceChallenge: Equatable, Sendable {
    public let codeVerifier: String
    public let codeChallenge: String
    public let state: String

    public init(codeVerifier: String, codeChallenge: String, state: String) {
        self.codeVerifier = codeVerifier
        self.codeChallenge = codeChallenge
        self.state = state
    }
}

public struct WorkOsPkceConfig: Equatable, Sendable {
    public let authorizeBaseURL: URL
    public let tokenURL: URL
    public let clientId: String
    public let redirectURI: String

    public init(
        authorizeBaseURL: URL,
        tokenURL: URL,
        clientId: String,
        redirectURI: String
    ) {
        self.authorizeBaseURL = authorizeBaseURL
        self.tokenURL = tokenURL
        self.clientId = clientId
        self.redirectURI = redirectURI
    }

    public static let `default` = WorkOsPkceConfig(
        authorizeBaseURL: URL(string: "https://api.workos.com/user_management/authorize")!,
        tokenURL: URL(string: "https://api.workos.com/user_management/authenticate")!,
        clientId: "client_shiftpulse_mobile",
        redirectURI: "shiftpulse://auth/callback"
    )
}

public enum WorkOsAuthError: Error, LocalizedError, Equatable {
    case stateMismatch
    case missingAuthorizationCode
    case invalidGrant
    case oauthError(code: String, detail: String)
    case networkFailure(statusCode: Int, detail: String)

    public var errorDescription: String? {
        switch self {
        case .stateMismatch:
            return "Sign-in session could not be verified. Please try again."
        case .missingAuthorizationCode:
            return "Sign-in was interrupted. Please try again."
        case .invalidGrant:
            return "Your sign-in session expired. Please sign in again."
        case let .oauthError(_, detail):
            return detail
        case let .networkFailure(_, detail):
            return detail
        }
    }
}

public enum PkceGenerator {
    public static func generate() -> PkceChallenge {
        let verifier = randomBase64URL(byteCount: 32)
        let challenge = computeCodeChallenge(codeVerifier: verifier)
        let state = randomBase64URL(byteCount: 24)
        return PkceChallenge(
            codeVerifier: verifier,
            codeChallenge: challenge,
            state: state
        )
    }

    public static func computeCodeChallenge(codeVerifier: String) -> String {
        let digest = SHA256.hash(data: Data(codeVerifier.utf8))
        return base64URLEncode(Data(digest))
    }

    public static func buildAuthorizationURL(
        config: WorkOsPkceConfig,
        pkce: PkceChallenge,
        emailHint: String? = nil
    ) -> URL {
        var components = URLComponents(url: config.authorizeBaseURL, resolvingAgainstBaseURL: false)!
        var items = components.queryItems ?? []
        items.append(contentsOf: [
            URLQueryItem(name: "client_id", value: config.clientId),
            URLQueryItem(name: "redirect_uri", value: config.redirectURI),
            URLQueryItem(name: "response_type", value: "code"),
            URLQueryItem(name: "provider", value: "authkit"),
            URLQueryItem(name: "code_challenge", value: pkce.codeChallenge),
            URLQueryItem(name: "code_challenge_method", value: "S256"),
            URLQueryItem(name: "state", value: pkce.state),
        ])
        if let hint = emailHint?.trimmingCharacters(in: .whitespacesAndNewlines), !hint.isEmpty {
            items.append(URLQueryItem(name: "login_hint", value: hint))
        }
        components.queryItems = items
        return components.url!
    }

    public static func parseCallbackURL(
        _ url: URL,
        expectedState: String
    ) -> Result<String, WorkOsAuthError> {
        let components = URLComponents(url: url, resolvingAgainstBaseURL: false)
        var params: [String: String] = [:]
        for item in components?.queryItems ?? [] {
            if let value = item.value {
                params[item.name] = value
            }
        }
        return parseCallbackQuery(params, expectedState: expectedState)
    }

    public static func parseCallbackQuery(
        _ queryParameters: [String: String],
        expectedState: String
    ) -> Result<String, WorkOsAuthError> {
        if let error = queryParameters["error"], !error.isEmpty {
            let description = queryParameters["error_description"] ?? "Sign-in could not be completed."
            return .failure(.oauthError(code: error, detail: description))
        }
        guard queryParameters["state"] == expectedState else {
            return .failure(.stateMismatch)
        }
        guard let code = queryParameters["code"], !code.isEmpty else {
            return .failure(.missingAuthorizationCode)
        }
        return .success(code)
    }

    private static func randomBase64URL(byteCount: Int) -> String {
        var bytes = [UInt8](repeating: 0, count: byteCount)
        let status = SecRandomCopyBytes(kSecRandomDefault, byteCount, &bytes)
        if status != errSecSuccess {
            for index in bytes.indices {
                bytes[index] = UInt8.random(in: 0 ... 255)
            }
        }
        return base64URLEncode(Data(bytes))
    }

    private static func base64URLEncode(_ data: Data) -> String {
        data.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }
}
