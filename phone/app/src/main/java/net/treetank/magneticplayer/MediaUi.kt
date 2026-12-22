package net.treetank.magneticplayer

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Cast
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.DownloadForOffline
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.OndemandVideo
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Smartphone
import androidx.compose.material.icons.filled.Subtitles
import androidx.compose.material.icons.filled.Tv
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHostState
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.AutoFixHigh
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedTextField
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.text.input.KeyboardType
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Buttons for a video: phone, screen (mpv on some server), and in the menu VLC, subtitles, download.
 * [big] (catalog title screen): a large "Play" on the phone, then screen, TV/Chromecast and download as icons, the rest in
 * the menu; the same actions. [imdb] lets the phone player offer "What next" after the film.
 */
@Composable
fun MediaActions(api: Api, ref: MediaRef, snack: SnackbarHostState, onPlayingOnPc: () -> Unit,
                 imdb: String? = null, big: Boolean = false, onPlay: (() -> Unit)? = null, playLabel: String? = null,
                 /** "Download missing subtitles" for this folder (a series) instead of the one file */
                 subsFolder: String? = null,
                 /** [big] on a title page opened from "On the phone" (D6): "On a screen…" opens one chooser for every screen */
                 oneChooser: Boolean = false) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var menu by remember { mutableStateOf(false) }
    var subsDialog by remember { mutableStateOf(false) }
    var subsGet by remember { mutableStateOf(false) }
    var chooser by remember { mutableStateOf(false) }
    var opening by remember { mutableStateOf<String?>(null) }
    val screens = remember { Servers.screens(ctx) }
    val subsAsk = remember { SubsAsk() }
    fun playOn(key: String?, cast: CastTarget? = null, tv: DlnaTarget? = null) = Screens.ui.launch {
        opening = ctx.getString(R.string.media_opening)
        try {
            if (cast != null) Screens.cast(ctx, ref, cast, null, subsAsk::ask) { opening = it }
            else if (tv != null) Screens.dlna(ctx, ref, tv, null, subsAsk::ask) { opening = it }
            else Screens.play(ctx, ref, key!!, null, subsAsk::ask) { opening = it }
            onPlayingOnPc()
            // G5: the Remote also when the screen that asked is gone by now (waking the server takes a while, and the
            // activity may have been recreated meanwhile: the callback above then switches a tab nobody sees)
            openRemoteTab(ctx)
        } catch (e: ApiException) {
            snack.showSnackbar(e.message ?: ctx.getString(R.string.media_error))
        } finally {
            opening = null
        }
    }
    // notification with download progress (Android 13+ asks for permission; downloading works without it anyway)
    val notifPermission = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.RequestPermission()) { }
    fun download() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && androidx.core.content.ContextCompat.checkSelfPermission(ctx,
                android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            notifPermission.launch(android.Manifest.permission.POST_NOTIFICATIONS)
        }
        DownloadService.start(ctx, ref)
        scope.launch { snack.showSnackbar(ctx.getString(R.string.media_downloading_snack)) }
    }
    fun onScreen() {
        // one screen and on the same server: immediately, as before; otherwise a screen picker
        if (screens.size == 1 && screens[0].key == ref.srv) playOn(screens[0].key) else chooser = true
    }
    @Composable
    fun moreMenu(withDownload: Boolean) = Box {
        TipIconButton(stringResource(R.string.media_cd_more), { menu = true }) { Icon(Icons.Filled.MoreVert, stringResource(R.string.media_cd_more)) }
        DropdownMenu(menu, { menu = false }) {
            DropdownMenuItem({ Text(stringResource(R.string.media_open_vlc)) }, {
                menu = false
                scope.launch {
                    val subs = withContext(Dispatchers.IO) { runCatching { api.subsList(ref) }.getOrDefault(emptyList()) }
                    openInVlc(ctx, api.mediaUrl(ref), ref.title, subs.firstOrNull()?.let { api.subUrl(ref, it.name) })
                }
            }, leadingIcon = { Icon(Icons.Filled.OndemandVideo, null) })
            DropdownMenuItem({ Text(stringResource(R.string.media_subs_menu)) }, { menu = false; subsDialog = true },
                leadingIcon = { Icon(Icons.Filled.Subtitles, null) })
            if (ref is MediaRef.InLibrary && api.srv.hasSubsGetTask && !api.srv.isGuest) DropdownMenuItem(
                { Text(stringResource(if (subsFolder != null) R.string.subs_get_series else R.string.subs_get_title)) },
                { menu = false; subsGet = true }, leadingIcon = { Icon(Icons.Filled.Subtitles, null) })
            if (withDownload) DropdownMenuItem({ Text(stringResource(R.string.media_download_to_phone)) }, {
                menu = false; download()
            }, leadingIcon = { Icon(Icons.Filled.DownloadForOffline, null) })
            // "Optimise…" (E2 with this one file as the scope, plan stage 3); a title page has its own Optimise button
            if (ref is MediaRef.InLibrary && !big && canOptimise(ctx, api.srv.key)) DropdownMenuItem({ Text(stringResource(R.string.s35_optimise_file)) }, {
                menu = false
                JobsNav.openOptimise(api.srv.key, Scopes.files(listOf(ref.root to ref.path), ref.path.substringAfterLast('/')))
            }, leadingIcon = { Icon(Icons.Filled.AutoFixHigh, null) })
        }
    }
    if (big) Column { Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
        androidx.compose.material3.Button({ onPlay?.invoke() ?: ctx.startActivity(PlayerActivity.intent(ctx, ref, imdb)) },
            Modifier.weight(1f).height(48.dp), contentPadding = PaddingValues(horizontal = 12.dp)) {
            Icon(Icons.Filled.PlayArrow, null); Spacer(Modifier.width(4.dp))
            // "Resume from 1:23:45" next to four icon buttons: two smaller lines instead of "Res…"
            val label = playLabel ?: stringResource(R.string.cat_play)
            Text(label, maxLines = 2, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                style = if (label.length > 8) MaterialTheme.typography.labelMedium else LocalTextStyle.current)
        }
        if (oneChooser) {
            androidx.compose.material3.OutlinedButton({ chooser = true }, Modifier.height(48.dp)) {
                Icon(Icons.Filled.Cast, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text(stringResource(R.string.st4_on_screen))
            }
            moreMenu(withDownload = true)
        } else {
            if (screens.isNotEmpty()) Tip(stringResource(R.string.cat_cd_on_computer)) {
                androidx.compose.material3.FilledTonalIconButton(::onScreen, Modifier.size(48.dp)) {
                    Icon(Icons.Filled.Computer, stringResource(R.string.cat_cd_on_computer))
                }
            }
            Tip(stringResource(R.string.media_cd_cast)) {
                androidx.compose.material3.FilledTonalIconButton({ chooser = true }, Modifier.size(48.dp)) {
                    Icon(Icons.Filled.Cast, stringResource(R.string.media_cd_cast))
                }
            }
            Tip(stringResource(R.string.media_download_to_phone)) {
                androidx.compose.material3.FilledTonalIconButton(::download, Modifier.size(48.dp)) {
                    Icon(Icons.Filled.DownloadForOffline, stringResource(R.string.media_download_to_phone))
                }
            }
            moreMenu(withDownload = false)
        }
    }
        SubsJobLine(api, ref, subsDialog)  // a subtitle download going on without its window
    } else Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        FilledTonalButton({ ctx.startActivity(PlayerActivity.intent(ctx, ref, imdb)) }) {
            Icon(Icons.Filled.Smartphone, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text(stringResource(R.string.media_phone_button))
        }
        if (screens.isNotEmpty()) FilledTonalButton(::onScreen) {
            Icon(Icons.Filled.Tv, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp))
            Text(if (screens.size == 1) screens[0].name.take(14) else stringResource(R.string.media_on_screen_ellipsis))
        }
        // Chromecasts (and the other screens) in a single picker
        TipIconButton(stringResource(R.string.media_cd_cast), { chooser = true }) { Icon(Icons.Filled.Cast, stringResource(R.string.media_cd_cast)) }
        moreMenu(withDownload = true)
    }
    if (subsDialog) SubtitlesSheet(api, ref, onDismiss = { subsDialog = false })
    if (subsGet && ref is MediaRef.InLibrary) SubsGetDialog(api, onDismiss = { subsGet = false }) { langs ->
        subsGet = false
        scope.launch {
            snack.showSnackbar(ctx.getString(R.string.subs_get_looking))
            snack.showSnackbar(startSubsGet(ctx, api, ref.root, subsFolder ?: ref.path, langs))
        }
    }
    if (chooser) ScreenChooser(ref, onPhone = null, onPick = { chooser = false; playOn(it) },
        onCast = { chooser = false; playOn(null, it) }, onDlna = { chooser = false; playOn(null, tv = it) }) { chooser = false }
    opening?.let { msg ->
        AlertDialog(onDismissRequest = {}, confirmButton = {}, text = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.size(24.dp)); Spacer(Modifier.width(16.dp)); Text(msg)
            }
        })
    }
    SubsAskDialog(subsAsk)

}

/** Brings the app's main screen forward on the Remote tab (onNewIntent switches the tab; singleTop keeps the same
 * activity). Started from the app itself, so Android ignores it when the app is no longer in front. */
fun openRemoteTab(ctx: android.content.Context) {
    runCatching {
        ctx.startActivity(android.content.Intent(ctx, MainActivity::class.java).putExtra("tab", TAB_REMOTE)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP or android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP or
                (if (ctx is android.app.Activity) 0 else android.content.Intent.FLAG_ACTIVITY_NEW_TASK)))
    }
}
