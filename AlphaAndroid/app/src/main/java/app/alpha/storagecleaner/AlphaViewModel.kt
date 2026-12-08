package app.alpha.storagecleaner

import android.Manifest
import android.app.Application
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.activity.result.IntentSenderRequest
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class MediaAccess { NONE, PARTIAL, FULL }
enum class ScanPhase { IDLE, SCANNING, DONE }

/** A delete Alpha asks the user to confirm in its own dialog (when it has All files access). */
data class PendingDelete(val keys: Set<String>, val count: Int, val bytes: Long)

class AlphaViewModel(app: Application) : AndroidViewModel(app) {
    private val context: Context get() = getApplication()
    private val prefs = app.getSharedPreferences("alpha", Context.MODE_PRIVATE)
    private val appScanner = AppScanner(app)

    var storage by mutableStateOf(StorageInfo.read(app)); private set
    var mediaAccess by mutableStateOf(MediaAccess.NONE); private set
    var allFilesAccess by mutableStateOf(false); private set
    var usageAccess by mutableStateOf(false); private set

    var phase by mutableStateOf(ScanPhase.IDLE); private set
    var progress by mutableStateOf(0f); private set
    var progressMessage by mutableStateOf(""); private set
    var results by mutableStateOf<List<CategoryResult>>(emptyList()); private set

    var apps by mutableStateOf<List<AppItem>?>(null); private set
    var appsLoading by mutableStateOf(false); private set

    var cleanedBytes by mutableLongStateOf(prefs.getLong("cleanedBytes", 0)); private set
    var pendingDelete by mutableStateOf<PendingDelete?>(null); private set
    var systemDeleteRequest by mutableStateOf<IntentSenderRequest?>(null); private set
    private var systemDeleteKeys: Set<String> = emptySet()
    var uninstallQueue by mutableStateOf<List<String>>(emptyList()); private set
    var message by mutableStateOf<String?>(null)

    private var scanJob: Job? = null
    /** What the access looked like when the last scan ran, to rescan when it grows. */
    private var scannedWith: Pair<MediaAccess, Boolean>? = null

    val recommendedBytes: Long get() = results.sumOf { it.recommendedSize }
    val recommendedCount: Int get() = results.sumOf { it.recommended.size }
    val unusedApps: List<AppItem> get() = apps.orEmpty().filter { it.recommended }
    val totalCacheBytes: Long get() = apps.orEmpty().sumOf { it.cacheBytes }

    fun result(kind: CategoryKind) = results.firstOrNull { it.kind == kind }

    // MARK: Permissions

    fun mediaPermissions(): Array<String> = when {
        Build.VERSION.SDK_INT >= 34 -> arrayOf(
            Manifest.permission.READ_MEDIA_IMAGES,
            Manifest.permission.READ_MEDIA_VIDEO,
            Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED,
        )
        Build.VERSION.SDK_INT >= 33 -> arrayOf(
            Manifest.permission.READ_MEDIA_IMAGES,
            Manifest.permission.READ_MEDIA_VIDEO,
        )
        else -> arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
    }

    private fun granted(permission: String) =
        ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED

    /** Call on start and whenever the app comes back to the foreground. */
    fun refresh() {
        storage = StorageInfo.read(context)
        allFilesAccess = Environment.isExternalStorageManager()
        mediaAccess = when {
            allFilesAccess -> MediaAccess.FULL
            Build.VERSION.SDK_INT >= 33 && granted(Manifest.permission.READ_MEDIA_IMAGES) -> MediaAccess.FULL
            Build.VERSION.SDK_INT < 33 && granted(Manifest.permission.READ_EXTERNAL_STORAGE) -> MediaAccess.FULL
            Build.VERSION.SDK_INT >= 34 && granted(Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED) -> MediaAccess.PARTIAL
            else -> MediaAccess.NONE
        }
        val hadUsage = usageAccess
        usageAccess = appScanner.hasUsageAccess()

        if (mediaAccess != MediaAccess.NONE && phase != ScanPhase.SCANNING &&
            scannedWith != (mediaAccess to allFilesAccess)
        ) {
            startScan()
        }
        if (usageAccess && (!hadUsage || apps == null)) scanApps()
    }

    // MARK: Scanning

