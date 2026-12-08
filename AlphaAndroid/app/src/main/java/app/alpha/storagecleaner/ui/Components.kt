package app.alpha.storagecleaner.ui

import android.util.LruCache
import android.util.Size
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size as GeoSize
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.alpha.storagecleaner.MediaItem
import app.alpha.storagecleaner.StorageInfo
import app.alpha.storagecleaner.formatBytes
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Composable
fun AlphaCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val shape = RoundedCornerShape(20.dp)
    val color = MaterialTheme.colorScheme.surfaceContainer
    val inner: @Composable () -> Unit = {
        Column(Modifier.fillMaxWidth().padding(18.dp), content = content)
    }
    if (onClick != null) {
        Surface(onClick = onClick, modifier = modifier.fillMaxWidth(), shape = shape, color = color, content = inner)
    } else {
        Surface(modifier = modifier.fillMaxWidth(), shape = shape, color = color, content = inner)
    }
}

@Composable
fun IconTile(icon: ImageVector, tint: Color, modifier: Modifier = Modifier) {
    Box(
        modifier
            .size(38.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(Brush.verticalGradient(listOf(tint.copy(alpha = 0.85f), tint))),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, contentDescription = null, tint = Color.White, modifier = Modifier.size(21.dp))
    }
}

@Composable
fun NavRow(icon: ImageVector, tint: Color, title: String, subtitle: String, trailing: String? = null, trailingColor: Color? = null) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        IconTile(icon, tint)
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Text(subtitle, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (trailing != null) {
            Text(
                trailing,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = if (trailingColor != null) FontWeight.Bold else FontWeight.Normal,
                color = trailingColor ?: MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Icon(
            Icons.AutoMirrored.Filled.KeyboardArrowRight,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.6f),
        )
    }
}

/** Ring showing used vs. free space, with the part Alpha can free in green. */
@Composable
fun StorageCard(storage: StorageInfo?, reclaimable: Long) {
    val used by animateFloatAsState(storage?.usedFraction ?: 0f, tween(700), label = "used")
    val freeable by animateFloatAsState(
        if (storage == null || storage.total == 0L) 0f
        else (reclaimable.toFloat() / storage.total).coerceAtMost(storage.usedFraction),
        tween(700), label = "freeable",
    )
    val track = MaterialTheme.colorScheme.outlineVariant
    val primary = MaterialTheme.colorScheme.primary

    AlphaCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(112.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.fillMaxSize()) {
                    val stroke = 14.dp.toPx()
                    val inset = stroke / 2
                    val arcSize = GeoSize(size.width - stroke, size.height - stroke)
                    val topLeft = Offset(inset, inset)
                    drawArc(track, 0f, 360f, false, topLeft, arcSize, style = Stroke(stroke))
                    drawArc(primary, -90f, 360f * used, false, topLeft, arcSize, style = Stroke(stroke, cap = StrokeCap.Round))
                    if (freeable > 0.002f) {
                        drawArc(
                            Freeable, -90f + 360f * (used - freeable), 360f * freeable, false,
                            topLeft, arcSize, style = Stroke(stroke, cap = StrokeCap.Butt),
                        )
                    }
                }
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("${(used * 100).toInt()}%", fontWeight = FontWeight.Bold, fontSize = 20.sp)
                    Text("used", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            Spacer(Modifier.width(20.dp))
            Column {
                if (storage != null) {
                    Text(formatBytes(storage.free), fontSize = 30.sp, fontWeight = FontWeight.Bold)
                    Text(
                        "free of ${formatBytes(storage.total)}",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.size(8.dp))
                    Legend(primary, "${formatBytes(storage.used)} used")
                    if (reclaimable > 0) Legend(Freeable, "${formatBytes(reclaimable)} Alpha can free")
                } else {
                    Text("Storage", fontSize = 24.sp, fontWeight = FontWeight.Bold)
                    Text("Couldn't read storage info.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

@Composable
private fun Legend(color: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 2.dp)) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(6.dp))
        Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private object ThumbnailCache {
    val cache = LruCache<String, ImageBitmap>(300)
}

@Composable
fun MediaThumbnail(item: MediaItem, modifier: Modifier = Modifier, sizePx: Int = 320) {
    val context = LocalContext.current
    val cacheKey = "${item.key}@$sizePx"
    val image by produceState(ThumbnailCache.cache.get(cacheKey), cacheKey) {
        if (value == null) {
            value = withContext(Dispatchers.IO) {
                try {
                    context.contentResolver.loadThumbnail(item.uri, Size(sizePx, sizePx), null)
                        .asImageBitmap()
                        .also { ThumbnailCache.cache.put(cacheKey, it) }
                } catch (e: Exception) {
                    null
                }
            }
        }
    }
    Box(modifier.background(MaterialTheme.colorScheme.outlineVariant)) {
        image?.let {
            Image(it, contentDescription = null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        }
    }
}
