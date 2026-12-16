package net.treetank.magneticplayer

import android.content.res.Resources
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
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
import org.json.JSONObject
import java.util.Locale
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.roundToInt

// ---------------------------------------------------------------- Encode by time, quality and space (agent 1.39+)
// docs/plan-archive-tradeoff.md stage 3; the same model and slider logic as the web page's Encode screen.

/** One VMAF step of a point's curve: the encoder's quality setting, the bytes after and the files it would encode. */
internal class EncCurve(val vmaf: Int, val q: Double, val bytes: Double, val files: Int?)

/** An encoder at one speed, with its work for the selection and its curve over VMAF (GET /api/encode/tradeoff). */
internal class EncPoint(val id: String, val family: String, val codec: String, val hw: Boolean, val label: String,
                        val speed: String, val qflag: String, val hours: Double, val status: String, val curve: List<EncCurve>,
                        val files: Int?) {
    val speedName get() = if (family == "svt") "preset $speed" else speed
    val qName get() = if (qflag == "cq") "CQ" else "CRF"

    /** Bytes and quality setting at VMAF [v0], interpolated between whole points (bytes on a log scale). */
    fun at(v0: Double): Pair<Double, Double> {
        if (curve.size < 2) return (curve.firstOrNull()?.bytes ?: 1.0) to (curve.firstOrNull()?.q ?: 0.0)
        val lo = curve[0].vmaf
        val n = curve.size
        val v = v0.coerceIn(lo.toDouble(), curve[n - 1].vmaf.toDouble())
        val i = minOf(n - 2, floor(v - lo).toInt())
        val f = v - lo - i
        val a = curve[i]
        val b = curve[i + 1]
        return exp(ln(a.bytes.coerceAtLeast(1.0)) * (1 - f) + ln(b.bytes.coerceAtLeast(1.0)) * f) to (a.q * (1 - f) + b.q * f)
    }

    fun sizeAt(v: Double) = at(v).first
    fun qAt(v: Double) = at(v).second.roundToInt()
    private fun bisect(lo0: Double, hi0: Double, ok: (Double) -> Boolean): Double {
        var lo = lo0
        var hi = hi0
        repeat(24) { val m = (lo + hi) / 2; if (ok(m)) lo = m else hi = m }
        return lo
    }
    fun vForSize(g: Double) = when { sizeAt(98.0) <= g -> 98.0; sizeAt(80.0) > g -> 80.0; else -> bisect(80.0, 98.0) { sizeAt(it) <= g } }
    fun vForQ(q: Int) = when { at(98.0).second >= q -> 98.0; at(80.0).second < q -> 80.0; else -> bisect(80.0, 98.0) { at(it).second >= q } }
}

internal class Tradeoff(val files: Int, val size: Long, val hours: Double, val points: List<EncPoint>, val defPoint: String?,
                        val defVmaf: Double, val profile: JSONObject, val scopeLabel: String?)

private fun JSONObject.intOrNull(k: String): Int? = if (has(k) && !isNull(k)) optInt(k) else null

internal fun Api.encodeTradeoff(scope: JSONObject?, height: Int, high: Boolean, skipEff: Boolean, skipSeed: Boolean): Tradeoff {
    val q = "scope=" + Uri.encode((scope ?: JSONObject()).toString()) + "&height=$height&only_high_bitrate=${if (high) 1 else 0}" +
        "&skip_efficient=${if (skipEff) 1 else 0}&skip_seeding=${if (skipSeed) 1 else 0}"
    // a big library takes a few seconds: every file against every point
    val j = JSONObject(request("GET", "/api/encode/tradeoff?$q", timeout = 90000))
    val pa = j.optJSONArray("points")
    val pts = List(pa?.length() ?: 0) { i ->
        val p = pa!!.getJSONObject(i)
        val ca = p.optJSONArray("curve")
        val curve = List(ca?.length() ?: 0) { k ->
            val c = ca!!.getJSONObject(k)
            EncCurve(c.optInt("vmaf"), c.optDouble("q", 0.0), c.optDouble("bytes", 1.0), c.intOrNull("files"))
        }
        EncPoint(p.optString("id"), p.optString("family"), p.optString("codec"), p.optBoolean("hw"), p.optString("label"),
            p.optString("speed"), p.optString("qflag"), p.optLong("work_s") / 3600.0, p.optString("status"), curve, p.intOrNull("files"))
    }
    val d = j.optJSONObject("default")
    return Tradeoff(j.optInt("files"), j.optLong("size"), j.optDouble("hours", 0.0), pts, d?.optString("point"),
        d?.optDouble("vmaf", 93.0) ?: 93.0, j.optJSONObject("profile") ?: JSONObject(), j.optStr("scope_label"))
}

/** GET /api/encode/profile, or POST with an [action] (start, pause, reset). */
internal fun Api.encodeProfile(action: String? = null): JSONObject =
    JSONObject(if (action == null) request("GET", "/api/encode/profile", timeout = 20000)
        else request("POST", "/api/encode/profile", JSONObject().put("action", action), 20000))

private const val Q0 = 84.0
private const val Q1 = 97.0

