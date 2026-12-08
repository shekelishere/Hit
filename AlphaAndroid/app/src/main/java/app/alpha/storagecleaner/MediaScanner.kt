package app.alpha.storagecleaner

import android.content.ContentResolver
import android.content.ContentUris
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import android.provider.BaseColumns
import android.provider.MediaStore
import android.util.Log
import android.util.Size
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.ensureActive
import java.util.concurrent.TimeUnit

/** Looks through photos, videos and (with All files access) downloads for things worth deleting. */
class MediaScanner(context: Context) {
    private val resolver: ContentResolver = context.contentResolver

    companion object {
        const val LARGE_VIDEO_BYTES = 50L * 1024 * 1024
        const val BIG_DOWNLOAD_BYTES = 20L * 1024 * 1024
        val OLD_SCREENSHOT_MS = TimeUnit.DAYS.toMillis(30)
        val OLD_DOWNLOAD_MS = TimeUnit.DAYS.toMillis(90)
        val SIMILAR_WINDOW_MS = TimeUnit.SECONDS.toMillis(90)
        const val SIMILAR_MAX_DISTANCE = 10
        const val DUPLICATE_MAX_DISTANCE = 3
        private const val APK_MIME = "application/vnd.android.package-archive"
    }

    private data class Printed(val item: MediaItem, val print: ImageHasher.Fingerprint)

