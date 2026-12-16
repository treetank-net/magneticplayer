package net.treetank.magneticplayer

import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.Downloading
import androidx.compose.material.icons.filled.DownloadDone
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

// The one title page (docs/plan-title-screen.md): the same page for a title on the disks ([TitleScreen]) and one that
// isn't ([MissingBody]), with the same section order and one scroll state, so a download finishing re-binds the page
// in place. The status card says what is happening to the title now and what can be done next.

/** A title by its copy's [id] or its [imdb] id, whatever its state. */
@Composable
internal fun TitlePage(c: CatCtx, id: String?, imdb: String?, why: String?, focusPath: String?, fromPhone: Boolean) {
    val ctx = LocalContext.current
    val cat = c.cat
    val x0 = id?.let { cat?.byId(it) } ?: imdb?.let { cat?.byImdb(it) }
    // a film with several copies on its server shows the one played by default (C4); picking another re-binds the page
    val dcv by DefaultCopies.version
    val x = remember(x0, cat, dcv) {
        if (x0 == null || cat == null) x0 else titleCopies(cat, x0).takeIf { it.size > 1 }?.let { defaultCopy(ctx, c.srvOf(x0), it) } ?: x0
    }
    val tt = imdb ?: x?.imdb
    val listState = rememberLazyListState()
    val dver by CatDownloads.version
    val servers = c.servers
    val dl = remember(dver, tt, servers) { tt?.let { CatDownloads.forImdb(servers, it) } }
    // while the page shows a download, its own list every 5 s (the catalog's own refresh brings the finished title)
    val watchSrv = dl?.srv?.takeIf { tt != null && !(dl.done && x != null) }
    if (watchSrv != null && tt != null) LaunchedEffect(tt, watchSrv) {
        val a = Api.of(ctx, watchSrv) ?: c.api
        while (true) {
            visibleDelay(5000)
            withContext(Dispatchers.IO) { runCatching { a.catalogDownloads(tt) } }
        }
    }
    // downloaded → on the disks: the page re-binds in place; a short note says why it changed
    var arriving by remember(tt) { mutableStateOf(false) }
    LaunchedEffect(x?.id, dl?.id) {
        if (x == null) { if (dl != null) arriving = true }
        else if (arriving) {
            arriving = false
            c.snack.showSnackbar(ctx.getString(R.string.title_in_library, x.title))
        }
    }
    when {
        x != null -> TitleScreen(c, x, focusPath, fromPhone, listState, dl)
        cat == null && id != null -> Hint(stringResource(R.string.media_loading))
        tt != null -> MissingBody(c, tt, why, listState, dl)
        cat == null -> Hint(stringResource(R.string.media_loading))
        else -> Hint(stringResource(R.string.cat_gone))
    }
}