internal class EncBest(val p: EncPoint, val g: Double, val t: Double, val v: Double, val q: Int, val over: String? = null)

/**
 * The three sliders: work time and space after on log scales between what the selection can reach, quality as VMAF.
 * One is locked, the last moved one stays, the third follows ([res]). A point picked by hand ([manual]) drives all three.
 */
internal class EncState {
    var data by mutableStateOf<Tradeoff?>(null)
    var loadedFor: String? = null
    var error by mutableStateOf<String?>(null)
    var lock by mutableStateOf("q")
    var last by mutableStateOf("time")
    var time by mutableStateOf(50.0)
    var q by mutableStateOf(93.0)
    var size by mutableStateOf(50.0)
    var manual by mutableStateOf<Pair<EncPoint, Int>?>(null)
    var saved: DoubleArray? = null
    var best by mutableStateOf<EncBest?>(null)
    var res by mutableStateOf<String?>(null)

    class Range(val t0: Double, val t1: Double, val g0: Double, val g1: Double)

    fun range(): Range {
        val d = data!!
        val t = d.points.map { it.hours }
        val g = d.points.map { it.sizeAt(Q0) }
        val t0 = maxOf(0.05, (t.minOrNull() ?: 1.0) / 1.5)
        val g0 = maxOf(1.0, (g.minOrNull() ?: 1.0) / 1.3)
        return Range(t0, maxOf((t.maxOrNull() ?: 1.0) * 1.5, t0 * 2), g0, maxOf(d.size.toDouble(), 2.0, g0 * 2))
    }
    fun t2h(x: Double) = range().let { it.t0 * (it.t1 / it.t0).pow(x / 100) }
    fun h2t(v: Double) = range().let { (100 * ln(v / it.t0) / ln(it.t1 / it.t0)).coerceIn(0.0, 100.0) }
    fun s2g(x: Double) = range().let { it.g0 * (it.g1 / it.g0).pow(x / 100) }
    fun g2s(v: Double) = range().let { (100 * ln(v / it.g0) / ln(it.g1 / it.g0)).coerceIn(0.0, 100.0) }

    fun loaded(d: Tradeoff, key: String, keep: Boolean) {
        data = d
        error = null
        if ((!keep || loadedFor == null) && d.points.isNotEmpty()) {
            val p = d.points.firstOrNull { it.id == d.defPoint } ?: d.points[d.points.size / 2]
            lock = "q"; last = "time"; q = d.defVmaf; manual = null
            time = h2t(p.hours)
        }
        manual = manual?.let { (p, qq) -> d.points.firstOrNull { it.id == p.id }?.let { it to qq } }
        loadedFor = key
        solve()
    }

    fun move(k: String, x: Double) {
        when (k) { "time" -> time = x; "q" -> q = x; else -> size = x }
        if (k != lock && k != last) last = k
        solve()
    }

    fun lockOn(k: String) {
        if (k == lock) return
        if (k == last) last = lock
        lock = k
        solve()
    }

    fun pick(p: EncPoint, qq: Int) {
        if (manual == null) saved = doubleArrayOf(time, q, size)
        manual = p to qq
        solve()
    }

    fun unpick() {
        manual = null
        saved?.let { time = it[0]; q = it[1]; size = it[2] }
        solve()
    }

    /** T and G a hair over: the slider's round trip must not drop the point it came from. */
    fun solve() {
        val d = data
        if (d == null || d.points.isEmpty()) { best = null; return }
        manual?.let { (p, qq) ->
            val v = p.vForQ(qq)
            val b = EncBest(p, p.sizeAt(v), p.hours, v, qq)
            time = h2t(b.t); size = g2s(b.g); q = v.coerceIn(Q0, Q1)
            best = b; res = null
            return
        }
        val pts = d.points
        val bigT = t2h(time) * 1.001
        val bigG = s2g(size) * 1.001
        val v0 = q
        val r = listOf("time", "q", "size").first { it != lock && it != last }
        val fastest = pts.minBy { it.hours }
        var b: EncBest? = null
        when (r) {
            "size" -> {
                pts.filter { it.hours <= bigT }.forEach { p -> val g = p.sizeAt(v0); if (b == null || g < b!!.g) b = EncBest(p, g, p.hours, v0, 0) }
                if (b == null) b = EncBest(fastest, fastest.sizeAt(v0), fastest.hours, v0, 0, "time")
            }
            "time" -> {
                pts.filter { it.sizeAt(v0) <= bigG }.forEach { p -> if (b == null || p.hours < b!!.t) b = EncBest(p, p.sizeAt(v0), p.hours, v0, 0) }
                if (b == null) { val p = pts.minBy { it.sizeAt(v0) }; b = EncBest(p, p.sizeAt(v0), p.hours, v0, 0, "size") }
            }
            else -> {
                pts.filter { it.hours <= bigT }.forEach { p ->
                    val v = minOf(Q1, p.vForSize(bigG))
                    if (b == null || v > b!!.v) b = EncBest(p, minOf(bigG, p.sizeAt(v)), p.hours, v, 0)
                }
                if (b == null) { val v = minOf(Q1, fastest.vForSize(bigG)); b = EncBest(fastest, fastest.sizeAt(v), fastest.hours, v, 0, "time") }
            }
        }
        val x = b!!
        val out = EncBest(x.p, x.g, x.t, x.v, x.p.qAt(x.v), x.over)
        when (r) { "size" -> size = g2s(out.g); "time" -> time = h2t(out.t); else -> q = out.v.coerceIn(Q0, Q1) }
        best = out
        res = r
    }
}

