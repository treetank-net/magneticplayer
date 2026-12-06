package net.treetank.magneticplayer

import android.content.Context
import android.net.Uri
import androidx.compose.runtime.mutableStateOf
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap

// What the one title page needs besides the catalog (docs/plan-title-screen.md): downloads tied to titles (agent 1.34+,
// `features.catalog_downloads`), the title pages a search was opened from (the magnet dialog's "For: <title>"), and
// the small navigation requests that let a notification, the Downloads tab or the magnet dialog open a title's page.

/** Agent 1.34+: downloads tied to titles (`downloads` in every `/api/catalog` answer, `/api/catalog/downloads`). */
val Server.hasCatalogDownloads get() = info?.optJSONObject("features")?.optBoolean("catalog_downloads", false) ?: false
/** Agent 1.34+: `/api/afterdl/mine` lists this device's completed downloads ("Downloaded: <name>"). */
val Server.hasDownloadedNotify get() = info?.optJSONObject("features")?.optBoolean("downloaded_notify", false) ?: false

/** One episode's progress in a series download. */
data class EpProgress(val season: Int?, val episode: Int, val progress: Double)

/**
 * A download tied to a title. [state]: downloading, queued, paused, checking, moving, error, done. [optimistic]: the
 * phone's own entry between "added" and the server's next list (shown at once after the magnet dialog).
 */
data class CatDownload(
    val imdb: String, val id: String, val name: String, val title: String?, val year: Int?, val genres: List<String>,
    val kind: String, val state: String, val progress: Double, val eta: Long?, val downRate: Long, val size: Long?,
    val added: Double, val source: String, val season: Int?, val episode: Int?, val episodes: List<EpProgress>,
    val doneAt: Double?, val inCatalog: Boolean, val srv: String = "", val optimistic: Boolean = false,
) {
    val done get() = state == "done"
    /** The title for a tile: the index's, else the torrent's name. */
    val label get() = title ?: name
}

private fun JSONObject.intOrNull(k: String): Int? = if (!has(k) || isNull(k)) null else optInt(k)

fun parseDownloads(a: JSONArray?, srv: String): List<CatDownload> = List(a?.length() ?: 0) { i -> a!!.getJSONObject(i) }.mapNotNull { x ->
    val imdb = x.optStr("imdb") ?: return@mapNotNull null
    val eps = x.optJSONArray("episodes")?.let { e ->
        List(e.length()) { e.getJSONObject(it) }.map { EpProgress(it.intOrNull("season"), it.optInt("episode"), it.optDouble("progress", 0.0)) }
    }.orEmpty()
    CatDownload(imdb, x.optString("id"), x.optString("name"), x.optStr("title"), x.intOrNull("year"),
        x.optJSONArray("genres")?.let { g -> List(g.length()) { g.optString(it) } }.orEmpty(),
        x.optString("kind", "movie"), x.optString("state", "downloading"), x.optDouble("progress", 0.0),
        if (x.isNull("eta")) null else x.optLong("eta").takeIf { it > 0 }, x.optLong("down_rate"),
        if (x.isNull("size")) null else x.optLong("size"), x.optDouble("added", 0.0), x.optString("source", "magnet"),
        x.intOrNull("season"), x.intOrNull("episode"), eps,
        if (x.isNull("done_at")) null else x.optDouble("done_at").takeIf { !it.isNaN() }, x.optBoolean("in_catalog"), srv)
}

/** One title's downloads (or all, [imdb] null), and the store updated with them. */
fun Api.catalogDownloads(imdb: String?): List<CatDownload> {
    val o = JSONObject(request("GET", "/api/catalog/downloads" + (imdb?.let { "?imdb=" + Uri.encode(it) } ?: ""), timeout = 10000))
    val list = parseDownloads(o.optJSONArray("items"), srv.key)
    if (imdb == null) CatDownloads.put(srv.key, list) else CatDownloads.putFor(srv.key, imdb, list)
    return list
}

/** The title page a download was started for, sent with the add (agent 1.34+; older agents ignore the fields). */
data class ForTitle(val imdb: String, val kind: String?, val season: Int? = null, val episode: Int? = null) {
    fun putInto(b: JSONObject) {
        b.put("imdb", imdb)
        kind?.let { b.put("kind", it) }; season?.let { b.put("season", it) }; episode?.let { b.put("episode", it) }
    }
}

/** The title a download is for, set or changed after it was added; [imdb] null = "not a film or series". */
fun Api.setTorrentTitle(id: String, imdb: String?, kind: String? = null, season: Int? = null, episode: Int? = null) {
    val b = JSONObject().put("imdb", imdb ?: JSONObject.NULL)
    if (imdb != null) { kind?.let { b.put("kind", it) }; season?.let { b.put("season", it) }; episode?.let { b.put("episode", it) } }
    request("POST", "/api/torrents/$id/title", b, 10000)
}

/**
 * The live downloads per server (in memory only: progress is not worth keeping), from every catalog answer and the
 * title page's own polling, plus the phone's optimistic entries until the server lists them (or [OPTIMISTIC_MS]).
 */
