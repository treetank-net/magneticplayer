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
 * country. The agent checks the services whose public page answers a plain request (Netflix); the others come as
 * state "phone" and this phone checks them in a hidden WebView while the title page is open, then reports the result
 * to the agent. Tapping a service opens the title in its app on this phone or, when the server has a screen, in the
 * computer's browser. No subscriptions are asked or assumed.
 */

data class WhereOffer(val service: String, val name: String, val kind: String, val state: String, val link: String, val ads: Boolean)

private fun offers(a: JSONArray?): List<WhereOffer> = a?.let { arr ->
    List(arr.length()) { i -> arr.getJSONObject(i) }.map {
        WhereOffer(it.optString("service"), it.optString("name"), it.optString("kind", "sub"), it.optString("state"),
            it.optString("link"), it.optBoolean("ads"))
    }
} ?: emptyList()

fun Api.where(imdb: String): List<WhereOffer> =
    offers(JSONObject(request("GET", "/api/catalog/where?imdb=" + Uri.encode(imdb), timeout = 45000)).optJSONArray("offers"))

/** Up to 50 titles from the agent's cache: offers by IMDb id; titles still being checked are left out. */
fun Api.whereMany(ids: List<String>): Map<String, List<WhereOffer>> {
    if (ids.isEmpty()) return emptyMap()
    val items = JSONObject(request("GET", "/api/catalog/where?imdb=" + Uri.encode(ids.take(50).joinToString(",")))).optJSONObject("items")
        ?: return emptyMap()
    return items.keys().asSequence().associateWith { offers(items.optJSONArray(it)) }
}

fun Api.whereReport(imdb: String, service: String, state: String): List<WhereOffer> =
    offers(JSONObject(request("POST", "/api/catalog/where", JSONObject().put("imdb", imdb).put("service", service).put("state", state)))
        .optJSONArray("offers"))

fun Api.whereOpen(url: String) { request("POST", "/api/catalog/where/open", JSONObject().put("url", url), timeout = 15000) }

data class WhereService(val service: String, val name: String, val check: String?, val on: Boolean)
data class WhereSettingsInfo(val enabled: Boolean, val online: Boolean, val services: List<WhereService>)

private fun whereSettings(o: JSONObject) = WhereSettingsInfo(o.optBoolean("enabled", true), o.optBoolean("online", true),
    o.optJSONArray("services")?.let { a -> List(a.length()) { a.getJSONObject(it) } }.orEmpty().map {
        WhereService(it.optString("service"), it.optString("name"), it.optStr("check"), it.optBoolean("on", true))
    })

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
        "apple" to 0xFF333333, "crunchyroll" to 0xFFF47521, "paramount" to 0xFF0064FF)
    private val letters = mapOf("netflix" to "N", "disney" to "D+", "hbomax" to "HB", "prime" to "P", "apple" to "tv",
        "crunchyroll" to "C", "paramount" to "P+")
    /** Package names of the services' phone apps (also in the manifest's <queries>): only to label the button. */
    val packages = mapOf("netflix" to listOf("com.netflix.mediaclient"), "disney" to listOf("com.disney.disneyplus"),
        "hbomax" to listOf("com.wbd.stream", "com.hbo.hbonow"), "prime" to listOf("com.amazon.avod.thirdpartyclient"),
        "apple" to listOf("com.apple.atve.androidtv.appletv", "com.apple.atve.amazon.appletv"),
        "crunchyroll" to listOf("com.crunchyroll.crunchyroid"), "paramount" to listOf("com.cbs.app"))

    fun color(s: String) = Color(colors[s] ?: 0xFF555B66)
    fun letter(s: String, name: String) = letters[s] ?: name.take(1)

    fun installed(ctx: Context, service: String): String? = packages[service]?.firstOrNull { p ->
        runCatching { ctx.packageManager.getPackageInfo(p, 0) }.isSuccess
    }

    /** Opens the title on this phone: in the service's app when it is installed, otherwise in the browser. */
    fun openOnPhone(ctx: Context, o: WhereOffer) {
        val i = Intent(Intent.ACTION_VIEW, Uri.parse(o.link)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val pkg = installed(ctx, o.service)
        try {
            ctx.startActivity(if (pkg != null) Intent(i).setPackage(pkg) else i)
        } catch (_: ActivityNotFoundException) {
            runCatching { ctx.startActivity(i) }
        }
    }
}

@Composable
fun ServiceBadge(service: String, name: String, size: Int = 24) {
    Box(Modifier.size(size.dp).clip(RoundedCornerShape((size / 4).dp)).background(WhereLook.color(service)), contentAlignment = Alignment.Center) {
        Text(WhereLook.letter(service, name), color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = (size * 0.45).sp, maxLines = 1)
    }
}

/**
 * How the phone reads a service's page in a WebView: `here`, `not_here`, `challenge` (a bot check the user must
 * answer) or null (not decided yet). Only services whose pages were probed have a rule (docs/plan-streaming.md).
 */