// the sliders outlive the screen (Preview replaces it, back brings it again), as the other choices on task screens
private val encStates = HashMap<String, EncState>()

private fun fmtH(r: Resources, x: Double): String = when {
    x < 1 -> "${maxOf(1, (x * 60).roundToInt())} min"
    x < 48 -> "${x.roundToInt()} h"
    else -> {
        val d = floor(x / 24).toInt()
        val h = (x - 24 * d).roundToInt()
        r.getQuantityString(R.plurals.enc2_days, d, d) + if (h > 0) " $h h" else ""
    }
}

private fun codecName(c: String) = when (c) { "av1" -> "AV1"; "hevc" -> "HEVC"; "h264" -> "H.264"; else -> c }
private fun heightName(h: Int) = if (h == 2160) "4K" else "${h}p"
private val MEASURED = Color(0xFF43A047)

@Composable
internal fun EncodeTradeoffJob(c: JobCtx) {
    val ctx = LocalContext.current
    val r = ctx.resources
    var page by remember { mutableStateOf("main") }
    var height by choice("enc2.height", 0)
    var high by choice("enc2.high", false)
    var skipEff by choice("enc2.skip_eff", true)
    var skipSeed by choice("enc2.skip_seed", true)
    var audioFix by choice("enc2.audio_fix", true)
    var loud by choice("enc2.loud", false)
    var folders by choice("enc2.folders", emptySet<Pair<Int, String>>())
    var names by choice("enc2.names", emptyMap<Int, String>())
    var hoursMode by choice("enc.hours", "any")
    var from by choice("enc.from", 22)
    var to by choice("enc.to", 7)
    val eff = c.scopeJson ?: JobScope.rootsJson(folders)
    val scopeKey = eff?.toString() ?: ""
    val s = remember(scopeKey) { encStates.getOrPut(scopeKey) { EncState() } }
    val jobs = loadJobs(c.api, eff)
    val heights = jobs.info?.jobs?.get("encode")?.options?.optJSONArray("heights")?.let { a -> List(a.length()) { a.optInt(it) } }
        ?: listOf(0, 1080, 720, 480, 360)
    val hEff = if (height in heights) height else 0
    val key = "$scopeKey|$hEff|$high|$skipEff|$skipSeed"
    var reload by remember { mutableStateOf(0) }
    LaunchedEffect(key, reload) {
        try {
            val d = withContext(Dispatchers.IO) { c.api.encodeTradeoff(eff, hEff, high, skipEff, skipSeed) }
            s.loaded(d, key, keep = true)
        } catch (e: ApiException) {
            s.error = e.message ?: ctx.getString(R.string.media_error)
        }
    }
    val hours: Pair<Int, Int>? = when (hoursMode) {
        "custom" -> (from to to).takeIf { it.first != it.second }
        else -> HOURS_PRESETS.firstOrNull { it.first == hoursMode }?.second
    }
    val winH = hours?.let { ((it.second - it.first + 24) % 24).takeIf { w -> w > 0 } ?: 24 } ?: 24

    when (page) {
        "adv" -> { BackHandler { page = "main" }; EncodeByHand(s, r, onBack = { page = "main" }); return }
        "hw" -> { BackHandler { page = "main"; reload++ }; EncodeMeasurements(c.api, r, onBack = { page = "main"; reload++ }); return }
    }

    val d = s.data
    val best = s.best
    val none = d != null && (d.points.isEmpty() || d.files == 0)
    JobFrame(c, stringResource(R.string.job_encode), stringResource(R.string.enc2_desc), d?.scopeLabel ?: jobs.info?.scopeLabel,
        stringResource(R.string.lib_preview), primaryEnabled = best != null && !none, onPrimary = {
            val b = s.best ?: return@JobFrame
            c.onPlan(planBody("encode", eff) {
                put("height", hEff); put("only_high_bitrate", high); put("skip_efficient", skipEff); put("skip_seeding", skipSeed)
                put("audio_fix", audioFix); put("loudness", loud)
                put("setting", JSONObject().put("point", b.p.id).put("q", b.q))
                put("hours", hours?.let { JSONObject().put("from", it.first).put("to", it.second) } ?: JSONObject.NULL)
            })
        }, onRefresh = { reload++ }) {
        if (d != null) Note(stringResource(R.string.enc2_scope, d.scopeLabel ?: stringResource(R.string.enc2_all),
            pluralStringResource(R.plurals.enc2_files, d.files, d.files), humanBytes(d.size), "%.1f".format(Locale.getDefault(), d.hours)))
        s.error?.let { Note(it, MaterialTheme.colorScheme.error) }
        Section(stringResource(R.string.enc2_which)) {
            SwitchRow(stringResource(R.string.enc2_high), high) { high = it }
            SwitchRow(stringResource(R.string.enc2_skip_eff, codecName(best?.p?.codec ?: "av1")), skipEff,
                sub = stringResource(R.string.enc2_skip_eff_sub)) { skipEff = it }
            SwitchRow(stringResource(R.string.enc2_skip_seed), skipSeed) { skipSeed = it }
            if (c.scope == null) FoldersPicker(c.api, folders, names) { f, nm -> folders = f; names = nm }
        }
        Section(stringResource(R.string.enc2_size)) {
            Chips(heights.map { it to if (it == 0) stringResource(R.string.enc2_keep) else heightName(it) }, hEff) { height = it }
            Note(stringResource(when (hEff) {
                2160 -> R.string.enc2_size_2160; 1080 -> R.string.enc2_size_1080; 720 -> R.string.enc2_size_720
                480 -> R.string.enc2_size_480; 360 -> R.string.enc2_size_360; 240 -> R.string.enc2_size_240
                144 -> R.string.enc2_size_144; else -> R.string.enc2_size_0
            }))
        }
        Section(stringResource(R.string.enc2_sound)) {
            val af = jobs.info?.jobs?.get("audio_fix")?.count ?: 0
            SwitchRow(stringResource(R.string.enc2_audio_fix), audioFix,
                sub = if (af > 0) pluralStringResource(R.plurals.enc2_audio_fix_n, af, af) else stringResource(R.string.enc2_audio_fix_sub)) { audioFix = it }
            SwitchRow(stringResource(R.string.enc2_loud), loud, sub = stringResource(R.string.enc2_loud_sub)) { loud = it }
        }
        Section(stringResource(R.string.enc2_how)) {
            when {
                d == null -> if (s.error == null) Note(stringResource(R.string.enc2_loading))
                none || best == null -> Note(stringResource(R.string.enc2_nothing))
                else -> {
                    Note(stringResource(R.string.enc2_how_hint))
                    TradeSlider(s, "time", R.string.enc2_s_time, fmtH(r, s.t2h(s.time)), s.time, 0.0..100.0,
                        R.string.enc2_fast to R.string.enc2_slow, if (s.res == "time") R.string.enc2_from_qs else R.string.enc2_at_most_t)
                    TradeSlider(s, "q", R.string.enc2_s_q, "VMAF %.0f".format(Locale.US, s.q), s.q, Q0..Q1,
                        R.string.enc2_qlo to R.string.enc2_qhi, words(s.q))
                    TradeSlider(s, "size", R.string.enc2_s_size, humanBytes(s.s2g(s.size).toLong()), s.size, 0.0..100.0,
                        R.string.enc2_small to R.string.enc2_as_now, if (s.res == "size") R.string.enc2_from_tq else R.string.enc2_at_most_s)
                    ResultCard(s, best, d, r, hEff, audioFix, loud)
                    TradePlot(s, best)
                    Note(stringResource(R.string.enc2_plot_hint))
                    LinkRow(stringResource(R.string.enc2_encoder) + " " + (if (s.manual != null) stringResource(R.string.enc2_by_hand) + " " else "") +
                        best.p.label + " " + best.p.speedName, stringResource(R.string.enc2_encoder_sub)) { page = "adv" }
                    val pr = d.profile
                    LinkRow(stringResource(R.string.enc2_profile_row) + " " + (if (pr.optBoolean("complete")) stringResource(R.string.enc2_profile_done)
                        else stringResource(R.string.enc2_profile_n, pr.optInt("done_points"), pr.optInt("total_points"))),
                        stringResource(R.string.enc2_profile_sub)) { page = "hw" }
                }
            }
        }
        Section(stringResource(R.string.job_encode_when)) {
            Chips(listOf("any" to stringResource(R.string.job_encode_when_any), "night" to stringResource(R.string.job_encode_when_night),
                "day" to stringResource(R.string.job_encode_when_day), "custom" to stringResource(R.string.job_encode_when_custom)), hoursMode) { hoursMode = it }
            if (hoursMode == "custom") Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                HourStepper(stringResource(R.string.job_encode_from), from) { from = it }
                Spacer(Modifier.width(12.dp))
                HourStepper(stringResource(R.string.job_encode_to), to) { to = it }
            }
            if (best != null) Note(if (winH == 24) stringResource(R.string.enc2_done_in, fmtH(r, best.t))
                else stringResource(R.string.enc2_win_cal, fmtH(r, best.t), fmtH(r, best.t * 24 / winH)))
        }
        if (d != null && best != null && !none) Summary {
            val n = best.p.curve.firstOrNull { it.vmaf == best.v.roundToInt() }?.files ?: best.p.files ?: d.files
            Text(stringResource(R.string.enc2_summary, pluralStringResource(R.plurals.enc2_files, n, n),
                humanBytes(maxOf(0L, d.size - best.g.toLong())), fmtH(r, best.t)) +
                (if (winH < 24) stringResource(R.string.enc2_summary_cal, fmtH(r, best.t * 24 / winH)) else ""),
                style = MaterialTheme.typography.bodyMedium)
        }
    }
}

