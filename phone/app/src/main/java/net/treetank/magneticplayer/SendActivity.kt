package net.treetank.magneticplayer

import android.Manifest
import android.content.ClipboardManager
import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.UploadFile
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * "Send to a server?": video files picked in the app or shared from another app (a file manager, the gallery), and a link
 * the server is to download itself. The files go through the same job as the browser's downloads ([UploadWorker]).
 */
class SendActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val link = intent.getStringExtra(EXTRA_LINK)
        val server = intent.getStringExtra(EXTRA_SERVER)
        val uris = when (intent.action) {
            Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
            Intent.ACTION_SEND_MULTIPLE -> IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
            else -> emptyList()
        }
        setContent {
            AppTheme {
                if (link != null) LinkDialog(link, server) { finish() } else SendDialog(uris.distinct(), server) { finish() }
            }
        }
    }

    companion object {
        private const val EXTRA_LINK = "send_link"
        private const val EXTRA_SERVER = "send_server"

        fun forFiles(ctx: Context, uris: List<Uri>, server: String?) = Intent(ctx, SendActivity::class.java)
            .setAction(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(uris))
            .putExtra(EXTRA_SERVER, server)

        fun forLink(ctx: Context, link: String, server: String?) = Intent(ctx, SendActivity::class.java)
            .putExtra(EXTRA_LINK, link).putExtra(EXTRA_SERVER, server)

        /** The first http(s) address in a shared or copied text. */
        fun linkIn(text: String?): String? = text?.let { Regex("""https?://\S+""", RegexOption.IGNORE_CASE).find(it)?.value }
    }
}

/** "File or link" over "Paste magnet" in Downloads: a file from this phone, or an address the server downloads. */
@Composable
fun AddFileOrLinkButton(srv: Server) {
    val ctx = LocalContext.current
    var menu by remember { mutableStateOf(false) }
    val pick = rememberLauncherForActivityResult(PickVideos()) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        // lasting access: the job may wait for the home Wi-Fi for days and outlive the app's process
        uris.forEach { runCatching { ctx.contentResolver.takePersistableUriPermission(it, Intent.FLAG_GRANT_READ_URI_PERMISSION) } }
        ctx.startActivity(SendActivity.forFiles(ctx, uris, srv.key))
    }
    Column(horizontalAlignment = Alignment.End) {
        ExtendedFloatingActionButton(onClick = { menu = true }, icon = { Icon(Icons.Filled.Add, stringResource(R.string.send_add)) }, text = { Text(stringResource(R.string.send_add)) },
            containerColor = MaterialTheme.colorScheme.secondaryContainer)
        DropdownMenu(menu, { menu = false }) {
            if (srv.takesFiles) DropdownMenuItem({ MenuText(R.string.send_file, R.string.send_file_desc) },
                { menu = false; runCatching { pick.launch(Unit) } }, leadingIcon = { Icon(Icons.Filled.UploadFile, null) })
            if (srv.hasFetchLink) DropdownMenuItem({ MenuText(R.string.send_link, R.string.send_link_desc) }, {
                menu = false
                val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                val copied = SendActivity.linkIn(cm.primaryClip?.getItemAt(0)?.coerceToText(ctx)?.toString())
                ctx.startActivity(SendActivity.forLink(ctx, copied ?: "", srv.key))
            }, leadingIcon = { Icon(Icons.Filled.Link, null) })
        }
    }
}

