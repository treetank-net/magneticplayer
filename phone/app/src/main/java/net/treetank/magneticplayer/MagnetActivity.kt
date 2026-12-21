package net.treetank.magneticplayer

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.runtime.rememberCoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

/** Opened by a tapped magnet link or "Share": wakes the server and sends it the magnet (with several torrent servers: a choice). */
class MagnetActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val magnet = extractMagnet(intent)
        val archive = ArchivePick.from(intent)  // the Internet Archive search: a .torrent address instead of a magnet
        val archiveSrv = intent.getStringExtra(ArchivePick.EXTRA_SERVER)
        // an ordinary link shared from the browser: a server with agent 1.45+ can download the video itself
        val link = if (magnet == null && archive == null) SendActivity.linkIn(intent.getStringExtra(Intent.EXTRA_TEXT)) else null
        if (link != null && Servers.all(this).any { it.hasFetchLink }) {
            startActivity(SendActivity.forLink(this, link, null))
            finish()
            return
        }
        setContent {
            AppTheme {
                MagnetDialog(
                    magnet = if (archive != null) null else magnet,
                    archive = archive, archiveSrv = archiveSrv,
                    onOpenApp = { tab ->
                        startActivity(Intent(this, MainActivity::class.java).putExtra("tab", tab)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP))
                        finish()
                    },
                    onOpenTitle = { srv, imdb ->
                        // the page the download is for, in its downloading state (plan-title-screen.md)
                        startActivity(Intent(this, MainActivity::class.java).putExtra(EXTRA_OPEN_SRV, srv)
                            .putExtra(EXTRA_OPEN_IMDB, imdb).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP))
                        finish()
                    },
                    onClose = { finish() },
                )
            }
        }
    }

    private fun extractMagnet(i: Intent): String? {
        i.dataString?.takeIf { it.startsWith("magnet:", ignoreCase = true) }?.let { return it }
        val text = i.getStringExtra(Intent.EXTRA_TEXT) ?: return null
        return Regex("""magnet:\?\S+""", RegexOption.IGNORE_CASE).find(text)?.value
    }
}

