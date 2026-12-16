package net.treetank.magneticplayer

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** One file of a task as the details screen shows it; `index` = its place in the task's `items` (for skip/retry). */
private class TdItem(val index: Int, val o: JSONObject) {
    val state: String = o.optString("state").ifEmpty { "pending" }
    val name: String = o.optString("name").ifEmpty { o.optString("path").substringAfterLast('/') }
}

private val TD_GREEN = Color(0xFF43A047)
private val TD_WARN = Color(0xFFE0A33A)

/** A task's files (prototype `docs/ux-task-details.html`, D2-D4): the whole task's progress, three numbers and how the
 *  estimate holds on the done files, filters with counts, a search, the files grouped now / failed and skipped / done
 *  (newest first) / queued; a file's menu skips a waiting file or tries a failed one again (agent 1.42+). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun TaskDetails(api: Api, id: String, snack: SnackbarHostState, onBack: () -> Unit) {
    val ctx = LocalContext.current
    val cs = rememberCoroutineScope()
    BackHandler(onBack = onBack)
    var t by remember(id) { mutableStateOf<JSONObject?>(null) }
    var err by remember(id) { mutableStateOf<String?>(null) }
    var filter by remember(id) { mutableStateOf("all") }
    var query by remember(id) { mutableStateOf("") }
    suspend fun refresh() {
        try { t = withContext(Dispatchers.IO) { JSONObject(api.request("GET", "/api/tasks/$id", timeout = 30000)) }; err = null }
        catch (e: ApiException) { err = e.message ?: ctx.getString(R.string.media_error) }
    }
    LaunchedEffect(id) {
        while (true) {
            MainVisible.await()
            refresh()
            delay(if (t?.optString("state") in setOf("running", "queued")) 5000 else 30000)
        }
    }
    fun post(path: String, body: JSONObject, done: Int) = cs.launch {
        try {
            withContext(Dispatchers.IO) { api.request("POST", path, body, 20000) }
            refresh()
            snack.showSnackbar(ctx.getString(done))
        } catch (e: ApiException) {
            snack.showSnackbar(e.message ?: ctx.getString(R.string.media_error))
        }
    }
    val task = t
    val state = task?.optString("state") ?: ""
    val live = state == "running" || state == "queued"
    val title = task?.optString("title") ?: ""
    Column(Modifier.fillMaxSize()) {
        ScreenHeader(if (live || task == null) title else stringResource(R.string.td_finished, title), onBack) { cs.launch { refresh() } }
        err?.let { Note(it, MaterialTheme.colorScheme.error) }
        if (task == null) return Hint(stringResource(R.string.media_loading))
        val arr = task.optJSONArray("items")
        val all = remember(task) { if (arr == null) emptyList() else List(arr.length()) { TdItem(it, arr.getJSONObject(it)) } }
        val counts = remember(all) { all.groupingBy { it.state }.eachCount() }
        val q = query.trim()
        val shown = remember(all, filter, q) {
            all.filter { (filter == "all" || it.state == filter) && (q.isEmpty() || it.name.contains(q, ignoreCase = true)) }
        }
        val groups = remember(shown) {
            listOf(
                R.string.td_g_now to shown.filter { it.state == "running" },
                R.string.td_g_problems to shown.filter { it.state == "error" || it.state == "skipped" },
                R.string.td_g_done to shown.filter { it.state == "done" }.asReversed(),
                R.string.td_g_queued to shown.filter { it.state == "pending" },
            ).filter { it.second.isNotEmpty() }
        }
        val canAct = api.srv.hasTaskItems
        LazyColumn(contentPadding = PaddingValues(12.dp, 8.dp, 12.dp, 24.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            item(key = "head") { TdHead(task, all, live) }
            item(key = "filters") {
                FlowRow(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("all" to R.string.td_f_all, "running" to R.string.td_f_now, "error" to R.string.td_f_failed,
                        "skipped" to R.string.td_f_skipped, "done" to R.string.td_f_done, "pending" to R.string.td_f_queued)
                        .forEach { (k, label) ->
                            val n = if (k == "all") all.size else counts[k] ?: 0
                            if (n > 0 || k == "all" || filter == k) FilterChip(filter == k, { filter = k }, { Text(stringResource(label, n)) })
                        }
                }
            }
            if (all.size > 8) item(key = "search") {
                OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth().padding(vertical = 4.dp), singleLine = true,
                    placeholder = { Text(stringResource(R.string.td_search)) })
            }
            if (shown.isEmpty()) item(key = "none") { Note(stringResource(R.string.td_none)) }
            groups.forEach { (heading, list) ->
                item(key = "h/$heading") { GroupHeading(stringResource(heading)) }
                items(list, key = { "i/" + it.index }) { i ->
                    TdRow(task, i,
                        onSkip = if (canAct && live && i.state == "pending") ({
                            post("/api/tasks/$id/item", JSONObject().put("index", i.index).put("action", "skip"), R.string.td_skipped)
                        }) else null,
                        onRetry = if (canAct && (i.state == "error" || i.state == "skipped")) ({
                            post("/api/tasks/$id/item", JSONObject().put("index", i.index).put("action", "retry"), R.string.td_retried)
                        }) else null)
                }
            }
            val failed = counts["error"] ?: 0
            if (!live && failed > 0) item(key = "retry") {
                OutlinedButton({ post("/api/tasks/$id/retry", JSONObject(), R.string.td_retried) }, Modifier.padding(top = 10.dp)) {
                    Text(stringResource(R.string.td_retry_all, failed))
                }
            }
        }
    }
}

@Composable
private fun TdHead(t: JSONObject, all: List<TdItem>, live: Boolean) {
    val small = MaterialTheme.typography.bodySmall
    val dim = MaterialTheme.colorScheme.onSurfaceVariant
    val done = all.count { it.state == "done" }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            val files = stringResource(R.string.j2_files_of, done, all.size)
            Text(if (live) stringResource(R.string.td_progress, t.optInt("pct")) + " · " + files else files, style = small, color = dim)
            if (live) LinearProgressIndicator({ (t.optInt("pct") / 100f).coerceIn(0f, 1f) }, Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val eta = t.optLong("eta").takeIf { live && it > 0 && !t.optBoolean("held") }
                TdStat(stringResource(R.string.td_s_done), "$done", Modifier.weight(1f))
                TdStat(stringResource(R.string.td_s_freed), humanBytes(t.optLong("saved")), Modifier.weight(1f))
                TdStat(stringResource(R.string.td_s_left), eta?.let { humanTime(it) } ?: "—", Modifier.weight(1f))
            }
            // how the estimate holds on the done files: says at once whether the time and space figures can be trusted
            val pairs = all.filter { it.state == "done" && it.o.optLong("new_size") > 0 && it.o.optLong("est") > 0 }
            if (pairs.isNotEmpty()) {
                val got = pairs.sumOf { it.o.optLong("new_size") }
                val est = pairs.sumOf { it.o.optLong("est") }
                val pct = Math.round((got - est) * 100.0 / est)
                Text(stringResource(R.string.td_estimate, humanBytes(got), humanBytes(est), (if (pct > 0) "+" else "") + "$pct %"),
                    style = small, color = dim)
            }
        }
    }
}

@Composable
private fun TdStat(label: String, value: String, modifier: Modifier) {
    Surface(modifier, color = MaterialTheme.colorScheme.surfaceVariant, shape = RoundedCornerShape(10.dp)) {
        Column(Modifier.padding(horizontal = 10.dp, vertical = 6.dp)) {
            Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(value, style = MaterialTheme.typography.titleSmall)
        }
    }
}

@Composable
private fun TdRow(t: JSONObject, i: TdItem, onSkip: (() -> Unit)?, onRetry: (() -> Unit)?) {
    var menu by remember(i.index) { mutableStateOf(false) }
    val small = MaterialTheme.typography.bodySmall
    val o = i.o
    val size = o.optLong("size")
    val (line, right, color) = when (i.state) {
        "done" -> {
            val n = o.optLong("new_size")
            if (n > 0 && size > 0) Triple("${humanBytes(size)} → ${humanBytes(n)}", "${Math.round((n - size) * 100.0 / size)} %", TD_GREEN)
            else Triple(o.optStr("note") ?: humanBytes(size), null, TD_GREEN)
        }
        "running" -> Triple(listOfNotNull(humanBytes(size), t.optStr("phase_label")).joinToString(" · "), null,
            MaterialTheme.colorScheme.onSurfaceVariant)
        "error" -> Triple(o.optStr("error") ?: "", null, MaterialTheme.colorScheme.error)
        "skipped" -> Triple(o.optStr("error") ?: "", null, TD_WARN)
        else -> Triple(o.optLong("est").takeIf { it > 0 }?.let { stringResource(R.string.td_queued_to, humanBytes(size), humanBytes(it)) }
            ?: humanBytes(size), null, MaterialTheme.colorScheme.onSurfaceVariant)
    }
    val acts = onSkip != null || onRetry != null
    Box {
        Column(Modifier.fillMaxWidth().then(if (acts) Modifier.clickable { menu = true } else Modifier).padding(vertical = 6.dp, horizontal = 4.dp)) {
            Text(i.name, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.MiddleEllipsis)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(line, Modifier.weight(1f), style = small, color = color, maxLines = 3, overflow = TextOverflow.Ellipsis)
                right?.let { Text(it, Modifier.padding(start = 8.dp), style = small, color = color) }
            }
            if (i.state == "running") LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 4.dp))
        }
        DropdownMenu(menu, { menu = false }) {
            onSkip?.let { DropdownMenuItem({ Text(stringResource(R.string.td_skip)) }, { menu = false; it() }) }
            onRetry?.let { DropdownMenuItem({ Text(stringResource(R.string.td_retry)) }, { menu = false; it() }) }
        }
        HorizontalDivider(Modifier.align(Alignment.BottomCenter), color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f))
    }
}

/** On a title's page (agent 1.42+): what happens to its files in the background, or that they wait in a task's queue. */
@Composable
internal fun TitleTasksLine(api: Api, root: Int, path: String) {
    var list by remember(root, path) { mutableStateOf<List<JSONObject>>(emptyList()) }
    LaunchedEffect(root, path) {
        while (true) {
            MainVisible.await()
            runCatching {
                withContext(Dispatchers.IO) {
                    org.json.JSONArray(api.request("GET", "/api/tasks/touching?root=$root&path=" + java.net.URLEncoder.encode(path, "UTF-8")))
                }
            }.getOrNull()?.let { a -> list = List(a.length()) { a.getJSONObject(it) } }
            delay(if (list.any { it.optString("item") == "running" }) 10000 else 60000)
        }
    }
    list.forEach { x ->
        val title = x.optString("title")
        val text = when {
            // the task's own percent would read as this file's (2 % of a 1659-file task), so only the step is named
            x.optString("item") == "running" -> listOfNotNull(stringResource(R.string.td_title_running, title), x.optStr("phase_label"))
                .joinToString(" · ")
            x.optBoolean("held") -> stringResource(R.string.td_title_held, title)
            else -> stringResource(R.string.td_title_queued, title)
        }
        Note(text, MaterialTheme.colorScheme.tertiary)
    }
}
