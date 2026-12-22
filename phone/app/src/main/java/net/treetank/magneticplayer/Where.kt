package net.treetank.magneticplayer

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.PhoneAndroid
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/*
 * Where to watch (agent 1.26+, docs/plan-streaming.md): the streaming services that have a title in this household's
 * country. In Poland the agent asks Filmweb (agent 1.27+: every service, with rent and buy prices); elsewhere, or when
 * Filmweb doesn't know the title, it checks the services' own pages. Services whose page needs a real browser come as
 * state "phone" with their rules, and this phone checks them in a hidden WebView while the title page is open, then
 * reports the result to the agent. Tapping a service opens the title in its app on this phone or, when the server has
 * a screen, in the computer's browser. No subscriptions are asked or assumed.
 */

/** [kind]: "sub", "free" or "rent" (rent or buy); prices in [currency]; [rules] for a phone check (agent 1.27+). */
/** Listing sites the agent joins with its page checks, by the offers' `source` (the agent's SOURCES). */
val JOINED_HOSTS = mapOf("moviepilot" to "moviepilot.de", "allocine" to "allocine.fr", "sensacine" to "sensacine.com",
    "adorocinema" to "adorocinema.com", "filmwebno" to "filmweb.no", "eiga" to "eiga.com",
    "reelgood" to "reelgood.com")

data class WhereOffer(val service: String, val name: String, val kind: String, val state: String, val link: String, val ads: Boolean,
                      val rentFrom: Double? = null, val buyFrom: Double? = null, val currency: String? = null, val until: String? = null,
                      val source: String? = null, val rules: JSONArray? = null) {
    val watchable get() = kind == "sub" || kind == "free"
}

private fun offers(a: JSONArray?): List<WhereOffer> = a?.let { arr ->
    List(arr.length()) { i -> arr.getJSONObject(i) }.map {
        WhereOffer(it.optString("service"), it.optString("name"), it.optString("kind", "sub"), it.optString("state"),
            it.optString("link"), it.optBoolean("ads"),
            it.optDouble("rent_from").takeIf { d -> !d.isNaN() }, it.optDouble("buy_from").takeIf { d -> !d.isNaN() },
            it.optStr("currency"), it.optStr("until"), it.optStr("source"), it.optJSONArray("rules"))
    }
} ?: emptyList()

/** "8,90 zł" in the phone's language. */
fun wherePrice(v: Double, currency: String?): String = runCatching {
    java.text.NumberFormat.getCurrencyInstance().apply { this.currency = java.util.Currency.getInstance(currency ?: "PLN") }.format(v)
}.getOrDefault(String.format(java.util.Locale.getDefault(), "%.2f %s", v, currency ?: ""))

/** One title's answer: [country] the household's, [away] the other country the server's traffic leaves from (a VPN;
 * agent 1.32+), when its own page checks are skipped. */
data class WhereAnswer(val offers: List<WhereOffer>, val country: String?, val away: String?)

fun Api.whereAnswer(imdb: String): WhereAnswer =
    JSONObject(request("GET", "/api/catalog/where?imdb=" + Uri.encode(imdb), timeout = 45000)).let {
        WhereAnswer(offers(it.optJSONArray("offers")), it.optStr("country"), it.optStr("away"))
    }

fun Api.where(imdb: String): List<WhereOffer> = whereAnswer(imdb).offers

/** The country this phone reaches the internet from (Cloudflare's trace page, as the agent does), cached ten minutes;
 * null if unknown. A service's page in the WebView answers for that country, which a VPN changes. */
object PhoneEgress {
    @Volatile private var cached: Pair<Long, String?>? = null
    fun get(): String? {
        cached?.let { (t, cc) -> if (System.currentTimeMillis() - t < 600_000) return cc }
        val cc = runCatching {
            val c = java.net.URL("https://www.cloudflare.com/cdn-cgi/trace").openConnection() as java.net.HttpURLConnection
            c.connectTimeout = 5000; c.readTimeout = 5000
            try { c.inputStream.bufferedReader().readText() } finally { c.disconnect() }
        }.getOrNull()?.let { Regex("(?m)^loc=([A-Z]{2})$").find(it)?.groupValues?.get(1) }?.takeIf { it != "XX" && it != "T1" }
        cached = System.currentTimeMillis() to cc
        return cc
    }
}

