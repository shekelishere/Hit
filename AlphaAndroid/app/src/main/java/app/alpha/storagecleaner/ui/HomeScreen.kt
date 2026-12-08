package app.alpha.storagecleaner.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.outlined.Android
import androidx.compose.material.icons.outlined.Apps
import androidx.compose.material.icons.outlined.BurstMode
import androidx.compose.material.icons.outlined.CleaningServices
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.Screenshot
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.VideoLibrary
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.alpha.storagecleaner.AlphaViewModel
import app.alpha.storagecleaner.CategoryKind
import app.alpha.storagecleaner.CategoryResult
import app.alpha.storagecleaner.MediaAccess
import app.alpha.storagecleaner.ScanPhase
import app.alpha.storagecleaner.formatBytes

val CategoryKind.icon: ImageVector
    get() = when (this) {
        CategoryKind.DUPLICATES -> Icons.Outlined.ContentCopy
        CategoryKind.SIMILAR -> Icons.Outlined.BurstMode
        CategoryKind.SCREENSHOTS -> Icons.Outlined.Screenshot
        CategoryKind.LARGE_VIDEOS -> Icons.Outlined.VideoLibrary
        CategoryKind.APK_FILES -> Icons.Outlined.Android
        CategoryKind.BIG_DOWNLOADS -> Icons.Outlined.Download
    }

val CategoryKind.tint: Color
    get() = when (this) {
        CategoryKind.DUPLICATES -> Color(0xFFE84A7F)
        CategoryKind.SIMILAR -> Color(0xFFF08A24)
        CategoryKind.SCREENSHOTS -> Color(0xFF1FA6A0)
        CategoryKind.LARGE_VIDEOS -> Color(0xFF5B5BD6)
        CategoryKind.APK_FILES -> Color(0xFF3DA35D)
        CategoryKind.BIG_DOWNLOADS -> Color(0xFF2F80ED)
    }

