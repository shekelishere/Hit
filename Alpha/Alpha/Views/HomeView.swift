import SwiftUI

struct HomeView: View {
    @Environment(ScanModel.self) private var model
    @Environment(\.scenePhase) private var scenePhase
    @State private var isCleaningAll = false
    @State private var errorMessage: String?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    StorageCard(storage: model.storage, reclaimable: model.recommendedBytes)

                    if !model.hasAccess && model.authorization != .notDetermined {
                        noAccessCard
                    } else {
                        switch model.phase {
                        case .idle: startCard
                        case .scanning: scanningCard
                        case .finished: resultsSection
                        }
                    }

                    if model.authorization == .limited {
                        limitedNote
                    }

                    if model.showRecentlyDeletedHint {
                        RecentlyDeletedCard(
                            open: model.openPhotosApp,
                            dismiss: { model.showRecentlyDeletedHint = false }
                        )
                    }

                    NavigationLink {
                        TipsView()
                    } label: {
                        tipsCard
                    }
                    .buttonStyle(.plain)

                    if model.cleanedBytes > 0 {
                        Label("\(Bytes.string(model.cleanedBytes)) cleaned with Alpha so far", systemImage: "sparkles")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                            .padding(.top, 4)
                    }
                }
                .padding()
            }
            .background(Color(.systemGroupedBackground))
            .navigationTitle("Alpha")
            .navigationDestination(for: CategoryKind.self) { kind in
                ReviewView(kind: kind)
            }
            .toolbar {
                if model.phase == .finished {
                    Button {
                        model.startScan()
                    } label: {
                        Label("Scan Again", systemImage: "arrow.clockwise")
                    }
                }
            }
            .alert("Couldn't delete", isPresented: Binding(
                get: { errorMessage != nil },
                set: { if !$0 { errorMessage = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(errorMessage ?? "")
            }
        }
        .task {
            if model.hasAccess && model.phase == .idle {
                model.startScan()
            }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { model.refreshStorage() }
        }
    }

    // MARK: - Cards

    private var startCard: some View {
        Card {
            VStack(alignment: .leading, spacing: 12) {
                Text("Find what you can delete")
                    .font(.title3.bold())
                Text("Alpha checks your photos and videos for duplicates, near-identical shots, old screenshots and huge videos, then tells you what's safe to remove. Everything stays on your iPhone.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Button {
                    Task { await model.requestAccessAndScan() }
                } label: {
                    Label("Scan my iPhone", systemImage: "magnifyingglass")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
                .padding(.top, 4)
            }
        }
    }

    private var scanningCard: some View {
        Card {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("Scanning…")
                        .font(.title3.bold())
                    Spacer()
                    Text(model.progress, format: .percent.precision(.fractionLength(0)))
                        .font(.title3.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                ProgressView(value: model.progress)
                    .tint(.accentColor)
                Text(model.progressMessage)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Button("Cancel", role: .cancel) {
                    model.cancelScan()
                }
                .font(.subheadline)
            }
        }
    }

    @ViewBuilder
    private var resultsSection: some View {
        if model.recommendedBytes > 0 {
            Card {
                VStack(alignment: .leading, spacing: 12) {
                    Text("Alpha recommends deleting")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                    Text(Bytes.string(model.recommendedBytes))
                        .font(.system(size: 40, weight: .bold, design: .rounded))
                    Text("\(model.recommendedCount) extra copies, similar shots and old screenshots. Your best photo in each set is always kept.")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                    Button {
                        Task {
                            isCleaningAll = true
                            defer { isCleaningAll = false }
                            do {
                                try await model.deleteAllRecommended()
                            } catch {
                                errorMessage = error.localizedDescription
                            }
                        }
                    } label: {
                        Group {
                            if isCleaningAll {
                                ProgressView()
                            } else {
                                Label("Free up \(Bytes.string(model.recommendedBytes))", systemImage: "trash")
                            }
                        }
                        .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                    .controlSize(.large)
                    .disabled(isCleaningAll)
                    Text("Or open a category below to choose yourself.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
        } else {
            Card {
                Label("Nothing obvious to delete. Check your large videos and the tips below.", systemImage: "checkmark.seal.fill")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        }

        VStack(spacing: 0) {
            ForEach(model.results) { result in
                NavigationLink(value: result.kind) {
                    CategoryRow(result: result)
                }
                .buttonStyle(.plain)
                if result.kind != model.results.last?.kind {
                    Divider().padding(.leading, 64)
                }
            }
        }
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20, style: .continuous))
    }

    private var noAccessCard: some View {
        Card {
            VStack(alignment: .leading, spacing: 12) {
                Label("Alpha needs your photos", systemImage: "photo.badge.exclamationmark")
                    .font(.title3.bold())
                Text("Without access to Photos, Alpha can't find duplicates or big videos. Turn on Photos access for Alpha in Settings, then come back.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Button("Open Settings", action: model.openAppSettings)
                    .buttonStyle(.borderedProminent)
            }
        }
    }

    private var limitedNote: some View {
        Card {
            VStack(alignment: .leading, spacing: 8) {
                Label("Alpha can only see the photos you picked", systemImage: "info.circle")
                    .font(.subheadline.bold())
                Text("For a full scan, set Photos access to Full Access in Settings.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Button("Open Settings", action: model.openAppSettings)
                    .font(.footnote.bold())
            }
        }
    }

    private var tipsCard: some View {
        Card {
            HStack(spacing: 14) {
                IconTile(symbol: "lightbulb", tint: .yellow)
                VStack(alignment: .leading, spacing: 2) {
                    Text("More ways to free space")
                        .font(.headline)
                    Text("Apps, messages, downloads and caches")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName: "chevron.right")
                    .font(.footnote.bold())
                    .foregroundStyle(.tertiary)
            }
        }
    }
}

// MARK: - Pieces

struct Card<Content: View>: View {
    @ViewBuilder var content: Content

    var body: some View {
        content
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(18)
            .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20, style: .continuous))
    }
}

struct IconTile: View {
    let symbol: String
    let tint: Color

    var body: some View {
        Image(systemName: symbol)
            .font(.system(size: 18, weight: .semibold))
            .foregroundStyle(.white)
            .frame(width: 36, height: 36)
            .background(tint.gradient, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
    }
}

struct CategoryRow: View {
    let result: CategoryResult

    var body: some View {
        HStack(spacing: 14) {
            IconTile(symbol: result.kind.symbol, tint: result.kind.tint)
            VStack(alignment: .leading, spacing: 2) {
                Text(result.kind.title)
                    .font(.headline)
                Text(subtitle)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            if result.recommendedSize > 0 {
                Text(Bytes.string(result.recommendedSize))
                    .font(.subheadline.bold())
                    .foregroundStyle(Color.accentColor)
            } else if result.itemCount > 0 {
                Text("Review")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Image(systemName: "chevron.right")
                .font(.footnote.bold())
                .foregroundStyle(.tertiary)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .contentShape(Rectangle())
    }

    private var subtitle: String {
        if result.itemCount == 0 { return "None found" }
        if result.kind.isGrouped {
            let sets = result.groups.count
            return "\(sets) \(sets == 1 ? "set" : "sets") · \(Bytes.string(result.totalSize))"
        }
        let n = result.itemCount
        return "\(n) \(n == 1 ? "item" : "items") · \(Bytes.string(result.totalSize))"
    }
}

struct RecentlyDeletedCard: View {
    let open: () -> Void
    let dismiss: () -> Void

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top) {
                    Label("One more step", systemImage: "exclamationmark.circle.fill")
                        .font(.headline)
                        .foregroundStyle(.orange)
                    Spacer()
                    Button(action: dismiss) {
                        Image(systemName: "xmark")
                            .font(.footnote.bold())
                            .foregroundStyle(.secondary)
                    }
                    .accessibilityLabel("Dismiss")
                }
                Text("Deleted items wait in Photos › Albums › Recently Deleted for 30 days. Empty it to get the space back now.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Button("Open Photos", action: open)
                    .buttonStyle(.bordered)
            }
        }
    }
}

#Preview {
    HomeView()
        .environment(ScanModel())
}
