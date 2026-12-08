package app.alpha.storagecleaner.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.outlined.Circle
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.TaskAlt
import androidx.compose.material.icons.outlined.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.alpha.storagecleaner.AlphaViewModel
import app.alpha.storagecleaner.CategoryKind
import app.alpha.storagecleaner.CategoryResult
import app.alpha.storagecleaner.MediaItem
import app.alpha.storagecleaner.formatAgo
import app.alpha.storagecleaner.formatBytes
import app.alpha.storagecleaner.formatDuration
import java.text.DateFormat
import java.util.Date

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ReviewScreen(kind: CategoryKind, vm: AlphaViewModel, onBack: () -> Unit) {
    val result = vm.result(kind)
    var selection by remember(kind) { mutableStateOf(result?.recommended ?: emptySet()) }
    var menuOpen by remember { mutableStateOf(false) }

    // Drop anything that was deleted from the selection.
    LaunchedEffect(result) {
        val remaining = result?.allItems?.map { it.key }?.toSet() ?: emptySet()
        selection = selection intersect remaining
    }

    fun toggle(key: String) {
        selection = if (key in selection) selection - key else selection + key
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = { Text(kind.title, fontWeight = FontWeight.SemiBold) },
                navigationIcon = {
                    IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                },
                actions = {
                    if (result != null && result.itemCount > 0) {
                        IconButton(onClick = { menuOpen = true }) { Icon(Icons.Filled.MoreVert, "Select") }
                        DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                            DropdownMenuItem(
                                text = { Text("Select recommended") },
                                enabled = result.recommended.isNotEmpty(),
                                onClick = { selection = result.recommended; menuOpen = false },
                            )
                            DropdownMenuItem(
                                text = { Text("Select all") },
                                onClick = { selection = result.allItems.map { it.key }.toSet(); menuOpen = false },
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
            if (result != null && result.itemCount > 0) {
                val chosen = result.allItems.filter { it.key in selection }
                DeleteBar(
                    label = if (chosen.isEmpty()) "Tap items to select them"
                    else "Delete ${chosen.size} · ${formatBytes(chosen.sumOf { it.size })}",
                    enabled = chosen.isNotEmpty(),
                    note = "Deleted items are removed permanently.",
                    onClick = { vm.requestDelete(selection) },
                )
            }
        },
    ) { padding ->
        if (result == null || result.itemCount == 0) {
            EmptyState(Modifier.padding(padding), "All clean", "Nothing left to review in ${kind.title}.")
            return@Scaffold
        }
        if (kind.isFiles) {
            FileList(result, selection, ::toggle, padding)
        } else {
            PhotoGrid(result, selection, ::toggle, padding)
        }
    }
}

@Composable
private fun Advice(text: String) {
    Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
        Icon(Icons.Outlined.Lightbulb, null, tint = Color(0xFFE0A800), modifier = Modifier.size(18.dp))
        Spacer(Modifier.size(8.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun PhotoGrid(result: CategoryResult, selection: Set<String>, toggle: (String) -> Unit, padding: PaddingValues) {
    LazyVerticalGrid(
        columns = GridCells.Fixed(3),
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 4.dp, end = 4.dp,
            top = padding.calculateTopPadding(),
            bottom = padding.calculateBottomPadding() + 8.dp,
        ),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        item(span = { GridItemSpan(maxLineSpan) }) { Advice(result.kind.advice) }

        result.groups.forEachIndexed { index, group ->
            if (result.kind.grouped) {
                item(key = "header-$index-${group.items.first().key}", span = { GridItemSpan(maxLineSpan) }) {
                    val deletingAll = group.items.all { it.key in selection }
                    Column(Modifier.padding(start = 12.dp, end = 12.dp, top = 16.dp, bottom = 4.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Set ${index + 1}", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                            Spacer(Modifier.size(8.dp))
                            Text(
                                "${group.items.size} photos · ${formatBytes(group.items.sumOf { it.size })}",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.weight(1f),
                            )
                            Text(
                                DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date(group.items.first().dateMillis)),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        if (deletingAll) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 4.dp)) {
                                Icon(Icons.Outlined.Warning, null, tint = Danger, modifier = Modifier.size(14.dp))
                                Spacer(Modifier.size(4.dp))
                                Text(
                                    "You're deleting every photo in this set",
                                    color = Danger,
                                    style = MaterialTheme.typography.labelMedium,
                                )
                            }
                        }
                    }
                }
            }
            items(group.items.size, key = { group.items[it].key }) { i ->
                val item = group.items[i]
                PhotoTile(
                    item = item,
                    selected = item.key in selection,
                    isBest = item.key == group.keepKey,
                    onClick = { toggle(item.key) },
                )
            }
        }
    }
}

private val overlayText = TextStyle(
    color = Color.White,
    fontSize = 11.sp,
    fontWeight = FontWeight.Bold,
    shadow = Shadow(Color.Black.copy(alpha = 0.7f), blurRadius = 4f),
)

@Composable
private fun PhotoTile(item: MediaItem, selected: Boolean, isBest: Boolean, onClick: () -> Unit) {
    val shape = RoundedCornerShape(8.dp)
    Box(
        Modifier
            .aspectRatio(1f)
            .clip(shape)
            .clickable(onClick = onClick)
            .then(if (selected) Modifier.border(3.dp, Danger, shape) else Modifier),
    ) {
        MediaThumbnail(item, Modifier.fillMaxSize())
        if (selected) Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.25f)))

        Icon(
            if (selected) Icons.Filled.CheckCircle else Icons.Outlined.Circle,
            contentDescription = if (selected) "Selected" else "Not selected",
            tint = if (selected) Danger else Color.White,
            modifier = Modifier
                .align(Alignment.TopEnd)
                .padding(6.dp)
                .size(24.dp)
                .then(if (selected) Modifier.background(Color.White, RoundedCornerShape(50)) else Modifier),
        )
        if (isBest) {
            Text(
                "BEST",
                color = Color.White,
                fontSize = 10.sp,
                fontWeight = FontWeight.Black,
                modifier = Modifier
                    .align(Alignment.TopStart)
                    .padding(6.dp)
                    .background(Freeable, RoundedCornerShape(50))
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            )
        }
        Row(
            Modifier.align(Alignment.BottomStart).padding(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (item.isVideo) {
                Icon(Icons.Filled.PlayArrow, null, tint = Color.White, modifier = Modifier.size(13.dp))
                Text("${formatDuration(item.durationMs)} · ", style = overlayText)
            }
            Text(formatBytes(item.size), style = overlayText)
        }
    }
}

