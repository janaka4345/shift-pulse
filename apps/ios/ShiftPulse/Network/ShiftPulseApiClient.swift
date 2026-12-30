import Foundation
import ShiftPulseContracts

public enum ShiftPulseApiError: Error, LocalizedError, Equatable {
    case invalidResponse
    case unauthorized
    case httpStatus(code: Int, detail: String)

    public var errorDescription: String? {
        switch self {
        case .invalidResponse:
            return "Unable to reach ShiftPulse right now. Please try again."
        case .unauthorized:
            return "Your sign-in session expired. Please sign in again."
        case let .httpStatus(_, detail):
            return detail
        }
    }
}

public protocol ShiftPulseApi {
    func getHealth() async throws -> HealthResponse
    func getCurrentPrincipal() async throws -> CurrentPrincipalResponse
    func registerDevice(_ request: DeviceRegisterRequest) async throws -> DeviceResponse
    func listShifts() async throws -> ShiftListResponse
    func listWorkSites() async throws -> WorkSiteListResponse
    func claimShift(shiftId: String) async throws -> ShiftResponse
    func listTimesheets() async throws -> TimesheetListResponse
    func syncAttendance(_ request: AttendanceSyncBatchRequest) async throws -> AttendanceSyncBatchResponse
}

/// Hand-written `URLSession` client consuming the generated `ShiftPulseContracts` Swift `Codable` DTOs.
public final class URLSessionShiftPulseApi: ShiftPulseApi {
    private let baseURL: URL
    private let urlSession: URLSession
    private let tokenStore: TokenStore
    private let encoder: JSONEncoder
    private let decoder: JSONDecoder

    public init(
        baseURL: URL,
        tokenStore: TokenStore,
        urlSession: URLSession = .shared
    ) {
        self.baseURL = baseURL
        self.tokenStore = tokenStore
        self.urlSession = urlSession
        self.encoder = ShiftPulseCoding.makeEncoder()
        self.decoder = ShiftPulseCoding.makeDecoder()
    }

    public func getHealth() async throws -> HealthResponse {
        try await send(method: "GET", path: "api/health", body: Optional<Int>.none)
    }

    public func getCurrentPrincipal() async throws -> CurrentPrincipalResponse {
        try await send(method: "GET", path: "api/v1/auth/me", body: Optional<Int>.none)
    }

    public func registerDevice(_ request: DeviceRegisterRequest) async throws -> DeviceResponse {
        try await send(method: "POST", path: "api/v1/devices", body: request)
    }

    public func listShifts() async throws -> ShiftListResponse {
        try await send(method: "GET", path: "api/v1/shifts", body: Optional<Int>.none)
    }

    public func listWorkSites() async throws -> WorkSiteListResponse {
        try await send(method: "GET", path: "api/v1/work-sites", body: Optional<Int>.none)
    }

    public func claimShift(shiftId: String) async throws -> ShiftResponse {
        try await send(method: "POST", path: "api/v1/shifts/\(shiftId)/claim", body: Optional<Int>.none)
    }

    public func listTimesheets() async throws -> TimesheetListResponse {
        try await send(method: "GET", path: "api/v1/timesheets", body: Optional<Int>.none)
    }

    public func syncAttendance(_ request: AttendanceSyncBatchRequest) async throws -> AttendanceSyncBatchResponse {
        try await send(method: "POST", path: "api/v1/sync/attendance", body: request)
    }

    private func send<RequestBody: Encodable, ResponseBody: Decodable>(
        method: String,
        path: String,
        body: RequestBody?
    ) async throws -> ResponseBody {
        let normalizedPath = path.hasPrefix("/") ? String(path.dropFirst()) : path
        let url = baseURL.appendingPathComponent(normalizedPath)
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        if let accessToken = tokenStore.readTokens()?.accessToken, !accessToken.isEmpty {
            request.setValue("Bearer \(accessToken)", forHTTPHeaderField: "Authorization")
        }

        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try encoder.encode(body)
        }

        let (data, response) = try await urlSession.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw ShiftPulseApiError.invalidResponse
        }

        if http.statusCode == 401 {
            throw ShiftPulseApiError.unauthorized
        }

        guard (200 ..< 300).contains(http.statusCode) else {
            let detail = extractProblemDetail(from: data)
                ?? "Unable to reach ShiftPulse right now. Please try again."
            throw ShiftPulseApiError.httpStatus(code: http.statusCode, detail: detail)
        }

        return try decoder.decode(ResponseBody.self, from: data)
    }

    private func extractProblemDetail(from data: Data) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        if let detail = json["detail"] as? String, !detail.isEmpty {
            return detail
        }
        if let title = json["title"] as? String, !title.isEmpty {
            return title
        }
        return nil
    }
}
