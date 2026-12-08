package app.alpha.storagecleaner.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.Send
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.outlined.Forum
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.MusicNote
import androidx.compose.material.icons.outlined.Inventory2
import androidx.compose.material.icons.outlined.SmartDisplay
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private data class Tip(
    val icon: ImageVector,
    val tint: Color,
    val title: String,
    val impact: String,
    val steps: List<String>,
)

private val tips = listOf(
    Tip(
        Icons.AutoMirrored.Outlined.Send, Color(0xFF2AABEE), "Clear Telegram's cache",
        "Often the biggest hidden space user: several GB",
        listOf(
            "Open Telegram › Settings › Data and Storage › Storage Usage.",
            "Tap Clear Entire Cache.",
            "Set Keep Media to 1 week so it doesn't grow back.",
        ),
    ),
    Tip(
        Icons.Outlined.Forum, Color(0xFF25D366), "Clean WhatsApp media",
        "WhatsApp keeps every photo and video it receives",
        listOf(
            "Open WhatsApp › Settings › Storage and data › Manage storage.",
            "Review Larger than 5 MB and Forwarded many times, and delete what you don't need.",
            "Under Media auto-download, turn off photos and videos on mobile data and Wi-Fi.",
        ),
    ),
    Tip(
        Icons.Outlined.CloudUpload, Color(0xFF4285F4), "Free up space in Google Photos",
        "Removes phone copies of photos already backed up",
        listOf(
            "Open Google Photos and tap your profile picture.",
            "Tap Free up space on this device (or Photos settings › Free up space).",
            "Only photos and videos that are safely backed up are removed from the phone.",
        ),
    ),
    Tip(
        Icons.Outlined.SmartDisplay, Color(0xFFE50914), "Remove downloaded shows and videos",
        "A single downloaded movie can be 1–4 GB",
        listOf(
            "In Netflix, YouTube, Prime Video or Disney+, open Downloads.",
            "Delete everything you've already watched.",
            "Turn off Smart Downloads / auto-downloads if the app has them.",
        ),
    ),
    Tip(
        Icons.Outlined.MusicNote, Color(0xFF1DB954), "Shrink music and podcast downloads",
        "Offline playlists add up fast",
        listOf(
            "In Spotify, YouTube Music or Podcasts, remove downloads you no longer play offline.",
            "In Spotify: Settings › Storage › Clear cache.",
            "Lower the download quality to save space on future downloads.",
        ),
    ),
    Tip(
        Icons.Outlined.Language, Color(0xFFF4B400), "Clear your browser's data",
        "Usually a few hundred MB",
        listOf(
            "In Chrome, tap ⋮ › Delete browsing data.",
            "Choose All time, tick Cached images and files, and tap Delete data.",
            "Leave Cookies unticked if you don't want to be signed out of websites.",
        ),
    ),
    Tip(
        Icons.Outlined.Inventory2, Color(0xFF8E44AD), "Let Android archive unused apps",
        "Android 15 and newer can do this automatically",
        listOf(
            "Open Play Store, tap your profile picture › Settings › General.",
            "Turn on Automatically archive apps.",
            "Archived apps keep their data and icon, and re-download when you tap them.",
        ),
    ),
    Tip(
        Icons.Outlined.Folder, Color(0xFFF08A24), "Use your phone's own cleaner",
        "Samsung, Xiaomi and others have one built in",
        listOf(
            "Samsung: Settings › Device care › Storage, then clean Recycle bin and Duplicate files.",
            "Xiaomi: open the Cleaner app.",
            "Google Pixel: the Files by Google app › Clean.",
            "Empty the Recycle bin / Trash in your Gallery app, or deleted photos keep using space for 30 days.",
        ),
    ),
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TipsScreen(onBack: () -> Unit) {
    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = { Text("Free More Space", fontWeight = FontWeight.SemiBold) },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
    ) { padding ->
        LazyColumn(
            contentPadding = PaddingValues(
                start = 16.dp, end = 16.dp,
                top = padding.calculateTopPadding(),
                bottom = padding.calculateBottomPadding() + 24.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
                Text(
                    "Android keeps each app's files private, so these clean-ups happen inside the apps themselves. Each takes a minute.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 4.dp, vertical = 4.dp),
                )
            }
            items(tips) { tip -> TipCard(tip) }
        }
    }
}

@Composable
private fun TipCard(tip: Tip) {
    var open by remember { mutableStateOf(false) }
    AlphaCard(onClick = { open = !open }) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            IconTile(tip.icon, tip.tint)
            Column(Modifier.weight(1f)) {
                Text(tip.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Text(tip.impact, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Icon(
                if (open) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore,
                contentDescription = if (open) "Collapse" else "Expand",
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        AnimatedVisibility(open) {
            Column(Modifier.padding(top = 14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                tip.steps.forEachIndexed { index, step ->
                    Row {
                        Box(
                            Modifier.size(22.dp).background(tip.tint, CircleShape),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text("${index + 1}", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                        Spacer(Modifier.size(10.dp))
                        Text(step, style = MaterialTheme.typography.bodyMedium)
                    }
                }
                Spacer(Modifier.height(2.dp))
            }
        }
    }
}
