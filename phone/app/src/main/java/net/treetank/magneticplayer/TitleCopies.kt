package net.treetank.magneticplayer

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

// "Copies" on a film's page (docs/ux-subs-timing.html C4, C5; the owner, 2026-12-16): two or more copies of one title
// on one server are listed where a series lists its episodes. ▶ on the page plays the copy "played by default" (the
// newest until another is picked, remembered on this phone); nothing is deleted by itself.

/** Copies of [x]'s film on its server (catalog items with its IMDb id), newest first; just [x] for a series. */
internal fun titleCopies(cat: CatalogData, x: CatItem): List<CatItem> =
    if (x.imdb == null || x.series) listOf(x)
    else cat.items.filter { it.imdb == x.imdb && it.srv == x.srv && !it.series }.sortedByDescending { it.added }.ifEmpty { listOf(x) }

private fun copyKey(x: CatItem) = "${x.root}|${x.path}"

/** Bumped when a default copy changes: the title page picks its copy again. */
internal object DefaultCopies {
    val version = mutableIntStateOf(0)
}

/** The copy that plays by default: the one picked on this phone, else the newest. */
internal fun defaultCopy(ctx: android.content.Context, srv: String, copies: List<CatItem>): CatItem {
    val imdb = copies.first().imdb ?: return copies.first()
    val k = Settings(ctx).defaultCopy(srv, imdb)
    return copies.firstOrNull { copyKey(it) == k } ?: copies.maxBy { it.added }
}

private val RELEASE_KIND = Regex("""(?i)(?:^|[\s._\-\[(])(hdcam|camrip|cam|hdts|telesync|ts|telecine|tc|dvdscr|bdscr|webscr|screener|scr|r5)(?=$|[\s._\-\])])""")

/** A cam, telesync or screener release from its name ("camrip", "TS"…), or null. */
internal fun releaseKind(path: String): String? =
    RELEASE_KIND.find(path.substringAfterLast('/').substringBeforeLast('.'))?.groupValues?.get(1)?.lowercase()

@Composable
internal fun CopiesSection(c: CatCtx, x: CatItem, copies: List<CatItem>, plays: CatItem, guest: Boolean) = Column {
    val ctx = LocalContext.current
    val srv = c.srvOf(x)
    val api = c.apiOf(x)
    val codecs = remember(x.imdb) { mutableStateMapOf<String, String>() }
    // the codec is not in the catalog: asked of the server for these few files only
    LaunchedEffect(copies.map { it.id }) {
        copies.filter { it.id !in codecs }.forEach { y ->
            withContext(Dispatchers.IO) {
                runCatching { api.mediaProbe(y.ref(srv)).optJSONObject("file")?.optJSONObject("video")?.optString("codec") }.getOrNull()
            }?.takeIf { it.isNotEmpty() }?.let { codecs[y.id] = videoCodecName(it) }
        }
    }
    var deleting by remember { mutableStateOf<CatItem?>(null) }
    SectionTitle(stringResource(R.string.title_copies) + " · " + copies.size, Modifier.padding(bottom = 4.dp))
    Column(Modifier.padding(horizontal = 16.dp)) {
        copies.forEach { y ->
            CopyRow(c, y, srv, codecs[y.id], y.id == plays.id, guest,
                onDefault = {
                    y.imdb?.let { Settings(ctx).setDefaultCopy(srv, it, copyKey(y)) }
                    DefaultCopies.version.intValue++
                },
                onDelete = { deleting = y })
        }
    }
    deleting?.let { y -> DeleteCopyDialog(c, api, y) { deleting = null } }
}

