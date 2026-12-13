import XCTest
@testable import Matinee

final class MatineeTests: XCTestCase {
    // Real responses captured from the Matinee server.
    static let librariesJSON = #"""
    [{"name":"Movies","path":"/media/movies","kind":"movie","id":1}]
    """#
    static let mediaJSON = #"""
    [{"title":"Big Buck","id":1,"season":null,"overview":"A large rabbit deals with three bullies.","duration":14.0,"year":2008,"library_id":1,"path":"/media/movies/Big.Buck.2008.mp4","episode":null,"poster_url":"https://image.tmdb.org/t/p/w500/abc123.jpg"},{"title":"Show Name","id":2,"season":1,"overview":null,"duration":14.02,"year":null,"library_id":1,"path":"/media/movies/Show.Name.S01E02.mkv","episode":2,"poster_url":null}]
    """#
    static let continueJSON = #"""
    [{"title":"Big Buck","id":1,"season":null,"overview":"A large rabbit deals with three bullies.","duration":14.0,"year":2008,"library_id":1,"path":"/media/movies/Big.Buck.2008.mp4","episode":null,"poster_url":"https://image.tmdb.org/t/p/w500/abc123.jpg","position":7.5}]
    """#
    static let progressNoneJSON = #"""
    {"media_id":1,"position":0,"duration":14.0,"watched":false,"updated_at":null}
    """#
    static let progressSavedJSON = #"""
    {"watched":false,"media_id":1,"position":7.5,"duration":14.0,"updated_at":"2026-12-13T03:43:11.586212Z"}
    """#

    private func decode<T: Decodable>(_ type: T.Type, _ json: String) throws -> T {
        try APIClient.decoder.decode(T.self, from: Data(json.utf8))
    }

    // MARK: decoding

    func testDecodesLibraries() throws {
        let libraries = try decode([Library].self, Self.librariesJSON)
        XCTAssertEqual(libraries.count, 1)
        XCTAssertEqual(libraries[0].name, "Movies")
        XCTAssertEqual(libraries[0].kind, "movie")
    }

    func testDecodesMovieWithPoster() throws {
        let media = try decode([Media].self, Self.mediaJSON)
        XCTAssertEqual(media.count, 2)
        let movie = media[0]
        XCTAssertEqual(movie.id, 1)
        XCTAssertEqual(movie.libraryId, 1)
        XCTAssertEqual(movie.title, "Big Buck")
        XCTAssertEqual(movie.year, 2008)
        XCTAssertEqual(movie.duration, 14.0)
        XCTAssertNil(movie.season)
        XCTAssertNil(movie.position)
        XCTAssertEqual(movie.posterURL?.host, "image.tmdb.org")
        XCTAssertEqual(movie.subtitle, "2008")
    }

    func testDecodesEpisodeWithoutPoster() throws {
        let episode = try decode([Media].self, Self.mediaJSON)[1]
        XCTAssertEqual(episode.title, "Show Name")
        XCTAssertEqual(episode.season, 1)
        XCTAssertEqual(episode.episode, 2)
        XCTAssertNil(episode.year)
        XCTAssertNil(episode.posterURL)
        XCTAssertNil(episode.overview)
        XCTAssertEqual(episode.subtitle, "S01E02")
    }

    func testDecodesContinueWatchingPosition() throws {
        let items = try decode([Media].self, Self.continueJSON)
        XCTAssertEqual(items.count, 1)
        XCTAssertEqual(items[0].id, 1)
        XCTAssertEqual(items[0].position, 7.5)
        XCTAssertEqual(items[0].duration, 14.0)
    }

    func testDecodesProgressWithNullTimestamp() throws {
        let none = try decode(Progress.self, Self.progressNoneJSON)
        XCTAssertEqual(none.mediaId, 1)
        XCTAssertEqual(none.position, 0)
        XCTAssertFalse(none.watched)
        let saved = try decode(Progress.self, Self.progressSavedJSON)
        XCTAssertEqual(saved.position, 7.5)
        XCTAssertEqual(saved.duration, 14.0)
    }

    // MARK: server address

    func testNormalizedServerURL() {
        XCTAssertEqual(normalizedServerURL("192.168.1.10:8000")?.absoluteString, "http://192.168.1.10:8000")
        XCTAssertEqual(normalizedServerURL("  localhost:8000/  ")?.absoluteString, "http://localhost:8000")
        XCTAssertEqual(normalizedServerURL("https://nas.example.com/")?.absoluteString, "https://nas.example.com")
        XCTAssertEqual(normalizedServerURL("HTTP://media.local:8000")?.host, "media.local")
        XCTAssertNil(normalizedServerURL(""))
        XCTAssertNil(normalizedServerURL("   "))
        XCTAssertNil(normalizedServerURL("http://"))
        XCTAssertNil(normalizedServerURL("ftp://example.com"))
    }

    // MARK: URLs

    func testURLBuilding() {
        let api = APIClient(baseURL: URL(string: "http://h:8000")!)
        XCTAssertEqual(api.hlsURL(for: 7).absoluteString, "http://h:8000/media/7/hls/index.m3u8")
        XCTAssertEqual(api.streamURL(for: 7).absoluteString, "http://h:8000/media/7/stream")
        XCTAssertEqual(api.url("/libraries").absoluteString, "http://h:8000/libraries")
    }

    func testURLBuildingKeepsProxyPath() {
        let api = APIClient(baseURL: URL(string: "https://home.example.com/matinee/")!)
        XCTAssertEqual(api.streamURL(for: 3).absoluteString, "https://home.example.com/matinee/media/3/stream")
    }

    func testMediaQueryIsEncoded() {
        let api = APIClient(baseURL: URL(string: "http://h:8000")!)
        XCTAssertEqual(
            api.mediaURL(query: " fast & furious+2 ", libraryId: 3, offset: 60, limit: 60).absoluteString,
            "http://h:8000/media?limit=60&offset=60&q=fast%20%26%20furious%2B2&library_id=3")
        XCTAssertEqual(
            api.mediaURL(query: "", libraryId: nil, offset: 0, limit: 60).absoluteString,
            "http://h:8000/media?limit=60&offset=0")
    }

    // MARK: formatting

    func testRuntime() {
        XCTAssertEqual(Format.runtime(5400), "1 h 30 min")
        XCTAssertEqual(Format.runtime(2700), "45 min")
        XCTAssertEqual(Format.runtime(59), "1 min")
        XCTAssertEqual(Format.runtime(3600), "1 h 0 min")
        XCTAssertNil(Format.runtime(nil))
        XCTAssertNil(Format.runtime(0))
    }

    func testClock() {
        XCTAssertEqual(Format.clock(0), "0:00")
        XCTAssertEqual(Format.clock(754), "12:34")
        XCTAssertEqual(Format.clock(3725), "1:02:05")
        XCTAssertEqual(Format.clock(-5), "0:00")
    }

    func testTimeLeft() {
        XCTAssertEqual(Format.left(duration: 5400, position: 1800), "1 h 0 min left")
        XCTAssertEqual(Format.left(duration: 14, position: 7.5), "Almost done")
        XCTAssertEqual(Format.left(duration: 100, position: 150), "Almost done")
        XCTAssertEqual(Format.left(duration: 600, position: 0), "10 min left")
    }
}
