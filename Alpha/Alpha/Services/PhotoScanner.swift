import Photos
import UIKit

/// Looks through the photo library for things that are safe or worth deleting.
///
/// Runs synchronously; call it from a background task. Checks `Task.isCancelled`
/// between batches so a scan can be stopped.
final class PhotoScanner {
    typealias ProgressHandler = (_ fraction: Double, _ message: String) -> Void

    /// Videos at or above this size show up under Large Videos.
    static let largeVideoThreshold: Int64 = 50 * 1_024 * 1_024
    /// Screenshots older than this are recommended for deletion.
    static let oldScreenshotAge: TimeInterval = 30 * 24 * 60 * 60
    /// Photos taken this close together can count as similar shots.
    static let similarTimeWindow: TimeInterval = 90
    /// Max differing bits (out of 64) for two photos to count as similar.
    static let similarMaxDistance = 10

    private let imageManager = PHImageManager()
    private let batchSize = 150

    func scan(progress: ProgressHandler) -> [CategoryResult] {
        progress(0, "Reading your library…")

        let photos = fetchAssets(.image, excludingScreenshots: true)
        let screenshots = fetchScreenshots()
        let videos = fetchAssets(.video, excludingScreenshots: false)

        // 1. Fingerprint every photo (0% – 75%).
        var prints = [Fingerprint?](repeating: nil, count: photos.count)
        var start = 0
        while start < photos.count {
            if Task.isCancelled { return [] }
            let end = min(start + batchSize, photos.count)
            prints.withUnsafeMutableBufferPointer { buffer in
                let out = buffer
                DispatchQueue.concurrentPerform(iterations: end - start) { offset in
                    out[start + offset] = self.fingerprint(photos[start + offset])
                }
            }
            start = end
            progress(0.75 * Double(end) / Double(max(photos.count, 1)),
                     "Comparing photos \(end) of \(photos.count)…")
        }

        // 2. Group duplicates and similar shots.
        progress(0.76, "Finding duplicates…")
        let fingerprinted = zip(photos, prints).compactMap { asset, print in
            print.map { (asset: asset, print: $0) }
        }
        let duplicateSets = findDuplicates(fingerprinted)
        let inDuplicates = Set(duplicateSets.flatMap { $0.map(\.localIdentifier) })
        let similarSets = findSimilar(fingerprinted.filter { !inDuplicates.contains($0.asset.localIdentifier) })

        // 3. Measure file sizes for everything we'll show (76% – 100%).
        let needSizes = duplicateSets.flatMap { $0 } + similarSets.flatMap { $0 } + screenshots + videos
        var sizes: [String: Int64] = [:]
        start = 0
        while start < needSizes.count {
            if Task.isCancelled { return [] }
            let end = min(start + batchSize, needSizes.count)
            var batch = [Int64](repeating: 0, count: end - start)
            batch.withUnsafeMutableBufferPointer { buffer in
                let out = buffer
                DispatchQueue.concurrentPerform(iterations: out.count) { offset in
                    out[offset] = Self.fileSize(of: needSizes[start + offset])
                }
            }
            for (offset, size) in batch.enumerated() {
                sizes[needSizes[start + offset].localIdentifier] = size
            }
            start = end
            progress(0.76 + 0.24 * Double(end) / Double(max(needSizes.count, 1)),
                     "Measuring sizes…")
        }

        func item(_ asset: PHAsset) -> MediaItem {
            MediaItem(asset: asset, size: sizes[asset.localIdentifier] ?? 0)
        }

        // 4. Build results with recommendations.
        var results: [CategoryResult] = []
        results.append(keepBestResult(.duplicates, sets: duplicateSets, item: item))
        results.append(keepBestResult(.similar, sets: similarSets, item: item))

        let cutoff = Date().addingTimeInterval(-Self.oldScreenshotAge)
        let shotItems = screenshots.map(item)
        let oldShots = shotItems.filter {
            !$0.asset.isFavorite && ($0.asset.creationDate ?? .distantPast) < cutoff
        }
        results.append(CategoryResult(
            kind: .screenshots,
            groups: shotItems.isEmpty ? [] : [MediaGroup(items: shotItems)],
            recommended: Set(oldShots.map(\.id))
        ))

        let bigVideos = videos.map(item)
            .filter { $0.size >= Self.largeVideoThreshold }
            .sorted { $0.size > $1.size }
        results.append(CategoryResult(
            kind: .largeVideos,
            groups: bigVideos.isEmpty ? [] : [MediaGroup(items: bigVideos)],
            recommended: []
        ))

        progress(1, "Done")
        return results
    }

    // MARK: - Fetching

