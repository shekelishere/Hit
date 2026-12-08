package app.alpha.storagecleaner.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.graphics.drawable.toBitmap
import app.alpha.storagecleaner.AlphaViewModel
import app.alpha.storagecleaner.AppItem
import app.alpha.storagecleaner.formatAgo
import app.alpha.storagecleaner.formatBytes
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppsScreen(vm: AlphaViewModel, onBack: () -> Unit) {
    val apps = vm.apps
    var selection by remember { mutableStateOf<Set<String>?>(null) }
    var menuOpen by remember { mutableStateOf(false) }

    // Pre-select the unused apps once the list has loaded; drop uninstalled ones after.
    LaunchedEffect(apps) {
        if (apps == null) return@LaunchedEffect
        val installed = apps.map { it.packageName }.toSet()
        selection = (selection ?: apps.filter { it.recommended }.map { it.packageName }.toSet()) intersect installed
    }
    val chosen = selection.orEmpty()

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = { Text("Apps", fontWeight = FontWeight.SemiBold) },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } },
                actions = {
                    if (!apps.isNullOrEmpty()) {
                        IconButton(onClick = { menuOpen = true }) { Icon(Icons.Filled.MoreVert, "Select") }
                        DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                            DropdownMenuItem(
                                text = { Text("Select unused") },
                                onClick = {
                                    selection = apps.filter { it.recommended }.map { it.packageName }.toSet()
                                    menuOpen = false
                                },
                            )
                            DropdownMenuItem(
                                text = { Text("Deselect all") },
                                onClick = { selection = emptySet(); menuOpen = false },
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
        bottomBar = {
            if (!apps.isNullOrEmpty()) {
                val picked = apps.filter { it.packageName in chosen }
                DeleteBar(
                    label = if (picked.isEmpty()) "Tap apps to select them"
                    else "Uninstall ${picked.size} · ${formatBytes(picked.sumOf { it.sizeBytes })}",
                    enabled = picked.isNotEmpty() && vm.uninstallQueue.isEmpty(),
                    note = "Android asks you to confirm each app. You can reinstall them from Play Store anytime.",
                    onClick = { vm.uninstall(picked.map { it.packageName }) },
                )
            }
        },
    ) { padding ->
        when {
            apps == null -> Box(Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
            apps.isEmpty() -> EmptyState(Modifier.padding(padding), "No apps found", "Only apps you installed are shown.")
            else -> LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(
                    top = padding.calculateTopPadding(),
                    bottom = padding.calculateBottomPadding() + 8.dp,
                ),
            ) {
                item {
                    Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                        Icon(Icons.Outlined.Lightbulb, null, tint = Color(0xFFE0A800), modifier = Modifier.size(18.dp))
                        Spacer(Modifier.size(8.dp))
                        Text(
                            "Apps you haven't opened in 30 days are marked. Uninstalling removes the app and its data.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
                items(apps, key = { it.packageName }) { app ->
                    AppRow(app, app.packageName in chosen) {
                        selection = if (app.packageName in chosen) chosen - app.packageName else chosen + app.packageName
                    }
                }
            }
        }
    }
}

@Composable
private fun AppRow(app: AppItem, selected: Boolean, toggle: () -> Unit) {
    val context = LocalContext.current
    val icon by produceState<ImageBitmap?>(null, app.packageName) {
        value = withContext(Dispatchers.IO) {
            try {
                context.packageManager.getApplicationIcon(app.packageName).toBitmap(96, 96).asImageBitmap()
            } catch (e: Exception) {
                null
            }
        }
    }
    Row(
        Modifier.fillMaxWidth().clickable(onClick = toggle).padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Checkbox(checked = selected, onCheckedChange = { toggle() })
        Box(Modifier.size(40.dp)) {
            icon?.let { Image(it, contentDescription = null, modifier = Modifier.fillMaxSize()) }
        }
        Spacer(Modifier.size(12.dp))
        Column(Modifier.weight(1f)) {
            Text(app.label, maxLines = 1, overflow = TextOverflow.Ellipsis, fontWeight = FontWeight.Medium)
            Text(
                if (app.lastUsedMillis > 0) "Last used ${formatAgo(app.lastUsedMillis)}"
                else "No recent use · installed ${formatAgo(app.installedMillis)}",
                style = MaterialTheme.typography.bodySmall,
                color = if (app.recommended) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Text(formatBytes(app.sizeBytes), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
    }
}
