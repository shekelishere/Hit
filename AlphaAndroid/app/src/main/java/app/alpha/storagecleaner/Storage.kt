package app.alpha.storagecleaner

import android.app.usage.StorageStatsManager
import android.content.Context
import android.os.Environment
import android.os.StatFs
import android.os.storage.StorageManager
import java.util.Locale
import java.util.concurrent.TimeUnit

data class StorageInfo(val total: Long, val free: Long) {
    val used: Long get() = (total - free).coerceAtLeast(0)
    val usedFraction: Float get() = if (total > 0) used.toFloat() / total else 0f

    companion object {
        fun read(context: Context): StorageInfo? = try {
            val stats = context.getSystemService(StorageStatsManager::class.java)
            StorageInfo(
                total = stats.getTotalBytes(StorageManager.UUID_DEFAULT),
                free = stats.getFreeBytes(StorageManager.UUID_DEFAULT),
            )
        } catch (e: Exception) {
            try {
                val fs = StatFs(Environment.getDataDirectory().path)
                StorageInfo(fs.totalBytes, fs.availableBytes)
            } catch (e: Exception) {
                null
            }
        }
    }
}

/** Sizes in the same units Android's Settings uses (1 GB = 1,000,000,000 bytes). */
fun formatBytes(bytes: Long): String {
    if (bytes < 1000) return "$bytes B"
    val units = listOf("KB", "MB", "GB", "TB")
    var value = bytes / 1000.0
    var unit = 0
    while (value >= 1000 && unit < units.lastIndex) {
        value /= 1000
        unit++
    }
    val pattern = if (value < 10 && unit >= 2) "%.1f %s" else "%.0f %s"
    return String.format(Locale.getDefault(), pattern, value, units[unit])
}

fun formatAgo(millis: Long, now: Long = System.currentTimeMillis()): String {
    if (millis <= 0) return "a long time ago"
    val days = TimeUnit.MILLISECONDS.toDays(now - millis)
    return when {
        days < 1 -> "today"
        days < 2 -> "yesterday"
        days < 30 -> "$days days ago"
        days < 60 -> "a month ago"
        days < 365 -> "${days / 30} months ago"
        days < 730 -> "a year ago"
        else -> "${days / 365} years ago"
    }
}

fun formatDuration(ms: Long): String {
    val total = ms / 1000
    val h = total / 3600
    val m = (total % 3600) / 60
    val s = total % 60
    return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
}
