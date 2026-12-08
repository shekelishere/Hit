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
     * Shrinks the image to 9×8 grayscale pixels and records, for each row,
     * whether brightness goes down or up from one pixel to the next.
     * Copies of the same picture get the same hash; different pictures almost never do.
     */
    fun fingerprint(bitmap: Bitmap): Fingerprint {
        val small = Bitmap.createScaledBitmap(bitmap, 9, 8, true)
        val pixels = IntArray(72)
        small.getPixels(pixels, 0, 9, 0, 0, 9, 8)
        if (small !== bitmap) small.recycle()

        val gray = IntArray(72) { i ->
            val c = pixels[i]
            (Color.red(c) * 299 + Color.green(c) * 587 + Color.blue(c) * 114) / 1000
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
