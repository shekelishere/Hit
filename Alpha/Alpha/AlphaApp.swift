import SwiftUI

@main
struct AlphaApp: App {
    @State private var model = ScanModel()

    var body: some Scene {
        WindowGroup {
            HomeView()
                .environment(model)
        }
    }
}
