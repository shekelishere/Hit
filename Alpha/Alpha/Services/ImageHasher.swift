import CoreGraphics

enum ImageHasher {
    /// Shrinks the image to 9×8 grayscale pixels and records, for each row,
    /// whether brightness goes down or up from one pixel to the next.
    /// Copies of the same picture (resized, recompressed, re-saved) get the
    /// same 64-bit hash; different pictures almost never do.
    static func fingerprint(_ image: CGImage) -> PhotoScanner.Fingerprint? {
        let width = 9
        let height = 8
        var pixels = [UInt8](repeating: 0, count: width * height)

        let drawn: Bool = pixels.withUnsafeMutableBytes { raw in
            guard let context = CGContext(
                data: raw.baseAddress,
                width: width,
                height: height,
                bitsPerComponent: 8,
                bytesPerRow: width,
                space: CGColorSpaceCreateDeviceGray(),
                bitmapInfo: CGImageAlphaInfo.none.rawValue
            ) else { return false }
            context.interpolationQuality = .medium
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        guard drawn else { return nil }

        var hash: UInt64 = 0
        for y in 0..<height {
            for x in 0..<(width - 1) {
                hash <<= 1
                if pixels[y * width + x] > pixels[y * width + x + 1] {
                    hash |= 1
                }
            }
        }
        let luma = pixels.reduce(0) { $0 + Int($1) } / pixels.count
        return PhotoScanner.Fingerprint(hash: hash, luma: luma)
    }
}