    private func fetchAssets(_ type: PHAssetMediaType, excludingScreenshots: Bool) -> [PHAsset] {
        let options = PHFetchOptions()
        options.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: true)]
        if excludingScreenshots {
            options.predicate = NSPredicate(
                format: "mediaType == %d AND (mediaSubtypes & %d) == 0",
                type.rawValue, PHAssetMediaSubtype.photoScreenshot.rawValue
            )
        } else {
            options.predicate = NSPredicate(format: "mediaType == %d", type.rawValue)
        }
        return Self.array(PHAsset.fetchAssets(with: options))
    }

    private func fetchScreenshots() -> [PHAsset] {
        let options = PHFetchOptions()
        options.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: true)]
        options.predicate = NSPredicate(
            format: "mediaType == %d AND (mediaSubtypes & %d) != 0",
            PHAssetMediaType.image.rawValue, PHAssetMediaSubtype.photoScreenshot.rawValue
        )
        return Self.array(PHAsset.fetchAssets(with: options))
    }

    private static func array(_ result: PHFetchResult<PHAsset>) -> [PHAsset] {
        guard result.count > 0 else { return [] }
        return result.objects(at: IndexSet(integersIn: 0..<result.count))
    }

    // MARK: - Fingerprints

    struct Fingerprint {
        /// 64-bit difference hash: survives resizing and recompression.
        let hash: UInt64
        /// Average brightness, 0–255.
        let luma: Int
    }

    private func fingerprint(_ asset: PHAsset) -> Fingerprint? {
        let options = PHImageRequestOptions()
        options.isSynchronous = true
        options.deliveryMode = .fastFormat
        options.resizeMode = .fast
        options.isNetworkAccessAllowed = false

        var cgImage: CGImage?
        imageManager.requestImage(
            for: asset,
            targetSize: CGSize(width: 64, height: 64),
            contentMode: .aspectFit,
            options: options
        ) { image, _ in
            cgImage = image?.cgImage
        }
        guard let cgImage else { return nil }
        return ImageHasher.fingerprint(cgImage)
    }

    private func findDuplicates(_ photos: [(asset: PHAsset, print: Fingerprint)]) -> [[PHAsset]] {
        struct Key: Hashable {
            let hash: UInt64
            let aspect: Int
        }
        var buckets: [Key: [(asset: PHAsset, print: Fingerprint)]] = [:]
        for photo in photos {
            // Nearly flat images (all black, all white) hash to almost nothing
            // and would match each other; leave them out.
            let bits = photo.print.hash.nonzeroBitCount
            guard bits >= 3, bits <= 61 else { continue }
            let aspect = Int((Double(photo.asset.pixelWidth) / Double(max(photo.asset.pixelHeight, 1)) * 100).rounded())
            buckets[Key(hash: photo.print.hash, aspect: aspect), default: []].append(photo)
        }

        var sets: [[PHAsset]] = []
        for bucket in buckets.values where bucket.count > 1 {
            // Split the bucket where brightness jumps, so look-alike but
            // different pictures don't end up together.
            let sorted = bucket.sorted { $0.print.luma < $1.print.luma }
            var current = [sorted[0]]
            for photo in sorted.dropFirst() {
                if photo.print.luma - current.last!.print.luma <= 6 {
                    current.append(photo)
                } else {
                    if current.count > 1 { sets.append(current.map(\.asset)) }
                    current = [photo]
                }
            }
            if current.count > 1 { sets.append(current.map(\.asset)) }
        }
        return sets.sorted { ($0.first?.creationDate ?? .distantPast) > ($1.first?.creationDate ?? .distantPast) }
    }

    /// Photos must already be sorted oldest first.
    private func findSimilar(_ photos: [(asset: PHAsset, print: Fingerprint)]) -> [[PHAsset]] {
        var sets: [[PHAsset]] = []
        var current: [(asset: PHAsset, print: Fingerprint)] = []

        func close() {
            if current.count > 1 { sets.append(current.map(\.asset)) }
            current = []
        }

        for photo in photos {
            guard let last = current.last,
                  let lastDate = last.asset.creationDate,
                  let date = photo.asset.creationDate
            else {
                close()
                current = [photo]
                continue
            }
            let closeInTime = date.timeIntervalSince(lastDate) <= Self.similarTimeWindow
            let looksAlike = (photo.print.hash ^ last.print.hash).nonzeroBitCount <= Self.similarMaxDistance
            if closeInTime && looksAlike {
                current.append(photo)
            } else {
                close()
                current = [photo]
            }
        }
        close()
        return sets.reversed()
    }

    // MARK: - Recommendations

    /// For each set, keep the best photo and recommend deleting the rest.
    private func keepBestResult(_ kind: CategoryKind, sets: [[PHAsset]], item: (PHAsset) -> MediaItem) -> CategoryResult {
        var groups: [MediaGroup] = []
        var recommended = Set<String>()
        for set in sets {
            let items = set.map(item)
            let best = items.max { Self.quality($0) < Self.quality($1) }!
            let ordered = [best] + items.filter { $0.id != best.id }
            groups.append(MediaGroup(items: ordered, keepID: best.id))
            for other in ordered.dropFirst() where !other.asset.isFavorite {
                recommended.insert(other.id)
            }
        }
        return CategoryResult(kind: kind, groups: groups, recommended: recommended)
    }

    /// Favorites first, then the highest resolution, then the largest file
    /// (for the same resolution a bigger file usually means more detail).
    private static func quality(_ item: MediaItem) -> (Int, Int, Int64) {
        (item.asset.isFavorite ? 1 : 0, item.asset.pixelWidth * item.asset.pixelHeight, item.size)
    }

    // MARK: - Sizes

    static func fileSize(of asset: PHAsset) -> Int64 {
        PHAssetResource.assetResources(for: asset).reduce(Int64(0)) { total, resource in
            total + ((resource.value(forKey: "fileSize") as? NSNumber)?.int64Value ?? 0)
        }
    }
}
