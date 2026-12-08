package app.alpha.storagecleaner

import android.net.Uri

enum class CategoryKind(
    val title: String,
    val advice: String,
    /** Shown in sets where one item is kept and the rest can go. */
    val grouped: Boolean,
    /** Needs "All files access"; shown as a file list instead of a photo grid. */
    val isFiles: Boolean,
) {
    DUPLICATES(
        "Duplicate Photos",
        "Exact copies of the same photo. Alpha keeps the best copy of each and marks the rest.",
        grouped = true, isFiles = false,
    ),
    SIMILAR(
        "Similar Photos",
        "Near-identical shots taken seconds apart. Alpha keeps the best one in each set and marks the others.",
        grouped = true, isFiles = false,
    ),
    SCREENSHOTS(
        "Screenshots",
        "Screenshots older than 30 days are marked. They're usually taken once and never looked at again.",
        grouped = false, isFiles = false,
    ),
    LARGE_VIDEOS(
        "Large Videos",
        "Your biggest videos, largest first. Nothing is marked: pick the ones you don't need, or back them up first.",
        grouped = false, isFiles = false,
    ),
    APK_FILES(
        "Installer Files (APK)",
        "APK files are app installers left behind after installing. Apps keep working without them, so they are all marked.",
        grouped = false, isFiles = true,
    ),
    BIG_DOWNLOADS(
        "Big Downloads",
        "Files over 20 MB in your Download folder. Ones older than 3 months are marked.",
        grouped = false, isFiles = true,
    ),
}

data class MediaItem(
    val uri: Uri,
    val name: String,
    /** Folder inside shared storage, e.g. "Pictures/Screenshots/". */
    val folder: String,
    val size: Long,
    val dateMillis: Long,
    val width: Int,
    val height: Int,
    val isVideo: Boolean,
    val durationMs: Long,
    val isFavorite: Boolean,
    val mime: String?,
    /** Photos and videos have thumbnails; other files don't. */
    val hasThumbnail: Boolean,
) {
    val key: String = uri.toString()
}

data class MediaGroup(
    val items: List<MediaItem>,
    /** The item Alpha suggests keeping, for grouped categories. */
    val keepKey: String? = null,
)

data class CategoryResult(
    val kind: CategoryKind,
    val groups: List<MediaGroup>,
    /** Keys of items Alpha recommends deleting. */
    val recommended: Set<String>,
) {
    val allItems: List<MediaItem> = groups.flatMap { it.items }
    val itemCount: Int get() = allItems.size
    val totalSize: Long = allItems.sumOf { it.size }
    val recommendedSize: Long = allItems.filter { it.key in recommended }.sumOf { it.size }

    fun without(keys: Set<String>): CategoryResult {
        val minimum = if (kind.grouped) 2 else 1
        val newGroups = groups
            .map { group ->
                MediaGroup(
                    items = group.items.filter { it.key !in keys },
                    keepKey = group.keepKey?.takeIf { it !in keys },
                )
            }
            .filter { it.items.size >= minimum }
        val remaining = newGroups.flatMap { it.items }.map { it.key }.toSet()
        return CategoryResult(kind, newGroups, recommended intersect remaining)
    }
}

data class AppItem(
    val packageName: String,
    val label: String,
    /** App + data + cache. */
    val sizeBytes: Long,
    val cacheBytes: Long,
    /** 0 when Android has no record of the app being used. */
    val lastUsedMillis: Long,
    val installedMillis: Long,
    val recommended: Boolean,
)