fun countryName(cc: String): String = java.util.Locale.forLanguageTag("und-$cc").displayCountry.ifEmpty { cc }

/** Up to 50 titles from the agent's cache: offers by IMDb id; titles still being checked are left out. */
fun Api.whereMany(ids: List<String>): Map<String, List<WhereOffer>> {
    if (ids.isEmpty()) return emptyMap()
    val items = JSONObject(request("GET", "/api/catalog/where?imdb=" + Uri.encode(ids.take(50).joinToString(",")))).optJSONObject("items")
        ?: return emptyMap()
    return items.keys().asSequence().associateWith { offers(items.optJSONArray(it)) }
}

/** [from]: the country this phone's check came from (agent 1.32+ keeps only checks from the household's country). */
fun Api.whereReport(imdb: String, service: String, state: String, from: String? = null): List<WhereOffer> =
    offers(JSONObject(request("POST", "/api/catalog/where", JSONObject().put("imdb", imdb).put("service", service).put("state", state)
        .apply { if (from != null) put("from", from) })).optJSONArray("offers"))

fun Api.whereOpen(url: String) { request("POST", "/api/catalog/where/open", JSONObject().put("url", url), timeout = 15000) }

data class WhereService(val service: String, val name: String, val check: String?, val on: Boolean, val source: Boolean = false,
                        val host: String? = null)
data class WhereSettingsInfo(val enabled: Boolean, val online: Boolean, val services: List<WhereService>, val country: String? = null,
                             val egress: String? = null)

private fun whereSettings(o: JSONObject) = WhereSettingsInfo(o.optBoolean("enabled", true), o.optBoolean("online", true),
    o.optJSONArray("services")?.let { a -> List(a.length()) { a.getJSONObject(it) } }.orEmpty().map {
        WhereService(it.optString("service"), it.optString("name"), it.optStr("check"), it.optBoolean("on", true), it.optBoolean("source"),
            it.optStr("host"))
    }, o.optStr("country"), o.optStr("egress"))

fun Api.whereSettings(): WhereSettingsInfo = whereSettings(JSONObject(request("GET", "/api/config/where")))
fun Api.setWhereSettings(enabled: Boolean? = null, checks: Map<String, Boolean> = emptyMap()): WhereSettingsInfo {
    val b = JSONObject()
    if (enabled != null) b.put("enabled", enabled)
    if (checks.isNotEmpty()) b.put("checks", JSONObject(checks as Map<*, *>))
    return whereSettings(JSONObject(request("POST", "/api/config/where", b)))
}

