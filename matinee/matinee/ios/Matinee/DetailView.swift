import SwiftUI

struct PlayRequest: Identifiable {
    let id = UUID()
    let start: Double
}

struct DetailView: View {
    let api: APIClient
    let media: Media
    let onPlaybackFinished: () -> Void

    @State private var progress: Progress?
    @State private var request: PlayRequest?

    /// Where to resume from; 0 when unwatched, finished, or barely started.
    private var resumeAt: Double {
        guard let progress, !progress.watched, progress.position >= 5 else { return 0 }
        return progress.position
    }

    private var metaParts: [String] {
        [media.year.map { String($0) }, Format.runtime(media.duration)].compactMap { $0 }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                HStack(alignment: .top, spacing: 16) {
                    PosterView(media: media).frame(width: 130)
                    VStack(alignment: .leading, spacing: 8) {
                        Text(media.title).font(.title2.bold())
                        HStack(spacing: 12) {
                            ForEach(metaParts, id: \.self) { Text($0) }
                        }
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                    }
                }
                Text(media.overview ?? "No description available.")
                actions
            }
            .padding()
        }
        .navigationBarTitleDisplayMode(.inline)
        .task { await loadProgress() }
        .fullScreenCover(item: $request, onDismiss: {
            Task {
                await loadProgress()
                onPlaybackFinished()
            }
        }) { request in
            PlayerScreen(api: api, media: media, startAt: request.start)
        }
    }

    private var actions: some View {
        VStack(spacing: 10) {
            Button {
                request = PlayRequest(start: resumeAt)
            } label: {
                Label(resumeAt > 0 ? "Resume from \(Format.clock(resumeAt))" : "Play", systemImage: "play.fill")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)

            if resumeAt > 0 {
                Button {
                    request = PlayRequest(start: 0)
                } label: {
                    Text("Start over").frame(maxWidth: .infinity)
                }
                .buttonStyle(.bordered)
                .controlSize(.large)
            }
        }
    }

    @MainActor private func loadProgress() async {
        if let latest = try? await api.progress(for: media.id) { progress = latest }
    }
}
