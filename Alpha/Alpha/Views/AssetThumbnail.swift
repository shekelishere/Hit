import Photos
import SwiftUI

/// Loads and shows a photo or video frame from the library.
struct AssetThumbnail: View {
    let asset: PHAsset
    var pointSize: CGFloat = 140

    @Environment(\.displayScale) private var displayScale
    @State private var image: UIImage?

    var body: some View {
        ZStack {
            Rectangle().fill(Color(.tertiarySystemFill))
            if let image {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFill()
            }
        }
        .task(id: asset.localIdentifier) {
            let side = pointSize * displayScale
            image = await ThumbnailLoader.image(for: asset, size: CGSize(width: side, height: side))
        }
    }
}

enum ThumbnailLoader {
    private static let manager = PHCachingImageManager()

    static func image(for asset: PHAsset, size: CGSize) async -> UIImage? {
        let options = PHImageRequestOptions()
        // highQualityFormat calls the handler exactly once, which the continuation needs.
        options.deliveryMode = .highQualityFormat
        options.resizeMode = .fast
        options.isNetworkAccessAllowed = true

        return await withCheckedContinuation { continuation in
            manager.requestImage(for: asset, targetSize: size, contentMode: .aspectFill, options: options) { image, _ in
                continuation.resume(returning: image)
            }
        }
    }
}