/**
 * A title that is not on the disks (opened from the search, a person, "What next", the wishlist, a notification…):
 * the same sections as [TitleScreen], the status card SEARCH or the download on its way.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MissingBody(c: CatCtx, imdb: String, why: String?, listState: LazyListState, dl: CatDownload?) {
    val ctx = LocalContext.current
    var info by remember(imdb) { mutableStateOf<TitleInfo?>(null) }
    var error by remember(imdb) { mutableStateOf<String?>(null) }
    var engines by remember { mutableStateOf<List<SearchEngine>>(emptyList()) }
    var similar by remember(imdb) { mutableStateOf<List<CatCard>?>(null) }
    LaunchedEffect(imdb) {
        try { info = withContext(Dispatchers.IO) { c.api.catalogTitle(imdb) } } catch (e: ApiException) { error = e.message }
    }
    LaunchedEffect(Unit) { engines = withContext(Dispatchers.IO) { runCatching { c.api.searchEngines() }.getOrDefault(emptyList()) } }
    // "What next" for this title: both "Similar" rows (Wikidata, the first answer may take ~10 s)
    LaunchedEffect(imdb) { similar = withContext(Dispatchers.IO) { runCatching { c.api.catalogNext(imdb) }.getOrDefault(emptyList()) } }
    val t = info
    val cat = c.cat
    val title = t?.title ?: dl?.label ?: ""
    val series = (t?.kind ?: dl?.kind) == "series"
    LazyColumn(state = listState, contentPadding = PaddingValues(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        // 1. header: the same wide one as on the disks, drawn grey
        item(key = "header") {
            Box(Modifier.fillMaxWidth().height(300.dp)) {
                SyntheticCover(title, null, t?.genres ?: dl?.genres.orEmpty(), Modifier.fillMaxSize(), missing = true, titleSize = 34.sp,
                    corner = 0.dp, padding = 20.dp, wide = true)
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    BackOnCover(c.pop)
                    Text(stringResource(if (series) R.string.s35_crumb_series else R.string.s35_crumb_film),
                        Modifier.clip(RoundedCornerShape(50)).background(Color.Black.copy(alpha = 0.35f))
                            .padding(horizontal = 10.dp, vertical = 4.dp), color = Color.White, style = MaterialTheme.typography.labelLarge,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
        if (t == null) {
            item(key = "head") {
                Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (title.isNotEmpty()) Text(title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    Text(error ?: stringResource(R.string.media_loading), color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (dl != null) DownloadStatusCard(c, dl)
                }
            }
            return@LazyColumn
        }
        // 1. title, facts, chips
        item(key = "head") {
            Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(t.title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                Text(ratingLine(t.year, t.minutes, t.rating, t.votes), style = MaterialTheme.typography.bodyMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    t.age?.let { AgeBadge(it) }
                    if (series) InfoBadge(stringResource(R.string.srch_series))
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    t.genres.forEach { g -> AssistChip({ c.push(Nav.results(listOf("genre:$g"))) }, { Text(genreLabel(g)) }) }
                    t.topics.forEach { (q, name) -> AssistChip({ c.push(Nav.results(listOf("topic:$q"))) }, { Text(name) }) }
                }
            }
        }
        // 2. the status card: the download on its way, else SEARCH (also under a download that is stuck)
        item(key = "status") {
            Column(Modifier.padding(horizontal = 16.dp).animateContentSize(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if (dl != null) DownloadStatusCard(c, dl)
                val copy = t.copies.firstOrNull()
                if (t.have && copy != null && dl == null) {
                    // on a disk this Library doesn't show yet (a scan, another folder): its own page
                    Button({ c.open(cat?.byId(copy.id) ?: copy) }, Modifier.fillMaxWidth().height(48.dp)) {
                        Text(stringResource(R.string.cat_open_title))
                    }
                } else if (dl == null || dl.state == "error" || CatDownloads.stalled(dl)) {
                    SearchCard(c, t.title, t.year, t.imdb, t.kind, engines,
                        if (dl != null) R.string.title_search_again else R.string.cat_search)
                }
            }
        }
        // 3. "Want to watch" + "What next?"
        item(key = "want") { WantNextRow(c, imdb, t.title, t.year, t.genres, why) }
        // 4. (episodes: only with a folder on the disks)
        item(key = "episodes") { Spacer(Modifier.height(0.dp)) }
        // 5. where to watch (agent 1.26+)
        item(key = "where") { Box(Modifier.padding(horizontal = 16.dp)) { WhereRow(c.api, t.imdb, c.snack) } }
        // 6. description (agent 1.17+: the lead of the Wikipedia article)
        t.about?.let { about -> item(key = "about") { AboutBlock(about, t.aboutSource) } }
        // 7. details
        if (t.directors.isNotEmpty()) item(key = "details") {
            Column(Modifier.padding(horizontal = 16.dp)) {
                MetaRow(stringResource(R.string.cat_directed)) { PeopleLinks(t.directors, c) }
            }
        }
        // 8. cast
        if (t.cast.isNotEmpty()) item(key = "cast") {
            SectionTitle(stringResource(R.string.cat_cast))
            Spacer(Modifier.height(8.dp))
            LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(t.cast.take(20), key = { it.first }) { (q, name, role) -> PersonTile(name, role) { c.push(Nav.person(q)) } }
            }
        }
        // 10. similar in your collection, 11. not in your collection (the full list: "What next?")
        val sim = similar.orEmpty().distinctBy { it.imdb }
        val mine = sim.filter { it.have }.mapNotNull { s -> s.id?.let { cat?.byId(it) }?.let { it to whyLabel(ctx, s.why) } }
        if (mine.isNotEmpty()) item(key = "similar") {
            CoverRow(stringResource(R.string.cat_similar), null, mine.take(12), null, { it.first.id }) { (y, w) ->
                CoverCard(y, w, width = 100.dp) { c.open(y) }
            }
        }
        val notMine = sim.filter { !it.have }.take(12).map { Suggestion(it.imdb, it.title, it.year, it.genres, whyLabel(ctx, it.why)) }
        if (notMine.isNotEmpty()) item(key = "similar-missing") {
            SuggestMissingRow(c, stringResource(R.string.cat_similar_missing), notMine)
        }
    }
}

/** SEARCH: Internet Archive (films), the household's sites, "Set up search engines ›", the phrase, "Paste magnet".
 *  Opening any of them remembers this page, so the magnet found next says "For: <title>" ([MagnetHint]). */
