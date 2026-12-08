package app.alpha.storagecleaner

import android.graphics.Bitmap
import android.graphics.Color

object ImageHasher {
    class Fingerprint(
        /** 64-bit difference hash: survives resizing and recompression. */
        val hash: Long,
        /** Average brightness, 0–255. */
        val luma: Int,
    )

    /**
     * Splits the image into a 9×8 grid, averages the brightness of each cell,
     * and records, for each row, whether brightness goes down or up from one
     * cell to the next. Copies of the same picture (resized, recompressed,
     * re-saved) get the same or a very close hash; different pictures don't.
     */
    fun fingerprint(bitmap: Bitmap): Fingerprint {
        val w = bitmap.width
        val h = bitmap.height
        val pixels = IntArray(w * h)
        bitmap.getPixels(pixels, 0, w, 0, 0, w, h)

        val gray = IntArray(72)
        for (cy in 0 until 8) {
            val y0 = cy * h / 8
            val y1 = maxOf((cy + 1) * h / 8, y0 + 1)
            for (cx in 0 until 9) {
                val x0 = cx * w / 9
                val x1 = maxOf((cx + 1) * w / 9, x0 + 1)
                var sum = 0L
                for (y in y0 until minOf(y1, h)) {
                    for (x in x0 until minOf(x1, w)) {
                        val c = pixels[y * w + x]
                        sum += (Color.red(c) * 299 + Color.green(c) * 587 + Color.blue(c) * 114) / 1000
                    }
                }
                val count = (minOf(y1, h) - y0) * (minOf(x1, w) - x0)
                gray[cy * 9 + cx] = if (count > 0) (sum / count).toInt() else 0
            }
        }

        var hash = 0L
        for (y in 0 until 8) {
            for (x in 0 until 8) {
                hash = hash shl 1
                if (gray[y * 9 + x] > gray[y * 9 + x + 1]) hash = hash or 1L
            }
        }
        return Fingerprint(hash, gray.sum() / gray.size)
    }

    fun distance(a: Long, b: Long): Int = java.lang.Long.bitCount(a xor b)
}
