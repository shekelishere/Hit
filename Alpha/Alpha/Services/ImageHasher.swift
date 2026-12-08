import CoreGraphics

enum ImageHasher {
    /// Splits the image into a 9×8 grid, averages the brightness of each cell,
    /// and records, for each row, whether brightness goes down or up from one
    /// cell to the next. Copies of the same picture (resized, recompressed,
    /// re-saved) get the same or a very close hash; different pictures don't.
    static func fingerprint(_ image: CGImage) -> PhotoScanner.Fingerprint? {
        let cell = 8
        let width = 9 * cell
        let height = 8 * cell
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

        var gray = [Int](repeating: 0, count: 72)
        for cy in 0..<8 {
            for cx in 0..<9 {
                var sum = 0
                for y in (cy * cell)..<((cy + 1) * cell) {
                    for x in (cx * cell)..<((cx + 1) * cell) {
                        sum += Int(pixels[y * width + x])
                    }
                }
                gray[cy * 9 + cx] = sum / (cell * cell)
            }
        }

        var hash: UInt64 = 0
        for y in 0..<8 {
            for x in 0..<8 {
                hash <<= 1
                if gray[y * 9 + x] > gray[y * 9 + x + 1] {
                    hash |= 1
                }
            }
        }
        let luma = gray.reduce(0, +) / gray.count
        return PhotoScanner.Fingerprint(hash: hash, luma: luma)
    }
}