/** The services' look (a coloured square with a letter, not their logos) and their Android apps. */
object WhereLook {
    private val colors = mapOf("netflix" to 0xFFB20710, "disney" to 0xFF113CCF, "hbomax" to 0xFF5A2CA0, "prime" to 0xFF1A98FF,
        "apple" to 0xFF333333, "crunchyroll" to 0xFFF47521, "paramount" to 0xFF0064FF, "skyshowtime" to 0xFF1D1D7A,
        "player" to 0xFF00A859, "canalplus" to 0xFF111111, "polsatboxgo" to 0xFFE30613, "cda" to 0xFFD32F2F, "tvpvod" to 0xFF1E3A8A,
        "mubi" to 0xFF001489, "itunes" to 0xFF555555, "prime_store" to 0xFF146EB4, "rakuten" to 0xFFBF0000, "chili" to 0xFFE4002B,
        "filmweb" to 0xFFF5B800)
    private val letters = mapOf("netflix" to "N", "disney" to "D+", "hbomax" to "HB", "prime" to "P", "apple" to "tv",
        "crunchyroll" to "C", "paramount" to "P+", "skyshowtime" to "S", "player" to "P", "canalplus" to "C+", "polsatboxgo" to "PB",
        "cda" to "cda", "tvpvod" to "TVP", "mubi" to "M", "itunes" to "iT", "prime_store" to "P", "rakuten" to "R", "chili" to "Ch",
        "filmweb" to "fw")
    /** Package names of the services' phone apps (also in the manifest's <queries>): only to label the button. */
    val packages = mapOf("netflix" to listOf("com.netflix.mediaclient"), "disney" to listOf("com.disney.disneyplus"),
        "hbomax" to listOf("com.wbd.stream", "com.hbo.hbonow"), "prime" to listOf("com.amazon.avod.thirdpartyclient"),
        "apple" to listOf("com.apple.atve.androidtv.appletv", "com.apple.atve.amazon.appletv"),
        "crunchyroll" to listOf("com.crunchyroll.crunchyroid"), "paramount" to listOf("com.cbs.app"),
        "prime_store" to listOf("com.amazon.avod.thirdpartyclient"), "player" to listOf("pl.tvn.player"), "cda" to listOf("pl.cda"),
        "mubi" to listOf("com.mubi"), "skyshowtime" to listOf("com.skyshowtime.skyshowtime.google"),
        "polsatboxgo" to listOf("pl.cyfrowypolsat.cpgo"), "canalplus" to listOf("com.canal.android.canal"),
        "rakuten" to listOf("tv.wuaki"), "tvpvod" to listOf("com.tvp.vodtv.mobile"),
        // other countries (their apps' link filters read from the makers' APKs, tools/applinks)
        "hulu" to listOf("com.hulu.plus"), "hulujp" to listOf("jp.happyon.android"),
        "peacock" to listOf("com.peacocktv.peacockandroid"), "nowtv" to listOf("com.bskyb.nowtv.beta"),
        "wow" to listOf("de.sky.online"), "itvx" to listOf("air.ITVMobilePlayer"), "channel4" to listOf("com.channel4.ondemand"),
        "stan" to listOf("au.com.stan.and"), "crave" to listOf("ca.bellmedia.cravetv"), "plutotv" to listOf("tv.pluto.android"),
        "tv2play" to listOf("no.tv2.sumo"), "teliaplay" to listOf("no.get.play"), "nrktv" to listOf("no.nrk.tv"),
        "youtube" to listOf("com.google.android.youtube"), "googleplay" to listOf("com.google.android.videos"))

    fun color(s: String) = Color(colors[s] ?: 0xFF555B66)
    fun letter(s: String, name: String) = letters[s] ?: name.take(1)

    // A link's host decides the app, not the offer's service: a channel inside Prime Video (e.g. "Crunchyroll (Prime
    // Video)") has a primevideo.com link that only the Prime Video app takes.
    private val linkServices = listOf(Regex("^https://([a-z0-9-]+\\.)*(primevideo\\.com|amazon\\.[a-z.]+)/") to "prime",
        Regex("^https://([a-z0-9-]+\\.)*(hbo)?max\\.com/") to "hbomax", Regex("^https://([a-z0-9-]+\\.)*hulu\\.jp/") to "hulujp")

    /** The installed app that opens this offer's link, or null. */
    fun installed(ctx: Context, o: WhereOffer): String? =
        packages[linkServices.firstOrNull { it.first.containsMatchIn(o.link) }?.second ?: o.service]?.firstOrNull { p ->
            runCatching { ctx.packageManager.getPackageInfo(p, 0) }.isSuccess
        }

    // The apps' own link filters (read from the installed apps): Max takes only play.(hbo)max.com, any path; Prime Video
    // takes app.primevideo.com/detail, but only with the title's gti, not the web page's id (that one shows an error).
    private val maxHost = Regex("^https://(www\\.)?(hbo)?max\\.com/")
    private val rakutenMovie = Regex("^https://www\\.rakuten\\.tv/[a-z]{2}/movies/([a-z0-9-]+)")
    private val primeDetail =Regex("^https://(www\\.)?primevideo\\.com/(.*/)?detail/([0-9A-Z]{10,})")
    // Amazon store pages (US, UK, DE) carry the gti in the link itself; the Prime Video app doesn't take www.amazon.*
    private val amazonGti = Regex("^https://www\\.amazon\\.[a-z.]+/.*?(amzn1\\.dv\\.gti\\.[0-9a-f-]{36})")
    private val primeGti = Regex("\"pageTitleId\":\"(amzn1\\.dv\\.gti\\.[0-9a-f-]{36})\"")
    private val gtis = java.util.concurrent.ConcurrentHashMap<String, String>()