    suspend fun scan(includeFiles: Boolean, progress: (Float, String) -> Unit): List<CategoryResult> = coroutineScope {
        progress(0f, "Reading your library…")
        val images = query(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL), isVideo = false)
        val videos = query(MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL), isVideo = true)
        val (screenshots, photos) = images.partition(::isScreenshot)

        // 1. Fingerprint every photo (0% – 90%).
        val prints = arrayOfNulls<ImageHasher.Fingerprint>(photos.size)
        photos.indices.chunked(8).forEach { chunk ->
            ensureActive()
            chunk.map { i -> async(Dispatchers.IO) { prints[i] = fingerprint(photos[i]) } }.awaitAll()
            val done = chunk.last() + 1
            progress(0.9f * done / photos.size, "Comparing photos $done of ${photos.size}…")
        }

        // 2. Group duplicates and similar shots.
        progress(0.9f, "Finding duplicates…")
        val printed = photos.indices.mapNotNull { i -> prints[i]?.let { Printed(photos[i], it) } }
        Log.i("Alpha", "Photos: ${photos.size}, fingerprinted: ${printed.size}, screenshots: ${screenshots.size}, videos: ${videos.size}")
        val duplicateSets = findDuplicates(printed)
        val inDuplicates = duplicateSets.flatten().map { it.key }.toSet()
        val similarSets = findSimilar(printed.filter { it.item.key !in inDuplicates })

        val now = System.currentTimeMillis()
        val results = mutableListOf(
            keepBest(CategoryKind.DUPLICATES, duplicateSets),
            keepBest(CategoryKind.SIMILAR, similarSets),
            flat(
                CategoryKind.SCREENSHOTS,
                screenshots.sortedByDescending { it.dateMillis },
            ) { !it.isFavorite && now - it.dateMillis > OLD_SCREENSHOT_MS },
            flat(
                CategoryKind.LARGE_VIDEOS,
                videos.filter { it.size >= LARGE_VIDEO_BYTES }.sortedByDescending { it.size },
            ) { false },
        )

        // 3. Files outside the photo library, if allowed.
        if (includeFiles) {
            ensureActive()
            progress(0.95f, "Looking through downloads…")
            val files = MediaStore.Files.getContentUri(MediaStore.VOLUME_EXTERNAL)
            val apks = queryFiles(
                files,
                "${MediaStore.MediaColumns.SIZE} > 0 AND (${MediaStore.MediaColumns.MIME_TYPE} = ? OR ${MediaStore.MediaColumns.DISPLAY_NAME} LIKE ?)",
                arrayOf(APK_MIME, "%.apk"),
            )
            results += flat(CategoryKind.APK_FILES, apks.sortedByDescending { it.size }) { true }

            val downloads = queryFiles(
                files,
                "${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ? AND ${MediaStore.MediaColumns.SIZE} >= ? " +
                    "AND ${MediaStore.Files.FileColumns.MEDIA_TYPE} NOT IN (1, 3) " +
                    "AND (${MediaStore.MediaColumns.MIME_TYPE} IS NULL OR ${MediaStore.MediaColumns.MIME_TYPE} != ?) " +
                    "AND ${MediaStore.MediaColumns.DISPLAY_NAME} NOT LIKE ?",
                arrayOf("Download/%", BIG_DOWNLOAD_BYTES.toString(), APK_MIME, "%.apk"),
            )
            results += flat(CategoryKind.BIG_DOWNLOADS, downloads.sortedByDescending { it.size }) {
                now - it.dateMillis > OLD_DOWNLOAD_MS
            }
        }

        progress(1f, "Done")
        results
    }

    // MARK: Queries

    private fun query(collection: Uri, isVideo: Boolean): List<MediaItem> {
        val projection = arrayOf(
            BaseColumns._ID,
            MediaStore.MediaColumns.DISPLAY_NAME,
            MediaStore.MediaColumns.SIZE,
            MediaStore.MediaColumns.DATE_TAKEN,
            MediaStore.MediaColumns.DATE_MODIFIED,
            MediaStore.MediaColumns.WIDTH,
            MediaStore.MediaColumns.HEIGHT,
            MediaStore.MediaColumns.RELATIVE_PATH,
            MediaStore.MediaColumns.IS_FAVORITE,
            MediaStore.MediaColumns.MIME_TYPE,
            MediaStore.MediaColumns.DURATION,
        )
        val items = mutableListOf<MediaItem>()
        resolver.query(collection, projection, null, null, "${MediaStore.MediaColumns.DATE_TAKEN} ASC")?.use { c ->
            val id = c.getColumnIndexOrThrow(BaseColumns._ID)
            val name = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DISPLAY_NAME)
            val size = c.getColumnIndexOrThrow(MediaStore.MediaColumns.SIZE)
            val taken = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DATE_TAKEN)
            val modified = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DATE_MODIFIED)
            val width = c.getColumnIndexOrThrow(MediaStore.MediaColumns.WIDTH)
            val height = c.getColumnIndexOrThrow(MediaStore.MediaColumns.HEIGHT)
            val path = c.getColumnIndexOrThrow(MediaStore.MediaColumns.RELATIVE_PATH)
            val favorite = c.getColumnIndexOrThrow(MediaStore.MediaColumns.IS_FAVORITE)
            val mime = c.getColumnIndexOrThrow(MediaStore.MediaColumns.MIME_TYPE)
            val duration = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DURATION)
            while (c.moveToNext()) {
                val dateTaken = c.getLong(taken)
                items += MediaItem(
                    uri = ContentUris.withAppendedId(collection, c.getLong(id)),
                    name = c.getString(name) ?: "",
                    folder = c.getString(path) ?: "",
                    size = c.getLong(size),
                    dateMillis = if (dateTaken > 0) dateTaken else c.getLong(modified) * 1000,
                    width = c.getInt(width),
                    height = c.getInt(height),
                    isVideo = isVideo,
                    durationMs = if (isVideo) c.getLong(duration) else 0,
                    isFavorite = c.getInt(favorite) == 1,
                    mime = c.getString(mime),
                    hasThumbnail = true,
                )
            }
        }
        return items
    }

    private fun queryFiles(collection: Uri, selection: String, args: Array<String>): List<MediaItem> {
        val projection = arrayOf(
            BaseColumns._ID,
            MediaStore.MediaColumns.DISPLAY_NAME,
            MediaStore.MediaColumns.SIZE,
            MediaStore.MediaColumns.DATE_MODIFIED,
            MediaStore.MediaColumns.MIME_TYPE,
        )
        val items = mutableListOf<MediaItem>()
        resolver.query(collection, projection, selection, args, null)?.use { c ->
            val id = c.getColumnIndexOrThrow(BaseColumns._ID)
            val name = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DISPLAY_NAME)
            val size = c.getColumnIndexOrThrow(MediaStore.MediaColumns.SIZE)
            val modified = c.getColumnIndexOrThrow(MediaStore.MediaColumns.DATE_MODIFIED)
            val mime = c.getColumnIndexOrThrow(MediaStore.MediaColumns.MIME_TYPE)
            while (c.moveToNext()) {
                items += MediaItem(
                    uri = ContentUris.withAppendedId(collection, c.getLong(id)),
                    name = c.getString(name) ?: "Unnamed file",
                    folder = "",
                    size = c.getLong(size),
                    dateMillis = c.getLong(modified) * 1000,
                    width = 0,
                    height = 0,
                    isVideo = false,
                    durationMs = 0,
                    isFavorite = false,
                    mime = c.getString(mime),
                    hasThumbnail = false,
                )
            }
        }
        return items
    }

    private fun isScreenshot(item: MediaItem): Boolean =
        item.folder.contains("screenshot", ignoreCase = true) ||
            item.name.startsWith("screenshot", ignoreCase = true)

    // MARK: Fingerprints

    private fun fingerprint(item: MediaItem): ImageHasher.Fingerprint? = try {
        val thumb = resolver.loadThumbnail(item.uri, Size(96, 96), null)
        val soft = if (thumb.config == Bitmap.Config.HARDWARE) thumb.copy(Bitmap.Config.ARGB_8888, false) else thumb
        val print = ImageHasher.fingerprint(soft)
        if (soft !== thumb) soft.recycle()
        thumb.recycle()
        print
    } catch (e: Exception) {
        null
    }

    private fun findDuplicates(photos: List<Printed>): List<List<MediaItem>> {
        // Nearly flat images (all black, all white) hash to almost nothing
        // and would match each other; leave them out.
        val list = photos.filter { java.lang.Long.bitCount(it.print.hash) in 3..61 }
        val aspects = list.map { (it.item.width.toDouble() / it.item.height.coerceAtLeast(1) * 100).toInt() }

        val parent = IntArray(list.size) { it }
        fun root(x: Int): Int {
            var r = x
            while (parent[r] != r) {
                parent[r] = parent[parent[r]]
                r = parent[r]
            }
            return r
        }

        // Copies of a photo (resized, re-saved) can differ by a few bits. Two hashes
        // within 3 bits of each other always share one of their four 16-bit quarters,
        // so only photos sharing a quarter need comparing.
        val buckets = HashMap<Long, MutableList<Int>>()
        list.forEachIndexed { i, photo ->
            for (quarter in 0 until 4) {
                val key = (quarter.toLong() shl 16) or ((photo.print.hash ushr (quarter * 16)) and 0xFFFF)
                buckets.getOrPut(key) { mutableListOf() } += i
            }
        }
        for (bucket in buckets.values) {
            if (bucket.size < 2 || bucket.size > 3000) continue
            for (x in bucket.indices) {
                for (y in x + 1 until bucket.size) {
                    val i = bucket[x]
                    val j = bucket[y]
                    if (ImageHasher.distance(list[i].print.hash, list[j].print.hash) <= DUPLICATE_MAX_DISTANCE &&
                        kotlin.math.abs(list[i].print.luma - list[j].print.luma) <= 8 &&
                        kotlin.math.abs(aspects[i] - aspects[j]) <= 2
                    ) {
                        parent[root(i)] = root(j)
                    }
                }
            }
        }

        return list.indices
            .groupBy(::root)
            .values
            .filter { it.size > 1 }
            .map { set -> set.map { list[it].item } }
            .sortedByDescending { set -> set.maxOf { it.dateMillis } }
    }

    /** Photos must be sorted oldest first. */
    private fun findSimilar(photos: List<Printed>): List<List<MediaItem>> {
        val sets = mutableListOf<List<MediaItem>>()
        var current = mutableListOf<Printed>()
        for (photo in photos) {
            val last = current.lastOrNull()
            if (last != null &&
                photo.item.dateMillis - last.item.dateMillis in 0..SIMILAR_WINDOW_MS &&
                ImageHasher.distance(photo.print.hash, last.print.hash) <= SIMILAR_MAX_DISTANCE
            ) {
                current += photo
            } else {
                if (current.size > 1) sets += current.map { it.item }
                current = mutableListOf(photo)
            }
        }
        if (current.size > 1) sets += current.map { it.item }
        return sets.reversed()
    }

    // MARK: Recommendations

    /** For each set, keep the best photo and recommend deleting the rest. */
    private fun keepBest(kind: CategoryKind, sets: List<List<MediaItem>>): CategoryResult {
        val recommended = mutableSetOf<String>()
        val groups = sets.map { set ->
            // Favorites first, then highest resolution, then the biggest file
            // (at the same resolution a bigger file usually means more detail).
            val best = set.maxWith(
                compareBy<MediaItem>({ it.isFavorite }, { it.width.toLong() * it.height }, { it.size }),
            )
            val ordered = listOf(best) + set.filter { it.key != best.key }
            ordered.drop(1).filter { !it.isFavorite }.forEach { recommended += it.key }
            MediaGroup(ordered, keepKey = best.key)
        }
        return CategoryResult(kind, groups, recommended)
    }

    private fun flat(kind: CategoryKind, items: List<MediaItem>, recommend: (MediaItem) -> Boolean): CategoryResult =
        CategoryResult(
            kind = kind,
            groups = if (items.isEmpty()) emptyList() else listOf(MediaGroup(items)),
            recommended = items.filter(recommend).map { it.key }.toSet(),
        )
}
