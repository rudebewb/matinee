import SwiftUI

struct PosterView: View {
    let media: Media
    var showProgress = false

    var body: some View {
        Rectangle()
            .fill(Color(.secondarySystemBackground))
            .aspectRatio(2 / 3, contentMode: .fit)
            .overlay {
                ZStack {
                    Text(media.title)
                        .font(.footnote.weight(.semibold))
                        .multilineTextAlignment(.center)
                        .foregroundStyle(.secondary)
                        .padding(8)
                    if let url = media.posterURL {
                        AsyncImage(url: url) { phase in
                            if let image = phase.image {
                                image.resizable().scaledToFill()
                            } else {
                                Color.clear
                            }
                        }
                    }
                }
            }
            .overlay(alignment: .bottom) {
                if showProgress, let position = media.position, let duration = media.duration, duration > 0 {
                    progressBar(min(position / duration, 1))
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color(.separator), lineWidth: 0.5))
    }

    private func progressBar(_ fraction: Double) -> some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Rectangle().fill(Color.black.opacity(0.45))
                Rectangle().fill(Color.accentColor).frame(width: geo.size.width * CGFloat(fraction))
            }
        }
        .frame(height: 5)
    }
}

struct MediaCard: View {
    let media: Media
    var showProgress = false

    private var subtitle: String? {
        if showProgress, let duration = media.duration, let position = media.position {
            return Format.left(duration: duration, position: position)
        }
        return media.subtitle
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            PosterView(media: media, showProgress: showProgress)
            Text(media.title)
                .font(.subheadline.weight(.semibold))
                .lineLimit(2)
                .multilineTextAlignment(.leading)
            if let subtitle {
                Text(subtitle).font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}