    /** The link as the service's app takes it, or null when it can't be had (then the browser opens the web link). */
    private fun appLink(link: String): String? {
        maxHost.find(link)?.let { m -> return "https://play." + (m.groupValues[2] + "max.com/") + link.substring(m.range.last + 1) }
        // Rakuten TV's app takes only deeplinkmobile.rakuten.tv; its movie id is the web page's slug (shows: the browser)
        rakutenMovie.find(link)?.let { m -> return "https://deeplinkmobile.rakuten.tv/movies/" + m.groupValues[1] }
        amazonGti.find(link)?.let { m -> return "https://app.primevideo.com/detail?gti=" + m.groupValues[1] }
        val id = primeDetail.find(link)?.groupValues?.get(3) ?: return link
        val gti = gtis[id] ?: runCatching {
            val c = java.net.URL("https://www.primevideo.com/detail/$id").openConnection() as java.net.HttpURLConnection
            c.connectTimeout = 5000; c.readTimeout = 8000
            c.setRequestProperty("User-Agent", "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36")
            try { c.inputStream.bufferedReader().use { r -> primeGti.find(r.readText())?.groupValues?.get(1) } } finally { c.disconnect() }
        }.getOrNull()?.also { gtis[id] = it } ?: return null
        return "https://app.primevideo.com/detail?gti=$gti"
    }