@Composable
internal fun SearchCard(c: CatCtx, title: String, year: Int?, imdb: String, kind: String?, engines: List<SearchEngine>, header: Int) {
    val ctx = LocalContext.current
    val phrase = listOfNotNull(title, year?.toString()).joinToString(" ")
    val srv = Servers.get(ctx, c.api.srv.key) ?: c.api.srv
    val hint = {
        MagnetHint.remember(ctx, TitleHint(c.srv, imdb, title, year, kind?.takeIf { it == "movie" || it == "series" },
            null, null, null, null, System.currentTimeMillis()))
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(header).uppercase(Locale.getDefault()),
            style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.onSurfaceVariant)
        // the built-in Internet Archive site (agent 1.19+): films only, searched by this server
        EngineRow(engines, phrase, imdb, onSetUp = { c.push(Nav.engines()) },
            onArchive = if (srv.archiveSearch && !srv.isGuest && kind != "series") { { hint(); ArchiveSearch.open(srv.key, phrase, fromTitle = true) } } else null,
            onOpen = hint)
        if (engines.isNotEmpty() || (srv.archiveSearch && !srv.isGuest)) Text(stringResource(R.string.d2_phrase, phrase),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedButton({
            hint()
            if (!pasteMagnet(ctx)) c.scopeSnack(ctx.getString(R.string.main_no_magnet_in_clipboard))
        }, Modifier.height(44.dp)) { Text(stringResource(R.string.main_paste_magnet), maxLines = 1) }
    }
}

/** "Want to watch" / "On your list" and "What next?": the same pair, at the same place, on every state of the page. */
@Composable
internal fun WantNextRow(c: CatCtx, imdb: String?, title: String, year: Int?, genres: List<String>, why: String?) {
    if (imdb == null) return
    val ctx = LocalContext.current
    Row(Modifier.padding(horizontal = 16.dp).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (c.wish != null) {
            val listed = c.listed(imdb)
            val toggle = { c.toggleWish(ctx, imdb, title, year, genres, why); Unit }
            if (listed) FilledTonalButton(toggle, Modifier.weight(1f).height(48.dp)) {
                Icon(Icons.Filled.Bookmark, null); Spacer(Modifier.width(6.dp)); Text(stringResource(R.string.cat_want_on), maxLines = 1)
            } else OutlinedButton(toggle, Modifier.weight(1f).height(48.dp)) {
                Icon(Icons.Filled.BookmarkBorder, null); Spacer(Modifier.width(6.dp)); Text(stringResource(R.string.cat_want_add), maxLines = 1)
            }
        }
        OutlinedButton({ c.push(Nav.next(imdb)) }, Modifier.weight(1f).height(48.dp)) {
            Text(stringResource(R.string.cat_what_next), maxLines = 1)
        }
    }
}

/** The description (the Wikipedia lead) and where it comes from. */
@Composable
internal fun AboutBlock(text: String, source: String?) {
    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(text, style = MaterialTheme.typography.bodyMedium)
        source?.let { Text(stringResource(R.string.d2_source, it), style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant) }
    }
}

// ---------------------------------------------------------------- the download's words, everywhere the same

private fun pct(d: CatDownload) = "${kotlin.math.floor(d.progress).toInt().coerceIn(0, 99)} %"

/** A torrent's or a file's percent as on the title page: whole, rounded down, "100" only when complete. */
fun pctText(progress: Double): String = if (progress >= 100.0) "100" else kotlin.math.floor(progress).toInt().coerceIn(0, 99).toString()

/** The state in a word or two, the same on the page, the tiles, the wishlist and the episode rows. */
@Composable
fun dlWord(d: CatDownload): String = when {
    d.done -> stringResource(R.string.title_st_done)
    d.state == "error" -> stringResource(R.string.title_st_error)
    CatDownloads.stalled(d) -> stringResource(R.string.title_st_nosources) + " · " + pct(d)
    d.state == "downloading" -> stringResource(R.string.title_st_downloading, pct(d))
    d.state == "paused" -> stringResource(R.string.title_st_paused) + " · " + pct(d)
    d.state == "checking" || d.state == "moving" -> stringResource(R.string.title_st_checking)
    else -> stringResource(R.string.title_st_waiting)
}

/** The progress bar's value, null when there is nothing to measure (done, error). */
fun dlBar(d: CatDownload): Float? = if (d.done || d.state == "error") null else (d.progress / 100).toFloat().coerceIn(0f, 1f)