@Composable
private fun CopyRow(c: CatCtx, y: CatItem, srv: String, codec: String?, isDefault: Boolean, guest: Boolean,
                    onDefault: () -> Unit, onDelete: () -> Unit) {
    val ctx = LocalContext.current
    var menu by remember { mutableStateOf(false) }
    val play = { playOnPhone(ctx, y.ref(srv), y.imdb, y.kind) }
    Row(Modifier.fillMaxWidth().clickable(onClick = play).padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Filled.PlayArrow, stringResource(R.string.cat_play), Modifier.padding(end = 12.dp), tint = MaterialTheme.colorScheme.primary)
        Column(Modifier.weight(1f)) {
            Text(listOfNotNull(qualityText(y.height), releaseKind(y.path) ?: codec, humanBytes(y.size)).joinToString(" · "),
                style = MaterialTheme.typography.bodyLarge, fontWeight = if (isDefault) FontWeight.SemiBold else null)
            Text(listOfNotNull(Servers.get(ctx, srv)?.name, y.rootName, if (isDefault) stringResource(R.string.title_copy_default) else null)
                .joinToString(" · "), style = MaterialTheme.typography.bodySmall,
                color = if (isDefault) Color(0xFF43A047) else MaterialTheme.colorScheme.onSurfaceVariant)
            Text(y.path.substringAfterLast('/'), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Box {
            TipIconButton(stringResource(R.string.title_copy_more), { menu = true }) { Icon(Icons.Filled.MoreVert, stringResource(R.string.title_copy_more)) }
            DropdownMenu(menu, { menu = false }) {
                DropdownMenuItem({ Text(stringResource(R.string.cat_play)) }, { menu = false; play() },
                    leadingIcon = { Icon(Icons.Filled.PlayArrow, null) })
                if (!isDefault) DropdownMenuItem({ Text(stringResource(R.string.title_copy_make_default)) }, { menu = false; onDefault() },
                    leadingIcon = { Icon(Icons.Filled.Star, null) })
                DropdownMenuItem({ Text(stringResource(R.string.cat_open_folder)) }, {
                    menu = false; c.onOpenFolder(y.root, y.dir ?: y.path.substringBeforeLast('/', ""))
                }, leadingIcon = { Icon(Icons.Filled.FolderOpen, null) })
                if (!guest) DropdownMenuItem({ Text(stringResource(R.string.title_copy_delete)) }, { menu = false; onDelete() },
                    leadingIcon = { Icon(Icons.Filled.Delete, null) })
            }
        }
    }
}

/** "Delete from the disk…": the server's trash plan for the copy's folder (or file) first, as in Duplicates; the copy
 *  goes to the trash of its library folder only after the confirmation. */
@Composable
private fun DeleteCopyDialog(c: CatCtx, api: Api, y: CatItem, onDone: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var plan by remember { mutableStateOf<LibPlan?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(y.id) {
        try {
            val body = JSONObject().put("kind", "trash")
                .put("items", JSONArray().put(JSONObject().put("root", y.root).put("path", y.dir ?: y.path)))
            var p = withContext(Dispatchers.IO) { api.planStart(body) }
            repeat(120) {
                if (p.state != "running") return@repeat
                delay(1000)
                p = withContext(Dispatchers.IO) { api.planGet(p.id) }
            }
            if (p.state == "error") error = p.error ?: ctx.getString(R.string.media_error) else plan = p
        } catch (e: ApiException) {
            error = e.message ?: ctx.getString(R.string.media_error)
        }
    }
    val r = plan?.result
    val items = r?.optJSONArray("items")?.length() ?: 0
    val skipped = r?.optJSONArray("skipped")?.optJSONObject(0)?.optString("reason")
    val days = r?.optInt("trash_days", 14) ?: 14
    AlertDialog(onDismissRequest = onDone, title = { Text(stringResource(R.string.title_copy_delete_q)) },
        text = {
            Text(when {
                error != null -> error!!
                r == null -> stringResource(R.string.title_copy_checking)
                items == 0 -> stringResource(R.string.title_copy_cant, skipped ?: "?")
                else -> pluralStringResource(R.plurals.title_copy_delete_text, days,
                    listOfNotNull(qualityText(y.height), releaseKind(y.path)).joinToString(" "), humanBytes(r.optLong("bytes")), days)
            })
        },
        confirmButton = {
            TextButton({
                val p = plan ?: return@TextButton
                busy = true
                scope.launch {
                    try {
                        withContext(Dispatchers.IO) { api.taskStart(p.id, List(items) { it }) }
                        c.snack.showSnackbar(ctx.getString(R.string.title_copy_deleting))
                    } catch (e: ApiException) {
                        c.snack.showSnackbar(e.message ?: ctx.getString(R.string.media_error))
                    }
                    onDone()
                }
            }, enabled = items > 0 && !busy) { Text(stringResource(R.string.title_copy_delete_ok)) }
        },
        dismissButton = { TextButton(onDone) { Text(stringResource(R.string.media_cancel)) } })
}
