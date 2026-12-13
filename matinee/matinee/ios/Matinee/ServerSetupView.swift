import SwiftUI

struct ServerSetupView: View {
    let onConnect: (URL) -> Void
    @State private var address = ""
    @State private var checking = false
    @State private var errorMessage: String?

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("192.168.1.10:8000", text: $address)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .submitLabel(.go)
                        .onSubmit { Task { await connect() } }
                } header: {
                    Text("Server address")
                } footer: {
                    Text("The address of the computer running the Matinee server, including the port.")
                }
                if let errorMessage {
                    Section { Text(errorMessage).foregroundStyle(.red) }
                }
                Section {
                    Button {
                        Task { await connect() }
                    } label: {
                        if checking { ProgressView().frame(maxWidth: .infinity) }
                        else { Text("Connect").frame(maxWidth: .infinity) }
                    }
                    .disabled(checking || address.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
            .navigationTitle("Connect to Matinee")
        }
    }

    @MainActor
    private func connect() async {
        errorMessage = nil
        guard let url = normalizedServerURL(address) else {
            errorMessage = "Enter an address like 192.168.1.10:8000."
            return
        }
        checking = true
        defer { checking = false }
        do {
            _ = try await APIClient(baseURL: url).libraries()
            onConnect(url)
        } catch {
            errorMessage = "Couldn't reach a Matinee server at \(url.absoluteString). Check the address and that the server is running."
        }
    }
}
