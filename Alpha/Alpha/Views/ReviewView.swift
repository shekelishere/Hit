import Photos
import SwiftUI

struct ReviewView: View {
    let kind: CategoryKind

    @Environment(ScanModel.self) private var model
    @State private var selection: Set<String> = []
    @State private var didSeedSelection = false
    @State private var isDeleting = false
    @State private var errorMessage: String?

    private let columns = Array(repeating: GridItem(.flexible(), spacing: 4), count: 3)

    private var result: CategoryResult? { model.result(for: kind) }

    var body: some View {
        Group {
            if let result, result.itemCount > 0 {
                content(result)
            } else {
                ContentUnavailableView(
                    "All clean",
                    systemImage: "checkmark.seal",
                    description: Text("Nothing left to review in \(kind.title).")
                )
            }
        }
        .background(Color(.systemGroupedBackground))
        .navigationTitle(kind.title)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if let result, result.itemCount > 0 {
                Menu {
                    Button("Select Recommended", systemImage: "wand.and.stars") {
                        selection = result.recommended
                    }
                    .disabled(result.recommended.isEmpty)
                    Button("Select All", systemImage: "checkmark.circle") {
                        selection = Set(result.allItems.map(\.id))
                    }
                    Button("Deselect All", systemImage: "circle") {
                        selection = []
                    }
                } label: {
                    Label("Select", systemImage: "checklist")
                }
            }
        }
        .onAppear {
            guard !didSeedSelection else { return }
            selection = result?.recommended ?? []
            didSeedSelection = true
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

    // MARK: - Content

    private func content(_ result: CategoryResult) -> some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                Label {
                    Text(kind.advice)
                } icon: {
                    Image(systemName: "lightbulb.fill").foregroundStyle(.yellow)
                }
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .padding(.horizontal)

                if kind.isGrouped {
                    ForEach(Array(result.groups.enumerated()), id: \.element.id) { index, group in
                        groupSection(group, number: index + 1)
                    }
                } else {
                    LazyVGrid(columns: columns, spacing: 4) {
                        ForEach(result.allItems) { item in
                            tile(item, isKeep: false)
                        }
                    }
                    .padding(.horizontal, 4)
                }
            }
            .padding(.vertical)
        }
        .safeAreaInset(edge: .bottom) {
            deleteBar(result)
        }
    }

    private func groupSection(_ group: MediaGroup, number: Int) -> some View {
        let groupSize = group.items.reduce(Int64(0)) { $0 + $1.size }
        let deletingAll = group.items.allSatisfy { selection.contains($0.id) }

        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Set \(number)")
                    .font(.headline)
                Text("\(group.items.count) photos · \(Bytes.string(groupSize))")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Spacer()
                if let date = group.items.first?.asset.creationDate {
                    Text(date, format: .dateTime.day().month().year())
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            .padding(.horizontal)

            if deletingAll {
                Label("You're deleting every photo in this set", systemImage: "exclamationmark.triangle.fill")
                    .font(.caption.bold())
                    .foregroundStyle(.red)
                    .padding(.horizontal)
            }

            LazyVGrid(columns: columns, spacing: 4) {
                ForEach(group.items) { item in
                    tile(item, isKeep: item.id == group.keepID)
                }
            }
            .padding(.horizontal, 4)
        }
    }

    private func tile(_ item: MediaItem, isKeep: Bool) -> some View {
        MediaTile(item: item, isSelected: selection.contains(item.id), isKeep: isKeep)
            .onTapGesture {
                if selection.contains(item.id) {
                    selection.remove(item.id)
                } else {
                    selection.insert(item.id)
                }
            }
            .contextMenu {
                Button(selection.contains(item.id) ? "Keep" : "Mark for Deletion",
                       systemImage: selection.contains(item.id) ? "arrow.uturn.backward" : "trash") {
                    if selection.contains(item.id) {
                        selection.remove(item.id)
                    } else {
                        selection.insert(item.id)
                    }
                }
            } preview: {
                AssetThumbnail(asset: item.asset, pointSize: 360)
                    .aspectRatio(
                        CGFloat(max(item.asset.pixelWidth, 1)) / CGFloat(max(item.asset.pixelHeight, 1)),
                        contentMode: .fit
                    )
                    .frame(width: 360)
            }
    }

    private func deleteBar(_ result: CategoryResult) -> some View {
        let selectedItems = result.allItems.filter { selection.contains($0.id) }
        let bytes = selectedItems.reduce(Int64(0)) { $0 + $1.size }

        return VStack(spacing: 6) {
            Button(role: .destructive) {
                Task { await deleteSelected() }
            } label: {
                Group {
                    if isDeleting {
                        ProgressView()
                    } else if selectedItems.isEmpty {
                        Text("Tap items to select them")
                    } else {
                        Text("Delete \(selectedItems.count) · \(Bytes.string(bytes))")
                    }
                }
                .font(.headline)
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .tint(.red)
            .controlSize(.large)
            .disabled(selectedItems.isEmpty || isDeleting)

            Text("Deleted items go to Recently Deleted in Photos.")
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(.horizontal)
        .padding(.top, 10)
        .padding(.bottom, 4)
        .background(.bar)
    }

    private func deleteSelected() async {
        isDeleting = true
        defer { isDeleting = false }
        let ids = selection
        do {
            if try await model.delete(ids) {
                selection.subtract(ids)
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}

struct MediaTile: View {
    let item: MediaItem
    let isSelected: Bool
    let isKeep: Bool

    var body: some View {
        Color.clear
            .aspectRatio(1, contentMode: .fit)
            .overlay {
                AssetThumbnail(asset: item.asset)
            }
            .overlay {
                if isSelected {
                    Color.black.opacity(0.25)
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .strokeBorder(isSelected ? Color.red : .clear, lineWidth: 3)
            }
            .overlay(alignment: .topTrailing) {
                Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .symbolRenderingMode(.palette)
                    .foregroundStyle(Color.white, isSelected ? Color.red : Color.black.opacity(0.25))
                    .shadow(radius: 2)
                    .padding(6)
            }
            .overlay(alignment: .topLeading) {
                if isKeep {
                    Text("BEST")
                        .font(.caption2.weight(.heavy))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 3)
                        .background(Color.green, in: Capsule())
                        .padding(6)
                }
            }
            .overlay(alignment: .bottomLeading) {
                HStack(spacing: 4) {
                    if item.asset.mediaType == .video {
                        Image(systemName: "play.fill")
                        Text(Duration.seconds(item.asset.duration), format: .time(pattern: .minuteSecond))
                        Text("·")
                    }
                    Text(Bytes.string(item.size))
                }
                .font(.caption2.bold())
                .foregroundStyle(.white)
                .shadow(color: .black.opacity(0.6), radius: 2)
                .padding(6)
            }
            .contentShape(Rectangle())
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(accessibilityText)
            .accessibilityAddTraits(isSelected ? [.isButton, .isSelected] : .isButton)
    }

    private var accessibilityText: String {
        var parts = [item.asset.mediaType == .video ? "Video" : "Photo", Bytes.string(item.size)]
        if isKeep { parts.append("best copy") }
        if let date = item.asset.creationDate {
            parts.append(date.formatted(date: .abbreviated, time: .omitted))
        }
        return parts.joined(separator: ", ")
    }
}
