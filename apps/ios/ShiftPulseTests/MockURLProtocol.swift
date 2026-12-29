import Foundation

struct CapturedRequest {
    let method: String
    let url: URL
    let headers: [String: String]
    let body: Data
}

struct StubHTTPResponse {
    let statusCode: Int
    let body: Data
    let headers: [String: String]

    init(statusCode: Int, json: String, headers: [String: String] = ["Content-Type": "application/json"]) {
        self.statusCode = statusCode
        self.body = Data(json.utf8)
        self.headers = headers
    }
}

/// Thread-safe `URLProtocol` stub for `URLSession` integration tests.
final class MockURLProtocol: URLProtocol {
    private static let lock = NSLock()
    private static var queuedResponses: [StubHTTPResponse] = []
    private static var captured: [CapturedRequest] = []

    static func reset() {
        lock.lock()
        defer { lock.unlock() }
        queuedResponses.removeAll()
        captured.removeAll()
    }

    static func enqueue(_ response: StubHTTPResponse) {
        lock.lock()
        defer { lock.unlock() }
        queuedResponses.append(response)
    }

    static func capturedRequests() -> [CapturedRequest] {
        lock.lock()
        defer { lock.unlock() }
        return captured
    }

    static func makeSession() -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [MockURLProtocol.self]
        return URLSession(configuration: config)
    }

    override class func canInit(with request: URLRequest) -> Bool {
        true
    }

    override class func canonicalRequest(for request: URLRequest) -> URLRequest {
        request
    }

    override func startLoading() {
        let bodyData = readBody(from: request)
        let capturedReq = CapturedRequest(
            method: request.httpMethod ?? "GET",
            url: request.url!,
            headers: request.allHTTPHeaderFields ?? [:],
            body: bodyData
        )

        MockURLProtocol.lock.lock()
        MockURLProtocol.captured.append(capturedReq)
        let next = MockURLProtocol.queuedResponses.isEmpty
            ? StubHTTPResponse(statusCode: 500, json: #"{"detail":"No mock response enqueued"}"#)
            : MockURLProtocol.queuedResponses.removeFirst()
        MockURLProtocol.lock.unlock()

        let httpResponse = HTTPURLResponse(
            url: request.url!,
            statusCode: next.statusCode,
            httpVersion: "HTTP/1.1",
            headerFields: next.headers
        )!

        client?.urlProtocol(self, didReceive: httpResponse, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: next.body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}

    private func readBody(from request: URLRequest) -> Data {
        if let body = request.httpBody {
            return body
        }
        guard let stream = request.httpBodyStream else {
            return Data()
        }
        stream.open()
        defer { stream.close() }
        var data = Data()
        let bufferSize = 4096
        var buffer = [UInt8](repeating: 0, count: bufferSize)
        while stream.hasBytesAvailable {
            let read = stream.read(&buffer, maxLength: bufferSize)
            if read > 0 {
                data.append(buffer, count: read)
            } else {
                break
            }
        }
        return data
    }
}
