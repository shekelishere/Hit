package app.alpha.storagecleaner

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.storage.StorageManager
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.alpha.storagecleaner.ui.AlphaTheme
import app.alpha.storagecleaner.ui.AppsScreen
import app.alpha.storagecleaner.ui.Danger
import app.alpha.storagecleaner.ui.HomeActions
import app.alpha.storagecleaner.ui.HomeScreen
import app.alpha.storagecleaner.ui.ReviewScreen
import app.alpha.storagecleaner.ui.TipsScreen

class MainActivity : ComponentActivity() {
    private val vm: AlphaViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            AlphaTheme {
                AlphaApp(vm)
            }
        }
    }
}

private const val HOME = "home"
private const val APPS = "apps"
private const val TIPS = "tips"
private const val REVIEW = "review:"

@Composable
fun AlphaApp(vm: AlphaViewModel) {
    val context = LocalContext.current
    var route by rememberSaveable { mutableStateOf(HOME) }
    BackHandler(enabled = route != HOME) { route = HOME }

    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { vm.refresh() }

    val mediaPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        vm.refresh()
    }
    val systemDelete = rememberLauncherForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { result ->
        vm.onSystemDeleteResult(result.resultCode == Activity.RESULT_OK)
    }
    val uninstall = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        vm.onUninstallReturned()
    }
    val clearCache = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        vm.onCacheCleared()
    }

    fun open(intent: Intent, fallback: Intent? = null) {
        try {
            context.startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            fallback?.let { runCatching { context.startActivity(it) } }
        }
    }

    val appDetails = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null))

    val actions = HomeActions(
        requestMedia = { mediaPermission.launch(vm.mediaPermissions()) },
        openAppSettings = { open(appDetails) },
        requestAllFiles = {
            open(
                Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.fromParts("package", context.packageName, null)),
                Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION),
            )
        },
        requestUsageAccess = {
            open(
                Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS, Uri.fromParts("package", context.packageName, null)),
                Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS),
            )
        },
        clearCaches = {
            try {
                clearCache.launch(Intent(StorageManager.ACTION_CLEAR_APP_CACHE))
            } catch (e: Exception) {
                Toast.makeText(context, "This phone doesn't support clearing all caches at once.", Toast.LENGTH_LONG).show()
            }
        },
        openCategory = { route = REVIEW + it.name },
        openApps = { route = APPS },
        openTips = { route = TIPS },
    )

    AnimatedContent(
        targetState = route,
        transitionSpec = {
            if (targetState == HOME) {
                (slideInHorizontally { -it / 4 } + fadeIn()) togetherWith (slideOutHorizontally { it } + fadeOut())
            } else {
                (slideInHorizontally { it } + fadeIn()) togetherWith (slideOutHorizontally { -it / 4 } + fadeOut())
            }
        },
        label = "screens",
    ) { screen ->
        when {
            screen == APPS -> AppsScreen(vm) { route = HOME }
            screen == TIPS -> TipsScreen { route = HOME }
            screen.startsWith(REVIEW) -> {
                val kind = CategoryKind.entries.firstOrNull { it.name == screen.removePrefix(REVIEW) }
                if (kind != null) ReviewScreen(kind, vm) { route = HOME } else HomeScreen(vm, actions)
            }
            else -> HomeScreen(vm, actions)
        }
    }

    // Android's own "Allow Alpha to delete…?" dialog.
    val deleteRequest = vm.systemDeleteRequest
    LaunchedEffect(deleteRequest) {
        if (deleteRequest != null) {
            vm.onSystemDeleteLaunched()
            systemDelete.launch(deleteRequest)
        }
    }

    // Uninstall apps one at a time; each opens Android's uninstall dialog.
    val nextUninstall = vm.uninstallQueue.firstOrNull()
    LaunchedEffect(nextUninstall, vm.uninstallQueue.size) {
        if (nextUninstall != null) {
            val intent = Intent(Intent.ACTION_DELETE, Uri.fromParts("package", nextUninstall, null))
            try {
                uninstall.launch(intent)
            } catch (e: Exception) {
                vm.onUninstallReturned()
            }
        }
    }

    // Alpha's own confirmation, used when it has All files access.
    vm.pendingDelete?.let { pending ->
        AlertDialog(
            onDismissRequest = { vm.dismissPendingDelete() },
            title = { Text("Delete ${pending.count} items?") },
            text = { Text("This frees ${formatBytes(pending.bytes)}. Deleted items are removed permanently and can't be recovered.") },
            confirmButton = {
                TextButton(onClick = { vm.confirmPendingDelete() }) { Text("Delete", color = Danger) }
            },
            dismissButton = {
                TextButton(onClick = { vm.dismissPendingDelete() }) { Text("Cancel") }
            },
        )
    }

    vm.message?.let { text ->
        LaunchedEffect(text) {
            Toast.makeText(context, text, Toast.LENGTH_SHORT).show()
            vm.message = null
        }
    }
}