    fun startScan() {
        if (mediaAccess == MediaAccess.NONE || phase == ScanPhase.SCANNING) return
        phase = ScanPhase.SCANNING
        progress = 0f
        progressMessage = "Getting ready…"
        val access = mediaAccess to allFilesAccess
        scanJob = viewModelScope.launch {
            var lastReport = 0f
            val found = withContext(Dispatchers.Default) {
                MediaScanner(context).scan(includeFiles = allFilesAccess) { fraction, text ->
                    if (fraction - lastReport >= 0.01f || fraction >= 1f) {
                        lastReport = fraction
                        viewModelScope.launch(Dispatchers.Main) {
                            if (phase == ScanPhase.SCANNING) {
                                progress = fraction
                                progressMessage = text
                            }
                        }
                    }
                }
            }
            results = found
            scannedWith = access
            phase = ScanPhase.DONE
            storage = StorageInfo.read(context)
        }
    }

    fun cancelScan() {
        scanJob?.cancel()
        scanJob = null
        phase = if (results.isEmpty()) ScanPhase.IDLE else ScanPhase.DONE
        scannedWith = mediaAccess to allFilesAccess
    }

    fun scanApps() {
        if (!usageAccess || appsLoading) return
        appsLoading = true
        viewModelScope.launch {
            apps = withContext(Dispatchers.IO) { appScanner.scan() }
            appsLoading = false
        }
    }

    // MARK: Deleting

    /**
     * With All files access Alpha deletes after its own confirmation dialog.
     * Otherwise Android shows its system "Allow Alpha to delete…?" dialog.
     */
    fun requestDelete(keys: Set<String>) {
        val items = results.flatMap { it.allItems }.filter { it.key in keys }.distinctBy { it.key }
        if (items.isEmpty()) return
        if (allFilesAccess) {
            pendingDelete = PendingDelete(items.map { it.key }.toSet(), items.size, items.sumOf { it.size })
        } else {
            val intent = MediaStore.createDeleteRequest(context.contentResolver, items.map { it.uri })
            systemDeleteKeys = items.map { it.key }.toSet()
            systemDeleteRequest = IntentSenderRequest.Builder(intent.intentSender).build()
        }
    }

    fun requestDeleteAllRecommended() {
        requestDelete(results.flatMap { it.recommended }.toSet())
    }

    fun onSystemDeleteLaunched() {
        systemDeleteRequest = null
    }

    fun onSystemDeleteResult(approved: Boolean) {
        val keys = systemDeleteKeys
        systemDeleteKeys = emptySet()
        if (approved) markDeleted(keys)
    }

    fun dismissPendingDelete() {
        pendingDelete = null
    }

    fun confirmPendingDelete() {
        val pending = pendingDelete ?: return
        pendingDelete = null
        val items = results.flatMap { it.allItems }.filter { it.key in pending.keys }.distinctBy { it.key }
        viewModelScope.launch {
            val deleted = withContext(Dispatchers.IO) {
                items.filter { item ->
                    try {
                        context.contentResolver.delete(item.uri, null, null) > 0
                    } catch (e: Exception) {
                        false
                    }
                }.map { it.key }.toSet()
            }
            markDeleted(deleted)
            val failed = items.size - deleted.size
            if (failed > 0) message = "$failed item(s) couldn't be deleted."
        }
    }

    private fun markDeleted(keys: Set<String>) {
        if (keys.isEmpty()) return
        val bytes = results.flatMap { it.allItems }.filter { it.key in keys }.distinctBy { it.key }.sumOf { it.size }
        results = results.map { it.without(keys) }
        cleanedBytes += bytes
        prefs.edit().putLong("cleanedBytes", cleanedBytes).apply()
        storage = StorageInfo.read(context)
        message = "Freed ${formatBytes(bytes)}"
    }

    // MARK: Apps

    fun uninstall(packages: List<String>) {
        uninstallQueue = packages
    }

    /** Called when the system uninstall screen closes, whatever the user chose. */
    fun onUninstallReturned() {
        val pkg = uninstallQueue.firstOrNull() ?: return
        uninstallQueue = uninstallQueue.drop(1)
        if (!appScanner.isInstalled(pkg)) {
            val freed = apps?.firstOrNull { it.packageName == pkg }?.sizeBytes ?: 0
            apps = apps?.filter { it.packageName != pkg }
            cleanedBytes += freed
            prefs.edit().putLong("cleanedBytes", cleanedBytes).apply()
        }
        storage = StorageInfo.read(context)
    }

    fun onCacheCleared() {
        storage = StorageInfo.read(context)
        if (usageAccess) {
            apps = null
            scanApps()
        }
    }
}