object CatDownloads {
    private const val OPTIMISTIC_MS = 120_000L
    private const val STALL_MS = 60_000L
    private val server = ConcurrentHashMap<String, List<CatDownload>>()
    private val local = ConcurrentHashMap<String, List<Pair<CatDownload, Long>>>()
    /** torrent → since when it has downloaded nothing (for "No sources") */
    private val still = ConcurrentHashMap<String, Long>()
    /** Bumped on every change, so pages and rows recompute. */
    val version = mutableStateOf(0)

    fun put(srv: String, list: List<CatDownload>) {
        server[srv] = list
        track(srv, list)
        prune(srv)
        version.value++
    }

    /** One title's entries (`?imdb=`): the others stay as they were. */
    fun putFor(srv: String, imdb: String, list: List<CatDownload>) {
        server[srv] = server[srv].orEmpty().filter { it.imdb != imdb } + list
        track(srv, list)
        prune(srv)
        version.value++
    }

    /** The answer of `/api/catalog` (any kind) carries the list on agents 1.34+. */
    fun fromAnswer(srv: String, o: JSONObject) {
        if (o.has("downloads")) put(srv, parseDownloads(o.optJSONArray("downloads"), srv))
    }

    private fun track(srv: String, list: List<CatDownload>) {
        val now = System.currentTimeMillis()
        list.forEach { d ->
            val k = "$srv/${d.id}"
            if (d.state == "downloading" && d.downRate <= 0) still.putIfAbsent(k, now) else still.remove(k)
        }
    }

    private fun prune(srv: String) {
        val now = System.currentTimeMillis()
        val known = server[srv].orEmpty()
        local[srv] = local[srv].orEmpty().filter { (d, at) ->
            now - at < OPTIMISTIC_MS && known.none { it.imdb == d.imdb && (it.id == d.id || d.id.isEmpty()) }
        }
    }

    /** Shown at once after the magnet dialog added a download for [imdb] ("Waiting", 0 %). */
    fun optimistic(srv: String, imdb: String, id: String?, title: String?, year: Int?, kind: String?, source: String) {
        val d = CatDownload(imdb, id.orEmpty(), title ?: imdb, title, year, emptyList(), kind ?: "movie", "queued", 0.0,
            null, 0, null, System.currentTimeMillis() / 1000.0, source, null, null, emptyList(), null, false, srv, optimistic = true)
        local[srv] = local[srv].orEmpty().filter { it.first.imdb != imdb } + (d to System.currentTimeMillis())
        version.value++
    }

    /** A download cancelled from the page: gone at once (the server's next list agrees). */
    fun drop(srv: String, id: String) {
        server[srv] = server[srv].orEmpty().filter { it.id != id }
        local[srv] = local[srv].orEmpty().filter { it.first.id != id }
        version.value++
    }

    /** Every download of [srv], the phone's optimistic ones first, newest first. */
    fun all(srv: String): List<CatDownload> {
        prune(srv)
        return local[srv].orEmpty().map { it.first } + server[srv].orEmpty()
    }

    /** The download that says most about [imdb] on the [servers]: a running one before a finished one. */
    fun forImdb(servers: List<String>, imdb: String): CatDownload? =
        servers.flatMap { all(it) }.filter { it.imdb == imdb }.sortedWith(compareBy<CatDownload> { it.done }.thenByDescending { it.added })
            .firstOrNull()

    fun byTorrent(srv: String, id: String): CatDownload? = server[srv]?.firstOrNull { it.id.equals(id, true) }

    /** Downloading but nothing came for a minute: "No sources". Not for an archive.org item at its very end: the
     *  agent fetches its last pieces from archive.org itself within a few minutes (mp_iafill). */
    fun stalled(d: CatDownload): Boolean =
        d.state == "downloading" && d.downRate <= 0 && !(d.source == "archive" && d.progress >= 99.0) && (still["${d.srv}/${d.id}"]?.let { System.currentTimeMillis() - it > STALL_MS } ?: false)

    /** Whether anything is on its way to the library (the Library then polls more often): running, or finished in the
     *  last 10 minutes. Also when the server's catalog has it already (`in_catalog`): this phone's copy of the catalog
     *  may not have it yet, and the page waiting for it would otherwise wait for the slow refresh. */
    fun active(servers: List<String>): Boolean {
        val now = System.currentTimeMillis() / 1000.0
        return servers.any { s -> all(s).any { !it.done || now - (it.doneAt ?: 0.0) < 600 } }
    }
}

// ---------------------------------------------------------------- the title pages a search was opened from

/** A title page a search was opened from: the title a magnet or an archive item found next is most likely for. */
data class TitleHint(val srv: String, val imdb: String?, val title: String, val year: Int?, val kind: String?,
                     val season: Int?, val episode: Int?, val root: Int?, val dir: String?, val at: Long)

/** The magnet dialog's "For:": [hint] the page, [sure] when the magnet's name (or the recognition) matches it. */
data class HintMatch(val hint: TitleHint, val sure: Boolean)