@Composable
private fun MenuText(title: Int, desc: Int) {
    Column(Modifier.padding(vertical = 6.dp)) {
        Text(stringResource(title))
        Text(stringResource(desc), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** The system file picker for videos that really are on this phone (a cloud file has no size and can't be resumed). */
private class PickVideos : androidx.activity.result.contract.ActivityResultContract<Unit, List<Uri>>() {
    private val base = ActivityResultContracts.OpenMultipleDocuments()
    // some file providers don't know .mkv: octet-stream lets them through, the name decides later
    override fun createIntent(context: Context, input: Unit) = base.createIntent(context,
        arrayOf("video/*", "application/x-matroska", "application/octet-stream")).putExtra(Intent.EXTRA_LOCAL_ONLY, true)
    override fun parseResult(resultCode: Int, intent: Intent?) = base.parseResult(resultCode, intent)
}

/** What can be sent out of the picked or shared files; [short]: some stay readable only while the app runs. */
private class Picked(val videos: List<Uploads.PhoneVideo>, val skipped: List<String>, val short: Boolean)

private val VIDEO_EXT = setOf("mkv", "mp4", "avi", "m4v", "mov", "webm", "wmv", "mpg", "mpeg", "ts", "m2ts", "flv", "ogv")

private fun inspect(ctx: Context, uris: List<Uri>): Picked {
    val cr = ctx.contentResolver
    val videos = mutableListOf<Uploads.PhoneVideo>()
    val skipped = mutableListOf<String>()
    var short = false
    for (uri in uris) {
        var name = uri.lastPathSegment?.substringAfterLast('/') ?: "video"
        // only other apps' content: a file:// address or our own provider could point at this app's private files
        if (uri.scheme != ContentResolver.SCHEME_CONTENT || uri.authority.orEmpty().startsWith(ctx.packageName)) { skipped += name; continue }
        runCatching {
            cr.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
        }.getOrNull()?.takeIf { it.isNotBlank() }?.let { name = it }
        if (name.substringAfterLast('.', "").lowercase() !in VIDEO_EXT) {
            val mime = runCatching { cr.getType(uri) }.getOrNull()
            val ext = if (mime?.endsWith("matroska") == true) "mkv" else MimeTypeMap.getSingleton().getExtensionFromMimeType(mime)
            if (ext !in VIDEO_EXT) { skipped += name; continue }
            name = "$name.$ext"
        }
        val fd = runCatching { cr.openFileDescriptor(uri, "r") }.getOrNull()
        val size = fd?.statSize ?: -1
        if (fd == null || size <= 0) { fd?.close(); skipped += name; continue }
        val v = Uploads.PhoneVideo(Uploads.idFor(uri, name, size), name, size, 0, uri.toString())
        if (lasting(ctx, uri)) fd.close() else { short = true; Uploads.hold(v, fd) }
        videos += v
    }
    return Picked(videos, skipped, short)
}

/** Whether the file stays readable after this window closes: picked in the app, or a gallery video we may read anyway. */
private fun lasting(ctx: Context, uri: Uri): Boolean {
    val cr = ctx.contentResolver
    if (cr.persistedUriPermissions.any { it.isReadPermission && it.uri == uri }) return true
    if (runCatching { cr.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }.isSuccess) return true
    return uri.authority == MediaStore.AUTHORITY && Uploads.canReadVideos(ctx)
}

@Composable
private fun SendDialog(uris: List<Uri>, server: String?, onClose: () -> Unit) {
    val ctx = LocalContext.current
    val servers = remember { Servers.all(ctx).filter { it.takesFiles } }
    var chosen by rememberSaveable {
        mutableStateOf((servers.firstOrNull { it.key == server } ?: servers.firstOrNull { it.key == Uploads.target(ctx)?.key } ?: servers.firstOrNull())?.key)
    }
    var picked by remember { mutableStateOf<Picked?>(null) }
    LaunchedEffect(Unit) { picked = withContext(Dispatchers.IO) { inspect(ctx, uris) } }
    val p = picked
    fun send() {
        val srv = servers.firstOrNull { it.key == chosen } ?: return
        p?.videos?.forEach { Uploads.enqueue(ctx, it, delete = false, to = srv) }
        Toast.makeText(ctx, ctx.getString(R.string.send_started, srv.name), Toast.LENGTH_LONG).show()
        onClose()
    }
    // the progress notification needs a permission on Android 13+; sending goes on without it too
    val notif = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { send() }
    fun drop() {
        p?.videos?.let { Uploads.dismiss(ctx, it) }
        onClose()
    }
    val ready = p != null && p.videos.isNotEmpty() && chosen != null
    AlertDialog(
        onDismissRequest = { drop() },
        title = {
            val n = p?.videos?.size ?: 1
            Text(if (n > 1) stringResource(R.string.send_title_many, n) else stringResource(R.string.send_title_one))
        },
        text = {
            if (p == null) { CircularProgressIndicator(); return@AlertDialog }
            Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                p.videos.forEach { v ->
                    Row {
                        Text(v.name, Modifier.weight(1f), maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(humanBytes(v.size), Modifier.padding(start = 8.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                if (p.videos.isEmpty()) Text(stringResource(R.string.send_nothing))
                if (p.skipped.isNotEmpty()) Text(stringResource(R.string.send_skipped, p.skipped.joinToString(", ")),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                if (servers.isEmpty()) Text(stringResource(R.string.send_no_server), color = MaterialTheme.colorScheme.error)
                else if (p.videos.isNotEmpty()) {
                    ServerChoice(servers, chosen) { chosen = it }
                    Text(stringResource(if (p.short) R.string.send_note_short else R.string.send_note),
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        },
        confirmButton = {
            TextButton({
                if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) !=
                    PackageManager.PERMISSION_GRANTED) notif.launch(Manifest.permission.POST_NOTIFICATIONS) else send()
            }, enabled = ready) { Text(stringResource(R.string.send_go)) }
        },
        dismissButton = { TextButton({ drop() }) { Text(stringResource(R.string.media_cancel)) } },
    )
}

@Composable
private fun ServerChoice(servers: List<Server>, chosen: String?, onPick: (String) -> Unit) {
    if (servers.size == 1) { Text(stringResource(R.string.send_to, servers[0].name)); return }
    Column {
        servers.forEach { s ->
            Row(Modifier.fillMaxWidth().clickable { onPick(s.key) }, verticalAlignment = Alignment.CenterVertically) {
                RadioButton(chosen == s.key, { onPick(s.key) })
                Text(s.name)
            }
        }
    }
}

@Composable
private fun LinkDialog(link: String, server: String?, onClose: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val servers = remember { Servers.all(ctx).filter { it.hasFetchLink } }
    var chosen by rememberSaveable { mutableStateOf((servers.firstOrNull { it.key == server } ?: servers.firstOrNull())?.key) }
    var text by rememberSaveable { mutableStateOf(link) }
    var error by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    fun go() {
        val srv = servers.firstOrNull { it.key == chosen } ?: return
        val url = SendActivity.linkIn(text) ?: run { error = ctx.getString(R.string.send_link_bad); return }
        busy = true; error = null
        scope.launch {
            try {
                val api = Api(Settings(ctx), srv)
                api.ensureAwake { status = it }
                withContext(Dispatchers.IO) { api.fetchLink(url) }
                Toast.makeText(ctx, ctx.getString(R.string.send_link_started, srv.name), Toast.LENGTH_LONG).show()
                onClose()
            } catch (e: ApiException) {
                error = e.message ?: ctx.getString(R.string.media_error)
            }
            busy = false; status = null
        }
    }
    AlertDialog(
        onDismissRequest = { if (!busy) onClose() },
        title = { Text(stringResource(R.string.send_link)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (servers.isEmpty()) { Text(stringResource(R.string.send_link_no_server)); return@Column }
                OutlinedTextField(text, { text = it; error = null }, Modifier.fillMaxWidth(), enabled = !busy, maxLines = 4,
                    label = { Text(stringResource(R.string.send_link_field)) }, placeholder = { Text("https://…/film.mkv") }, isError = error != null)
                (error ?: status)?.let {
                    Text(it, color = if (error != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
                }
                ServerChoice(servers, chosen) { chosen = it }
                Text(stringResource(R.string.send_link_note), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        },
        confirmButton = { TextButton({ go() }, enabled = !busy && text.isNotBlank() && chosen != null) { Text(stringResource(R.string.send_link_go)) } },
        dismissButton = { TextButton(onClose) { Text(stringResource(R.string.media_cancel)) } },
    )
}