    /** Opens the title on this phone: in the service's app when it is installed, otherwise in the browser. */
    fun openOnPhone(ctx: Context, o: WhereOffer) {
        val web = Intent(Intent.ACTION_VIEW, Uri.parse(o.link)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val pkg = installed(ctx, o)
        if (pkg == null) { runCatching { ctx.startActivity(web) }; return }
        val main = android.os.Handler(android.os.Looper.getMainLooper())
        Thread {
            val link = appLink(o.link)     // Prime Video: a page fetch for the gti
            main.post {
                try {
                    ctx.startActivity(if (link != null) Intent(web).setData(Uri.parse(link)).setPackage(pkg) else web)
                } catch (_: ActivityNotFoundException) {
                    runCatching { ctx.startActivity(web) }
                }
            }
        }.start()
    }
}

@Composable
fun ServiceBadge(service: String, name: String, size: Int = 24) {
    Box(Modifier.size(size.dp).clip(RoundedCornerShape((size / 4).dp)).background(WhereLook.color(service)), contentAlignment = Alignment.Center) {
        Text(WhereLook.letter(service, name), color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = (size * 0.45).sp, maxLines = 1)
    }
}

/**
 * How the phone reads a service's page in a WebView: rules from the agent (1.27+, `mp_where.SERVICES`), each a set of
 * regexes on the page's address, title and visible text giving `here`, `not_here` or `challenge` (a bot check the
 * user must answer). Agent 1.26 sent no rules: Disney+'s, the only one it left to the phone, is kept here for it.
 */
private val OLD_AGENT_RULES = mapOf("disney" to JSONArray("""[
    {"title": "cannot be found", "state": "not_here"},
    {"url": "^https://www\\.disneyplus\\.com/[a-z]{2}-[a-z]{2}/?(\\?.*)?$", "state": "not_here"},
    {"url": "/browse/entity-", "title": "\\| Disney\\+$", "state": "here"},
    {"title": "just a moment|attention required|checking your browser", "state": "challenge"}]"""))

private fun rulesOf(o: WhereOffer): JSONArray? = o.rules ?: OLD_AGENT_RULES[o.service]

/** The state of the first rule whose fields all match, or null. Rules on the HTTP status are the agent's: skipped. */
private fun ruleState(rules: JSONArray, url: String, title: String, text: String): String? {
    for (i in 0 until rules.length()) {
        val r = rules.optJSONObject(i) ?: continue
        if (r.has("status")) continue
        val ok = listOf("url" to url, "title" to title, "text" to text).all { (f, v) ->
            !r.has(f) || runCatching { Regex(r.getString(f), RegexOption.IGNORE_CASE).containsMatchIn(v) }.getOrDefault(false)
        }
        if (ok) return r.optString("state").ifEmpty { null }
    }
    return null
}

/** What the row shows for one offer: the agent's state, or the phone's own check ("checking", "challenge"). */
/** [away]: the phone reaches the internet from another country, so its checks don't run. */
private fun shown(o: WhereOffer, local: Map<String, String>, away: Boolean = false): String =
    if (o.state != "phone") o.state else local[o.service] ?: if (rulesOf(o) != null && !away) "checking" else "unknown"

/**
 * "Watch on" for a title page: the services that have it here. Nothing at all when none has it or the server is too
 * old. [api] is the server the title page belongs to.
 */
@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
fun WhereRow(api: Api, imdb: String, snack: SnackbarHostState) {
    val ctx = LocalContext.current
    val srv = Servers.get(ctx, api.srv.key) ?: api.srv
    if (!srv.hasWhere || srv.isGuest) return
    val scope = rememberCoroutineScope()
    var answer by remember(imdb) { mutableStateOf<WhereAnswer?>(null) }
    val list = answer?.offers
    // where this phone reaches the internet from: "" while not known yet, null if it can't be told
    var phoneFrom by remember { mutableStateOf<String?>("") }
    LaunchedEffect(Unit) { phoneFrom = withContext(Dispatchers.IO) { PhoneEgress.get() } }
    val local = remember(imdb) { mutableStateMapOf<String, String>() }
    var picked by remember { mutableStateOf<WhereOffer?>(null) }
    var solving by remember { mutableStateOf<WhereOffer?>(null) }
    var round by remember(imdb) { mutableStateOf(0) }
    var showStores by remember(imdb) { mutableStateOf(false) }
    LaunchedEffect(imdb) { answer = withContext(Dispatchers.IO) { runCatching { api.whereAnswer(imdb) }.getOrNull() } }
    val all = list ?: run {
        // the first answer for a title waits for the agent's checks (Wikidata, the services' pages): seconds, sometimes 20+
        Text(stringResource(R.string.wh_watch_on).uppercase() + " · " + stringResource(R.string.wh_checking), style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.alpha(0.6f))
        return
    }
    // the phone's checks: one hidden WebView per service the agent left to the phone (one at a time), only from the
    // household's country (a phone on a VPN would see another country's catalogue)
    val home = answer?.country
    val phoneAway = phoneFrom?.takeIf { it.isNotEmpty() && home != null && it != home }
    val todo = all.firstOrNull { it.state == "phone" && rulesOf(it) != null && it.service !in local }
        ?.takeIf { phoneFrom != "" && phoneAway == null }
    if (todo != null) key(todo.service, round) {
        PageCheck(todo.link, rulesOf(todo)!!) { res ->
            local[todo.service] = res
            if (res == "here" || res == "not_here") scope.launch(Dispatchers.IO) {
                runCatching { api.whereReport(imdb, todo.service, res, phoneFrom?.takeIf { it.isNotEmpty() }) }
            }
        }
    }
    val rows = all.map { it to shown(it, local, phoneAway != null) }.filter { it.second != "not_here" }
    if (rows.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.wh_watch_on).uppercase(), style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        val chips = rows.filter { it.second != "challenge" }
        val stores = chips.filter { !it.first.watchable }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            chips.filter { it.first.watchable }.forEach { (o, st) ->
                val note = when (st) {
                    "here" -> if (o.kind == "free") stringResource(R.string.wh_free) else if (o.ads) stringResource(R.string.wh_with_ads) else null
                    "checking" -> stringResource(R.string.wh_checking)
                    else -> stringResource(R.string.wh_unchecked)
                }
                OfferChip(o, note, if (st == "here") 1f else if (st == "checking") 0.6f else 0.45f) {
                    if (srv.whereOpen) picked = o else WhereLook.openOnPhone(ctx, o)
                }
            }
            if (stores.isNotEmpty() && !showStores) {
                val from = stores.mapNotNull { it.first.rentFrom ?: it.first.buyFrom }.minOrNull()
                Surface(shape = RoundedCornerShape(18.dp), color = MaterialTheme.colorScheme.surfaceVariant,
                    modifier = Modifier.clip(RoundedCornerShape(18.dp)).clickable { showStores = true }) {
                    Text(if (from != null) stringResource(R.string.wh_rent_group, wherePrice(from, stores.first().first.currency), stores.size)
                        else stringResource(R.string.wh_rent_group_noprice, stores.size),
                        Modifier.padding(horizontal = 12.dp, vertical = 9.dp), style = MaterialTheme.typography.bodyMedium)
                }
            }
            if (showStores) stores.forEach { (o, _) ->
                val note = o.rentFrom?.let { stringResource(R.string.wh_rent_note, wherePrice(it, o.currency)) }
                    ?: o.buyFrom?.let { stringResource(R.string.wh_buy_note, wherePrice(it, o.currency)) }
                OfferChip(o, note, 1f) { if (srv.whereOpen) picked = o else WhereLook.openOnPhone(ctx, o) }
            }
        }
        rows.filter { it.second == "challenge" }.forEach { (o, _) ->
            Surface(shape = RoundedCornerShape(12.dp), color = Color(0x33F2C46D), modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    ServiceBadge(o.service, o.name)
                    Spacer(Modifier.width(10.dp))
                    Text(stringResource(R.string.wh_challenge, o.name), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                    TextButton({ solving = o }) { Text(stringResource(R.string.wh_challenge_open)) }
                }
            }
        }
        answer?.away?.let {
            Text(stringResource(R.string.wh_server_away, countryName(it)), style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.error)
        }
        if (phoneAway != null && all.any { it.state == "phone" }) Text(stringResource(R.string.wh_phone_away, countryName(phoneAway)),
            style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.error)
        val joinedHost = all.firstNotNullOfOrNull { JOINED_HOSTS[it.source] }
        // with the server away and no listing site, "checked on the services' pages" would be untrue
        if (answer?.away == null || joinedHost != null || all.any { it.source == "filmweb" }) Text(when {
            all.any { it.source == "filmweb" } -> stringResource(R.string.wh_source_filmweb)
            // a listing site joined with the page checks (agent 1.28+: moviepilot.de, 1.29+: the AlloCiné family)
            joinedHost != null -> stringResource(R.string.wh_source_joined, joinedHost)
            else -> stringResource(R.string.wh_source)
        }, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    picked?.let { o ->
        ModalBottomSheet({ picked = null }) {
            Column(Modifier.padding(start = 20.dp, end = 20.dp, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ServiceBadge(o.service, o.name); Spacer(Modifier.width(8.dp))
                    Text(o.name, style = MaterialTheme.typography.titleMedium)
                }
                val prices = listOfNotNull(o.rentFrom?.let { stringResource(R.string.wh_sheet_rent_from, wherePrice(it, o.currency)) },
                    o.buyFrom?.let { stringResource(R.string.wh_sheet_buy_from, wherePrice(it, o.currency)) })
                Text(when {
                    !o.watchable && prices.isNotEmpty() -> prices.joinToString(" · ")
                    shown(o, local, phoneAway != null) == "here" -> stringResource(R.string.wh_sheet_here)
                    else -> stringResource(R.string.wh_sheet_maybe)
                }, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                o.until?.let { Text(stringResource(R.string.wh_sheet_until, it), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Spacer(Modifier.size(6.dp))
                val app = WhereLook.installed(ctx, o) != null
                SheetOption(Icons.Filled.PhoneAndroid,
                    if (app) stringResource(R.string.wh_open_app, o.name) else stringResource(R.string.wh_open_browser),
                    stringResource(R.string.wh_open_phone_hint)) { picked = null; WhereLook.openOnPhone(ctx, o) }
                SheetOption(Icons.Filled.Computer, stringResource(R.string.wh_open_pc, srv.name), stringResource(R.string.wh_open_pc_hint)) {
                    picked = null
                    scope.launch {
                        val err = withContext(Dispatchers.IO) { runCatching { api.whereOpen(o.link) }.exceptionOrNull() }
                        snack.showSnackbar(err?.message ?: ctx.getString(R.string.wh_opened_pc, srv.name))
                    }
                }
            }
        }
    }
    solving?.let { o ->
        ChallengeDialog(o.link) { solving = null; local.remove(o.service); round++ }
    }
}

@Composable
private fun OfferChip(o: WhereOffer, note: String?, alpha: Float, onClick: () -> Unit) {
    Surface(shape = RoundedCornerShape(18.dp), color = MaterialTheme.colorScheme.surfaceVariant,
        modifier = Modifier.alpha(alpha).clip(RoundedCornerShape(18.dp)).clickable(onClick = onClick)) {
        Row(Modifier.padding(start = 6.dp, end = 12.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            ServiceBadge(o.service, o.name)
            Spacer(Modifier.width(7.dp))
            Text(o.name, style = MaterialTheme.typography.bodyMedium)
            note?.let { Spacer(Modifier.width(5.dp)); Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}

@Composable
private fun SheetOption(icon: androidx.compose.ui.graphics.vector.ImageVector, title: String, hint: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null); Spacer(Modifier.width(14.dp))
        Column {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            Text(hint, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/**
 * Loads [url] in an invisible WebView and reads the page every second for up to 20 s: [rules] decide `here` or
 * `not_here`; a bot check that doesn't pass by itself is `challenge`; no decision is `unknown`. The visible text is read
 * only when a rule needs it.
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun PageCheck(url: String, rules: JSONArray, onResult: (String) -> Unit) {
    val needsText = remember(rules) { (0 until rules.length()).any { rules.optJSONObject(it)?.has("text") == true } }
    var web by remember { mutableStateOf<WebView?>(null) }
    AndroidView({ c ->
        WebView(c).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = WebViewClient()
            loadUrl(url)
            web = this
        }
    }, Modifier.size(1.dp).alpha(0f), onRelease = { it.stopLoading(); it.destroy() })
    LaunchedEffect(url) {
        var sawChallenge = false
        var last: String? = null
        for (i in 0 until 20) {
            delay(1000)
            val w = web ?: continue
            val text = if (needsText) pageText(w) else ""
            last = ruleState(rules, w.url.orEmpty(), w.title.orEmpty(), text)
            if (last == "here" || last == "not_here") { onResult(last); return@LaunchedEffect }
            if (last == "challenge") sawChallenge = true else if (sawChallenge && i > 12) break
        }
        onResult(if (last == "challenge" || sawChallenge) "challenge" else "unknown")
    }
}

/** The page's visible text (up to 30 000 characters), "" when it can't be read. */
private suspend fun pageText(w: WebView): String = kotlinx.coroutines.suspendCancellableCoroutine { c ->
    w.evaluateJavascript("(document.body && document.body.innerText || '').slice(0, 30000)") { v ->
        // the result comes JSON-encoded
        c.resumeWith(Result.success(runCatching { JSONArray("[$v]").optString(0) }.getOrDefault("")))
    }
}

/** The service's page full screen, so the user answers its bot check; its cookie stays in the WebView for later checks. */
@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun ChallengeDialog(url: String, onDone: () -> Unit) {
    Dialog(onDone, DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.fillMaxSize()) {
            Column {
                Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(R.string.wh_challenge_hint), Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.bodyMedium)
                    TextButton(onDone) { Text(stringResource(R.string.wh_challenge_done)) }
                }
                AndroidView({ c ->
                    WebView(c).apply {
                        settings.javaScriptEnabled = true
                        settings.domStorageEnabled = true
                        webViewClient = WebViewClient()
                        loadUrl(url)
                    }
                }, Modifier.fillMaxSize(), onRelease = { it.destroy() })
            }
        }
    }
}

/** The line on the magnet screen: "Also on Netflix · Open" when a service has the recognised title here. */
@Composable
fun WhereMagnetLine(api: Api, imdb: String, onOpen: () -> Unit) {
    val ctx = LocalContext.current
    val srv = Servers.get(ctx, api.srv.key) ?: api.srv
    if (!srv.hasWhere || srv.isGuest) return
    var list by remember(imdb) { mutableStateOf<List<WhereOffer>>(emptyList()) }
    LaunchedEffect(imdb) { list = withContext(Dispatchers.IO) { runCatching { api.where(imdb) }.getOrDefault(emptyList()) } }
    val o = list.firstOrNull { it.state == "here" && it.watchable } ?: return
    Surface(shape = RoundedCornerShape(12.dp), color = MaterialTheme.colorScheme.surfaceVariant, modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(start = 10.dp, end = 4.dp, top = 4.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            ServiceBadge(o.service, o.name)
            Spacer(Modifier.width(10.dp))
            Text(stringResource(R.string.wh_magnet_also, o.name), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
            TextButton({ onOpen(); WhereLook.openOnPhone(ctx, o) }) { Text(stringResource(R.string.wh_magnet_open)) }
        }
    }
}

/** Small badges for a card (wishlist): up to two services that have the title here, then "+n". */
@Composable
fun WhereBadges(offers: List<WhereOffer>?) {
    val here = offers.orEmpty().filter { it.state == "here" && it.watchable }
    if (here.isEmpty()) return
    Row(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
        here.take(2).forEach { ServiceBadge(it.service, it.name, size = 18) }
        if (here.size > 2) Text("+${here.size - 2}", style = MaterialTheme.typography.labelSmall)
    }
}

/** Settings → Services and keys → Where to watch: the switch and each service's check (stored on the server). */
@Composable
fun WhereSettings(api: Api, snack: SnackbarHostState) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var info by remember { mutableStateOf<WhereSettingsInfo?>(null) }
    LaunchedEffect(api.srv.key) { info = withContext(Dispatchers.IO) { runCatching { api.whereSettings() }.getOrNull() } }
    fun save(enabled: Boolean? = null, checks: Map<String, Boolean> = emptyMap()) = scope.launch {
        try { info = withContext(Dispatchers.IO) { api.setWhereSettings(enabled, checks) } }
        catch (e: ApiException) { snack.showSnackbar(e.message ?: ctx.getString(R.string.main_error)) }
    }
    val i = info ?: return Text(stringResource(R.string.media_loading), style = MaterialTheme.typography.bodySmall)
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(stringResource(R.string.wh_settings_check), style = MaterialTheme.typography.bodyLarge)
                    Text(stringResource(R.string.wh_settings_check_hint), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Switch(i.enabled, { save(enabled = it) })
            }
            if (!i.online) Text(stringResource(R.string.wh_settings_offline), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error)
            i.country?.let { c ->
                Text(stringResource(R.string.wh_settings_country, countryName(c)),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                i.egress?.takeIf { it != c }?.let { e ->
                    Text(stringResource(R.string.wh_settings_server_away, countryName(e), countryName(c)),
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                }
            }
            if (i.enabled) i.services.filter { it.check != null }.forEach { s ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ServiceBadge(s.service, s.name); Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(s.name, style = MaterialTheme.typography.bodyMedium)
                        Text(when {
                            s.source && s.service == "filmweb" -> stringResource(R.string.wh_settings_filmweb)
                            s.source -> stringResource(R.string.wh_settings_source, s.host ?: s.name)
                            s.check == "agent" -> stringResource(R.string.wh_settings_by_server)
                            s.check == "phone" -> stringResource(R.string.wh_settings_by_phone)
                            else -> stringResource(R.string.wh_settings_link_only)
                        },
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(s.on, { save(checks = mapOf(s.service to it)) })
                }
            }
        }
    }
}