/**
 * The 5 most recent title pages a search was opened from (the sites, Internet Archive, "Paste magnet", an episode's
 * "Search"), each for 2 hours (owner, 2026-12-06). The magnet dialog matches a magnet's name with them ([match]); a
 * series page with its folder also says where the download goes ([target]).
 */
object MagnetHint {
    private const val TTL = 2 * 3600_000L
    private const val MAX = 5
    private fun prefs(ctx: Context) = ctx.applicationContext.getSharedPreferences("magnet_hint", Context.MODE_PRIVATE)
    private fun key(s: String) = norm(s).filter { it.isLetterOrDigit() }

    fun remember(ctx: Context, h: TitleHint) {
        val list = listOf(h) + recent(ctx).filter { !(it.imdb == h.imdb && it.title == h.title && it.season == h.season && it.episode == h.episode) }
        val a = JSONArray()
        list.take(MAX).forEach { x ->
            a.put(JSONObject().put("srv", x.srv).put("imdb", x.imdb ?: JSONObject.NULL).put("title", x.title)
                .put("year", x.year ?: JSONObject.NULL).put("kind", x.kind ?: JSONObject.NULL).put("season", x.season ?: JSONObject.NULL)
                .put("episode", x.episode ?: JSONObject.NULL).put("root", x.root ?: JSONObject.NULL).put("dir", x.dir ?: JSONObject.NULL)
                .put("at", x.at))
        }
        prefs(ctx).edit().putString("pages", a.toString()).apply()
    }

    /** The remembered pages younger than two hours, newest first. */
    fun recent(ctx: Context): List<TitleHint> {
        val a = runCatching { JSONArray(prefs(ctx).getString("pages", "[]")) }.getOrDefault(JSONArray())
        val now = System.currentTimeMillis()
        return List(a.length()) { a.getJSONObject(it) }.map { o ->
            TitleHint(o.optString("srv"), o.optStr("imdb"), o.optString("title"), o.intOrNull("year"), o.optStr("kind"),
                o.intOrNull("season"), o.intOrNull("episode"), o.intOrNull("root"), o.optStr("dir"), o.optLong("at"))
        }.filter { now - it.at < TTL && it.title.isNotBlank() }
    }

    /** Whether [name] (a magnet's or an archive item's name, or the recognised title) names [h]'s title. A short
     *  title ("Up") must come with its year. */
    private fun names(h: TitleHint, name: String): Boolean {
        val t = key(h.title)
        if (t.length < 2) return false
        val n = key(name)
        return n.contains(t) && (t.length >= 5 || h.year == null || h.year.toString() in name)
    }

    /**
     * The page a download is most likely for. A page whose title the [name] or the recognised title carries (or
     * whose IMDb id the recognition found) is sure; otherwise the newest page is only a suggestion. Null when no
     * page with an IMDb id is remembered.
     */
    fun match(ctx: Context, name: String?, guessImdb: String?, guessTitle: String?): HintMatch? {
        val pages = recent(ctx).filter { it.imdb != null }
        if (pages.isEmpty()) return null
        pages.firstOrNull { h -> (guessImdb != null && h.imdb == guessImdb) ||
            listOfNotNull(name, guessTitle).any { names(h, it) } }?.let { return HintMatch(it, true) }
        return HintMatch(pages.first(), false)
    }

    /** Where a magnet found from a series page goes: its folder, when the magnet's name carries the series' title. */
    fun target(ctx: Context, srv: String, magnet: String, guessTitle: String?): DlTarget? {
        val name = magnetName(magnet)
        val h = recent(ctx).firstOrNull { it.srv == srv && it.dir != null && it.root != null &&
            listOfNotNull(name, guessTitle).any { n -> names(it, n) } } ?: return null
        return DlTarget(h.root!!, RootNames.get(srv, h.root) ?: "", h.dir!!, 0, emptyList(), true)
    }
}

// ---------------------------------------------------------------- navigation requests

/** The Library's stack and mode per server, kept while another tab is open (the tab leaves the composition). */
object CatalogStacks {
    val stacks = ConcurrentHashMap<String, String>()
    val modes = ConcurrentHashMap<String, String>()
}

/** Open a torrent's files on the Downloads tab ([open] = torrent id). [fromTitle]: asked by a title's page ("Open
 *  download"), so Back there returns to the Library; a notification opens them with Back to the Downloads list. */
object TorrentNav {
    val open = mutableStateOf<String?>(null)
    @Volatile var fromTitle = false
    fun openFromTitle(id: String) { fromTitle = true; open.value = id }
}

/** A tab switch asked from inside a tab (MainScreen applies it). */
object MainNav {
    val tab = mutableStateOf<Int?>(null)
}

/** Ask the Library of [srv] to show [imdb]'s page (a notification, the Downloads tab, the magnet dialog). */
fun openTitlePage(srv: String, imdb: String) {
    CatalogNav.openTitle.value = srv to imdb
    MainNav.tab.value = TAB_LIBRARY
}
