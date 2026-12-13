import SwiftUI

final class HomeViewModel: ObservableObject {
    @Published var libraries: [Library] = []
    @Published var continueItems: [Media] = []
    @Published var items: [Media] = []
    @Published var selectedLibrary: Int?
    @Published var query = ""
    @Published var canLoadMore = false
    @Published var didLoad = false
    @Published var errorMessage: String?

    let api: APIClient
    private let pageSize = 60

    init(api: APIClient) { self.api = api }

    @MainActor func loadLibraries() async {
        do {
            libraries = try await api.libraries()
            if let selected = selectedLibrary, !libraries.contains(where: { $0.id == selected }) {
                selectedLibrary = nil
            }
        } catch { report(error) }
    }

    @MainActor func loadContinue() async {
        if let items = try? await api.continueWatching() { continueItems = items }
    }

    @MainActor func reloadGrid() async {
        do {
            let page = try await api.media(query: query, libraryId: selectedLibrary, offset: 0, limit: pageSize)
            items = page
            canLoadMore = page.count == pageSize
            errorMessage = nil
            didLoad = true
        } catch { report(error); didLoad = true }
    }

    @MainActor func loadMore() async {
        guard canLoadMore else { return }
        canLoadMore = false
        do {
            let page = try await api.media(query: query, libraryId: selectedLibrary, offset: items.count, limit: pageSize)
            items += page
            canLoadMore = page.count == pageSize
        } catch {
            canLoadMore = true
            report(error)
        }
    }

    @MainActor func refreshAll() async {
        await loadLibraries()
        await reloadGrid()
        await loadContinue()
    }

    /// Cancelled requests (a newer search replaced them) are not errors.
    @MainActor private func report(_ error: Error) {
        if error is CancellationError { return }
        if let urlError = error as? URLError, urlError.code == .cancelled { return }
        errorMessage = error.localizedDescription
    }
}

struct HomeView: View {
    @StateObject private var vm: HomeViewModel
    let serverName: String
    let onChangeServer: () -> Void

    init(api: APIClient, serverName: String, onChangeServer: @escaping () -> Void) {
        _vm = StateObject(wrappedValue: HomeViewModel(api: api))
        self.serverName = serverName
        self.onChangeServer = onChangeServer
    }

    private struct GridKey: Equatable {
        var query: String
        var library: Int?
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 24) {
                    if !vm.continueItems.isEmpty { continueSection }
                    gridSection
                }
                .padding(.horizontal)
                .padding(.bottom, 32)
            }
            .navigationTitle("Matinee")
            .navigationDestination(for: Media.self) { media in
                DetailView(api: vm.api, media: media, onPlaybackFinished: { Task { await vm.loadContinue() } })
            }
            .searchable(text: $vm.query, prompt: "Search titles")
            .refreshable { await vm.refreshAll() }
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Menu {
                        Text("Connected to \(serverName)")
                        Button("Change server", action: onChangeServer)
                    } label: {
                        Image(systemName: "ellipsis.circle")
                    }
                }
            }
        }
        .task {
            await vm.loadLibraries()
            await vm.loadContinue()
        }
        .task(id: GridKey(query: vm.query, library: vm.selectedLibrary)) {
            // Wait for a pause in typing, but load right away when the search is empty.
            if !vm.query.isEmpty {
                guard (try? await Task.sleep(nanoseconds: 250_000_000)) != nil else { return }
            }
            await vm.reloadGrid()
        }
    }

    private var continueSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Continue watching").font(.title3.bold())
            ScrollView(.horizontal, showsIndicators: false) {
                LazyHStack(alignment: .top, spacing: 14) {
                    ForEach(vm.continueItems) { media in
                        NavigationLink(value: media) {
                            MediaCard(media: media, showProgress: true).frame(width: 130)
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
    }

    private var gridSection: some View {
        VStack(alignment: .leading, spacing: 14) {
            if !vm.libraries.isEmpty { chips }
            if let message = vm.errorMessage {
                errorBanner(message)
            } else if vm.items.isEmpty && vm.didLoad {
                emptyState
            }
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 110, maximum: 180), spacing: 14, alignment: .top)], spacing: 20) {
                ForEach(vm.items) { media in
                    NavigationLink(value: media) { MediaCard(media: media) }
                        .buttonStyle(.plain)
                        .onAppear {
                            if media.id == vm.items.last?.id { Task { await vm.loadMore() } }
                        }
                }
            }
        }
    }

    private var chips: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                chip("All", id: nil)
                ForEach(vm.libraries) { chip($0.name, id: $0.id) }
            }
        }
    }

    private func chip(_ title: String, id: Int?) -> some View {
        let selected = vm.selectedLibrary == id
        return Button { vm.selectedLibrary = id } label: {
            Text(title)
                .font(.subheadline)
                .padding(.horizontal, 14)
                .padding(.vertical, 8)
                .background(selected ? Color.primary : Color.clear, in: Capsule())
                .foregroundStyle(selected ? Color(.systemBackground) : Color.primary)
                .overlay(Capsule().stroke(Color(.separator)))
        }
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var emptyState: some View {
        VStack(spacing: 6) {
            if !vm.query.isEmpty {
                Text("No titles match “\(vm.query)”").font(.headline)
                Text("Check the spelling or try a shorter search.").foregroundStyle(.secondary)
            } else if vm.libraries.isEmpty {
                Text("Your library is empty").font(.headline)
                Text("Add a folder in the Matinee web app, then pull down to refresh.").foregroundStyle(.secondary)
            } else {
                Text("No videos found").font(.headline)
                Text("Check that the folder contains video files, then rescan it in the web app.").foregroundStyle(.secondary)
            }
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 40)
    }

    private func errorBanner(_ message: String) -> some View {
        VStack(spacing: 10) {
            Text("Couldn't load your library").font(.headline)
            Text(message).foregroundStyle(.secondary)
            Button("Try again") { Task { await vm.refreshAll() } }.buttonStyle(.bordered)
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 40)
    }
}