data class HomeActions(
    val requestMedia: () -> Unit,
    val openAppSettings: () -> Unit,
    val requestAllFiles: () -> Unit,
    val requestUsageAccess: () -> Unit,
    val clearCaches: () -> Unit,
    val openCategory: (CategoryKind) -> Unit,
    val openApps: () -> Unit,
    val openTips: () -> Unit,
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(vm: AlphaViewModel, actions: HomeActions) {
    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = { Text("Alpha", fontWeight = FontWeight.Bold, fontSize = 30.sp) },
                actions = {
                    if (vm.phase == ScanPhase.DONE) {
                        IconButton(onClick = { vm.startScan() }) {
                            Icon(Icons.Filled.Refresh, contentDescription = "Scan again")
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
    ) { padding ->
        LazyColumn(
            contentPadding = PaddingValues(
                start = 16.dp, end = 16.dp,
                top = padding.calculateTopPadding() + 4.dp,
                bottom = padding.calculateBottomPadding() + 24.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            item { StorageCard(vm.storage, vm.recommendedBytes) }

            when {
                vm.mediaAccess == MediaAccess.NONE -> item { StartCard(actions) }
                vm.phase == ScanPhase.SCANNING -> item { ScanningCard(vm) }
                vm.phase == ScanPhase.DONE -> {
                    item { RecommendCard(vm) }
                    item { CategoryList(vm.results, actions.openCategory) }
                }
                else -> {}
            }

            if (vm.mediaAccess == MediaAccess.PARTIAL) {
                item {
                    NoteCard(
                        icon = Icons.Outlined.Info,
                        title = "Alpha can only see the photos you picked",
                        text = "For a full scan, allow access to all photos and videos.",
                        button = "Allow all",
                        onClick = actions.requestMedia,
                    )
                }
            }

            item { AppsCard(vm, actions) }
            item { FilesCard(vm, actions) }

            item {
                AlphaCard(onClick = actions.openTips) {
                    NavRow(Icons.Outlined.Lightbulb, Color(0xFFE0A800), "More ways to free space", "WhatsApp, Telegram, Chrome, downloads…")
                }
            }

            if (vm.cleanedBytes > 0) {
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.AutoAwesome, null, Modifier.size(14.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
                        Spacer(Modifier.size(6.dp))
                        Text(
                            "${formatBytes(vm.cleanedBytes)} cleaned with Alpha so far",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun StartCard(actions: HomeActions) {
    AlphaCard {
        Text("Find what you can delete", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text(
            "Alpha checks your photos and videos for duplicates, near-identical shots, old screenshots and huge videos, then tells you what's safe to remove. Everything stays on your phone.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(14.dp))
        Button(onClick = actions.requestMedia, modifier = Modifier.fillMaxWidth().height(50.dp)) {
            Icon(Icons.Outlined.Search, null)
            Spacer(Modifier.size(8.dp))
            Text("Scan my phone", fontWeight = FontWeight.SemiBold)
        }
        TextButton(onClick = actions.openAppSettings, modifier = Modifier.align(Alignment.CenterHorizontally)) {
            Text("Permission blocked? Open settings")
        }
    }
}

@Composable
private fun ScanningCard(vm: AlphaViewModel) {
    AlphaCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Scanning…", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            Text("${(vm.progress * 100).toInt()}%", style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Spacer(Modifier.height(12.dp))
        LinearProgressIndicator(progress = { vm.progress }, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(8.dp))
        Text(vm.progressMessage, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        TextButton(onClick = { vm.cancelScan() }) { Text("Cancel") }
    }
}

@Composable
private fun RecommendCard(vm: AlphaViewModel) {
    AlphaCard {
        if (vm.recommendedBytes > 0) {
            Text("Alpha recommends deleting", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(formatBytes(vm.recommendedBytes), fontSize = 40.sp, fontWeight = FontWeight.Bold)
            Text(
                "${plural(vm.recommendedCount, "item")}: extra copies, similar shots, old screenshots and leftover files. Your best photo in each set is always kept.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(14.dp))
            Button(onClick = { vm.requestDeleteAllRecommended() }, modifier = Modifier.fillMaxWidth().height(50.dp)) {
                Text("Free up ${formatBytes(vm.recommendedBytes)}", fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(6.dp))
            Text(
                "Or open a category below to choose yourself.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.CheckCircle, null, tint = Freeable)
                Spacer(Modifier.size(10.dp))
                Text(
                    "Nothing obvious to delete. Check your large videos, apps and the tips below.",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun CategoryList(results: List<CategoryResult>, open: (CategoryKind) -> Unit) {
    AlphaCard {
        results.forEachIndexed { index, result ->
            if (index > 0) HorizontalDivider(Modifier.padding(start = 52.dp, top = 12.dp, bottom = 12.dp))
            val subtitle = when {
                result.itemCount == 0 -> "None found"
                result.kind.grouped -> "${plural(result.groups.size, "set")} · ${formatBytes(result.totalSize)}"
                else -> "${plural(result.itemCount, "item")} · ${formatBytes(result.totalSize)}"
            }
            val trailing = when {
                result.recommendedSize > 0 -> formatBytes(result.recommendedSize)
                result.itemCount > 0 -> "Review"
                else -> null
            }
            Box(Modifier.fillMaxWidth().clickable { open(result.kind) }) {
                NavRow(
                    result.kind.icon, result.kind.tint, result.kind.title, subtitle,
                    trailing, if (result.recommendedSize > 0) MaterialTheme.colorScheme.primary else null,
                )
            }
        }
    }
}

@Composable
private fun AppsCard(vm: AlphaViewModel, actions: HomeActions) {
    if (!vm.usageAccess) {
        NoteCard(
            icon = Icons.Outlined.Apps,
            title = "Find apps you don't use",
            text = "Allow Usage access so Alpha can see which apps you haven't opened in a month and how much space each one takes.",
            button = "Allow usage access",
            onClick = actions.requestUsageAccess,
        )
        return
    }
    val unused = vm.unusedApps
    AlphaCard(onClick = actions.openApps) {
        NavRow(
            Icons.Outlined.Apps, Color(0xFF8E44AD), "Apps you don't use",
            when {
                vm.apps == null -> "Checking your apps…"
                unused.isEmpty() -> "You use all your apps"
                else -> "${plural(unused.size, "app")} not opened in 30+ days"
            },
            unused.sumOf { it.sizeBytes }.takeIf { it > 0 }?.let(::formatBytes),
            MaterialTheme.colorScheme.primary,
        )
    }
}

@Composable
private fun FilesCard(vm: AlphaViewModel, actions: HomeActions) {
    if (!vm.allFilesAccess) {
        NoteCard(
            icon = Icons.Outlined.FolderOpen,
            title = "Find leftover files and clear caches",
            text = "Allow All files access so Alpha can find APK installers and big downloads, and clear every app's cache in one tap.",
            button = "Allow all files access",
            onClick = actions.requestAllFiles,
        )
        return
    }
    AlphaCard {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            IconTile(Icons.Outlined.CleaningServices, Color(0xFF00A3BF))
            Column(Modifier.weight(1f)) {
                Text("Clear app caches", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Text(
                    if (vm.totalCacheBytes > 0) "${formatBytes(vm.totalCacheBytes)} of temporary files"
                    else "Temporary files apps can rebuild",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Button(onClick = actions.clearCaches) { Text("Clear") }
        }
    }
}

@Composable
fun NoteCard(icon: ImageVector, title: String, text: String, button: String, onClick: () -> Unit) {
    AlphaCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.size(10.dp))
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        }
        Spacer(Modifier.height(6.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        TextButton(onClick = onClick, contentPadding = PaddingValues(0.dp)) {
            Text(button, fontWeight = FontWeight.SemiBold)
        }
    }
}

private fun plural(n: Int, word: String) = if (n == 1) "1 $word" else "$n ${word}s"