private enum class Phase { Working, Done, Error }

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MagnetDialog(magnet: String?, archive: ArchivePick? = null, archiveSrv: String? = null,
                         onOpenApp: (Int) -> Unit, onOpenTitle: (String, String) -> Unit, onClose: () -> Unit) {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    // an Internet Archive item needs an agent that takes a .torrent address (1.19+)
    val targets = remember { Servers.all(ctx).filter { it.hasTorrent && !it.isGuest && (archive == null || it.archiveSearch) } }
    // the server that found the archive item, the remembered choice, the only torrent server, or null = ask
    var target by remember {
        mutableStateOf(archiveSrv?.takeIf { k -> targets.any { it.key == k } }
            ?: Servers.magnetKey(ctx)?.takeIf { k -> targets.any { it.key == k } } ?: targets.singleOrNull()?.key)
    }
    val linkName = archive?.label ?: magnet?.let { magnetName(it) }
    if (target == null && targets.size > 1 && (magnet != null || archive != null)) {
        return MagnetTargetDialog(targets, linkName ?: "torrent", onClose) { k, keep ->
            if (keep) Servers.setMagnetKey(ctx, k)
            target = k
        }
    }
    val api = remember(target) { Api.of(ctx, target) ?: Api(Settings(ctx), Server.NONE) }
    var phase by remember { mutableStateOf(Phase.Working) }
    var status by remember { mutableStateOf(ctx.getString(R.string.media_magnet_checking, api.srv.name.ifEmpty { ctx.getString(R.string.media_server_lower) })) }
    var attempt by remember { mutableIntStateOf(0) }
    var sequential by remember { mutableStateOf(api.s.sequential) }
    var autoClose by remember { mutableStateOf(true) }
    var countdown by remember { mutableIntStateOf(8) }
    var after by remember { mutableStateOf(api.s.afterDefault) }
    var tid by remember { mutableStateOf<String?>(null) }
    var guess by remember { mutableStateOf<DlGuess?>(null) }
    var dest by remember { mutableStateOf<DlTarget?>(null) }
    var picking by remember { mutableStateOf(false) }
    // agent 1.34+: the title page the download is for ("For: <title>"), or only a suggestion ("Is this <title>?")
    var forTitle by remember { mutableStateOf<TitleHint?>(null) }
    var suggest by remember { mutableStateOf<TitleHint?>(null) }
    var changing by remember { mutableStateOf(false) }
    val titled = (Servers.get(ctx, api.srv.key) ?: api.srv).hasCatalogDownloads
    val scope = rememberCoroutineScope()
    val name = linkName ?: "torrent"

    LaunchedEffect(attempt) {
        if (magnet == null && archive == null) {
            phase = Phase.Error; status = ctx.getString(R.string.media_magnet_no_link); return@LaunchedEffect
        }
        if (!api.configured) {
            phase = Phase.Error; status = ctx.getString(R.string.media_magnet_no_server); return@LaunchedEffect
        }
        phase = Phase.Working
        try {
            api.ensureAwake { status = it }
            // agent 1.5+: recognition and a tagged directory, so the download goes straight to the right place
            if (guess == null && (Servers.get(ctx, api.srv.key) ?: api.srv).libraryGuess) {
                status = ctx.getString(R.string.media_magnet_guessing)
                guess = withContext(Dispatchers.IO) { runCatching { api.guess(magnet, name = archive?.label) }.getOrNull() }
                dest = guess?.let { g -> g.pick?.let { g.targets.getOrNull(it) } }
                if (guess?.let { it.confidence == "low" || dest == null } == true) autoClose = false
            }
            // found from a series page (E1 search sheet): its folder, when the magnet carries the series' title
            if (magnet != null) MagnetHint.target(ctx, api.srv.key, magnet, guess?.title)?.let { dest = it }
            if (titled && forTitle == null && suggest == null) {
                // the page the search was opened from: sure when the name (or the recognition) names it, else only
                // a suggestion; a magnet without a name never gets a title by itself (owner, 2026-12-06)
                val m = MagnetHint.match(ctx, linkName, guess?.let { sureImdb(it) }, guess?.title)
                when {
                    m != null && m.sure && linkName != null -> forTitle = m.hint
                    m != null -> { suggest = m.hint; autoClose = false }
                    else -> guess?.let { g -> sureImdb(g)?.let { forTitle = guessHint(api.srv.key, g, it) } }
                }
            }
            status = ctx.getString(R.string.media_magnet_sending, api.srv.name)
            val ft = forTitle?.takeIf { titled }?.let { h -> h.imdb?.let { ForTitle(it, h.kind, h.season, h.episode) } }
            tid = if (archive != null) api.addTorrentUrlRetrying(archive, sequential, after, dest, guess?.raw, ft) { status = it }
                else api.addMagnetRetrying(magnet!!, sequential, after, dest, guess?.raw, ft) { status = it }
            forTitle?.let { h -> h.imdb?.let { CatDownloads.optimistic(api.srv.key, it, tid, h.title, h.year, h.kind,
                if (archive != null) "archive" else "magnet") } }
            phase = Phase.Done
            status = ctx.getString(R.string.media_magnet_added, api.srv.name)
            // no name in the link: the agent recognizes it once the client has the metadata (and moves it when sure);
            // while this card is open it shows what came out
            val id = tid
            if (id != null && magnet != null && magnetName(magnet) == null && (Servers.get(ctx, api.srv.key) ?: api.srv).libraryGuess) {
                autoClose = false
                status = ctx.getString(R.string.media_magnet_waiting_name)
                repeat(40) {
                    delay(3000)
                    val g = withContext(Dispatchers.IO) { runCatching { api.guess(magnet, id) }.getOrNull() }
                    if (g?.title != null) {
                        guess = g
                        // the agent ties a sure recognition itself once it has the name: say so ("For:")
                        if (titled && forTitle == null && suggest == null) sureImdb(g)?.let { forTitle = guessHint(api.srv.key, g, it) }
                        dest = g.pick?.let { g.targets.getOrNull(it) }
                        status = ctx.getString(if (g.confidence == "high" && dest != null) R.string.media_magnet_named_moving
                            else R.string.media_magnet_named, api.srv.name)
                        return@LaunchedEffect
                    }
                }
                status = ctx.getString(R.string.media_magnet_name_later)
            }
        } catch (e: ApiException) {
            phase = Phase.Error
            status = e.message ?: ctx.getString(R.string.media_error)
        }
    }
    LaunchedEffect(phase, autoClose) {
        if (phase == Phase.Done && autoClose) {
            while (countdown > 0) { delay(1000); countdown-- }
            onClose()
        }
    }
    // Back while sending used to close the activity and cancel the send (a tap outside is already ignored); the
    // "Cancel" button still does it on purpose
    androidx.activity.compose.BackHandler(enabled = phase == Phase.Working) {}

    Box(
        Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.45f))
            .clickable(remember { MutableInteractionSource() }, null) { if (phase != Phase.Working) onClose() },
        contentAlignment = Alignment.Center,
    ) {
        Card(
            Modifier.padding(24.dp).fillMaxWidth()
                .clickable(remember { MutableInteractionSource() }, null) { autoClose = false },
        ) {
            Column(Modifier.padding(20.dp)) {
                Text("MagneticPlayer → ${api.srv.name}", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.height(6.dp))
                Text(name, style = MaterialTheme.typography.titleMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(16.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    when (phase) {
                        Phase.Working -> CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 3.dp)
                        Phase.Done -> Icon(Icons.Filled.CheckCircle, null, tint = Color(0xFF3FA96B))
                        Phase.Error -> Icon(Icons.Filled.ErrorOutline, null, tint = MaterialTheme.colorScheme.error)
                    }
                    Spacer(Modifier.size(12.dp))
                    Text(status, style = MaterialTheme.typography.bodyMedium)
                }
                val g = guess
                if (phase == Phase.Done && tid != null && g != null && g.targets.isNotEmpty()) {
                    Spacer(Modifier.height(10.dp))
                    if (g.title != null) {
                        Text((g.tag?.let { tagLabel(it) + ": " } ?: "") + g.title + (g.year?.let { " ($it)" } ?: ""),
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        val d = dest
                        Text(stringResource(R.string.media_magnet_to, d?.let { targetLabel(it) } ?: "—"),
                            Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        TextButton({ autoClose = false; picking = true }) { Text(stringResource(R.string.media_magnet_change)) }
                    }
                    if (g.confidence == "low" || dest == null) {
                        Text(stringResource(R.string.media_magnet_unsure), style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.error)
                    }
                    // "Also on Netflix · Open" when a streaming service has the recognised title here (agent 1.26+)
                    g.raw.optStr("imdb")?.takeIf { it.startsWith("tt") }?.let { imdb ->
                        Spacer(Modifier.height(8.dp))
                        WhereMagnetLine(api, imdb) { autoClose = false }
                    }
                }
                if (phase == Phase.Done && tid != null && titled) {
                    Spacer(Modifier.height(10.dp))
                    TitleForRow(forTitle, suggest, unnamed = linkName == null,
                        canChange = guess?.raw?.optStr("imdb") != null || MagnetHint.recent(ctx).any { it.imdb != null },
                        onChange = { autoClose = false; changing = true },
                        onAccept = { h ->
                            autoClose = false
                            val id = tid!!
                            scope.launch {
                                val err = withContext(Dispatchers.IO) {
                                    runCatching { api.setTorrentTitle(id, h.imdb, h.kind, h.season, h.episode) }.exceptionOrNull()
                                }
                                if (err == null) {
                                    forTitle = h; suggest = null
                                    h.imdb?.let { CatDownloads.optimistic(api.srv.key, it, id, h.title, h.year, h.kind,
                                        if (archive != null) "archive" else "magnet") }
                                } else status = ctx.getString(R.string.title_for_failed, err.message ?: "")
                            }
                        })
                }
                if (changing && tid != null) {
                    val options = remember(guess) {
                        (MagnetHint.recent(ctx).filter { it.imdb != null } +
                            listOfNotNull(guess?.let { g -> g.raw.optStr("imdb")?.takeIf { it.startsWith("tt") }?.let { guessHint(api.srv.key, g, it) } }))
                            .distinctBy { Triple(it.imdb, it.season, it.episode) }
                    }
                    TitleChangeDialog(options, forTitle, { changing = false }) { h ->
                        changing = false
                        val id = tid!!
                        scope.launch {
                            val err = withContext(Dispatchers.IO) {
                                runCatching { api.setTorrentTitle(id, h?.imdb, h?.kind, h?.season, h?.episode) }.exceptionOrNull()
                            }
                            if (err != null) { status = ctx.getString(R.string.title_for_failed, err.message ?: ""); return@launch }
                            CatDownloads.drop(api.srv.key, id)
                            forTitle = h; suggest = null
                            h?.imdb?.let { CatDownloads.optimistic(api.srv.key, it, id, h.title, h.year, h.kind,
                                if (archive != null) "archive" else "magnet") }
                        }
                    }
                }
                if (picking && g != null && tid != null) {
                    TargetPicker(g.targets, dest, { picking = false }) { t ->
                        picking = false
                        val id = tid!!
                        val learn = g.tag == null || g.tag !in t.tags
                        scope.launch {
                            val err = withContext(Dispatchers.IO) { runCatching { api.moveTorrent(id, t, learn) }.exceptionOrNull() }
                            if (err == null) dest = t
                            else status = ctx.getString(R.string.media_magnet_move_failed, err.message ?: "")
                        }
                    }
                }
                if (phase == Phase.Done && tid != null) {
                    Spacer(Modifier.height(10.dp))
                    Text(stringResource(R.string.media_magnet_when_done), style = MaterialTheme.typography.labelMedium)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("none" to stringResource(R.string.media_magnet_after_none), "stop" to stringResource(R.string.media_magnet_after_stop),
                            "suspend" to stringResource(R.string.media_magnet_after_suspend))
                            .forEach { (k, label) ->
                                FilterChip(after == k, {
                                    autoClose = false
                                    after = k
                                    scope.launch(Dispatchers.IO) { runCatching { api.setAfter(tid!!, k) } }
                                }, { Text(label) })
                            }
                    }
                }
                if (phase == Phase.Error && (magnet != null || archive != null) && api.configured) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(sequential, { sequential = it })
                        Text(stringResource(R.string.media_magnet_sequential), style = MaterialTheme.typography.bodySmall)
                    }
                }
                Spacer(Modifier.height(12.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                    when (phase) {
                        Phase.Working -> TextButton(onClose) { Text(stringResource(R.string.media_cancel)) }
                        Phase.Done -> {
                            val shown = forTitle?.imdb
                            if (shown != null) TextButton({ onOpenTitle(api.srv.key, shown) }) { Text(stringResource(R.string.title_show)) }
                            else TextButton({ onOpenApp(TAB_TORRENTS) }) { Text(stringResource(R.string.media_magnet_show)) }
                            TextButton(onClose) { Text(if (autoClose) "OK ($countdown)" else "OK") }
                        }
                        Phase.Error -> {
                            if (!api.configured) TextButton({ onOpenApp(TAB_SETTINGS) }) { Text(stringResource(R.string.media_settings)) }
                            else if (magnet != null || archive != null) TextButton({ attempt++ }) { Text(stringResource(R.string.media_retry)) }
                            TextButton(onClose) { Text(stringResource(R.string.media_close)) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun targetLabel(t: DlTarget) = t.name + (if (t.sub.isNotEmpty()) " / ${t.sub}" else "") +
    " · " + stringResource(R.string.media_magnet_free, humanBytes(t.free))

/** Changing the download directory after recognition (the agent moves the torrent and remembers the choice for this title). */
@Composable
internal fun TargetPicker(targets: List<DlTarget>, current: DlTarget?, onClose: () -> Unit, onPick: (DlTarget) -> Unit) {
    androidx.compose.material3.AlertDialog(
        onDismissRequest = onClose,
        title = { Text(stringResource(R.string.media_magnet_pick_folder)) },
        text = {
            Column {
                targets.forEach { t ->
                    Row(Modifier.fillMaxWidth().clickable { if (t != current) onPick(t) else onClose() }.padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        androidx.compose.material3.RadioButton(t == current, null)
                        Spacer(Modifier.size(8.dp))
                        Column(Modifier.weight(1f)) {
                            Text(t.name + (if (t.sub.isNotEmpty()) " / ${t.sub}" else ""), style = MaterialTheme.typography.bodyLarge)
                            Text((t.tags.map { tagLabel(it) } + stringResource(R.string.media_magnet_free, humanBytes(t.free))).joinToString(" · "),
                                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClose) { Text(stringResource(R.string.media_cancel)) } },
    )
}

/** Several servers download torrents: which to send to (with "remember", changeable in Settings). */
@Composable
private fun MagnetTargetDialog(targets: List<Server>, name: String, onClose: () -> Unit, onPick: (String, Boolean) -> Unit) {
    var keep by remember { mutableStateOf(false) }
    androidx.compose.material3.AlertDialog(
        onDismissRequest = onClose,
        title = { Text(stringResource(R.string.media_magnet_where)) },
        text = {
            Column {
                Text(name, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(8.dp))
                targets.forEach { s ->
                    Row(Modifier.fillMaxWidth().clickable { onPick(s.key, keep) }.padding(vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(s.name, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
                        Text(s.host, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                Row(Modifier.clickable { keep = !keep }, verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(keep, { keep = it })
                    Text(stringResource(R.string.media_magnet_remember), style = MaterialTheme.typography.bodySmall)
                }
            }
        },
        confirmButton = { TextButton(onClose) { Text(stringResource(R.string.media_cancel)) } },
    )
}

const val EXTRA_OPEN_SRV = "open_srv"
const val EXTRA_OPEN_IMDB = "open_imdb"
const val EXTRA_OPEN_TORRENT = "open_torrent"

/** The recognition's IMDb id when the agent itself would tie the download to it (a sure guess). */
private fun sureImdb(g: DlGuess): String? = g.raw.optStr("imdb")?.takeIf { it.startsWith("tt") && g.confidence == "high" }

private fun guessHint(srv: String, g: DlGuess, imdb: String) = TitleHint(srv, imdb, g.title ?: imdb, g.year,
    g.raw.optStr("kind")?.takeIf { it == "movie" || it == "series" }, null, null, null, null, System.currentTimeMillis())

private fun hintLabel(h: TitleHint) = h.title + (h.year?.let { " ($it)" } ?: "") +
    (h.season?.let { s -> " · S" + s.toString().padStart(2, '0') + (h.episode?.let { "E" + it.toString().padStart(2, '0') } ?: "") } ?: "")

/**
 * "For: <title>" + "Change" when the download is tied to a title page; a suggestion with "It is <title>" when the
 * name says something else; "Is this <title>?" + "Yes" for a magnet without a name. Nothing when there is no page.
 */
@Composable
private fun TitleForRow(forTitle: TitleHint?, suggest: TitleHint?, unnamed: Boolean, canChange: Boolean, onChange: () -> Unit, onAccept: (TitleHint) -> Unit) {
    when {
        forTitle != null -> Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.title_for, hintLabel(forTitle)), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
            TextButton(onChange) { Text(stringResource(R.string.media_magnet_change)) }
        }
        suggest != null -> Column {
            Text(if (unnamed) stringResource(R.string.title_is_this, hintLabel(suggest))
                else stringResource(R.string.title_other_name, hintLabel(suggest)),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                TextButton(onChange) { Text(stringResource(R.string.title_other)) }
                TextButton({ onAccept(suggest) }) {
                    Text(if (unnamed) stringResource(R.string.title_yes) else stringResource(R.string.title_it_is, suggest.title))
                }
            }
        }
        canChange -> Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.title_for_none), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            TextButton(onChange) { Text(stringResource(R.string.media_magnet_change)) }
        }
    }
}

/** "Change": the remembered title pages, the recognised title and "Not a film or series" (null). */
@Composable
private fun TitleChangeDialog(options: List<TitleHint>, current: TitleHint?, onClose: () -> Unit, onPick: (TitleHint?) -> Unit) {
    androidx.compose.material3.AlertDialog(
        onDismissRequest = onClose,
        title = { Text(stringResource(R.string.title_change)) },
        text = {
            Column {
                options.forEach { h ->
                    val on = current != null && current.imdb == h.imdb && current.season == h.season && current.episode == h.episode
                    Row(Modifier.fillMaxWidth().clickable { if (!on) onPick(h) else onClose() }.padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        androidx.compose.material3.RadioButton(on, null)
                        Spacer(Modifier.size(8.dp))
                        Text(hintLabel(h), style = MaterialTheme.typography.bodyLarge)
                    }
                }
                Row(Modifier.fillMaxWidth().clickable { if (current != null) onPick(null) else onClose() }.padding(vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    androidx.compose.material3.RadioButton(current == null, null)
                    Spacer(Modifier.size(8.dp))
                    Text(stringResource(R.string.title_not_a_title), style = MaterialTheme.typography.bodyLarge)
                }
            }
        },
        confirmButton = { TextButton(onClose) { Text(stringResource(R.string.media_cancel)) } },
    )
}
