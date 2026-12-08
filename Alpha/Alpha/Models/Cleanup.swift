import Photos
import SwiftUI

enum CategoryKind: String, CaseIterable, Identifiable {
    case duplicates
    case similar
    case screenshots
    case largeVideos

    var id: String { rawValue }

    var title: String {
        switch self {
        case .duplicates: "Duplicate Photos"
        case .similar: "Similar Photos"
        case .screenshots: "Screenshots"
        case .largeVideos: "Large Videos"
        }
    }

    var symbol: String {
        switch self {
        case .duplicates: "square.on.square"
        case .similar: "rectangle.stack"
        case .screenshots: "iphone.gen3"
        case .largeVideos: "video"
        }
    }

    var tint: Color {
        switch self {
        case .duplicates: .pink
        case .similar: .orange
        case .screenshots: .teal
        case .largeVideos: .indigo
        }
    }

    /// Why Alpha recommends (or doesn't recommend) deleting these.
    var advice: String {
        switch self {
        case .duplicates:
            "Exact copies of the same photo. Alpha keeps the best copy of each and marks the rest for deletion."
        case .similar:
            "Burst-like shots taken seconds apart. Alpha keeps the highest-quality one in each set and marks the others."
        case .screenshots:
            "Screenshots older than 30 days are marked. They are usually taken once and never looked at again."
        case .largeVideos:
            "Your biggest videos, largest first. Nothing is marked: pick the ones you don't need, or save them elsewhere first."
        }
    }

    /// Whether items are shown in sets (keep one, delete the rest) or as one flat list.
    var isGrouped: Bool { self == .duplicates || self == .similar }
}

struct MediaItem: Identifiable, Hashable {
    let asset: PHAsset
    let size: Int64

    var id: String { asset.localIdentifier }

    static func == (lhs: MediaItem, rhs: MediaItem) -> Bool { lhs.id == rhs.id }
    func hash(into hasher: inout Hasher) { hasher.combine(id) }
}

struct MediaGroup: Identifiable {
    let id = UUID()
    var items: [MediaItem]
    /// The item Alpha suggests keeping, for grouped categories.
    var keepID: String?
}

struct CategoryResult: Identifiable {
    let kind: CategoryKind
    var groups: [MediaGroup]
    /// Items Alpha recommends deleting.
    var recommended: Set<String>

    var id: CategoryKind { kind }
    var allItems: [MediaItem] { groups.flatMap(\.items) }
    var itemCount: Int { groups.reduce(0) { $0 + $1.items.count } }
    var totalSize: Int64 { allItems.reduce(0) { $0 + $1.size } }
    var recommendedSize: Int64 {
        allItems.filter { recommended.contains($0.id) }.reduce(0) { $0 + $1.size }
    }

    mutating func remove(ids: Set<String>) {
        for index in groups.indices {
            groups[index].items.removeAll { ids.contains($0.id) }
            if let keep = groups[index].keepID, ids.contains(keep) {
                groups[index].keepID = nil
            }
        }
        // A set with one photo left is no longer a duplicate/similar set.
        let minimum = kind.isGrouped ? 2 : 1
        groups.removeAll { $0.items.count < minimum }
        let remaining = Set(allItems.map(\.id))
        recommended = recommended.intersection(remaining).subtracting(ids)
    }
}
