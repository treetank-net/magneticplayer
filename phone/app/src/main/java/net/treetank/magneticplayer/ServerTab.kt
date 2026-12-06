package net.treetank.magneticplayer

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** A notification's or another tab's wish for a segment of the Server tab ("downloads", "work", "disks"). */
const val EXTRA_SEGMENT = "server_segment"
/** The server a task notification belongs to: it becomes the active one. */
const val EXTRA_TASK_SRV = "task_srv"

/**
 * The Server tab (plan-navigation.md, the owner's 2026-12-06 decision, variant A): the Downloads tab with the server's
 * other work next to it, as segments like the Library's: Downloads · Background work (count) · Disks (disks, tidy-up,
 * encoding). The segment is kept across tabs and set by notifications, the header's activity pill and "Optimise".
 */
object ServerNav {
    val segment = mutableStateOf("downloads")
    /** Tasks of the active server (brief), read by the header's pill every 10 s; the segment's count uses it too. */
    val tasks = mutableStateOf<List<LibTask>>(emptyList())

    /** Opens a segment from inside another tab. */
    fun show(seg: String) { segment.value = seg; MainNav.tab.value = TAB_TORRENTS }
}

private fun LibTask.active() = state == "running" || state == "queued"

@Composable
fun ServerTab(api: Api, srv: Server, snack: SnackbarHostState, downloads: @Composable () -> Unit) {
    if (!srv.serverTab) return downloads()
    val ctx = LocalContext.current
    val cs = rememberCoroutineScope()
    var plan by rememberSaveable { mutableStateOf<String?>(null) }
    var jobScope by rememberSaveable { mutableStateOf<String?>(null) }
    var job by rememberSaveable { mutableStateOf<String?>(null) }
    // "Optimise" with a scope from a title page, a folder, a tag (JobsNav.openOptimise)
    val pendingJobs = JobsNav.pending.value
    LaunchedEffect(pendingJobs, api.srv.key) {
        if (pendingJobs != null && pendingJobs.first == api.srv.key) {
            JobsNav.pending.value = null
            jobScope = pendingJobs.second.encode(); job = null; plan = null; ServerNav.segment.value = "disks"
        }
    }
    val p = plan
    if (p != null) {
        BackHandler { plan = null }
        return PlanScreen(api, p, onBack = { plan = null }, onPlan = { plan = it }, onStarted = {
            plan = null; job = null; ServerNav.segment.value = "work"
            cs.launch { snack.showSnackbar(ctx.getString(R.string.lib_task_started)) }
        })
    }
    val hasDownloads = srv.hasTorrent || srv.hasCatalog
    val segs = buildList { if (hasDownloads) add("downloads"); add("work"); add("disks") }
    val seg = ServerNav.segment.value.takeIf { it in segs } ?: segs[0]
    val busy = ServerNav.tasks.value.count { it.active() }
    Column(Modifier.fillMaxSize()) {
        SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp)) {
            segs.forEachIndexed { i, s ->
                SegmentedButton(seg == s, { ServerNav.segment.value = s }, SegmentedButtonDefaults.itemShape(i, segs.size)) {
                    Text(when (s) {
                        "downloads" -> stringResource(R.string.srv_seg_downloads)
                        "work" -> if (busy > 0) stringResource(R.string.srv_seg_work_n, busy) else stringResource(R.string.srv_seg_work)
                        else -> stringResource(R.string.srv_seg_disks)
                    }, maxLines = 1)
                }
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when (seg) {
                "downloads" -> downloads()
                "work" -> if (api.srv.hasTaskQueue) BackgroundWork2(api, snack, null) else BackgroundWorkScreen(api, snack, null)
                else -> JobsArea(api, snack, jobScope, { jobScope = it }, job, { job = it }, bgWork = false,
                    onBgWork = { if (it) ServerNav.segment.value = "work" }, onBack = null) { plan = it }
            }
        }
    }
}

/**
 * The header's activity pill: what the active server is doing in the background ("Encode to AV1 51 %"), shown while a
 * task runs or waits; a tap opens the Server tab's Background work. Reads the brief task list every 10 s.
 */
@Composable
fun ActivityPill(api: Api, onOpen: () -> Unit) {
    LaunchedEffect(api.srv.key) {
        ServerNav.tasks.value = emptyList()
        while (true) {
            MainVisible.await()
            runCatching { withContext(Dispatchers.IO) { api.tasks(brief = true) } }.getOrNull()?.let { ServerNav.tasks.value = it }
            delay(10_000)
        }
    }
    val list = ServerNav.tasks.value
    val t = list.firstOrNull { it.state == "running" } ?: list.firstOrNull { it.state == "queued" } ?: return
    val more = list.count { it.active() } - 1
    val text = t.title + (if (t.state == "running" && !t.paused && t.phase !in WAIT_PHASES) " " + pctText(t.pct.toDouble()) + " %" else "") +
        (if (more > 0) " +$more" else "")
    TextButton(onOpen, Modifier.widthIn(max = 170.dp)) {
        Icon(if (t.paused || t.state == "queued") Icons.Filled.Pause else Icons.Filled.Sync,
            stringResource(R.string.srv_pill_cd), Modifier.size(16.dp))
        Spacer(Modifier.width(4.dp))
        Text(text, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}
