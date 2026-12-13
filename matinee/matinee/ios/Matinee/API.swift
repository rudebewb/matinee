import Foundation

// MARK: - Models (these mirror the server's JSON; keys are snake_case)

struct Library: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let path: String
    let kind: String
}

struct Media: Codable, Identifiable, Hashable {
    let id: Int
    let libraryId: Int
    let title: String
    let year: Int?
    let season: Int?
    let episode: Int?
    let overview: String?
    let posterUrl: String?
    let duration: Double?
    /// Only present in /continue-watching responses.
    let position: Double?

    var posterURL: URL? { posterUrl.flatMap { URL(string: $0) } }

    /// "S01E02" for episodes, the year for movies.
    var subtitle: String? {
        if let season {
            return "S" + Format.pad2(season) + (episode.map { "E" + Format.pad2($0) } ?? "")
        }
        return year.map { String($0) }
    }
}

struct Progress: Codable, Hashable {
    let mediaId: Int
    let position: Double
    let duration: Double
    let watched: Bool
}

// MARK: - Formatting

enum Format {
    static func pad2(_ n: Int) -> String { n < 10 ? "0\(n)" : "\(n)" }

    /// "1 h 52 min" or "45 min"; nil when there is no usable duration.
    static func runtime(_ seconds: Double?) -> String? {
        guard let seconds, seconds > 0 else { return nil }
        let minutes = max(1, Int((seconds / 60).rounded()))
        return minutes >= 60 ? "\(minutes / 60) h \(minutes % 60) min" : "\(minutes) min"
    }

    /// "12:34" or "1:02:05".
    static func clock(_ seconds: Double) -> String {
        let s = max(0, Int(seconds))
        let h = s / 3600, m = (s % 3600) / 60, sec = s % 60
        return h > 0 ? "\(h):\(pad2(m)):\(pad2(sec))" : "\(m):\(pad2(sec))"
    }

    /// Time remaining, for the "Continue watching" cards.
    static func left(duration: Double, position: Double) -> String {
        let remaining = max(duration - position, 0)
        guard remaining >= 30, let text = runtime(remaining) else { return "Almost done" }
        return text + " left"
    }
}

/// Turns what a person types ("192.168.1.10:8000") into a server URL, or nil if it can't be one.
func normalizedServerURL(_ raw: String) -> URL? {
    var s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !s.isEmpty else { return nil }
    if !s.contains("://") { s = "http://" + s }
    while s.hasSuffix("/") { s.removeLast() }
    guard let url = URL(string: s),
          let scheme = url.scheme?.lowercased(), scheme == "http" || scheme == "https",
          let host = url.host, !host.isEmpty else { return nil }
    return url
}

// MARK: - Client

enum APIError: LocalizedError {
    case notHTTP
    case server(status: Int, detail: String?)

    var errorDescription: String? {
        switch self {
        case .notHTTP: return "The server sent an unexpected response."
        case .server(let status, let detail): return detail ?? "The server returned an error (\(status))."
        }
    }
}

private struct ErrorBody: Decodable { let detail: String? }

struct APIClient {
    let baseURL: URL
    var session: URLSession = .shared

    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()

    private static let queryAllowed = CharacterSet(
        charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")

    private static func encode(_ value: String) -> String {
        value.addingPercentEncoding(withAllowedCharacters: queryAllowed) ?? ""
    }

    /// `path` starts with "/". A path on the base URL (reverse proxy) is kept.
    func url(_ path: String, query: [(String, String)] = []) -> URL {
        var c = URLComponents(url: baseURL, resolvingAgainstBaseURL: false)!
        var prefix = c.path
        while prefix.hasSuffix("/") { prefix.removeLast() }
        c.path = prefix + path
        if !query.isEmpty {
            c.percentEncodedQuery = query.map { "\($0.0)=\(Self.encode($0.1))" }.joined(separator: "&")
        }
        return c.url!
    }

    func mediaURL(query: String, libraryId: Int?, offset: Int, limit: Int) -> URL {
        var items = [("limit", String(limit)), ("offset", String(offset))]
        let q = query.trimmingCharacters(in: .whitespacesAndNewlines)
        if !q.isEmpty { items.append(("q", q)) }
        if let libraryId { items.append(("library_id", String(libraryId))) }
        return url("/media", query: items)
    }

    func hlsURL(for id: Int) -> URL { url("/media/\(id)/hls/index.m3u8") }
    func streamURL(for id: Int) -> URL { url("/media/\(id)/stream") }

    private func send<T: Decodable>(_ type: T.Type, _ request: URLRequest) async throws -> T {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw APIError.notHTTP }
        guard (200..<300).contains(http.statusCode) else {
            let detail = (try? Self.decoder.decode(ErrorBody.self, from: data))?.detail
            throw APIError.server(status: http.statusCode, detail: detail)
        }
        return try Self.decoder.decode(T.self, from: data)
    }

    func libraries() async throws -> [Library] {
        try await send([Library].self, URLRequest(url: url("/libraries")))
    }

    func media(query: String, libraryId: Int?, offset: Int, limit: Int) async throws -> [Media] {
        try await send([Media].self, URLRequest(url: mediaURL(query: query, libraryId: libraryId, offset: offset, limit: limit)))
    }

    func continueWatching() async throws -> [Media] {
        try await send([Media].self, URLRequest(url: url("/continue-watching")))
    }

    func progress(for id: Int) async throws -> Progress {
        try await send(Progress.self, URLRequest(url: url("/media/\(id)/progress")))
    }

    func saveProgress(mediaId: Int, position: Double, duration: Double?) async throws {
        var request = URLRequest(url: url("/media/\(mediaId)/progress"))
        request.httpMethod = "PUT"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        var body: [String: Double] = ["position": position]
        if let duration, duration > 0 { body["duration"] = duration }
        request.httpBody = try JSONEncoder().encode(body)
        _ = try await send(Progress.self, request)
    }
}