@Composable
private fun FileList(result: CategoryResult, selection: Set<String>, toggle: (String) -> Unit, padding: PaddingValues) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            top = padding.calculateTopPadding(),
            bottom = padding.calculateBottomPadding() + 8.dp,
        ),
    ) {
        item { Advice(result.kind.advice) }
        items(result.allItems, key = { it.key }) { file ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .clickable { toggle(file.key) }
                    .padding(horizontal = 12.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Checkbox(checked = file.key in selection, onCheckedChange = { toggle(file.key) })
                IconTile(result.kind.icon, result.kind.tint)
                Spacer(Modifier.size(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(file.name, maxLines = 1, overflow = TextOverflow.Ellipsis, fontWeight = FontWeight.Medium)
                    Text(
                        "${formatBytes(file.size)} · ${formatAgo(file.dateMillis)}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}

@Composable
fun DeleteBar(label: String, enabled: Boolean, note: String, onClick: () -> Unit) {
    Surface(color = MaterialTheme.colorScheme.surfaceContainer, shadowElevation = 8.dp) {
        Column(
            Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 16.dp, vertical = 10.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Button(
                onClick = onClick,
                enabled = enabled,
                colors = ButtonDefaults.buttonColors(containerColor = Danger, contentColor = Color.White),
                modifier = Modifier.fillMaxWidth().height(50.dp),
            ) {
                Text(label, fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(4.dp))
            Text(note, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun EmptyState(modifier: Modifier, title: String, text: String) {
    Column(
        modifier.fillMaxSize().padding(32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(Icons.Outlined.TaskAlt, null, tint = Freeable, modifier = Modifier.size(56.dp))
        Spacer(Modifier.height(12.dp))
        Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