@Composable
private fun words(v: Double) = stringResource(when {
    v >= 95.5 -> R.string.enc2_w5; v >= 92.5 -> R.string.enc2_w4; v >= 89 -> R.string.enc2_w3; v >= 86 -> R.string.enc2_w2; else -> R.string.enc2_w1
})

@Composable
private fun TradeSlider(s: EncState, k: String, title: Int, value: String, x: Double, range: ClosedFloatingPointRange<Double>,
                        ends: Pair<Int, Int>, under: Int, ) = TradeSlider(s, k, title, value, x, range, ends, stringResource(under))

@Composable
private fun TradeSlider(s: EncState, k: String, title: Int, value: String, x: Double, range: ClosedFloatingPointRange<Double>,
                        ends: Pair<Int, Int>, under: String) {
    val isRes = k == s.res
    val locked = k == s.lock
    val manual = s.manual != null
    Column(Modifier.fillMaxWidth().padding(top = 4.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(title), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
            Text(value, style = MaterialTheme.typography.bodyMedium,
                color = if (isRes) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.onSurface)
            TipIconButton(stringResource(R.string.enc2_lock_tip), { s.lockOn(k) }, enabled = !manual) {
                Icon(if (locked) Icons.Filled.Lock else Icons.Filled.LockOpen, stringResource(R.string.enc2_lock_tip),
                    tint = if (locked) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        // a locked line stays put: unlock it (lock another) to move it
        Slider(x.toFloat(), { s.move(k, it.toDouble()) }, enabled = !manual && !locked,
            valueRange = range.start.toFloat()..range.endInclusive.toFloat())
        Row {
            Note(stringResource(ends.first))
            Spacer(Modifier.weight(1f))
            Note(stringResource(ends.second))
        }
        Note(under, if (isRes) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun settingText(p: EncPoint, q: Int, height: Int, audioFix: Boolean, loud: Boolean): String = listOfNotNull(
    p.speedName, "${p.qName} $q", codecName(p.codec) + ", MKV",
    if (height > 0) stringResource(R.string.enc2_at_most, heightName(height)) else null,
    stringResource(if (loud) R.string.enc2_set_loud else if (audioFix) R.string.enc2_set_fix else R.string.enc2_set_keep),
    stringResource(R.string.enc2_set_subs)).joinToString(" · ")

@Composable
private fun statusText(p: EncPoint) = when (p.status) {
    "measured" -> stringResource(R.string.enc2_measured); "calibrated" -> stringResource(R.string.enc2_calibrated)
    "borrowed" -> stringResource(R.string.enc2_borrowed); "research" -> stringResource(R.string.enc2_research); else -> ""
}

@Composable
private fun ResultCard(s: EncState, b: EncBest, d: Tradeoff, r: Resources, height: Int, audioFix: Boolean, loud: Boolean) {
    val p = b.p
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer,
        contentColor = MaterialTheme.colorScheme.onSecondaryContainer)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(p.label + " (" + stringResource(if (p.hw) R.string.enc2_gpu else R.string.enc2_cpu) + ")",
                style = MaterialTheme.typography.titleSmall)
            Text(settingText(p, b.q, height, audioFix, loud), style = MaterialTheme.typography.bodySmall)
            Row(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                Num(stringResource(R.string.enc2_num_t), fmtH(r, b.t))
                Num(stringResource(R.string.enc2_num_s), humanBytes(b.g.toLong()) + " / " + humanBytes(maxOf(0L, d.size - b.g.toLong())))
                Num(stringResource(R.string.enc2_num_q), "%.1f".format(Locale.getDefault(), b.v))
            }
            if (s.manual != null) {
                Text(stringResource(R.string.enc2_manual), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.tertiary)
                OutlinedButton({ s.unpick() }) { Text(stringResource(R.string.enc2_back_to_sliders)) }
            } else if (b.over != null) Text(stringResource(if (b.over == "time") R.string.enc2_over_time else R.string.enc2_over_size),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.tertiary)
            Text(statusText(p), style = MaterialTheme.typography.bodySmall, color = if (p.status == "measured") MEASURED else Color.Unspecified)
            Text(stringResource(when (p.codec) { "av1" -> R.string.enc2_play_av1; "hevc" -> R.string.enc2_play_hevc; else -> R.string.enc2_play_h264 }),
                style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.Num(label: String, value: String) {
    Column(Modifier.weight(1f)) {
        Text(label, style = MaterialTheme.typography.labelSmall)
        Text(value, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** Every point at the chosen quality on time × size (log scales), the best front as a line, the choice ringed. */
@Composable
private fun TradePlot(s: EncState, b: EncBest) {
    val r = s.range()
    val line = MaterialTheme.colorScheme.outlineVariant
    val accent = MaterialTheme.colorScheme.primary
    val muted = MaterialTheme.colorScheme.onSurfaceVariant
    val ring = MaterialTheme.colorScheme.tertiary
    val pts = s.data?.points.orEmpty().map { Triple(it.hours, it.sizeAt(b.v), it) }.sortedBy { it.first }
    val front = mutableListOf<Triple<Double, Double, EncPoint>>()
    var m = Double.MAX_VALUE
    pts.forEach { if (it.second < m) { front.add(it); m = it.second } }
    val res = LocalContext.current.resources
    Column {
        Canvas(Modifier.fillMaxWidth().height(120.dp)) {
            val left = 8f
            val bottom = size.height - 4f
            fun x(t: Double) = left + (size.width - left - 8f) * (ln(t / r.t0) / ln(r.t1 / r.t0)).coerceIn(0.0, 1.0).toFloat()
            fun y(g: Double) = bottom - (bottom - 6f) * (ln(g / r.g0) / ln(r.g1 / r.g0)).coerceIn(0.0, 1.0).toFloat()
            drawLine(line, Offset(left, bottom), Offset(size.width, bottom), 2f)
            drawLine(line, Offset(left, 0f), Offset(left, bottom), 2f)
            if (front.size > 1) drawPath(Path().apply {
                front.forEachIndexed { i, z -> if (i == 0) moveTo(x(z.first), y(z.second)) else lineTo(x(z.first), y(z.second)) }
            }, accent, style = Stroke(3f))
            pts.forEach { z -> drawCircle(if (z.third.status == "measured") MEASURED else muted, 9f, Offset(x(z.first), y(z.second))) }
            drawCircle(ring, 20f, Offset(x(b.t), y(b.g)), style = Stroke(5f))
        }
        Row {
            Note(fmtH(res, r.t0))
            Spacer(Modifier.weight(1f))
            Note(stringResource(R.string.enc2_axis_t))
            Spacer(Modifier.weight(1f))
            Note(fmtH(res, r.t1))
        }
    }
}

@Composable
private fun LinkRow(title: String, sub: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
            Note(sub)
        }
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
    }
}

@Composable
private fun SubPage(title: String, onBack: () -> Unit, bottom: (@Composable () -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize()) {
        ScreenHeader(title, onBack)
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp), content = content)
        if (bottom != null) Surface(tonalElevation = 3.dp) { bottom() }
    }
}

// ---------------------------------------------------------------- the encoder by hand

@Composable
private fun EncodeByHand(s: EncState, r: Resources, onBack: () -> Unit) {
    val d = s.data
    val b = s.best
    if (d == null || b == null) { LaunchedEffect(Unit) { onBack() }; return }
    val v = b.v
    var pick by remember { mutableStateOf(b.p to b.q) }
    val (p, q) = pick
    val fam = d.points.filter { it.family == p.family }
    val (qa, qb) = when { p.family == "svt" -> 18 to 55; p.qflag == "cq" -> 15 to 45; else -> 14 to 40 }
    val vv = p.vForQ(q)
    SubPage(stringResource(R.string.enc2_adv_title), onBack, bottom = {
        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onBack, Modifier.weight(1f)) { Text(stringResource(R.string.media_cancel)) }
            Button({ s.pick(p, q); onBack() }, Modifier.weight(1f)) { Text(stringResource(R.string.enc2_use)) }
        }
    }) {
        Note(stringResource(R.string.enc2_adv_help))
        Note(stringResource(R.string.enc2_adv_at, "%.0f".format(Locale.US, v), "%.1f".format(Locale.getDefault(), d.hours)))
        Column {
            d.points.map { Triple(it, it.sizeAt(v), it.hours) }.sortedBy { it.second }.forEach { (x, g, t) ->
                val sel = x.id == p.id
                Row(Modifier.fillMaxWidth().clickable { pick = x to x.qAt(v) }
                    .padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(x.label + " " + x.speedName, style = MaterialTheme.typography.bodyMedium,
                            fontWeight = if (sel) FontWeight.Bold else FontWeight.Normal,
                            color = if (sel) MaterialTheme.colorScheme.primary else Color.Unspecified)
                        Note(stringResource(if (x.status == "measured") R.string.enc2_tag_m else R.string.enc2_tag_e),
                            if (x.status == "measured") MEASURED else MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Text(humanBytes(g.toLong()), Modifier.width(76.dp), style = MaterialTheme.typography.bodyMedium)
                    Text(fmtH(r, t), Modifier.width(64.dp), style = MaterialTheme.typography.bodyMedium)
                }
                HorizontalDivider()
            }
        }
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(p.label + " (" + stringResource(if (p.hw) R.string.enc2_gpu else R.string.enc2_cpu) + ")", style = MaterialTheme.typography.titleSmall)
                Note(stringResource(R.string.enc2_speed))
                if (fam.size > 1) Slider(fam.indexOf(p).toFloat(), { i -> pick = fam[i.roundToInt().coerceIn(0, fam.size - 1)] to q },
                    valueRange = 0f..(fam.size - 1).toFloat(), steps = maxOf(0, fam.size - 2))
                Row { Note(stringResource(R.string.enc2_slow_small)); Spacer(Modifier.weight(1f)); Note(stringResource(R.string.enc2_fast)) }
                Text(p.speedName, style = MaterialTheme.typography.bodySmall)
                Note(stringResource(R.string.enc2_qual))
                Slider(q.coerceIn(qa, qb).toFloat(), { x -> pick = p to x.roundToInt() }, valueRange = qa.toFloat()..qb.toFloat(),
                    steps = maxOf(0, qb - qa - 1))
                Row { Note(stringResource(R.string.enc2_better)); Spacer(Modifier.weight(1f)); Note(stringResource(R.string.enc2_less_space)) }
                Text("${p.qName} $q", style = MaterialTheme.typography.bodySmall)
                Row(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                    Num(stringResource(R.string.enc2_num_t), fmtH(r, p.hours))
                    Num(stringResource(R.string.enc2_num_s1), humanBytes(p.sizeAt(vv).toLong()))
                    Num("VMAF", "%.1f".format(Locale.getDefault(), vv))
                }
            }
        }
    }
}

// ---------------------------------------------------------------- this server's measurements

@Composable
private fun EncodeMeasurements(api: Api, r: Resources, onBack: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var prof by remember { mutableStateOf<JSONObject?>(null) }
    var err by remember { mutableStateOf<String?>(null) }
    var askReset by remember { mutableStateOf(false) }
    // agent 1.41+: a static ffmpeg with SVT-AV1 and libvmaf installed for the agent (GET/POST /api/encode/codecs)
    var codecs by remember { mutableStateOf<JSONObject?>(null) }
    var askRemove by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        while (true) {
            try { prof = withContext(Dispatchers.IO) { api.encodeProfile() }; err = null }
            catch (e: ApiException) { err = e.message ?: ctx.getString(R.string.media_error) }
            if (api.srv.hasEncodeCodecs) codecs = withContext(Dispatchers.IO) {
                runCatching { JSONObject(api.request("GET", "/api/encode/codecs", timeout = 30000)) }.getOrNull()
            } ?: codecs
            delay(if ((codecs?.optJSONObject("job")?.optString("state") ?: "") in CODECS_RUNNING) 2000 else 5000)
        }
    }
    fun act(a: String) = scope.launch {
        try { prof = withContext(Dispatchers.IO) { api.encodeProfile(a) } } catch (e: ApiException) { err = e.message }
    }
    fun codecsAct(a: String) = scope.launch {
        try {
            codecs = withContext(Dispatchers.IO) {
                JSONObject(api.request("POST", "/api/encode/codecs", JSONObject().put("action", a), 30000))
            }
            if (a == "remove") prof = withContext(Dispatchers.IO) { api.encodeProfile() }
        } catch (e: ApiException) { err = e.message }
    }
    SubPage(stringResource(R.string.enc2_hw_title, api.srv.name.ifEmpty { stringResource(R.string.enc2_this_server) }), onBack) {
        err?.let { Note(it, MaterialTheme.colorScheme.error) }
        val s = prof ?: run { Note(stringResource(R.string.media_loading)); return@SubPage }
        val hw = s.optJSONObject("hardware") ?: JSONObject()
        Section(stringResource(R.string.enc2_hw)) {
            Note(stringResource(R.string.enc2_cpu_line, hw.optStr("cpu") ?: "?", hw.optStr("threads") ?: "?", hw.optStr("max_cpus") ?: "?") +
                (hw.intOrNull("clock_cap_mhz")?.let { stringResource(R.string.enc2_clock, it) } ?: ""))
            Note(stringResource(R.string.enc2_gpu_line, hw.optStr("gpu") ?: stringResource(R.string.enc2_none)))
            Note("ffmpeg " + (hw.optStr("ffmpeg") ?: "?") + " · libvmaf " + stringResource(if (hw.optBoolean("vmaf")) R.string.enc2_yes else R.string.enc2_no))
        }
        Section(stringResource(R.string.enc2_prof_title)) {
            val done = s.optInt("done_points")
            val total = s.optInt("total_points")
            LinearProgressIndicator({ if (total > 0) done.toFloat() / total else 0f }, Modifier.fillMaxWidth().padding(vertical = 4.dp))
            val state = s.optString("state")
            val stateText = stringResource(when (state) {
                "running" -> R.string.enc2_state_running; "paused" -> R.string.enc2_state_paused; "done" -> R.string.enc2_state_done
                "waiting" -> R.string.enc2_state_waiting; else -> R.string.enc2_state_idle
            })
            val cur = s.optJSONObject("current")?.let {
                stringResource(R.string.enc2_now, it.optString("point"), it.optInt("sample"), it.optInt("samples"))
            }
            Note(stringResource(R.string.enc2_profile_n, done, total) + " · " + stateText + (cur?.let { " · $it" } ?: ""))
            when (s.optString("stale")) {
                "hardware" -> Note(stringResource(R.string.enc2_stale_hardware), MaterialTheme.colorScheme.tertiary)
                "clock" -> Note(stringResource(R.string.enc2_stale_clock), MaterialTheme.colorScheme.tertiary)
            }
            s.optStr("error")?.let { Note(it, MaterialTheme.colorScheme.error) }
            Note(stringResource(R.string.enc2_prof_help))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (state == "paused") OutlinedButton({ act("start") }) { Text(stringResource(R.string.enc2_prof_start)) }
                else OutlinedButton({ act("pause") }) { Text(stringResource(R.string.enc2_prof_pause)) }
                OutlinedButton({ askReset = true }) { Text(stringResource(R.string.enc2_prof_reset)) }
            }
        }
        Section(stringResource(R.string.enc2_encoders)) {
            val fa = s.optJSONArray("families")
            for (i in 0 until (fa?.length() ?: 0)) {
                val f = fa!!.getJSONObject(i)
                val st = f.optString("status")
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(f.optString("label") + " · " + stringResource(if (f.optBoolean("hw")) R.string.enc2_gpu else R.string.enc2_cpu),
                        Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                    Text(stringResource(when (st) {
                        "measured", "calibrated" -> R.string.enc2_fam_measured; "borrowed" -> R.string.enc2_fam_borrowed
                        "queued" -> R.string.enc2_fam_queued; else -> R.string.enc2_fam_research
                    }), style = MaterialTheme.typography.bodySmall,
                        color = if (st == "measured" || st == "calibrated") MEASURED else MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            val encs = hw.optJSONArray("encoders")?.let { a -> List(a.length()) { a.optString(it) } }.orEmpty()
            if (api.srv.hasEncodeCodecs) codecs?.let { CodecsBox(it, { a -> codecsAct(a) }, { askRemove = true }) }
            else if ("libsvtav1" !in encs || !hw.optBoolean("vmaf")) Note(stringResource(R.string.enc2_missing))
        }
    }
    if (askRemove) AlertDialog(onDismissRequest = { askRemove = false }, text = { Text(stringResource(R.string.enc3_codecs_remove_q)) },
        confirmButton = { TextButton({ askRemove = false; codecsAct("remove") }) { Text(stringResource(R.string.enc3_codecs_remove)) } },
        dismissButton = { TextButton({ askRemove = false }) { Text(stringResource(R.string.media_cancel)) } })
    if (askReset) AlertDialog(onDismissRequest = { askReset = false }, text = { Text(stringResource(R.string.enc2_prof_reset_q)) },
        confirmButton = { TextButton({ askReset = false; act("reset") }) { Text(stringResource(R.string.enc2_prof_reset)) } },
        dismissButton = { TextButton({ askReset = false }) { Text(stringResource(R.string.media_cancel)) } })
}

private val CODECS_RUNNING = setOf("resolving", "downloading", "verifying", "unpacking", "checking")

/** What this server's ffmpeg lacks and the install of a static build for the agent (agent 1.41+, `/api/encode/codecs`):
 *  progress and Cancel while it runs, the error with its details, Install / Resume / Try again, Remove. */
@Composable
private fun CodecsBox(c: JSONObject, act: (String) -> Unit, askRemove: () -> Unit) {
    val j = c.optJSONObject("job") ?: JSONObject()
    val state = j.optString("state")
    val src = c.optJSONObject("source")?.optStr("name") ?: ""
    val missing = c.optJSONArray("missing")?.let { a -> List(a.length()) { if (a.optString(it) == "libsvtav1") "SVT-AV1" else a.optString(it) } }.orEmpty()
    if (missing.isNotEmpty()) Note(stringResource(R.string.enc3_codecs_lacks, missing.joinToString(stringResource(R.string.enc3_codecs_and))))
    if (state in CODECS_RUNNING) {
        val total = j.optLong("total_bytes")
        LinearProgressIndicator({ j.optInt("progress") / 100f }, Modifier.fillMaxWidth().padding(vertical = 4.dp))
        Note((j.optStr("step") ?: "") + if (total > 0) " " + stringResource(R.string.enc3_codecs_of, humanBytes(j.optLong("done_bytes")), humanBytes(total)) else "")
        j.optStr("asset")?.let { Note(it) }
        OutlinedButton({ act("cancel") }) { Text(stringResource(R.string.enc3_codecs_cancel)) }
        return
    }
    when (state) {
        "error" -> {
            Note(j.optStr("error") ?: j.optStr("step") ?: "", MaterialTheme.colorScheme.error)
            j.optStr("detail")?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
        "done", "cancelled" -> j.optStr("step")?.let { Note(it) }
    }
    if (missing.isNotEmpty() && !c.optBoolean("supported")) c.optStr("reason")?.let { Note(it) }
    else if (missing.isNotEmpty() && c.optBoolean("can_install")) {
        Note(stringResource(R.string.enc3_codecs_offer, src))
        Button({ act("install") }) {
            Text(stringResource(when (state) {
                "cancelled" -> R.string.enc3_codecs_resume; "error" -> R.string.enc3_codecs_retry; else -> R.string.enc3_codecs_install
            }))
        }
    }
    val inst = c.optJSONObject("installed")
    if (inst?.optString("by") == "agent") {
        Note(stringResource(R.string.enc3_codecs_by_agent, inst.optStr("version") ?: "", src))
        if (c.optBoolean("can_remove")) OutlinedButton(askRemove) { Text(stringResource(R.string.enc3_codecs_remove)) }
    } else if (inst?.optString("by") == "hand" && missing.isNotEmpty()) Note(stringResource(R.string.enc3_codecs_by_hand, inst.optStr("dir") ?: ""))
}
