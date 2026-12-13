import SwiftUI

@main
struct MatineeApp: App {
    @AppStorage("serverURL") private var serverURL = ""

    var body: some Scene {
        WindowGroup {
            if !serverURL.isEmpty, let url = URL(string: serverURL) {
                HomeView(api: APIClient(baseURL: url), serverName: url.host ?? serverURL,
                         onChangeServer: { serverURL = "" })
                    .id(serverURL)
            } else {
                ServerSetupView { serverURL = $0.absoluteString }
            }
        }
    }
}
