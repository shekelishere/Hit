package app.alpha.storagecleaner

import android.app.AppOpsManager
import android.app.usage.StorageStatsManager
import android.app.usage.UsageStatsManager
import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Process
import java.util.concurrent.TimeUnit

/** Finds installed apps you haven't opened in a while, with how much space each takes. */
class AppScanner(private val context: Context) {
    companion object {
        val UNUSED_AFTER_MS = TimeUnit.DAYS.toMillis(30)
    }

    fun hasUsageAccess(): Boolean {
        val appOps = context.getSystemService(AppOpsManager::class.java)
        val mode = appOps.unsafeCheckOpNoThrow(
            AppOpsManager.OPSTR_GET_USAGE_STATS,
            Process.myUid(),
            context.packageName,
        )
        return mode == AppOpsManager.MODE_ALLOWED
    }

    @Suppress("DEPRECATION")
    fun isInstalled(packageName: String): Boolean = try {
        context.packageManager.getPackageInfo(packageName, 0)
        true
    } catch (e: PackageManager.NameNotFoundException) {
        false
    }

    @Suppress("DEPRECATION")
    fun scan(): List<AppItem> {
        val pm = context.packageManager
        val usage = context.getSystemService(UsageStatsManager::class.java)
        val storage = context.getSystemService(StorageStatsManager::class.java)
        val now = System.currentTimeMillis()

        val lastUsed: Map<String, Long> = try {
            usage.queryAndAggregateUsageStats(now - TimeUnit.DAYS.toMillis(730), now)
                .mapValues { (_, stats) -> maxOf(stats.lastTimeUsed, stats.lastTimeVisible) }
        } catch (e: Exception) {
            emptyMap()
        }

        val systemFlags = ApplicationInfo.FLAG_SYSTEM or ApplicationInfo.FLAG_UPDATED_SYSTEM_APP
        return pm.getInstalledApplications(0)
            .filter { it.flags and systemFlags == 0 && it.packageName != context.packageName }
            .mapNotNull { info ->
                val installed = try {
                    pm.getPackageInfo(info.packageName, 0).firstInstallTime
                } catch (e: Exception) {
                    return@mapNotNull null
                }
                val stats = try {
                    storage.queryStatsForPackage(info.storageUuid, info.packageName, Process.myUserHandle())
                } catch (e: Exception) {
                    null
                }
                val used = lastUsed[info.packageName]?.takeIf { it > 0 } ?: 0L
                val idleSince = if (used > 0) used else installed
                AppItem(
                    packageName = info.packageName,
                    label = pm.getApplicationLabel(info).toString(),
                    sizeBytes = stats?.let { it.appBytes + it.dataBytes + it.cacheBytes } ?: 0L,
                    cacheBytes = stats?.cacheBytes ?: 0L,
                    lastUsedMillis = used,
                    installedMillis = installed,
                    recommended = now - idleSince > UNUSED_AFTER_MS,
                )
            }
            .sortedWith(compareByDescending<AppItem> { it.recommended }.thenByDescending { it.sizeBytes })
    }
}