private val PHONE_RULES: Map<String, (title: String, url: String) -> String?> = mapOf(
    "disney" to { t, u ->
        when {
            t.contains("cannot be found", true) -> "not_here"
            // a title not offered in this country redirects to the country's home page (/pl-pl), not to a 404
            Regex("^https://www\\.disneyplus\\.com/[a-z]{2}-[a-z]{2}/?(\\?.*)?$").matches(u) -> "not_here"
            t.startsWith("Watch ", true) || t.contains("| Disney+", true) && !t.startsWith("Disney+", true) -> "here"
            else -> null
        }
    },
)
private fun challenge(title: String) = title.contains("Just a moment", true) || title.contains("Attention Required", true) ||
    title.contains("Checking your browser", true)

/** What the row shows for one offer: the agent's state, or the phone's own check ("checking", "challenge"). */
private fun shown(o: WhereOffer, local: Map<String, String>): String =
    if (o.state != "phone") o.state else local[o.service] ?: if (o.service in PHONE_RULES) "checking" else "unknown"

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
    var list by remember(imdb) { mutableStateOf<List<WhereOffer>?>(null) }
    val local = remember(imdb) { mutableStateMapOf<String, String>() }
    var picked by remember { mutableStateOf<WhereOffer?>(null) }
    var solving by remember { mutableStateOf<WhereOffer?>(null) }
    var round by remember(imdb) { mutableStateOf(0) }
    LaunchedEffect(imdb) { list = withContext(Dispatchers.IO) { runCatching { api.where(imdb) }.getOrNull() } }
    val all = list ?: run {
        // the first answer for a title waits for the agent's checks (Wikidata, the services' pages): seconds, sometimes 20+
        Text(stringResource(R.string.wh_watch_on).uppercase() + " · " + stringResource(R.string.wh_checking), style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.alpha(0.6f))
        return
    }
    // the phone's checks: one hidden WebView per service the agent left to the phone (one at a time)
    val todo = all.firstOrNull { it.state == "phone" && it.service in PHONE_RULES && it.service !in local }
    if (todo != null) key(todo.service, round) {
        PageCheck(todo.link, PHONE_RULES.getValue(todo.service)) { res ->
            local[todo.service] = res
            if (res == "here" || res == "not_here") scope.launch(Dispatchers.IO) { runCatching { api.whereReport(imdb, todo.service, res) } }
        }
    }
    val rows = all.map { it to shown(it, local) }.filter { it.second != "not_here" }
    if (rows.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.wh_watch_on).uppercase(), style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            rows.filter { it.second != "challenge" }.forEach { (o, st) ->
                val note = when (st) {
                    "here" -> if (o.ads) stringResource(R.string.wh_with_ads) else null
                    "checking" -> stringResource(R.string.wh_checking)
                    else -> stringResource(R.string.wh_unchecked)
                }
                Surface(shape = RoundedCornerShape(18.dp), color = MaterialTheme.colorScheme.surfaceVariant,
                    modifier = Modifier.alpha(if (st == "here") 1f else if (st == "checking") 0.6f else 0.45f).clip(RoundedCornerShape(18.dp))
                        .clickable { if (srv.whereOpen) picked = o else WhereLook.openOnPhone(ctx, o) }) {
                    Row(Modifier.padding(start = 6.dp, end = 12.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        ServiceBadge(o.service, o.name)
                        Spacer(Modifier.width(7.dp))
                        Text(o.name, style = MaterialTheme.typography.bodyMedium)
                        note?.let { Spacer(Modifier.width(5.dp)); Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                    }
                }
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
        Text(stringResource(R.string.wh_source), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    picked?.let { o ->
        ModalBottomSheet({ picked = null }) {
            Column(Modifier.padding(start = 20.dp, end = 20.dp, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ServiceBadge(o.service, o.name); Spacer(Modifier.width(8.dp))
                    Text(o.name, style = MaterialTheme.typography.titleMedium)
                }
                Text(stringResource(if (shown(o, local) == "here") R.string.wh_sheet_here else R.string.wh_sheet_maybe),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.size(6.dp))
                val app = WhereLook.installed(ctx, o.service) != null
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
 * Loads [url] in an invisible WebView and reads the page's title every second for up to 20 s: [rule] decides `here`
 * or `not_here`; a bot check that doesn't pass by itself is `challenge`; no decision is `unknown`.
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun PageCheck(url: String, rule: (String, String) -> String?, onResult: (String) -> Unit) {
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
        for (i in 0 until 20) {
            delay(1000)
            val w = web ?: continue
            val title = w.title.orEmpty()
            val res = rule(title, w.url.orEmpty())
            if (res != null) { onResult(res); return@LaunchedEffect }
            if (challenge(title)) sawChallenge = true else if (sawChallenge && i > 12) break
        }
        val w = web
        onResult(if (w != null && challenge(w.title.orEmpty())) "challenge" else if (sawChallenge) "challenge" else "unknown")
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
    val o = list.firstOrNull { it.state == "here" } ?: return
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
    val here = offers.orEmpty().filter { it.state == "here" }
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
            if (i.enabled) i.services.filter { it.check != null }.forEach { s ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ServiceBadge(s.service, s.name); Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(s.name, style = MaterialTheme.typography.bodyMedium)
                        Text(stringResource(when {
                            s.check == "agent" -> R.string.wh_settings_by_server
                            s.service in PHONE_RULES -> R.string.wh_settings_by_phone
                            else -> R.string.wh_settings_link_only
                        }),
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(s.on, { save(checks = mapOf(s.service to it)) })
                }
            }
        }
    }
}
