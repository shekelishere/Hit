import Observation
import Photos
import UIKit

@MainActor
@Observable
final class ScanModel {
    enum Phase: Equatable {
        case idle
        case scanning
        case finished
    }

    private(set) var phase: Phase = .idle
    private(set) var progress: Double = 0
    private(set) var progressMessage = ""
    private(set) var results: [CategoryResult] = []
    private(set) var storage: StorageInfo? = StorageInfo.current()
    private(set) var authorization = PHPhotoLibrary.authorizationStatus(for: .readWrite)
    /// Set after a delete: the space only comes back once Recently Deleted is emptied.
    var showRecentlyDeletedHint = false

    /// Total bytes the user has deleted with Alpha, kept between launches.
    private(set) var cleanedBytes: Int64 = Int64(UserDefaults.standard.integer(forKey: "cleanedBytes")) {
        didSet { UserDefaults.standard.set(Int(cleanedBytes), forKey: "cleanedBytes") }
    }

    private var scanTask: Task<[CategoryResult]?, Never>?

    var hasAccess: Bool { authorization == .authorized || authorization == .limited }

    /// Bytes Alpha recommends deleting across every category.
    var recommendedBytes: Int64 { results.reduce(0) { $0 + $1.recommendedSize } }
    var recommendedCount: Int { results.reduce(0) { $0 + $1.recommended.count } }

    func result(for kind: CategoryKind) -> CategoryResult? {
        results.first { $0.kind == kind }
    }

    func refreshStorage() {
        storage = StorageInfo.current()
        authorization = PHPhotoLibrary.authorizationStatus(for: .readWrite)
    }

    // MARK: - Scanning

    func requestAccessAndScan() async {
        if authorization == .notDetermined {
            authorization = await PHPhotoLibrary.requestAuthorization(for: .readWrite)
        }
        guard hasAccess else { return }
        startScan()
    }

    func startScan() {
        guard hasAccess, phase != .scanning else { return }
        phase = .scanning
        progress = 0
        progressMessage = "Getting ready…"

        let work = Task.detached(priority: .userInitiated) { [weak self] () -> [CategoryResult]? in
            var lastReport = 0.0
            let results = PhotoScanner().scan { fraction, message in
                // Don't flood the main thread with tiny updates.
                guard fraction - lastReport >= 0.01 || fraction >= 1 else { return }
                lastReport = fraction
                Task { @MainActor in self?.updateProgress(fraction, message) }
            }
            return Task.isCancelled ? nil : results
        }
        scanTask = work

        Task {
            guard let results = await work.value else { return }
            self.results = results
            self.phase = .finished
            self.refreshStorage()
        }
    }

    func cancelScan() {
        scanTask?.cancel()
        scanTask = nil
        phase = results.isEmpty ? .idle : .finished
    }

    private func updateProgress(_ fraction: Double, _ message: String) {
        guard phase == .scanning else { return }
        progress = fraction
        progressMessage = message
    }

    // MARK: - Deleting

    /// Deletes the given items. iOS asks the user to confirm first.
    /// Returns false if the user said no.
    @discardableResult
    func delete(_ ids: Set<String>) async throws -> Bool {
        guard !ids.isEmpty else { return false }
        let bytes = results
            .flatMap(\.allItems)
            .filter { ids.contains($0.id) }
            .reduce(Int64(0)) { $0 + $1.size }
        let assets = PHAsset.fetchAssets(withLocalIdentifiers: Array(ids), options: nil)

        do {
            try await PHPhotoLibrary.shared().performChanges {
                PHAssetChangeRequest.deleteAssets(assets)
            }
        } catch let error as PHPhotosError where error.code == .userCancelled {
            return false
        }

        for index in results.indices {
            results[index].remove(ids: ids)
        }
        cleanedBytes += bytes
        showRecentlyDeletedHint = true
        refreshStorage()
        return true
    }

    @discardableResult
    func deleteAllRecommended() async throws -> Bool {
        let ids = results.reduce(into: Set<String>()) { $0.formUnion($1.recommended) }
        return try await delete(ids)
    }

    // MARK: - Links

    func openPhotosApp() {
        if let url = URL(string: "photos-redirect://") {
            UIApplication.shared.open(url)
        }
    }

    func openAppSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) {
            UIApplication.shared.open(url)
        }
    }
}
