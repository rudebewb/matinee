import AVKit
import SwiftUI

/// Owns the AVPlayer for one viewing and reports watch progress to the server.
final class PlaybackSession: ObservableObject {
    let player = AVPlayer()
    private let api: APIClient
    private let media: Media
    private var startAt: Double
    private var timeObserver: Any?
    private var statusObservation: NSKeyValueObservation?
    private var usingDirectStream = false
    private var finished = false

    init(api: APIClient, media: Media, startAt: Double) {
        self.api = api
        self.media = media
        self.startAt = startAt
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .moviePlayback)
        try? AVAudioSession.sharedInstance().setActive(true)
        load(api.hlsURL(for: media.id))
        // Save the position every 10 seconds while playing.
        timeObserver = player.addPeriodicTimeObserver(
            forInterval: CMTime(seconds: 10, preferredTimescale: 1), queue: .main
        ) { [weak self] _ in
            Task { await self?.save() }
        }
        player.play()
    }

    deinit {
        if let timeObserver { player.removeTimeObserver(timeObserver) }
    }

    private var currentSeconds: Double {
        let t = player.currentTime().seconds
        return t.isFinite ? t : 0
    }

    private func load(_ url: URL) {
        let item = AVPlayerItem(url: url)
        statusObservation = item.observe(\.status, options: [.new]) { [weak self] item, _ in
            if item.status == .failed {
                DispatchQueue.main.async { self?.fallBackToOriginalFile() }
            }
        }
        player.replaceCurrentItem(with: item)
        if startAt > 0 {
            player.seek(to: CMTime(seconds: startAt, preferredTimescale: 600),
                        toleranceBefore: .zero, toleranceAfter: .zero)
        }
    }

    /// If the HLS stream can't be played, try the original file once.
    private func fallBackToOriginalFile() {
        guard !usingDirectStream, !finished else { return }
        usingDirectStream = true
        startAt = max(startAt, currentSeconds)
        load(api.streamURL(for: media.id))
        player.play()
    }

    func save() async {
        let position = currentSeconds
        guard position > 0 else { return }
        var duration = media.duration
        if duration == nil, let d = player.currentItem?.duration.seconds, d.isFinite, d > 0 { duration = d }
        try? await api.saveProgress(mediaId: media.id, position: position, duration: duration)
    }

    /// Saves the final position, then stops. Safe to call more than once.
    func finish() async {
        guard !finished else { return }
        finished = true
        await save()
        player.pause()
        if let timeObserver { player.removeTimeObserver(timeObserver) }
        timeObserver = nil
        statusObservation = nil
        player.replaceCurrentItem(with: nil)
    }
}

struct PlayerViewController: UIViewControllerRepresentable {
    let player: AVPlayer

    func makeUIViewController(context: Context) -> AVPlayerViewController {
        let controller = AVPlayerViewController()
        controller.player = player
        controller.allowsPictureInPicturePlayback = true
        return controller
    }

    func updateUIViewController(_ controller: AVPlayerViewController, context: Context) {}
}

struct PlayerScreen: View {
    @StateObject private var session: PlaybackSession
    @Environment(\.dismiss) private var dismiss

    init(api: APIClient, media: Media, startAt: Double) {
        _session = StateObject(wrappedValue: PlaybackSession(api: api, media: media, startAt: startAt))
    }

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.black.ignoresSafeArea()
            PlayerViewController(player: session.player).ignoresSafeArea()
            Button {
                Task {
                    await session.finish()
                    dismiss()
                }
            } label: {
                Label("Close", systemImage: "xmark")
                    .padding(.horizontal, 14)
                    .padding(.vertical, 8)
                    .background(.ultraThinMaterial, in: Capsule())
            }
            .padding()
        }
        .onDisappear { Task { await session.finish() } }
    }
}