private fun epCode(d: CatDownload) = d.season?.let { s ->
    String.format(Locale.ROOT, "S%02d", s) + (d.episode?.let { String.format(Locale.ROOT, "E%02d", it) } ?: "")
}

/**
 * The status card of a download tied to the title: the state word, the bar, what it means and the next actions
 * ("Open download", "Resume", "Cancel"). [compact]: under the ▶ of a title already on the disks.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun DownloadStatusCard(c: CatCtx, d: CatDownload, compact: Boolean = false) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var confirm by remember { mutableStateOf(false) }
    val api = Api.of(ctx, d.srv) ?: c.api
    val stalled = CatDownloads.stalled(d)
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(horizontal = 14.dp, vertical = if (compact) 8.dp else 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(when {
                    d.done -> Icons.Filled.DownloadDone
                    d.state == "error" -> Icons.Filled.ErrorOutline
                    else -> Icons.Filled.Downloading
                }, null, Modifier.size(20.dp), tint = if (d.state == "error") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(8.dp))
                Text(listOfNotNull(epCode(d), dlWord(d)).joinToString(" · "), style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold)
            }
            val bar = dlBar(d)
            if (d.done) LinearProgressIndicator(Modifier.fillMaxWidth())  // being added: no measure, only that it moves
            else if (bar != null) LinearProgressIndicator(progress = { bar }, modifier = Modifier.fillMaxWidth())
            val line = when {
                d.done -> stringResource(R.string.title_adding)
                d.state == "error" -> stringResource(R.string.title_error_hint)
                stalled -> stringResource(R.string.title_nosources_hint)
                d.state == "downloading" -> listOfNotNull(
                    d.eta?.let { stringResource(R.string.main_time_left, "~" + humanTime(it)) },
                    d.downRate.takeIf { it > 0 }?.let { "↓ ${humanBytes(it)}/s" },
                    d.size?.takeIf { it > 0 }?.let { humanBytes(it) }).joinToString(" · ").ifEmpty { null }
                d.state == "paused" -> stringResource(R.string.title_paused_hint)
                d.optimistic -> stringResource(R.string.title_sent_hint, Servers.get(ctx, d.srv)?.name ?: d.srv)
                d.state == "checking" || d.state == "moving" -> null
                else -> stringResource(R.string.title_waiting_hint)
            }
            if (line != null) Text(line, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (!d.done && d.id.isNotEmpty()) FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                if (d.state == "paused") TextButton({
                    scope.launch {
                        runCatching { withContext(Dispatchers.IO) { api.action(d.id, "resume"); api.catalogDownloads(d.imdb) } }
                            .onFailure { c.snack.showSnackbar(it.message ?: ctx.getString(R.string.media_error)) }
                    }
                }) { Text(stringResource(R.string.main_resume)) }
                TextButton({ TorrentNav.openFromTitle(d.id); MainNav.tab.value = TAB_TORRENTS }) { Text(stringResource(R.string.title_open_download)) }
                TextButton({ confirm = true }) { Text(stringResource(R.string.title_cancel_download)) }
            }
        }
    }
    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text(stringResource(R.string.title_cancel_q)) },
        text = { Text(stringResource(R.string.title_cancel_text)) },
        confirmButton = {
            TextButton({
                confirm = false
                scope.launch {
                    runCatching { withContext(Dispatchers.IO) { api.action(d.id, "remove_data") } }
                        .onSuccess { CatDownloads.drop(d.srv, d.id) }
                        .onFailure { c.snack.showSnackbar(it.message ?: ctx.getString(R.string.media_error)) }
                }
            }) { Text(stringResource(R.string.title_cancel_yes)) }
        },
        dismissButton = { TextButton({ confirm = false }) { Text(stringResource(R.string.title_cancel_no)) } },
    )
}

/** A download as a tile in "Recently added": the drawn cover, the bar and the state word; a tap opens the title. */
@Composable
internal fun DownloadTile(d: CatDownload, width: Dp = 112.dp, onClick: () -> Unit) {
    Column(Modifier.width(width).clickable(onClick = onClick), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        SyntheticCover(d.label, d.year, d.genres, Modifier.width(width).height(width * 1.5f), missing = true, labelPoster = true)
        val bar = dlBar(d)
        if (d.done) LinearProgressIndicator(Modifier.fillMaxWidth().height(4.dp))
        else if (bar != null) LinearProgressIndicator(progress = { bar }, modifier = Modifier.fillMaxWidth().height(4.dp))
        Text(listOfNotNull(epCode(d), dlWord(d)).joinToString(" · "), style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.primary, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}
