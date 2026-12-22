# Agent HTTP API

Address: `http://<computer>:8765`. Everything except `/api/ping` and `/api/pair` requires a device token in the
`Authorization: Bearer <token>` header or in the `?token=` parameter (the latter for players that can't set
headers). A device token comes from pairing (below); the old shared `token` from `config.json` still works as the
"legacy" device until someone disables it. Responses are JSON, and errors look like `{"error": "..."}` with a 4xx or
5xx status. Agent 1.18.8+: an unexpected error (a bug in the agent) is a 500 with `error` in plain words ("Something
went wrong on the computer…") and `detail` (the exception, for the "Details" fold); the traceback goes to the journal.
Subtitle jobs (`GET /api/subs/job`) carry the same `error` + `detail`.

**Message language.** User-facing text in responses (`error`, `reason` in `power.wake`, `problems` in the Chromecast
assessment, subtitle provider states, the Chromecast profile name) is in English or Polish depending on the
`Accept-Language` header: the highest-ranked language `pl*` → Polish, otherwise (also without the header) English.
The app sends the phone's language, the web page sends `navigator.language`, and the browser adds this header on
its own anyway. Background jobs (subtitle search, conversion) write in the language of the request that started
them. JSON keys and state values (`state`, `verdict` etc.) don't change. Agent logs stay in Polish.

`/media`, `/lib` and `/sub` accept `?ticket=` from `POST /api/media/ticket` instead of a token: a signature for one
file, valid for 12 h. This is how another server (a screen) gets a video without being paired with the file server.
A ticket doesn't work for the API.

Responses from `/media`, `/lib` and `/sub` carry `Access-Control-Allow-Origin: *` (plus `OPTIONS` for preflight),
because the Chromecast receiver reads the video and subtitles from a different origin. Without it, subtitles are
skipped.

`ref` means a file reference: `torrent_id` + `file_index`, `root` + `path` or `playing: true`
(see [architecture](architecture.md#file-reference-ref)). In GET it is passed as query parameters, in POST in the
JSON body.

## Web client

| method and path | description |
|---|---|
| `GET /` | the `web/index.html` page, without a token (the data goes through the API with a token anyway) |

## System

| method and path | description |
|---|---|
| `GET /api/ping` | `{"ok": true, "app": "magneticplayer", "version", "id"}`, without a token. `id` lets the app check that the same server is at the address before it sends the token. Agent 1.14.1+: `tasks`, when the latest library task finished (epoch s, 0 = none): the app reads `/api/tasks` for its "task finished" notifications only when this changes |
| `GET /api/info` | `id`, `name`, `api` (API level, currently 2), `hostname`, `version`, `backend`, `keep_awake` (reason sleep is blocked), `iface`, `ip`, `mac`, `wake_on`, `wireless`, `device` (who is asking), `features` and `power` (below) |
| `POST /api/wake/verified` | the app has woken this server over the network; the agent stores this in the config (`wake_verified`) and from then on reports waking as `yes` to all devices |
| `POST /api/wake` | `{"mac", "ip"?}`: sends a magic packet from this server (waking another server when the phone can't reach it) |
| `POST /api/system/suspend` | closes mpv and suspends the computer |
| `POST /api/system/screen_on` | wakes the computer's screen and, with `auto_unlock`, also removes the lock screen → `{"unlocked"}` |
| `POST /api/system/unlock` | wakes the screen and removes the lock regardless of `auto_unlock` |
| `GET /api/app/version` | `{"version_code", "version_name"}` of the published app or `{"version_code": 0}` |
| `GET /app/MagneticPlayer.apk` | the published app file |

`features`: `torrent` (`"deluge"`, `"transmission"` or `null`), `library`, `player` (mpv + graphical session, unless
config `player: false`), `subs_search`, `unlock`, `apk`, `wake_others`, `upload` (accepts videos from the phone,
below), `install` (installs the agent on another computer, below). `power`: `suspend`, `poweroff` (both `false`
with config `power: false`), `wake` (`confidence: "no"` with config `wake: false`, light install)
(`{"method": "wol"|null, "mac", "confidence": "maybe"|"no", "reason"}`). Only the app knows `yes` for `confidence`,
once waking has worked; the agent reports `yes` after `POST /api/wake/verified`. Wakeup counters from
`/sys/class/wakeup` don't help: on the jmpc motherboard (ASUS H110M-A) every wakeup is attributed to the power
button.

## Pairing and devices

| method and path | description |
|---|---|
| `POST /api/pair` | without a token: `{"code", "name"}` → `{"token", "device_id", "role", "expires"}`. A code works once, for 10 min (a guest code: one day); after 10 bad attempts per minute, refused |
| `POST /api/pair/code` | a new code for another device → `{"code", "expires_in", "host", "port", "id", "name"}`; with `{"role": "guest", "days": N}` a code for a guest (`days` = how long access lasts, 0 or missing = no limit) |
| `GET /api/devices` | `[{id, name, created, last_seen, current, role, expires, legacy?}]` |
| `POST /api/devices/revoke` | `{"id"}`; `"legacy"` disables the old shared token |
| `POST /api/media/ticket` | `ref` (+ `"variant": "cast"`) → `{"url", "subs": [{name, lang, default, url, vtt}], "title", "expires", "variant", "content_type"}`; URLs with a ticket, host from the `Host` header; `vtt` is the subtitles converted to WebVTT (for Chromecast); with `variant: "cast"` the URL points to the Chromecast version if there is one (`&v=cast`, `content_type: video/mp4`) |

A **guest** (`role: "guest"`, agent 1.3+) only has an allow-list of endpoints (`GUEST_ALLOWED` in the agent): info,
Library, the torrent list and their files, video and subtitle files, tickets, format and Chromecast versions, the
screen (`player/*`, `screen_on`), Chromecast, subtitles, waking other servers. Everything else gets `403` ("a guest
doesn't have access to this"): adding torrents and torrent actions, library and OpenSubtitles settings, `fs`,
suspend, unlock, uploads, pairing and the device list, installation. `/api/info` tells a guest `role: "guest"` and
has `upload`, `install`, `unlock`, `suspend` and `poweroff` set to `false` for them. After `expires` the token stops
working (`401`).

`/media` and `/lib` with `&v=cast` serve the Chromecast version (when there is one), and with `&cap=<subtitles>` and
the `getcaptionInfo.sec` request header they answer with a `CaptionInfo.sec` header holding the URL of those
subtitles (Samsung TVs, DLNA).

## File format, Chromecast version (agent 1.2+)

| method and path | description |
|---|---|
| `GET /api/media/probe?ref` | `{"ffmpeg", "file": {container, duration, video, audio[], subs[]}, "cast": {verdict: ok\|maybe\|no, problems[], video_copy, audio_copy}, "complete", "variant": {size, cast} \| null, "job", "encoder": {encoder, label, hw}, "cast_devices": [{id, name, label, verdict, problems}]}`; `cast` is the overall assessment (the most cautious one), `cast_devices` the assessment for each Chromecast with a known model; agent 1.14.2+: `variant.audio` `{"lang", "title"}`, the one audio track of the prepared version (a phone offers preparing it again when the language picked since differs); agent 1.18+ (`features.convert_audio_match`): `?audio=<kind|lang>` (the remembered choice, as in `/api/player/open`) adds `audio_want` `{index, lang, title, kind, codec, channels}` (the film's track a version made now would carry: the choice's track, else Polish, else the default) and `variant.audio_match` (whether the prepared version carries that track; only when the film has two or more audio tracks and the version's track is known); `variant.audio` also gets `index` (the film's track it came from, noted in `.mp-cast/<name>.cast.mp4.json` when the version is made, or matched by language and title for older versions) and `kind` (lector, dubbing, original, description, commentary or "", read from the title as the app does) |
| `GET /api/media/title?ref` | (agent 1.18+, `features.media_title`, guests too) `{"title"}`: a library video's recognised name as mpv and the Remote show it ("Series · S2 E3", "Film (1968)", `Catalog.title_for`), `null` when the catalog doesn't know it; the phone's player shows it instead of the file name |
| `POST /api/media/convert` | `ref` → job state (`state: queued\|running\|done\|error`, `pct`, `speed`, `encoder`, `error`, `finishing`: ffmpeg has finished encoding and is moving the index to the start of the file, which takes up to a minute on a slow disk); `"cancel": true` aborts, `"remove": true` deletes the version; 409 when the torrent isn't fully downloaded; agent 1.14+ (`features.convert_audio`): `audio` (a remembered choice as in `/api/player/open`, e.g. `"|ja"`) picks the audio track of a Chromecast variant |
| `GET /api/media/converts` | all jobs since the agent started |
| `POST /api/media/live` | (agent 1.38+, `features.live_transcode`, guests too) `ref` (+ `start` in seconds, + `audio` as in `/api/media/convert`) → starts transcoding the film on the fly to HLS (one session per server: another film or audio track ends the previous one, the same one is reused) and answers at once with the status below plus `url` (the playlist with a ticket in the path, `/hls/<id>/<ticket>/index.m3u8`), `expires`, `content_type` (`application/x-mpegURL`) and `subs` (as in `/api/media/ticket`); 409 without ffmpeg or an encoder, 409 for an incomplete torrent, 507 with less than 2 GiB free in the cache |
| `GET /api/media/live?id=` | the session's status: `{id, state: running\|paused\|done\|idle\|error, title, duration, segment, start, position, ready_to, head, startable, speed, encoder, audio, error}`, seconds of film time; `position` = where the receiver reads (its last segment request), `ready_to` = how far the transcoded part reaches from there without a gap, `head` = where ffmpeg is, `startable` = enough is ready (3 segments) to load the playlist, `paused` = ffmpeg stopped because it is 300 s ahead; `{"state": "none"}` when there is none. Asking with `id` keeps a paused session alive (it ends after 30 min without requests) |
| `POST /api/media/live/stop` | `{"id"}` (or none: the current one) → `{"ok"}`; ffmpeg ends and the session's temp dir is removed |
| `GET /hls/<id>/<ticket>/index.m3u8`, `…/s00012.ts` | no token (the ticket in the path, scope of one session, 12 h): the VOD playlist of the whole film (`#EXT-X-ENDLIST`, 4 s segments) and its MPEG-TS segments (H.264 + AAC); a segment not made yet waits up to 25 s when ffmpeg will reach it soon, otherwise ffmpeg restarts there (a seek); 503 with `Retry-After` while it isn't ready, 404 after the session ended, 401 for a bad ticket |

The version sits next to the video in `.mp-cast/<name>.cast.mp4`. H.264 8-bit ≤1080p video is kept, anything else
goes through the best working encoder: NVENC, VideoToolbox, VAAPI, Quick Sync, V4L2 or x264, at 1080p. AAC/MP3
audio is kept, anything else → AAC stereo. `features.transcode` in `/api/info` is the encoder label, and
`transcode_hw` says whether it is hardware. Agent 1.38+: the probe also has `live` (the status of a live transcode of
this file, or `null`), and `features.live_transcode` is the segment length in seconds (4) when the agent can
transcode on the fly, `0` when it has no H.264 encoder (`docs/architecture.md`, "Casting with on-the-fly
transcoding").

## Chromecast controlled by the agent (web client, Remote in the app)

The agent listens to all Chromecasts on the network, so the status also shows what someone else started (a phone via
the Cast SDK, YouTube, Spotify). The app uses this when it has no Cast session of its own.

| method and path | description |
|---|---|
| `GET /api/cast/devices` | `[{id, name, model, product, profile, label}]` (mDNS via pychromecast; the first call waits up to 3 s); `product` = `product_name` from `eureka_info`, `label` = the model name from the profile (`docs/devices.md`) |
| `GET /api/announce` | what other remotes on the network are playing (multicast announcements on `239.255.77.77:47700` from phones and other agents, no entries older than 10 s): `[{target: {kind, id, name}, from: {kind, id, name}, title, state, pos, dur}]`; the agent itself announces mpv on its own screen (`docs/devices.md`) |
| `GET /api/renderers` | registry of Chromecasts seen on the network (`renderers.json`): `id`, `name`, `model`, `product`, `profile`, `build`, `host`, `first_seen`, `last_seen` |
| `POST /api/cast/play` | `ref` + `device` (+ `start`) → plays (the Chromecast version if there is one; VTT subtitles); agent 1.38+: `"live": true` (+ `audio`) transcodes on the fly instead (`/api/media/live`), waits until the first segments are ready (up to 60 s) and casts the HLS playlist; the answer then has `live` (its status) |
| `GET /api/cast/status` | `{active, device, id, app, mine, title, state, pos, duration, volume, muted, volume_fixed, all}`: the first playing Chromecast (those started by the agent first), `all` = all playing ones; `app` = the app on the Chromecast ("Default Media Receiver", "YouTube"…), `mine`: started by the agent; `volume` in percent, `volume_fixed`: fixed volume (the buttons disappear); agent 1.38+: `live` on an entry playing this server's live transcode (its status as in `GET /api/media/live`: how far it is ready, whether it failed) |
| `POST /api/cast/cmd` | `{"cmd": "toggle\|play\|pause\|seek\|seek_rel\|volume\|mute\|stop", "value", "device"}`; without `device` it acts on the Chromecast from the status; `volume` in percent 0–100, `seek_rel` in seconds; `stop` closes the app on the Chromecast (someone else's too); agent 1.38+: stopping a live-transcoded film also ends its transcode |

From the console: `magneticplayer_agent.py --pair` (code + QR in the terminal), `--devices`, `--revoke ID`.

## Torrents and jobs

| method and path | description |
|---|---|
| `GET /api/torrents` | list: `id`, `name`, `progress`, `state`, speeds, `eta`, `size`, `sequential`, `peers`, `mine` (sent from the app), `after`; agent 1.23+: `ratio`, `seeding_time` (s), `private` |
| `POST /api/torrents` | `{"magnet", "sequential": true, "after": "none\|stop\|suspend", "root"?, "sub"?, "guess"?}` → `{"id", "path"}`; `root`/`sub` (agent 1.5+): download straight into a library folder (the subfolder is created), `guess`: the recognition from `/api/library/guess`, so a change can be remembered |
| `POST /api/torrents` … `imdb` | agent 1.34+ (`features.catalog_downloads`): with a magnet or an archive.org item, `"imdb": "tt…"` (the title page it was started from: a missing title, a suggestion, the wishlist, a series), optionally `"kind": "movie"\|"series"` (else from the IMDb index), `"season"` and `"episode"` (numbers: an episode or a season searched from the series' page). Kept with the job; the title then shows as downloading in the catalog's `downloads`. A malformed id is ignored, the download still starts. Without `imdb` the agent's recognition of the name (with the files once the client has them) is used when it is sure |
| `POST /api/torrents/<id>/title` | agent 1.34+ (`features.catalog_downloads`): the title a download is for, set or changed after it was added (the magnet dialog's "For: <title>", a magnet shared from a browser carries no id): `{"imdb", "kind"?, "season"?, "episode"?}` → `{"ok", "imdb", "kind"?, …}`; `{"imdb": null}` → "not a title": cleared, and not even a sure recognition ties it to one any more. 400 for a bad id, 404 for a torrent the agent has no job for |
| `POST /api/torrents` … `sub_langs` | agent 1.21.3+ (`features.subs_want`): `"sub_langs": ["pl", "en"]` (or `"pl,en"`, up to 3) with a magnet or an archive.org item: the downloader's subtitle languages, prepared by the automatic subtitles when the download completes (after any language a player asked for meanwhile) |
| `POST /api/torrents` with `torrent_url` | agent 1.19+ (`features.archive_search`): `{"torrent_url", "title", "year"?, "sequential", "after", "root"?, "sub"?, "guess"?}` → `{"id", "path", "name", "file", "size"}`. Adds an Internet Archive item by its **.torrent file**, not a magnet (archive.org serves through HTTP web seeds listed only in the .torrent; a magnet finds no peers). Only `https://archive.org/download/<id>/<id>_archive.torrent` is accepted (redirects only to https `*.archive.org`, 8 MB, 30 s). Only one file is wanted, chosen with the item's file formats from `archive.org/metadata/<id>/files`: h.264 first (an item's `.mp4` can also be an old MPEG-4 Part 2 upload, "HiRes MPEG4", which phones play badly), then the tallest picture, then the largest; if the metadata doesn't answer, the largest `.mp4`/`.m4v`, else the largest `.mkv`/`.avi`/`.ogv`/…; never ISO images, thumbnails or `_512kb` copies; the rest get priority 0 in the add call itself (added paused, checked, then resumed). The file is renamed to `<name>/<name>.<ext>` and the torrent shown as `<name>`, where `<name>` is "`title` (`year`)", so the library and the subtitle search know the year. Without `root` the agent recognises `<name>` itself and uses the folder when it is sure (the web page). Errors: 400 for another address, 409 without a torrent client, 422 for an item without a video file, 502 when archive.org does not answer |
| `GET /api/archive/search?q=&any=&rows=` | agent 1.19+ (`features.archive_search`): films on archive.org (`mediatype:movies`, title words; a trailing year is used to put that year first, otherwise by downloads). `any=1` also returns items without a stated licence (default: only those with `licenseurl`); `rows` up to 50 (default 30); cached 10 min. → `{"query", "year", "any_licence", "results": [{"id", "title", "year", "size" (the whole item, bytes), "downloads", "licence": "public_domain"\|"cc"\|"other"\|null, "licence_code" ("BY-SA 3.0"), "licence_url", "page", "torrent_url"}]}`; items without an archive torrent are left out |
| `POST /api/torrents/<id>/move` | `{"root", "sub"?, "learn"?}` (agent 1.5+): the client moves the torrent (it keeps seeding); `learn`: next time this title goes to the folder with this tag |
| `GET /api/torrents/<id>/files` | files: `index`, `path`, `size`, `progress`, `media`, `ready` (contiguous bytes from the start), `duration`, `ready_sec` |
| `POST /api/torrents/<id>/action` | `{"action": "pause\|resume\|remove\|remove_data\|sequential_on\|sequential_off"}` (depending on the backend) |
| `POST /api/torrents/<id>/after` | `{"after": "none\|stop\|suspend"}` |
| `GET /api/jobs` | job history: `id`, `name`, `added`, `after`, `after_done`, `magnet`, `in_client`, `progress`, `state`; agent 1.19+ also `torrent_url` (an Internet Archive item, `magnet` is then null) |
| `GET /media/<id>/<index>[/name]` | stream of a torrent file (Range), downloaded pieces only: on a missing piece it waits up to 20 s, then drops the connection. The `X-Ready-End` header (also in `HEAD` and `/lib`): up to which byte it can be read from the start of the range |

## Library

| method and path | description |
|---|---|
| `GET /api/library` | folders visible to the device: `index`, `id`, `name`, `path`, `exists`, `tags`, `visible`, `exclude`, `open`, `profile`/`profiles` (storage profiles), `replicate_to` and `replica` (`pending`, `copied`, `last`, `error`); `?manage=1` (household member): also those hidden from them and those tagged `kopia` (backup) (`open: false` when they can't open them) |
| `POST /api/library` | `{"path", "name"?}` adds a folder, `{"op": "remove", "index"}` removes it, `{"op": "update", "index", "name"?, "tags"?, "visible"?, "exclude"?, "replicate_to"?}` changes it (agent 1.4+, `features.library_tags`; `replicate_to`: another folder's `id` or null, agent 1.6+); returns the list as with `?manage=1` |
| `POST /api/library/guess` | `{"magnet"\|"name"\|"torrent"}` (agent 1.5+, `features.library_guess`) → `name`, `guess` (`tag`: filmy/seriale/bajki/muzyka/inne/null, i.e. movies/series/kids/music/other, `kind`, `title`, `year`, `imdb`, `season`, `genres`, `confidence`: high/medium/low, `why`), `targets` (writable folders without `kopia`: `root`, `id`, `name`, `path`, `tags`, `free`, `sub`, `existing`) and `pick` (an index into `targets` or null). Series: an existing subfolder with its title, otherwise a new `<title>`; movie: the folder with the tag that has the most free space |
| `GET /api/library/search?q=` | (agent 1.5+, `features.library_search`) folders and media files whose name contains every word of `q` (case and diacritics ignored), only in folders the device sees, without excluded subfolders and `kopia`: list of `root`, `root_name`, `path`, `dir`, `size`, `media`, max 100. Names are cached for 5 minutes |
| `GET /api/library/browse?root=&path=` | `root`, `path`, `dirs`, `files` (`name`, `size`, `mtime`, `media`, `subs`) |
| `GET /api/library/cover?root=&path=[&w=720]` | (agent 1.6+, `features.library_covers`, guests too) a cover for a folder or a video: `poster`/`folder`/`cover`/`movie`/`show` `.jpg\|.png\|.webp` in a folder, `<name>.jpg`/`<name>-poster.jpg` next to a video, otherwise a frame of the (biggest, not an extra) video, 360 px wide (`w=720`: 720), cached in `~/.cache/magneticplayer/covers`; 404 = nothing. Agent 1.10+: the frame is a fifth in, without black bars, the most typical of ~3 s; header `X-Cover-Kind: frame` or `picture` |
| `GET /api/library/segments?root=&path=` | (agent 1.11+, `features.segments`, guests too) intro and end credits of an episode, found by comparing its sound with the neighbouring episodes of its folder: `{"state": "pending"}` while that runs (5–10 s; the next episode is queued too), then `{"state": "done", "intro": [start, end] or null, "credits": start or null}` in seconds; `unavailable` without ffmpeg/numpy |
| `GET /api/library/episodes?root=&path=` | (agent 1.10+, `features.library_episodes`, guests too) a series folder: `episodes` in watching order and `extras`, each `path` (relative to the library folder), `name`, `season`, `episode` (null when the name has none), `size` |
| `GET /api/fs?path=` | subfolders for choosing a new folder (`parent`, `dirs`) |
| `GET /lib/<root>/<path>` | stream of a library file (Range). Agent 1.15.2+: a file of a torrent still downloading into the library is served like `/media/` (downloaded pieces only, `X-Ready-End`); before, the undownloaded parts went out as zeros and a phone kept them as a "whole" copy. Every stream (`/lib`, `/media`) also sends `Last-Modified` (the file's mtime) and, for a torrent still downloading, `X-Downloading: 1`: the app keeps the stamp with a downloaded copy and takes the copy again when the file changes |

## Disks, background tasks, storage profiles (agent 1.6+, `features.library_tasks`)

Household members only. Nothing changes without a preview: a **plan** proposes items, a **task** carries out the
chosen ones in the background (one at a time, persisted in `tasks.json`, continued after an agent restart).

| method and path | description |
|---|---|
| `GET /api/library/disks` | `disks` (with library folders first, fullest first): `id`, `name`, `mount`, `total`, `free`, `used`, `system` (1.8+: the system disk), `home` (1.8+: where "add folder" starts browsing), `roots` (`root`, `id`, `name`, `tags`, `size`, `files`, `profile`, `profiles`; empty for disks without library folders, listed since 1.8: `/`, `/home`, `/media/*`, `/mnt/*`, `/run/media/*`, `/srv/*` of at least 8 GB); `trash` (`root`, `root_name`, `day`, `size`, `files`); `trash_days` |
| `GET /api/library/moves?since=<epoch s>` | agent 1.14+ (`features.library_moves`): `moves` made by tasks after `since` (`at`, `from_root`, `from`, `to_root`, `to`; folder numbers as they are now, paths relative to the folder; a moved folder covers everything under it) and `now` (pass it as the next `since`). Phones re-key their positions and "watched" marks with it |
| `POST /api/library/plan` | starts a planner, returns `{"id", "state": "running", "progress"}`. Kinds: `{"kind": "free", "root", "need"?}` move items off the disk of `root` to folders with the same tag on other disks (default: up to 15% free); `{"kind": "shrink", "root", "path", "profile"?, "encoder"?}` re-encode by storage profiles (`profile` is saved for that folder/subfolder/file first; `encoder`: `auto`/`cpu`/`gpu`, default the server's `shrink_encoder`, agent 1.7+); `{"kind": "modernize", "encoder"?}` (agent 1.8.2+, `features.library_modernize`) every video in an old picture format that phones and TVs no longer decode (DivX 3, WMV, RealVideo, Flash, Theora…) in all library folders except backups, re-encoded by the folder's profile (`original` and `tidy` count as `good`) even when that saves little, and allowed to grow up to 25%; the result is a `shrink` plan whose items carry `old_format: true`; since agent 1.15.0 also videos with a modern picture whose MP3/MP2/AC3 sound has damaged frames, items with `audio_fix: true`, `broken` (audio track indexes) and `audio_codecs` (e.g. `["MP3"]`): only those tracks are re-encoded to AAC, the picture is copied; the plan's `audio_unchecked` counts files the background check hasn't reached yet (also said in `warnings`); `{"kind": "subs", "every"?}` (agent 1.9+, `features.subs_fit`) videos with SRT/text SUB files to fit to their film, in all library folders except backups (files assessed before are left out unless `every`); items carry `subs` `[{"name", "lang", "locked"}]`, the result `minutes`; a finished item has `result` and a localized `note`, the task `fixed` and `unfit`; `{"kind": "subs_get", "languages": "pl,en", "root"?, "path"?}` (agent 1.13+, `features.subs_get_task`) videos without subtitles in these languages (no sidecar file, no track in the video; a sidecar without a language in its name counts by the language of its text, 1.13.2+) in one file or folder (`root` + `path`) or all library folders except backups (samples, trailers and extras folders left out, 1.15.3+); items carry `langs` (the missing ones); running an item searches, downloads the best match (the provider that worked for that folder first, then hash match and score, up to 3 tries) and fits it, `note` says what was saved; `{"kind": "tidy"}` items whose recognition doesn't match the folder's tag; `{"kind": "dupes"}` identical videos; `{"kind": "trash", "items": [{"root", "path"}]}` deleting to the trash; `{"kind": "move", "items": [{"root", "path", "to_root", "to_sub"?}]}` explicit moves |
| `GET /api/library/plan/<id>` | `state` (`running`/`done`/`error`), `progress`, `step` (the file or folder being looked at, while running; agent 1.15.3+), `result`: `kind` (`move`/`shrink`/`trash`/`dupes`), `title`, `items`, `bytes`, `skipped` (with `reason`); free: `need`, `free_before`, `free_after`, `total`; shrink: `est`, `saved`, `hours` (video length), `encoder` (label), `encoder_id` (`cpu`/`gpu`, 1.7+), `encoders` (1.7+: `id`, `label`, `note`, `bframes`, `est`, `saved`, `work_hours` = estimated hours of work or null), `warnings`, `trash_days`; tidy: `checked`; dupes: `groups` (`size`, `files`: `root`, `root_id`, `root_name`, `path`, `torrent` = still in the torrent client, the trash plan skips it, agent 1.15.3+), `wasted`. Items: `name`, `path`, `root`, `root_name`, `size`; move: `to_root`, `to_name`, `to_sub`, `torrent` (moved by the client), `extra` (subtitles etc. next to a single video), `tag`, `unsure`, `guess`; shrink: `profile`, `est`, `codec`, `height`, `to_height`, `duration`, `bitrate`. Plans live in memory for an hour |
| `POST /api/library/plan` with `{"kind":"verify"}` | Available when `features.jobs` includes `verify`. Optional `scope` selects videos. The preview lists candidates even if probing failed. Once queued, FFmpeg decodes video and audio to a null output. Each failed item has an `error` describing source damage or why the check was inconclusive. Files stay in place. Progress advances per file. This checks decoding, not disk hardware or checksums. |
| `POST /api/tasks` | `{"plan", "pick"?: [item indexes]}` → the task |
| `GET /api/tasks` | newest first: `id`, `kind`, `title` (in the language of the request; tasks created before 1.8.1 keep the language they were made in), `state` (`queued`/`running`/`done`/`cancelled`), `created`, `started`, `finished`, `total`, `done_bytes`, `pct`, `current`, `saved`, `errors`, `paused` (the encode is stopped: somebody streams with `shrink_while_watching: "pause"`, or a conversion runs; `HEAD` probes don't count; agent 1.37+: the computer is busy with "only when idle" on), `encoder` (label, shrink tasks from 1.7), `note` (1.7+, localized: why it is slower, stopped or waiting to swap a film that is being watched), `items` (with `state`: `pending`/`running`/`done`/`error`/`skipped`, `error`, `saved`), `item_count`, `items_done` (1.14.1+). `?brief=1` (1.14.1+, `features.tasks_brief`) leaves `items` out: a finished task with hundreds of files is ~400 kB; `GET /api/tasks/<id>` still has them; agent 1.14.2+: `error_groups` `[{"error", "count"}]`, item errors grouped by reason (up to 5, most frequent first; a full disk reads "no space left on the disk" instead of ffmpeg's tail); agent 1.34.2+: `phase` (`encode`/`verify`/`replace`/`end_seeding`, null outside an encode) and `phase_label` (localized): `verify` decodes the whole result before the original is swapped (minutes on a long film; the bar stands at the end of the file and `eta` is null when it is the last one) |
| `GET /api/tasks/<id>`, `POST /api/tasks/<id>/cancel` | one task; stop it (the current item stays as it was) |
| `POST /api/tasks/<id>/remove` | agent 1.13+ (`features.task_remove`): a finished or cancelled task off the list; 409 for a queued or running one |
| `POST /api/library/profile` | `{"root", "path", "profile": "original"\|"tidy"\|"good"\|"compact"\|"tiny"}` (`path` empty = the whole folder); agent 1.16+ also `"mini"` (360p) and `"same"` (H.265 at the same resolution) |
| `POST /api/library/trash/empty` | delete everything in the trash now → `{"freed"}` |

### Task scopes, counters and new task kinds (agent 1.16+, `features.jobs_v2`)

`features.jobs_v2: true` means everything in this section exists; `features.jobs` lists the kinds the counters cover
(`free`, `dupes`, `audio_fix`, `modernize`, `downscale`, `compress`, `subs_get`, `subs`, `tags`, `trash`). Older
apps keep using the kinds and parameters above, which work as before. All of it is for household members only.

**Scope.** Every plan body and `GET /api/library/jobs` take an optional `scope` (a JSON object in the body, URL-encoded
JSON text in a query string); absent or `{}` is the whole machine (all library folders except backups and hidden ones):

```json
{"roots": [{"root": 0, "path": "Series/Pioneer One"}],
 "files": [{"root": 0, "path": "Movies/Sintel (2010)/Sintel.2010.mkv"}],
 "imdb": "tt1727587",
 "tag": "animation",
 "age": [0, 7]}
```

`roots` (folders by library folder index; `path` `""` = the whole library folder; several are ORed), `tag` and `age`
are filters combined with AND; `files` and `imdb` are exact sets, intersected with the filters when both are given.
`tag` matches a folder tag, the catalog title's grouping folder or one of its genres (case ignored); `age` is a list
of the groups 0, 7, 12, 16 and 18 (a catalog age rating under 6 is 0, under 12 is 7 and so on; a kids' title without a
rating counts as 0). A file without a catalog title never matches `imdb` or `age`. Malformed scopes → 400 with a
localized `error`. See `mp_scope.py`.

| method and path | description |
|---|---|
| `GET /api/library/jobs?scope=&languages=pl,en` | counters for the task boards, from the background scan (below), never probing files inside the request: `scope_label` (localized, null for the whole machine), `files` and `size` (videos in the scope), `checked_at` (when the scan last finished, null before the first one), `pending` (videos not scanned yet: new ones and files of unfinished torrents), `jobs` = `{kind: {"applicable", "count", "size", "saving", "eta" (seconds of work, null while the encoder speed is unknown), "why" (localized, when not applicable or nothing to do), "pending", "options"}}`. `options` per kind: `free` none (not applicable in a scope; `count` = disks under 15% free); `dupes` `same_files` `{groups, saving}`, `same_title` `{titles, saving}`, `seeding`; `audio_fix` `checked`, `total`, `examples` (up to 3: `name`, `codec`, `errors`); `modernize` `examples` (`name`, `format`, `size`), `eta_gpu`, `eta_cpu`; `downscale` `by_target` (`"1080"`/`"720"`/`"480"`/`"360"`: `count`, `saving`, `eta`; the top-level numbers are the 1080 target) and `folders` (`root`, `path`, `name`, `mix` like "4K 2 · 1080p 12", `saving_by_target`); `compress` `by_quality` (`transparent`/`balanced`/`saving`: `count`, `saving`, `eta`; top level = balanced, default filters) and `need_free`; `encode` (1.35+) `by` (`"<codec>/<height>"` for `hevc`/`av1` × `0`/`1080`/`720`/`480`/`360`: `count`, `size`, `saving`, `eta`; balanced quality, big files only at height 0; top level = `hevc/0`), `by_quality` (compression's), `need_free`, `av1` (`{"cpu"?: label, "gpu"?: label}`, empty until the first AV1 plan); `subs_get` `no_subs`, `no_subs_in_lang`, `have`, `per_day` (20), `languages`; `subs` `unchecked`, `watched_now`, `all`, `fitted_before`; `tags` (titles the catalog didn't recognise) `recognised`, `total`; `trash` (not applicable in a scope; `count` files, `size` bytes in the trash) `days` |
| `GET /api/config/jobs`, `POST /api/config/jobs` | `{"audio_fix_auto": bool, "subs_auto": "pl,en"\|""}`: new files found by the background scan get a "Fix sound (new files)" task when their sound is damaged, and a "Download subtitles (new files)" task for the missing languages. `POST` takes either field and returns both |

New plan kinds and parameters for `POST /api/library/plan` (each also takes `scope`; the old forms of `free`,
`modernize`, `dupes`, `subs_get` and `subs` are used when none of the new parameters below is present, and the old
kinds `shrink`, `tidy`, `trash` and `move` take a `scope` too, which filters their items). Every result carries
`scope_label` (in the language of the request); a task made from it keeps the label and `/api/tasks` returns
`scope_label` (string or null) and `kind`.

- `{"kind": "audio_fix", "quality": "standard"|"high"}`: videos whose MP3/MP2/AC3 sound has damaged frames; only those
  tracks become AAC (standard: 128k stereo / 256k 5.1, high: 192k / 384k), the picture is copied. The result has the
  shape of a `shrink` plan (`encoders`, `est`, `saved`, `hours`) plus `options`; items have `audio_fix: true`,
  `broken`, `audio_codecs`. Files the background check hasn't reached are checked while planning.
- `{"kind": "modernize", "encoder"?, "audio": "keep_if_ok"|"always_aac"}`: old picture formats (DivX 3, WMV,
  RealVideo, Flash, Theora, MPEG-4 ASP…) re-encoded to H.264 at the same resolution (so every phone and TV plays them),
  as `.mkv`; `keep_if_ok` copies sound phones play and converts the rest to AAC, `always_aac` converts all of it.
- `{"kind": "downscale", "target": 1080|720|480|360, "encoder"?, "remember"?: bool}`: H.265 at the target height,
  never enlarging; files already at or under it are left out. `remember` saves the matching profile (`good`,
  `compact`, `tiny`, `mini`) for the folders in `scope.roots`.
- `{"kind": "compress", "quality": "transparent"|"balanced"|"saving", "only_high_bitrate"?: true,
  "skip_hevc_av1"?: true, "skip_seeding"?: true, "end_seeding"?: false, "encoder"?}`: H.265 at the same resolution
  (profile `same`); "high bitrate" is over 3 GB per hour. Files a torrent still seeds can't be re-encoded: with
  `skip_seeding: false` they are listed in `skipped`; with the default they are left out and counted in the result's
  `seeding: {"count", "bytes"}` (agent 1.34.2+; before it they vanished without a word). With `end_seeding: true`
  (1.34.2+) they become items with `end_seeding: <torrent id>`: the task removes that torrent from the client (the
  files stay) right before the encode, and fails the item if the file now belongs to another torrent. Old formats are
  left to `modernize`.
- `{"kind": "encode", "codec": "hevc"|"av1"|"h264", "height": 0|1080|720|480|360, "quality":
  "transparent"|"balanced"|"saving", "only_high_bitrate"?: false, "skip_efficient"?: true, "skip_seeding"?: true,
  "end_seeding"?: false, "encoder"?, "hours"?: {"from": 0-23, "to": 0-23}}` (agent 1.35+, `features.jobs` has
  `encode`): compression, a smaller picture and another codec in one ffmpeg run, replacing `compress` and `downscale`
  in the app. `height` 0 keeps the resolution; others never enlarge. `skip_efficient` leaves out files already in the
  codec or a newer one (rank H.264 < HEVC/VP9 < AV1) unless the picture gets smaller; `only_high_bitrate` applies only
  at the file's own size. Old formats are included (items with `old_format`, allowed to grow as in `modernize`), and
  so is a file going to an older codec on purpose (`compat`, e.g. HEVC → H.264 for a TV). The three quality names
  are the same for every codec: x265 CRF 20/24/27 (NVENC CQ 23/27/30), x264 CRF 18/21/24, AV1 CRF 26/32/38 (SVT-AV1
  `-preset 8`, or `av1_preset` from config.json, agent 1.38.2+, until the time/quality/space choice of
  `docs/plan-archive-tradeoff.md` replaces it; or libaom `-cpu-used 6 -row-mt 1` where SVT-AV1 is missing; `av1_nvenc` CQ 28/33/38 on RTX 40xx).
  AV1 encoders are looked for on the first `encode` plan with `codec: "av1"` (a trial of up to a minute), not at
  start; a server whose ffmpeg has no encoder for the codec fails the plan. Items carry `to_codec`, `to_height`,
  `q`; the result adds `codec` and `run_hours` (the window; `hours` stays the video's length, as in every encode
  plan), and `encoders` lists the codec's own encoders. `run_hours` becomes the task's `hours` (agent 1.36.0: 1.35.0
  copied the video length there too, which stopped other encode tasks; such a number now counts as no window): outside them the next file waits (`note` "Waiting for its hours", `paused` true) and a running encode is
  suspended (SIGSTOP, Linux/macOS); `"to"` before `"from"` runs over midnight (22-7 = 22:00-6:59).
  Agent 1.39+ (`features.encode_tradeoff`): `height` also takes 2160, 240 and 144; `"setting": {"point":
  "svt:6", "q": 38}` (a point and its CRF/CQ from `/api/encode/tradeoff`) overrides `codec`, `encoder` and `quality`
  (a point the server can't run is a 400); `"audio_fix"?: true` (`false` leaves damaged MP3/AC3 sound as it is);
  `"loudness"?: false` (every audio track → AAC with loudness normalisation, as in Re-encode). Items add `point`,
  `loudness`, `no_audio_fix`. The SVT-AV1 work estimate follows `av1_preset` (learned per preset, else the p8 speed
  divided by the research ratio: before 1.39 every preset counted at p8's speed, so p6 ETAs were too short).
  `GET /api/library/jobs`: `encode.options` adds `heights` (choices for the scope: 0 plus up to four heights below
  its tallest file, down to 144) and `tallest`.

- `{"kind": "dupes", "what": "same_files"|"same_title", "keep": "folder"|"quality"|"space"|"manual"}`: `same_files` are
  identical files (sampled hashes, hard links not counted), `same_title` the files of one catalog title (one film,
  one episode) in several copies. The result is kind `dupes` with `groups` (`files` carry `keep: true` on the copy that
  stays: a copy a torrent still seeds first, then the one in a folder whose tag fits the title for `folder`, the best
  picture for `quality`, the one on the disk with the most free room for `space`; none for `manual`) and `items` = the other copies, with op `trash`.
- `{"kind": "free", "root", "amount"?: bytes, "to_percent"?: 15, "order": "watched_oldest"|"largest",
  "skip_kept"?: true}`: deletes whole titles on the disk of `root` to the trash (not a move) until `amount` bytes or
  `to_percent` % free. `watched_oldest` takes only titles streamed from this server, the longest ago first; `skip_kept`
  leaves out titles streamed in the last 14 days (`skipped`, reason "being watched"). The space only comes back when
  the trash is emptied (`warnings`, `trash_days`). Not available in a scope (400).
- `{"kind": "subs_get", "languages": "pl,en", "which": "no_subs"|"no_subs_in_lang"|"new_only", "order": "recent"|"alpha"}`:
  `no_subs` = videos with no subtitles at all, `no_subs_in_lang` = missing one of the languages; `recent` puts the
  recently added and streamed first. `new_only` stores `subs_auto` (as `POST /api/config/jobs`) and returns a result
  with no items.
- `{"kind": "subs", "which": "unchecked"|"watched_now"|"all", "sub_to_srt"?: true, "mark_bad"?: false,
  "queue_bad"?: false}`: `watched_now` = unchecked subtitles in folders streamed in the last 14 days; `sub_to_srt:
  false` leaves out `.sub` files; `mark_bad` moves a default subtitle that doesn't fit to `Subtitles/` (the item's
  `result` says `aside`); `queue_bad` queues a "Download subtitles that didn't fit" task for those languages when the
  task finishes.

Played titles: the agent remembers when each video was last streamed from it (`played.json`, a `GET` of `/lib/…`;
`HEAD` probes don't count), which is what "watched" means above.

### Folder layout, balance, For Chromecast, pause and queue order (agent 1.17+)

`features.jobs` adds `layout`, `balance` and `cast_ready`; `features.task_queue: true` means the task routes below
exist. Apps show these screens only when the agent lists them.

New plan kinds for `POST /api/library/plan`:

- `{"kind": "layout", "levels"?: ["kind", "age", "category", "genre", "collection", "decade"], "ages"?: {"0": "kids",
  "7": "kids", "12": "teens", "16": "films", "18": "films"}, "keep"?: [{"root", "path"}], "keep_unsure"?: true,
  "seeding"?: "move"|"skip", "remember"?: false}` (A2): moves whole titles into folders by catalog tags, inside the
  same disk (into the library folder there whose tag fits the kind: films, series, kids). `levels` in order are the
  folder levels: `kind` picks the library folder, `age` puts films under `Kids/` / `Teens/` (by the `ages` mapping,
  `films` = no folder), `category` the grouping folder (`Anime/`), `genre` the first catalog genre, `collection` the
  film series (`Blender Open Movies/`), `decade` `1960–1969/`. Without `levels`/`ages` the saved ones are used
  (`layout_levels`, `layout_ages` in `/api/config/jobs`; `remember: true` saves the given ones). `keep` = the folders
  arranged by hand that stay as they are: given once, it is saved as `layout_keep` (confirmed); never confirmed, every
  detected hand folder is kept. `keep_unsure: false` lists titles without a sure catalog match as `unsure` items (the
  app leaves them unticked). `seeding: "move"` moves a seeding torrent through its client, whole (a torrent holding
  several titles moves only when they all belong in the same folder, else it is skipped with reason "together");
  `skip` leaves seeding torrents alone. A title another queued or running task still works on is skipped ("busy").
  Agent 1.17.1+: when one disk has several folders whose tag fits, a folder fits a title only if the title has all of
  its tags, and the most tags win (`bajki` + `pl` beats `bajki` for a cartoon with Polish sound). Known tags: kinds and
  their synonyms, age groups, `anime`, `muzyka`/`music` and sound languages (`pl`, `en`, `de`, `fr`, `es`, `it`, `ru`,
  `ja`, `uk`, `cs`; from the facts scan, or set by hand); other folder tags don't count. An unknown sound language or a
  tie leaves the title in its folder. The item's `why` names the winning tags, e.g. "(bajki + pl)".
  Also 1.17.1+: the `kids` age group takes only titles for children, not every low age rating: Wikidata says
  children's film (P136) or intended public children (P2360), or the title is animated without dark genres (with
  "Family" or an age rating; unrated animation may be adult anime). A live-action film rated 6 stays with the films,
  a cartoon rated 12 or unrated goes to the kids. A title already in a kids folder stays a kids title (the catalog's
  match may be wrong), and "Family" alone (live-action fairy tales) stays where it is.
  Result: `items` (op `move` with `to_root`, `to_name`, `to_sub`, `torrent`, `titles` = titles in that torrent,
  `unsure`, `why` = the destination, `prune` = empty folders left behind are removed, `same_disk: true`), `levels`,
  `ages`, `confirmed`, `hand_folders`, `stats` (`unsure`, `seeding`, `kept`), `skipped`, `eta`. A task with only
  same-disk moves is quick: it runs between the files of a running encode instead of waiting.
- `{"kind": "balance", "goal": "even"|"kind_per_disk"|"fill_newer", "rules"?: {"skip_watching": true, "seeding":
  true, "backup": false}}` (A3), the whole machine only (400 with a scope; an error with one disk): whole titles move
  to the folder with the same tag on another disk, same subfolder. `even` evens out the free share, `kind_per_disk`
  gathers the series on the disk holding most of them and moves films and the rest to the others, `fill_newer` fills the largest disk first (leaving
  10% free). A series always moves whole; no move leaves a disk under 5% free. `skip_watching` leaves what was
  streamed in the last 14 days or is watched now; `seeding: false` leaves seeding torrents (true: moved whole by the
  client, which keeps seeding); `backup: true` never moves a title of a replicated folder onto its replica's disk.
  Result: `items` (op `move`, `why` = destination), `disks` (`name`, `total`, `free`, `free_after`, `pct`,
  `pct_after`), `goal`, `rules`, `skipped`, `eta` (copy time).
- `{"kind": "cast_ready", "add_aac"?: true, "subs_to_srt"?: true, "avi_to_mkv"?: true}` (B5): videos whose picture a
  Chromecast plays (H.264 8-bit up to 1080p, HEVC 8-bit) but whose sound it doesn't (DTS, AC3, E-AC3, TrueHD…), with
  text subtitle tracks, or in AVI. Running an item writes the text subtitle tracks next to the video as `.<lang>.srt`
  and remuxes it to `.mkv` with an AAC stereo track (192k) first and default, the original tracks kept; the picture is
  copied, never re-encoded. The original goes to the trash. A file a torrent still seeds only gets its subtitles
  written next to it. Items: `why` (localized reasons), `est` (size after), `add_aac`, `aac_from`, `aac_lang`,
  `audio_codec`, `subs` `[{n, lang}]`, `avi`, `seeding`, `title`, `series`; result: `est`, `saved` (negative: the
  files grow), `eta`, `by_title`, `warnings` (files whose subtitle codecs weren't probed yet).

Counters in `GET /api/library/jobs` (also `?levels=kind,age` for the layout counter with other levels than the saved
ones): `layout` `count` titles to move, `options` `levels`, `ages`, `confirmed`, `hand_folders` (`root`, `root_id`,
`root_name`, `path`, `name`, `titles`, `size`, `keep`), `unsure`, `seeding`, `kept`, `tree` (`[{path, titles}]`, the
destination folders, e.g. `Films/Kids`); `balance` (not applicable in a scope or with one disk; top-level numbers for
`even`) `options` `disks` (as in the result, now) and `by_goal` `{goal: {count, size, eta, disks}}`; `cast_ready`
`count` files, `saving` (negative: growth), `eta`, `pending` (files whose subtitle codecs aren't known yet),
`options` `by_title` (top 3: `title`, `series`, `files`, `why`, `size`), `more_files`, `by_reason` `{aac, subs, avi}`,
`growth`. `GET /api/config/jobs` also returns `layout_levels`, `layout_ages` and `layout_keep` (`[{root, path}]`, null
= never confirmed); `POST` takes them (`layout_keep: null` forgets the confirmation).

Task routes (`features.task_queue`):

| method and path | description |
|---|---|
| `POST /api/tasks/<id>/pause` | a person pauses a queued or running task (`held`): a running one stops at the next file boundary, or its detached encode is suspended (SIGSTOP; on Windows it finishes the file); it goes back to `queued` and keeps its place. Survives an agent restart → the task |
| `POST /api/tasks/<id>/resume` | continues it (a suspended encode is resumed and re-attached) → the task |
| `POST /api/tasks/<id>/move` | `{"to": "up"\|"down"\|"top"}`: a queued task in the queue → `{"queue": [ids]}` |
| `POST /api/tasks/order` | `{"ids": [...]}`: the queued tasks in this order (others keep theirs after them) → `{"queue": [ids]}` |
| `POST /api/tasks/<id>/retry` | a new task with the failed items of a finished or cancelled one (after emptying the trash) → the new task |
| `POST /api/tasks/<id>/item` | agent 1.42+ (`features.task_items`): `{"index": n, "action": "skip"\|"retry"}` for one file of a task (`n` = its place in `items`). `skip`: a file that hasn't started yet in a queued or running task becomes `skipped` (`error` "skipped by hand", `by_hand: true`) and the task goes on with the next ones; its size counts as done, so the bar still ends at 100 % and the time left keeps its pace → the task. `retry`: a failed or skipped file as a new task of its own (in any state of the old task, which keeps its record) → the new task. 409 for any other state, 404 for a bad index |
| `GET /api/tasks/touching?root=&path=` | agent 1.42+: the queued and running tasks with a file still to do at `path` of library folder `root`, under it or holding it (a title's folder or video) → `[{"id", "title", "state", "item" (`pending`/`running`), "queue", "held", "pct", "phase_label"}]` (`pct`/`phase_label` only while that file runs); for a title's page |
| `POST /api/tasks/<id>/hours` | agent 1.35+: `{"hours": {"from": 22, "to": 7}}` or `{"hours": null}` (any time) for a queued or running task → the task (with `hours`) |

`/api/tasks` adds per task: `held`, `paused` (true also when held), `quick`, `queue` (1-based place of a queued task),
`eta` (seconds left of a running task, without paused time, or of work for a queued one; null when unknown),
`estimate` (localized, for a queued task: "Quick: starts in a break between files", the OpenSubtitles daily limit);
`error_groups` items of a finished task that ran out of space carry `fix: "empty_trash_retry"`, `trash` (bytes in the
trash) and `disk`. `POST /api/tasks/<id>/remove` also takes a queued task (it leaves the queue).

The catalog (`/api/catalog/*` entries) adds `series` (up to two film-series Wikidata ids, P179) and their labels;
entries cached before are fetched again once. Folders named like the layout's own (`Films/`, `Kids/`, `Teens/`, a
decade) are looked into: their subfolders are titles, as at the top of a library folder.

### Archive trade-off (agent 1.39+, `features.encode_tradeoff`)

The server measures its own encoders on short pieces of the owner's films (`docs/plan-archive-tradeoff.md`) and gives
the screen a curve of size and time per encoder point.

| endpoint | what |
|---|---|
| `GET /api/encode/profile` | `{state: idle\|running\|waiting\|paused\|done, current, error, done_points, total_points, complete, stale: none\|hardware\|clock\|incomplete, hardware: {cpu, threads, max_cpus, clock_cap_mhz, gpu, ffmpeg, vmaf, encoders}, measured_at: {clock_cap_mhz}, families: [{id, label, hw, codec, status: measured\|calibrated\|borrowed\|research\|queued, points}], updated}`. Measuring starts 2 min after the agent starts, waits while somebody watches, and suspends a running encode for each point (task `note` "Paused for a moment: the server measures its encoders") |
| `POST /api/encode/profile` | `{"action": "start"\|"pause"\|"reset"}` → the status above; `reset` forgets every measurement and measures again |
| `GET /api/encode/tradeoff?scope=&height=0&only_high_bitrate=false&skip_efficient=true&skip_seeding=true` | for the files an `encode` plan would take: `files`, `size`, `hours` (video length), `px_seconds`, `threads`, `default` (`{"point": "svt:6", "vmaf": 93}`), `scope_label`, `profile` (`state`, `done_points`, `total_points`, `complete`, `stale`) and `points` `[{id, family, codec, encoder, hw, label, speed, qflag, work_s (seconds of work at this server's clock cap for the files encoded at VMAF 93), files (how many of them), status, curve: [{vmaf: 80…98, q, bytes, files}]}]`; `bytes` is counted file by file as the plan does: the picture from the model plus the sound that stays, and a file that would shrink by less than 15 % (old formats: grow by more than 25 %) at its size now. `files` at the top counts every candidate |

### Codec install (agent 1.41+, `features.encode_codecs`)

Owner only (guests get 403). The agent downloads a static ffmpeg with SVT-AV1 and libvmaf for itself
(`docs/plan-archive-tradeoff.md`, stage 4); Linux x86_64 (arm64 untried), elsewhere `supported: false`.

| endpoint | what |
|---|---|
| `GET /api/encode/codecs` | `{supported, reason (null, or why not on this system, localized), platform ("linux-x86_64"), ffmpeg: {path, version, svtav1, vmaf, local (the agent's own install)}, missing: ["libsvtav1", "libvmaf"] (what the ffmpeg in use lacks), installed: null \| {by: "agent"\|"hand", dir, version, asset, release, installed_at, active}, source: {name, url, license}, adds: ["libsvtav1", "libvmaf"], can_install, can_remove, job: {state: idle\|resolving\|downloading\|verifying\|unpacking\|checking\|done\|error\|cancelled, step (localized text of the state), asset, release, done_bytes, total_bytes, progress (0-100 or null), error (plain words), detail (technical), started, finished}}`. `job` is the last install since the agent started. `installed.by: "hand"`: an ffmpeg in `~/.local/opt/ffmpeg-svt` without the agent's mark (the manual steps of install-and-maintenance.md): no install or remove offered |
| `POST /api/encode/codecs` | `{"action": "install"\|"cancel"\|"remove"}` → the status above. `install` starts in the background (no-op while one runs; resumes a cancelled download); `cancel` stops it, the `.part` stays; `remove` deletes the agent's install and goes back to the system ffmpeg. 400 for another action, 409 when not supported, with a hand install there (install), while an install runs or with nothing to remove (remove). After an install or remove the encoders are detected again and `GET /api/encode/profile` turns `stale: "hardware"` and measures again |

### Re-encode, advanced (agent 1.18.1+)

`features.jobs` adds `reencode` (board B6, plan item F3); apps show the screen only when it is listed.

- `{"kind": "reencode", "steps": {...}, "encoder"?: "auto"|"cpu"|"gpu", "name"?: "Archive"}`: several changes
  in one ffmpeg run per file. `steps` (every key optional, `on: false` = skipped; defaults in brackets):
  `resolution` `{on, height: 720|480|360 [720]}` (never enlarged; the class of a 1920×800 film is 1080p),
  `codec` `{on, mode: "hevc_saving"|"hevc_quality"|"h264" [hevc_saving]}`, `picture` `{on, deinterlace [true],
  denoise [false], crop [true]}`, `sound` `{on, mode: "fix"|"loudness"|"leave" [fix]}` (fix: tracks with damaged
  frames become AAC; loudness: every track AAC through `loudnorm`), `cast` `{on, add_aac [true], subs_to_srt [true]}`,
  `container` `{on, format: "mkv"|"mp4" [mkv]}`. A step with nothing chosen inside (or sound `leave`) counts as off;
  with every step off the plan is a 400. The encode's order is fixed: sound fix and deinterlace, denoise, crop, scale,
  video codec; audio additions; container. Per file a step is skipped when not needed: no scaling at or below the
  target, no video encode when the file is already in the chosen codec and the picture doesn't change, deinterlace
  and crop only where `idet`/`cropdetect` found interlacing or bars (over 4 % of the picture), the AAC track only when
  the first track isn't AAC/MP3 (and never with `loudness`), `.srt` only for text tracks with a language not next to
  the file yet, the container only when it changes. Picture changes without the codec step are encoded as
  `hevc_saving`. Without the container step an MP4 stays MP4 and anything else becomes MKV. With MP4, image subtitles
  and attachments are dropped and text subtitles become `mov_text`; a file whose picture MP4 can't hold without
  re-encoding is skipped. Interlacing and black bars are measured during the preview (three 3-second samples per
  file, 240 s budget); files past the budget are measured when their encode starts (`reencode.detect`, a warning
  says how many). Seeding torrents are skipped unless only subtitles would be written.
  Result: as the other encode kinds (`items` with op `shrink`, `bytes`, `est`, `saved`, `hours`, `encoder`,
  `encoder_id`, `encoders`, `skipped`, `trash_days`) plus `eta`, `passes` (most board steps one file needs: separate
  tasks would encode it that many times), `steps` (normalized), `warnings` (pointless combinations: denoise or crop
  or H.265 quality at 360p, picture changes without the codec step, loudness with the extra AAC track, MP4 drops
  image subtitles). Items add `steps` (ids: `deinterlace`, `denoise`, `crop`, `resolution`, `codec`, `sound_fix`,
  `loudness`, `add_aac`, `subs_srt`, `container`), `labels` (localized, one per step, e.g. "Crop to 720×432"),
  `passes`, `to_height`, `to_codec`, and `reencode` (what the encode does: `video`, `deinterlace`, `denoise`, `crop`,
  `target`, `cls`, `sound`, `broken`, `add_aac`, `subs`, `format`, `remux`, `max_growth`, `detect`). An item with
  only subtitles to write (`remux: false`) leaves the video untouched. A result bigger than `max_growth` × the
  original (1.0 for H.265 saving or a lower resolution, else 1.25) keeps the original (item `skipped`). The title is
  "Re-encode" or "Re-encode: <name>".
  Agent 1.18.6: NVIDIA encodes decode on the card too (no API change).
  Agent 1.18.5: `steps.watched_only` (true) keeps only files last played more than three days ago (streamed, or marked watched by
  a phone; tracked since agent 1.16); the built-in "Archive" set (id `series_archive`, was "Series archive") has it on and
  now takes films too. "For Chromecast" makes MKV (a Chromecast with Google TV plays it and it keeps picture subtitles;
  pick MP4 for a 1st-3rd generation Chromecast).
- Counter: `GET /api/library/jobs?reencode=<steps JSON>` (with `&only=reencode` nothing else is computed): `reencode`
  `count` files, `size`, `saving` (may be negative), `eta`, `why`, `options` `steps`, `passes`, `by_step` `{step id:
  files}`, `unmeasured` (files whose bars/interlacing no preview measured yet: counted, measured later), `skipped`
  (seeding, MP4 can't hold), `warnings`, `presets`. Without `reencode` the entry has only `options.presets`.
- Step sets: `GET /api/config/jobs` returns `reencode_presets` `[{id, name, builtin, steps}]`: the built-in
  `series_archive` (480p, H.265 saving, fix sound, MKV), `chromecast` (H.264 compatible, fix sound, AAC stereo and
  subtitles to .srt, MP4) and `old_vhs` (deinterlace, denoise, crop, H.265 quality, even loudness, MKV), named in the
  request's language, then the saved ones. `POST /api/config/jobs` takes `{"reencode_preset": {"name", "steps"}}`
  (saved; one with the same name, any case, is replaced; at most 20) and `{"reencode_preset_delete": "<id>"}`.

## Catalog: films instead of folders (agent 1.8+, `features.catalog`)

The agent walks the library in the background and keeps every film and series as a title: identification (local IMDb
index), languages of the audio tracks and subtitles (ffprobe once per file + subtitle files next to it) and details from
Wikidata by IMDb id (cast in billing order with roles, directors, main subjects, age rating, Polish title). See
`mp_catalog.py`. Lists are in the request's language (`Accept-Language`) where it matters (topics, reasons).

| request | answer |
|---|---|
| `GET /api/catalog?since=<version>` | `{"version", "same": true}` when nothing changed since `version`; otherwise `version`, `scanning`, `done`, `total` (walk progress), `last` (time of the last walk), `items`, `people` (`{Wikidata id: name}`), `topics` (`{Wikidata id: label}`). Item: `id` (stable key), `root`, `root_name`, `path` (main video, relative to the folder; a series: its first episode), `dir` (the title's folder or null), `title` (original), `title_pl` (only when the film has Polish audio or subtitles), `year`, `kind` (`movie`/`series`), `imdb`, `genres` (IMDb, English names), `rating` (IMDb, 0–10), `votes`, `minutes`, `height`, `audio`, `subs` (2-letter languages; `?` = a subtitle file of unknown language), `size`, `added` (time), `kids`, `episodes`, `age` (minimum age from FSK/MPAA, 0 for kids' folders, null = unknown), `cast`, `roles` (same order as `cast`), `directors`, `topics` (Wikidata ids). Newest first |
| `GET /api/catalog?since=<cursor>` | agent 1.18+ (`features.catalog_delta`): every answer also has `cursor` (`"<epoch>.<version>"`). Sent back as `since`: `{"version", "cursor", "same": true}` when nothing changed; `delta: true` with `since` (the version it starts from), `items` (only the items changed or new since then, whole), `removed` (ids of items gone since), `people` and `topics` (names for those items only) and the usual `version`, `cursor`, `scanning`, `done`, `total`, `last`. The phone replaces items by `id`, drops `removed`, merges the names and sorts newest first. The whole catalog (no `delta`) comes instead when the cursor's epoch is another one (the catalog file was rebuilt, names were relabelled, the IMDb index was rebuilt, the asking device's folders, their tags, visibility or exclusions changed, another `Accept-Language`), when the cursor is older than the tombstones kept (5000 removals) or newer than the catalog, when the catalog has 100 items or fewer, or when more than half of it changed. A bare version (`since=<version>`, apps before 1.18) works as before |
| `GET /api/catalog` … `downloads` | agent 1.34+ (`features.catalog_downloads`): every answer (also `same: true` and `delta` ones, and a bare-version `since`) carries `downloads`, the titles being downloaded, always whole (a few entries): `[{imdb, id, name, title, year, genres, kind, state, progress, eta, down_rate, size, added, source, imdb_from, server, season?, episode?, episodes?, done_at?, in_catalog?}]`, newest first. `id` the torrent (as in `/api/torrents`), `kind` `movie`/`series`, `state` `downloading`, `queued`, `paused`, `checking`, `moving`, `error` or `done`, `progress` 0–100, `eta` seconds or null (unknown, or done), `source` `magnet` or `archive`, `imdb_from` `app` (sent with the download) or `guess` (the agent's recognition, only when sure), `title`, `year`, `genres` from the agent's IMDb index (null and `[]` when the index doesn't know the id: show `name`), `server` this agent's id, `season`/`episode` as sent with the download, `episodes` (a series, once the client has the file list) `[{season, episode, progress}]`. A finished download stays for 15 minutes as `state: "done"` with `done_at` and `in_catalog` (an item with this IMDb id is in the catalog; the item itself comes as a normal catalog change). A progress change never changes the catalog's `version` or `cursor`. Only downloads tied to a title (the app's `imdb`, else a sure recognition) are listed, and only those whose folder the asking device sees. While a torrent downloads into a library folder the catalog may already have an item for its file: the app shows the download until `done` |
| `GET /api/catalog/downloads?imdb=tt…` | agent 1.34+: `{items, server}`, the same entries alone (`imdb` optional: one title's), for a page that watches a download more often than the catalog is polled. Reads the client's list at most every 3 s |
| `GET /api/catalog/title?imdb=tt…` | a title, also one that is not on the disks: the IMDb index row (`title`, `year`, `kind`, `genres`, `rating`, `votes`, `minutes`) + `have`, `copies` (catalog items with this id), `cast` (`[id, name, role]`), `directors` (`[id, name]`), `topics` (`[id, label]`), `age`. Agent 1.17+ (`features.catalog_search`): a title that is not on the disks (agent 1.34+: any title) also has `about` (the lead of its Wikipedia article, Polish for `Accept-Language: pl` when there is one, else English; up to 1500 characters) and `about_source` (`"Wikipedia"`), when Wikidata links an article; fetched when the page is opened, cached for a day, left out offline |
| `GET /api/catalog/search?q=<text>&limit=20` | agent 1.17+ (`features.catalog_search`): titles from the local IMDb index (films and series with 300+ votes) whose original or primary title starts with `q` (case, accents, punctuation and the words the/a/an/and ignored; under 3 characters only whole titles), an exact title first, then the most voted; a trailing year ("Metropolis 1927") ranks that year first. `items: [{imdb, title, year, end, kind, genres, rating, votes, minutes, have, id?}]` (`have`: a title this device sees in the catalog has the same IMDb id, `id` is its catalog key), `index` (false while there is no index yet). `limit` 1–50. No network: one indexed lookup |
| `GET /api/catalog/episodes?imdb=tt…` | agent 1.16+ (`features.episode_lists`): every season and episode of a series, the ones on this server marked. `seasons: [{season, episodes: [{season, episode, title, imdb, aired, year, have, state, root, path}], have, missing, upcoming, total}]`, the same four counts for the whole series, `other` (own videos that match no episode: `[{root, path}]`), `source` (`wikidata`, `imdb` or null), `running`, `pending` (an IMDb datasets pass is still queued). `state`: `have`, `missing` or `upcoming`. Sources: Wikidata first, IMDb datasets (a niced weekly pass) when Wikidata is incomplete; no API keys. The first request for a series waits for Wikidata (up to 30 s); later ones answer from the cache. Without online lookups (`ident_online: false`) only the own files, all in `other` |
| `GET /api/catalog/person?id=Q…` | `id`, `name`, `role` (`director` when Wikidata lists more films they directed than acted in, otherwise `actor`), `films` (catalog items with `role` and `as_director`), `missing` (up to 20 best known films with this person that are not on the disks: `imdb`, `title`, `year`, `genres`, `rating`, `votes`, `minutes`, `have: false`) |
| `GET /api/catalog/next?imdb=tt…` | "what next": `items` (up to 24), titles from the collection first (`have: true` with `id`, `root`, `path`, `audio`, `subs`, `title_pl`?) then ones that are not on the disks (`have: false`); each with `reason` (`actor`/`topic`/`genre`) and `why` (text: "też Cary Grant", "Mystery, Romance"). Wikidata queries are cached for a day; the first answer may take ~10 s |
| `GET /api/catalog/suggest?imdb=tt…&limit=20` | agent 1.18+ (`features.suggest_missing`): Discover's "Because you watched <title>: not on your disks" row. Popular titles (5000+ IMDb votes) from the local IMDb index, of the same kind (film or series) as `imdb`, that share its directors (first two), first billed actors (four), genres (pairs of its specific genres, within ±15 years) or era, and that no library folder has (any folder, not only the ones the device sees). Ranked by a score (a shared director 4, each shared actor 2.5, each shared genre 1.5, Drama/Comedy/Romance 0.5, within 10 years 1, plus log10 of the votes), at most 4 for one person or for genres alone before the rest; a kids' title gets only animation and family titles. `items: [{imdb, title, year, kind, genres, rating, votes, minutes, have: false, reason, why}]` (`reason`: `director`, `actor` or `genre`; `why`: "directed by Fritz Lang", "also …" or the shared genres, Polish for `Accept-Language: pl`), `source` (`{imdb, title, year, kind}`), `index` (false while there is no index yet: `items` empty). `limit` 1–40. Candidates are computed once per watched title and kept for a day (5 minutes when a Wikidata query failed); the first answer for a title may take 2–30 s (Wikidata people lookups, shared with `/api/catalog/next` and `/api/catalog/person`), later ones are instant and only drop what the library has meanwhile. Without online lookups (`ident_online: false`) genres and era only. 400 for a bad id |
| `GET /api/catalog/where?imdb=tt…` | agent 1.26+ (`features.where_to_watch`, `docs/plan-streaming.md`): streaming services that have the title in this household's country. `{imdb, checked_at, offers: [{service, name, kind, state, link, ads?}]}`: `service` a stable key (`netflix`, `disney`, `hbomax`, `prime`, `apple`, `crunchyroll`, `paramount`), `kind` `sub` (subscription) or `rent` (rent or buy), `state` `here` (the agent saw the title on the service's public page), `phone` (the agent can't check this service: the phone checks `link` in a WebView and reports it), `unknown` (no answer, a bot check, or the check is off) or `not_here`, in that order; `ads` when the page says the title plays on the plan with ads. Candidates come from Wikidata ids (cached a week), checks are cached a day (`unknown` an hour). The first answer may take a few seconds. `offline: true` and no offers with `ident_online: false`. 400 for a bad id. Agent 1.27+: `country`; each offer has `source` (`filmweb`: from filmweb.pl's list, the only source when it knows the title, Poland only; agent 1.28+ `moviepilot`: from moviepilot.de's list, Germany, joined with the page checks, prices in EUR, other services as `mp-<name>`; agent 1.29+ `allocine` (FR), `sensacine` (ES), `adorocinema` (BR): the same, without prices, other services as `ac-<slug>`; agent 1.30+ `filmwebno` (NO, no prices, other services as `no-<name>`) and `eiga` (JP, rent and buy prices in JPY, other services as `jp-<slug>`); agent 1.31+ `reelgood` (US, CA, GB, AU, NZ; film prices in the country's currency, other services as `rg-<name>`); agent 1.32+ `away`: the country the agent reaches the internet from when it isn't the household's (a VPN), its own page checks skipped; `agent` or `phone`: who checked the service's page; `wikidata`: an id not checked yet); `kind` also `free`; Filmweb offers add `rent_from`, `buy_from` (numbers), `currency`, `until` (date) and services beyond the list above (`skyshowtime`, `player`, `canalplus`, `polsatboxgo`, `cda`, `tvpvod`, `mubi`, `itunes`, `prime_store`, `rakuten`, `chili`, `fw<id>` for the rest); sorted by state, then subscription, free, rent, then price; `phone` offers carry `rules` `[{url?, title?, text?, status?, state}]` (regexes, case ignored; the first rule whose fields all match gives `here`, `not_here` or `challenge`; `status` rules are the agent's own, skipped by the phone) |
| `GET /api/catalog/where?imdb=tt1,tt2,…` | agent 1.26+: up to 50 titles for lists, from the cache only: `{items: {imdb: offers}, pending: [imdb…]}`; pending ones are filled in the background, ask again later |
| `POST /api/catalog/where` | agent 1.26+: a phone's check `{imdb, service, state: "here"\|"not_here", link?, ads?}` (`link` required when the agent has no id of that service for the title, e.g. found by search; only the services' sites) → the title's answer as in GET. Agent 1.32+: `from`, the country the phone reaches the internet from; a check from another country than the household's is not kept |
| `GET /api/config/where` | agent 1.26+: `{enabled, online, services: [{service, name, check: "agent"\|"phone"\|null, on}]}` for Settings → Services and keys (`enabled` = config `where`, `online` = `ident_online`). Agent 1.27+: `country` (config `where_country`, else from the system's time zone, else the locale) and, in Poland, a first row `{service: "filmweb", source: true}`; agent 1.28+: source rows also carry `host` and `complete` (true: its list is the whole answer), in Germany `moviepilot`, 1.29+ `allocine` / `sensacine` / `adorocinema` in FR / ES / BR, 1.30+ `filmwebno` / `eiga` in NO / JP, 1.31+ `reelgood` in US / CA / GB / AU / NZ. Agent 1.29+: the `where` answer also has `sources: [{source, name, host, complete}]`, the listing sources used for this country. Agent 1.32+: `egress`, the country the agent reaches the internet from (null if unknown) |
| `POST /api/config/where` | agent 1.26+: `{enabled?, checks?: {service: bool}}` → the same; a service switched off is never checked (the agent answers `unknown` instead of `phone` for a phone-checked one). Agent 1.27+: `country` (two letters, `""` back to the locale's) and `checks.filmweb`; 1.28+ `checks.moviepilot`, 1.29+ `checks.allocine` etc. |
| `POST /api/catalog/where/open` | agent 1.26+ (`features.where_open`: the computer has a graphical session): `{url}` wakes the screen and opens a service's page in the computer's default browser ("Open on computer"). Only the services' sites; 400 for any other address, 409 without a screen |
| `GET /api/wishlist` | `items`: the shared "want to watch" list: `imdb`, `title`, `year`, `genres`, `why`, `by` (device name), `at`, `have` (+ `id`, `root`, `path`, `where` when the film is on a disk now) |
| `POST /api/wishlist` | `{"imdb", "title", "year"?, "genres"?, "why"?}` adds (no duplicates) → the list |
| `POST /api/wishlist/remove` | `{"imdb"}` → the list |
| `GET /api/catalog/interest` | agent 1.36+ (`features.catalog_interest`): `keys`: what the household opens, `{"g:<genre>": score, "p:<actor>": …, "d:<director>": …, "k:kids": …}`; each open adds 1, halved every 30 days; scores under 0.05 left out |
| `POST /api/catalog/interest` | `{"keys": [...]}`: one opened title page (up to 20 keys, `g:`/`p:`/`d:`/`k:` + up to 120 characters; others ignored) → `{"ok": true}`. Stored in `interest.json` (keys only, no titles or devices; at most 500) |
| `GET /api/config/search` | `engines`: `[{"name", "url"}]` set by the user, empty by default. The app shows "Search" for a film that is not on the disks only when there is at least one, and opens `url` in the browser with `{title}`, `{year}` and `{imdb}` filled in. The agent never queries them and the project ships none |
| `GET /api/config/subtitles` | agent 1.21+: `{"subflow": {"auto", "original", "fallback", "sources", "providers", "backup", "backup_max", "whisper", "target", "translate", "snap", "min_lift", "hide_descriptions", "last"?}, "rhythm": {"jump", "desc_weight", "onset_lag", "max_disagree", "min_sharp"}, "whisper": {…as above}}`; agent 1.22+: `"osarchive": {"enabled", "db_url", "index_url", "local", "dir", "languages", "status": {"enabled", "ready", "building", "progress", "error"}}` (the OpenSubtitles.org archive on archive.org; provider `osarchive` in `/api/subs/search` results, first in `subflow.providers`; `status` is read-only); agent 1.22.1+: `subflow.hide_descriptions` (default `false`): `/sub` serves SubRip and WebVTT without sound descriptions (`[door slams]`, `(laughs)`, `♪ …`), cues left empty dropped; files on disk and mpv on the server are unchanged; agent 1.39.2+: `subflow.whisper_bad` (`"identified"` default, or `"never"`): a file found for this film whose fit says "bad" still goes to Whisper (architecture.md, "Timing by the rhythm of speech") |
| `POST /api/config/subtitles` | agent 1.21+: `{"<section>": {"<key>": value}}` (sections `subflow`, `rhythm`, `whisper`, 1.22+ `osarchive`), one or more sections; a value of the wrong type, an unknown key or a value outside its choices → 400; `null` restores the default → all settings. Owners only (MCP: `set_subtitle_settings`) |
| `POST /api/config/search` | `{"engines": [{"name", "url", "kind", "open"}]}` (up to 10; `url` is http(s) with `{q}`, `{title}` or `{imdb}`; agent 1.16+ keeps `kind`: `torrents` (default), `video` or `subtitles`, and `open`: `browser` (default) or `app`, the app's own browser that sends magnets to the server) → the saved list; `features.search_engines` is their number. The built-in "Internet Archive" site is not on this list (`features.archive_search`, `/api/archive/search`, agent 1.19+) |

## After download (agent 1.23+, `features.afterdl`)

The owner's steps for every new video once its download finished, whichever way it was added (the app, archive.org,
or straight in the torrent client). Plan and decisions: `docs/plan-after-download.md`. Off by default.

| method and path | description |
|---|---|
| `GET /api/config/afterdl` | `{"enabled", "sources": ["app", "client", "archive"], "recipes": {"film": [step], "series": [step]}, "effects": {"film": [{"labels", "warning"}], "series": …}, "templates": [{"id", "title", "steps", "effects"}]}`. A step is `{"kind", …options}`: `move` (none), `subs` (`langs`: always these, `downloader`: plus the downloader's `sub_langs`), `cast_ready` (`mode`: `keep_seeding` = while it seeds only text subtitles are written next to the file, `in_place` = ends seeding and does everything; `add_aac`, `subs_to_srt`, `avi_to_mkv`), `shrink` (`min_gb`, `min_mbps`: only files above either; `quality`: `transparent`/`balanced`/`saving`; `encoder`: `auto`/`cpu`/`gpu`; `skip_hevc_av1`; `original`: `delete` (default: right away, seeding has ended) or `trash` (kept for `trash_days`); agent 1.25+: `ask` (default true: ask the downloader's phone first) and `answer_after_h` (0-168, default 6: no answer by then = yes)), `seed_end` (`ratio`, `days`, `min_days`; `then`: `pause` or `remove` from the client, files stay). Effect labels per step: `keeps_file` or `changes_file`, `ends_seeding` (the first step that changes the file while the torrent may still seed), `gpu`, `moves` (seeding pauses while the client moves), `no_effect`; `warning`: text in the request's language. Templates: `right_away`, `free_gpu`, `archive`, `seeder` |
| `POST /api/config/afterdl` | changes: `enabled`, `sources`, `recipes` (`{"film": [steps] \| "<template id>"}`) (the old global `answer_after_h` is accepted and ignored since 1.25); `null` restores a default; a wrong type, an unknown option or a second `seed_end` → 400 → the settings as in GET (MCP: `get_after_download`, `set_after_download`) |
| `GET /api/afterdl?since=` | `{"enabled", "runs": [{"id", "torrent", "name" (the video's file name), "ref": {"root", "path"} \| null, "source": "app"\|"client"\|"archive", "by" (the downloader's device id, null for the client), "kind": "film"\|"series", "state": "running"\|"done"\|"error"\|"cancelled", "created", "finished", "step" (index of the current step), "steps": [{"kind", "state": "pending"\|"running"\|"done"\|"skipped"\|"error", "note" (text: a result or what it waits for, e.g. "ratio 0.4 / 2 · day 1 of 7"), "auto", agent 1.25+ for a step that asked: "ask": {"until", "default", "answer": null\|"yes"\|"no", "auto", "facts"}, "open" (an answer still changes it)}]}]}`, newest first, at most 200: running ones and those finished after `since` (epoch s) |
| `GET /api/afterdl?root=&path=` | (agent 1.24+, `features.afterdl_file`) every run of one library file, newest first, same shape: a title page's history |
| `GET /api/afterdl/<id>` | one run as above, its steps with `opts`, plus `events`: `[{"at", "text", "step"?, "auto"?}]` (downloaded, decisions, seeding paused or ended, moves, restarts of a step) |
| `GET /api/afterdl/mine?since=` | (agent 1.25+, `features.afterdl_ask`) the calling device's notifications: `{"now", "running" (its runs still going on), "questions": [{"run", "step", "kind", "name", "until", "default", "facts"}], "done": [runs as above, finished after `since`]}`. Shrink `facts`: `size`, `mbps`, `est` (bytes after), `secs` (encoding time or null), `gpu`. Agent 1.34+ (`features.downloaded_notify`): also `"downloaded": [{"id", "name", "imdb", "kind", "at", "afterdl", "source"}]`, the device's downloads (added by it, `by`) that completed in (`since`, `now`], oldest first, at most 20; `imdb`/`kind` the title it is tied to (null without one), `afterdl: true` when an after download run for the torrent will end with its own "ready" summary (the phone then doesn't notify twice). `at` is set once after download decided about the torrent (the tick after completion, at most 5 minutes later) |
| `POST /api/afterdl/<id>` | `{"action": "skip"}` (the current step, also of a failed run), `"retry"` (the failed step), `"cancel"` (the rest), agent 1.25+ `{"action": "answer", "step", "answer": "yes"\|"no"}` (until the step starts its work; any household device) → the run; 400 for an action that doesn't fit its state, 404 for an unknown run |

How it runs: torrents complete when the feature first runs are the existing library and are only marked seen. Every
video of a new torrent (≥ 50 MB, not an extra) is its own run; the recipe is `series` for a torrent with several
videos or a recognised series. Steps go in order, every ~20 s; waiting steps (seeding, a queued task, subtitles in
their queue) don't block other runs. `move` uses the app's folder when the magnet was added with one, else the folder
for the recognised title, only when the recognition is sure (otherwise skipped, "left where it is"); it is a one-item
move task (by the client while it seeds; journalled in `/api/library/moves`). `cast_ready` and `shrink` are one-item
tasks (`/api/tasks`, they wait while somebody watches). A step that keeps failing (~10 min) stops the run with `error`.
While enabled, `subflow.auto` no longer queues completed torrents itself: the `subs` step does.

## Watch state from phones (agent 1.18+, `features.watch_sync`)

A phone keeps positions, "watched" marks and subtitle choices itself and works without the computer. At a sync point
(the server answers again, the app comes back on screen after a while, the Library refreshes its catalog) it sends what
changed since its last sync and gets back what the agent has newer for this device. See `mp_watch.py`.

| request | answer |
|---|---|
| `POST /api/watch/sync` | body `{"now": phone epoch ms, "since": the last answer's seq (0 the first time), "items": [{"root", "path", "pos"? ms, "pos_at"? ms, "watched_at"? ms, "sub"? name, "sub_at"? ms}]}` (library videos: `root` = folder number, `path` relative to it; up to 300 per request). Times are the phone's: the agent moves them onto its own clock with `now`. Per device (the token's) and per video the newer change wins: `pos` with `pos_at`, `watched_at`. `sub` (a version picked on a downloaded copy while offline, a name from `/api/subs/list`) becomes its language's default like `POST /api/subs/default`, unless the video's subtitles changed on the server after `sub_at` (a choice made there, a file written or renamed) or the version is gone. Positions and "watched" also count as "streamed" for the disk tasks (`played.json`, at the time watched). → `{"seq", "items": [{"root", "path", "pos", "pos_at", "watched_at"}], "subs_applied": [{"root", "path", "sub", "name"}], "subs_kept": [{"root", "path", "sub"}]}`: `items` are this device's entries changed after `since` (except the ones in this request), times on the phone's clock; `subs_applied` = choices made the default (`name` = the version's name now), `subs_kept` = choices turned down (the server's subtitles stay; the phone refreshes its copy). 403 without a device token. State in `watch.json`; moves made by tasks re-key it |

## Files sent from phones (agent 1.8+)

Every finished upload is remembered with the phone it came from (`uploads.json`), so the Downloads screen can show what
landed on the server. Video files in the upload folder without an entry (sent earlier) are listed too.

| request | answer |
|---|---|
| `GET /api/uploads` | `new` (how many wait for a decision), `items` (newest first): `id`, `name`, `device` (null for older files), `size`, `at`, `state` (`new`/`moving`/`moved`/`kept`/`gone`), `to` (folder name after a move), `moved_at`, `error`; a `new` one also has `guess` (as in `/api/library/guess`), `targets` (with `here`: the folder it lies in now) and `pick` (suggested target index or null) |
| `POST /api/uploads/move` | `{"id", "root", "sub"?, "learn"?, "guess"?}` moves the file and its subtitles into the library folder in the background (another disk: a copy, `state: "moving"` meanwhile); `learn` remembers the folder for this title like a magnet does |
| `POST /api/uploads/keep` | `{"id"}`: leave it where it is (no longer "new") |

A file downloaded from a link (below) is listed here too, with `host` (the site); its `device` is who asked for it.

## Videos from a link (agent 1.45+, `features.fetch_link`)

The server downloads an ordinary http(s) link to a video file itself. One at a time, in order; a finished file joins
"Files sent from phones" as `new`. Household members only.

| request | answer |
|---|---|
| `GET /api/fetches` | `{"items"}`: `id`, `name`, `host`, `device`, `size` (null when the site doesn't say), `received`, `rate` (bytes/s), `at`, `state` (`queued`/`running`/`waiting`: tries again by itself/`error`), `error` (text). The address itself is never returned: it may carry a secret |
| `POST /api/fetches` | `{"url"}` → the new item; the same address while it is still listed → that item (a failed one starts again). `400`: not http(s), a user name or password in the address, a home network address; `409`: no folder for files or 100 waiting |
| `POST /api/fetches/<id>/action` | `{"action": "retry"\|"remove"}`; `remove` also stops a running one and deletes its part |

What counts as a video: the name's extension (from `Content-Disposition`, else the address) or the `Content-Type`; a
web page in place of the file is an error. A dropped connection waits 10 s to 30 min between attempts and continues with
`Range` + `If-Range` when the site sent a strong `ETag` or `Last-Modified`, else it starts over. Address rules:
[network-and-security.md](network-and-security.md).

## MCP for an AI assistant (agent 1.6+, `features.mcp`)

| method and path | description |
|---|---|
| `POST /mcp` | MCP over Streamable HTTP (JSON responses only), `Authorization: Bearer <device token>`; without it `401` with `WWW-Authenticate: Bearer resource_metadata=…`. Tools in `server/mp_mcp.py`; a guest device gets only the read tools |
| tool `set_title_tags` | `{"imdb": "tt…", "tags": ["pl", …]}` (agent 1.17.1+, household member): hand tags of a title, saved as `title_tags` in the config; they count for the folder layout's choice of folder (a language tag stands for the title's sound) |
| `GET /.well-known/oauth-protected-resource`, `GET /.well-known/oauth-authorization-server` | OAuth metadata (RFC 9728, RFC 8414) |
| `POST /oauth/register` | dynamic client registration; redirect URIs: loopback `http` or `https` |
| `GET /oauth/authorize` | page in the browser: files an access request and waits for the phone; then redirects with a one-time code (2 min) |
| `POST /oauth/token` | `grant_type=authorization_code`, `code`, `code_verifier` (PKCE S256) → `{"access_token", "token_type": "Bearer"}`: an ordinary device token |

## Uploading from the phone

Resumable file upload (app: videos downloaded by the browser, picked or shared by hand; the web page: files from that
computer; [plan-upload.md](plan-upload.md)).
`<id>` is chosen by the phone (8–80 characters `A-Za-z0-9_-`, fixed per file). Works without Deluge and
Transmission.

| method and path | description |
|---|---|
| `GET /api/upload/<id>` | `{"received", "size", "done", "name"}`; `404` with `received: 0` when the server knows nothing about it |
| `PUT /api/upload/<id>?name=&size=&offset=` | the body (Content-Length, may be 0 = just a check) is appended from `offset` → `{"received", "size", "done", "name"}`. The last chunk completes the file, and `name` is then the final name (on a collision "video (2).mkv"). Errors: `409` with `received` when `offset` doesn't match (and when the same file is coming over another connection), `507` when out of space (512 MB is kept in reserve), `400` when a chunk goes past `size` |

Chunks go to `<folder>/.mp-upload/<id>.part` and are written as a stream (not in memory). An interrupted connection
keeps what arrived, and after 60 s of silence the agent closes it. `name` is the bare file name: folders, control
characters and a leading dot are stripped. Target folder: `upload_dir` in `config.json`, and without it
`Z telefonu` ("From phone") in the first existing library folder. Without either, `features.upload` is `false`.

## Access requests (agent 1.3+, `features.access_requests`)

| method and path | description |
|---|---|
| `POST /api/access/request` | without a token, only from a private address: `{"name"}` → `{"id", "secret", "expires_in"}` (300 s); another request from the same address replaces the previous one; `429` with more than 5 pending or 10 per minute |
| `GET /api/access/request/<id>?secret=` | without a token: `{"state": pending\|approved\|delivered\|denied, "expires_in"}`; with `approved`, once, `"code"` (a pairing code for `POST /api/pair`) and `"role"`; `404` after expiry or with a wrong secret |
| `GET /api/access/requests` | household member: `{"requests": [{id, name, ip, age, expires_in}]}` |
| `POST /api/access/requests/<id>` | household member: `{"action": "approve"\|"deny", "role": "guest"\|"owner", "days"}` (guest: `days` limits access as with an invitation); `409` when already decided or expired |

Requests live in the agent's memory (`mp_access.py`); a restart clears them.

## Installing on another computer (agent 1.3+)

| method and path | description |
|---|---|
| `POST /api/install/code` | a one-time join code (30 min) → `{"code", "expires_in", "url", "command", "command_full", "command_windows"}`; `command` is `curl -fsSL <url> \| bash` (light install), `command_full` with `?full=1` (full, with the administrator password), `command_windows` is `irm <url>/ps \| iex` (PowerShell, light); `409` when there are no install scripts next to the agent |
| `GET /api/install/status?code=` | only for the device that created the code: `{"state": waiting\|downloading\|joined, "server": {host, port, id, name, pair_code, version} \| null, "downloads", "expires_in"}` |
| `GET /i/<code>[?full=1]` | without a token: a bash script that downloads the bundle and runs `install.sh` with `JOIN=<url>` |
| `GET /i/<code>/ps` | without a token: a PowerShell script that downloads the bundle (`tar` from Windows 10+) and runs `install.ps1` with `MP_JOIN=<url>`; `409` when the server has no `install.ps1` |
| `GET /i/<code>/bundle.tar.gz` | without a token: the agent from this server (`server/*.py`, `web/`, `install*.sh`, `uninstall.sh`, `install.ps1`, `uninstall.ps1`; no venv and no APK) |
| `POST /api/install/join` | without a token, from the new agent (`--join`): `{"code", "id", "name", "port", "pair_code", "version"}`; the address is taken from the connection. Uses up the code |

Codes live in the agent's memory (a restart clears them). A bad, used or expired code gives `403`, and after 10 bad
attempts per minute `429`. After the new server registers, the code lives for at least another 10 min (as long as
the pairing code is valid), so the phone has time to collect it.

## Player on the computer (mpv)

| method and path | description |
|---|---|
| `POST /api/player/open` | `ref` + optionally `start` (seconds); or a video from another server: `{"url", "subs": [url…], "title", "start"?}`. Agent 1.13+ (`features.player_sub_lang`): `sub_lang`, the phone's last subtitle choice: a language (the first subtitle track in it is selected) or `"off"`. Agent 1.13.3+ (`features.player_audio`): `audio`, the phone's remembered audio choice `"kind|lang"` (`lector\|pl`, `original\|`, `\|en`; kind from the track title: lector, dubbing, original, description, commentary); the matching track is selected once the file is loaded, as the phone's player does; agent 1.14.2+: a library video gets its recognised name as mpv's title (`player/status` `title`: "Series · S2 E3", "Film (1968)") instead of the file name |
| `GET /api/player/status` | `running`, `title`, `path`, `pos`, `duration`, `paused`, `volume`, `muted`, `fullscreen`, `sub`, `audio`, `tracks[]` (`id`, `type`, `title`, `lang`, `codec`, `selected`, `external`, `default`, `forced`, `demux-channel-count`, `demux-w`, `demux-h`) |
| `POST /api/player/cmd` | `{"cmd", "value"?}`, commands below |

Commands:
- playback: `toggle_pause`, `pause`, `play`, `seek` (s, relative), `seek_to` (s), `stop`;
- picture and sound: `fullscreen` (toggles without `value`), `volume`, `volume_rel`, `mute`;
- tracks: `track` (`{"type": "video|audio|sub", "id": N|"no"}`), `sub_cycle`, `audio_cycle`, `sub_delay` (s).

## Subtitles

| method and path | description |
|---|---|
| `GET /api/subs/list?<ref>` | subtitles next to the video: `name`, `lang`, `ext` (a text `.sub` is listed as `srt`: `/sub` serves it converted); agent 1.9+: `fit` `{"verdict": "good"/"unsure"/"bad", "z"}` when the file was assessed against the film, plus `manual` (total shift by hand, agent 1.18.7+; a file only shifted by hand has `fit` with `manual` alone); agent 1.18.8+: `weak` (true: "fits" only because it lines up where it is, the frame rate corrected at most) and `verdict: "pending"` with `reason: "incomplete"` for a file waiting for its film to finish downloading; agent 1.12+ (`features.subs_versions`): `default` (true = next to the video, the language's version in use; false = another version in `Subtitles/` or a torrent's `Subs/`, `name` is then a relative path) and `source` `{"provider", "id", "release"}` for files the agent downloaded; agent 1.18+: `mtime` (epoch s, when the file was last written: a downloaded copy on a phone compares it at a sync point) |
| `POST /api/subs/default` | agent 1.12+: `ref` + `name` of another version → it becomes its language's default (`<name>.<lang>.srt`), the current default moves to `Subtitles/`; → `{"name"}`. 409 when the current default belongs to a seeding torrent |
| `GET /sub?<ref>&name=[&vtt=1]` | the subtitle file. A `.srt` always comes as UTF-8 SubRip, also when the file is really MicroDVD, MPL2 or TMPlayer (often cp1250). With `vtt=1` the agent converts it to WebVTT (for `<track>` in the browser) |
| `POST /api/subs/search` | `ref` + `languages: "en,pl"`, optionally `title` and `year` (manual correction) → `query`, `title`, `year`, `providers`, `results[]` (`id`, `provider`, `lang`, `release`, `score`, `hash_match`, `hi`, `title_match`), `hidden`. With `"async": true` it returns `{"job"}` right away. Agent 1.17.2+: without `title`, when neither the file's hash nor its name finds subtitles of this title, one more round (`round: 2` in the job) asks by the catalog's titles (IMDb's, English and Polish Wikidata labels), year and IMDb id; a result matched by IMDb id counts as `title_match`. The task "download missing subtitles" uses it too. Agent 1.17.3+: each result also has `downloads`, `machine` (machine or AI translation), `trusted` (trusted uploader), `rank` (the uploader's rank, when given), `fps`, `fps_off` (the subtitles declare a frame rate other than the video's) and `imdb` (the film or series the provider files them under); results are sorted by language, then not machine-translated, hash match, same frame rate, score, trusted, downloads (`mp_subs.rank_key`; 1.17.5+: among hash matches a provider without a download quota, e.g. NapiProjekt, before OpenSubtitles), and the automatic download skips machine translations while anything else is left |
| `POST /api/subs/job/stop` | `{"id"}`: "That's enough", don't wait for slow providers and skip the second round |
| `GET /api/subs/job?id=` | progress: `phase` (`file`/`search`/`match`/`done`), `round` (2 = title from `[brackets]`), `query`, `matched`/`total`, `providers` (`state`: `pending`/`running`/`done`/`skip`/`error`, `count`, `error`, `secs`), `elapsed`, `done`, `result` or `error`. Agent 1.46+, for downloads and re-timings: what the job is for (`kind`: `download`/`retime`, `lang`, `provider`, `sub`: the result's id or the file's name), `ended`, and in phase `fit` while the film's sound is analysed `pct` and `eta` (seconds left, missing until it can be told) |
| `GET /api/subs/jobs?<ref>` | agent 1.46+ (`features.subs_jobs`): `{"jobs"}`, this video's downloads and re-timings, running or ended in the last half an hour, the newest first, each as in `/api/subs/job`. A client that stopped waiting (or another one) finds them again; the job never depends on somebody asking about it |
| `POST /api/subs/download` | `ref` + `id`, `provider`, `languages` (and the same `title`/`year` as for the search) → `{"name", "provider", "release"}`; agent 1.12+: the new file becomes the default and the previous default of that language moves to `Subtitles/` (nothing is overwritten; downloading the same subtitles again reuses that file). Agent 1.12.1+: MPL2, MicroDVD and TMPlayer subtitles (NapiProjekt gives MPL2) are saved as a real SubRip `.srt`. If the video is playing in mpv, the subtitles are turned on right away. 422 when the file is empty (all cues at zero time or blank). Agent 1.9+ (`features.subs_fit`): the file is then fitted to the film's speech; with `"fit": "wait"` the response carries `fit` `{"verdict", "z", "ratio", "offset", "changed", "name", "locked"}` (agent 1.18.8+: also `weak`; agent 1.19.1+: `cuts` `[[minute, offset s], …]` when 10-minute pieces fit at different offsets, the copy is cut differently, verdict "unsure"; while the film is still downloading `{"verdict": "pending", "reason": "incomplete", "error"}`: nothing is fitted then, the agent fits the file once the torrent is complete; a fit that failed is `{"verdict": "error", "error"}`) (the first time for a film its whole sound is analysed: from half a minute to a few minutes for a big file on a slow disk; `name` may change when a `.sub` became `.srt`), otherwise `fit: {"verdict": "pending"}` and it happens in the background. Agent 1.12.1+ (`features.subs_download_job`): the file is written and fitted in a temporary folder and only then placed next to the video, so a player never sees it unfitted; with `"async": true` the response is `{"job"}` at once and `GET /api/subs/job?id=` shows `phase` `download` → `fit` → `done` with the same `result` (the app shows "Downloading…", "Fitting…"). Agent 1.46+: the same download asked for again while it runs returns the running job's id |
| `POST /api/subs/fit` | agent 1.9+: `ref` + `name` of a subtitle file next to the video → the same `fit` object (agent 1.12.1+: `by` = `embedded` when the video's own subtitle track was the reference, `speech` otherwise); a file of a torrent in the client is only assessed (`locked`) |
| `POST /api/subs/retime` | agent 1.20+ (`features.subs_retime`: this computer has Whisper): `ref` + `name` → re-times the file with Whisper cut by cut and rewrites it in place (the original kept) → `{"verdict": "good", "by": "whisper", "tempo"` (% speed difference), `"offset"` (s, the first stretch), `"cuts": [[film minute, change s], …]`, `"alone"` (lines given their own time), `"matched"`, `"lines"`, `"error"` (median s against the words heard), `"heard"` (minutes listened to), `"device"` (cuda/cpu), `"secs"`; agent 1.40+: `"lam"` (the cost of a cut chosen for this film), `"held_out"` (share of heard lines left out of the fit that it predicts within 1 s), `"agree"` (share of heard lines within 1 s of the result; under 0.8 the file is left as it was), `"whole"` (true: the whole film was listened to); agent 1.43+: `"refined"` (null when the second pass didn't run; else `{"probes"` (gaps heard by the subtitles, at most 12), `"phrases"` (lines heard as a phrase of 3+ words), `"before"`, `"after"` (share of them shown 0-1 s before their phrase), `"kept"` (false: the first pass stands)} or `{"error"}`)} or `{"verdict": "error", "error"}` (torrent file, film downloading, too few lines recognised…). Takes 1-3 minutes on a GPU; `"async": true` → `{"job"}`, `/api/subs/job` shows `phase: "retime"`, `heard`, `device`. A fit that comes out "unsure" starts this by itself (`fit.retime: "pending"`), agent 1.39.2+ also a "bad" one of a file this agent downloaded (subflow `whisper_bad`); config `"whisper": {"auto": false}` turns that off. Agent 1.39.2+: a file in the film's language becomes the film's baseline (`/api/subs/auto`), so translations fit to it. Config `"whisper"`: `python` (default `~/.local/share/magneticplayer/whisper-venv/bin/python`), `device` (auto/cuda/cpu), `model_en`, `model`, `lead` (s a line shows before the speech, 0.15), `extend` (s a line may stay longer, 0), agent 1.43+ `refine` (`hard`: the second pass only when the whole film was heard, `always`, `never`) |
| `GET /api/subs/auto?<ref>` | agent 1.21+ (`features.subs_auto`): the automatic subtitles of one video → `{"settings", "queued", "running", "baseline": {"lang", "name", "by": "rhythm"\|"whisper"\|"embedded", "verdict", "cuts", "at"} or null, "result"}` (`result`: the last run, `{"lang", "baseline", "target": {…as /api/subs/fit with "by": "baseline"}}` or `{"error"}`) |
| `GET /api/subs/list?…&want=pl` | agent 1.21.3+ (`features.subs_want`): the player's subtitle language; when the film has no subtitles in it fitted to its baseline yet, they are prepared first (in the background, ~10 s; the list answers at once as before) |
| `POST /api/subs/auto` | agent 1.21+: `ref` (+ `force`: a new baseline) → runs it now: a baseline in the film's language, then the target language fitted to it (see architecture.md, "Automatic subtitles after a download"); `"async": true` → `{"job"}` (`phase: "auto"`). A fit of a file in another language than a film's baseline (`/api/subs/fit`, a download) returns `{"verdict", "by": "baseline", "hypothesis": "copy"\|"release"\|"lines", "score", "lift", "lifts", "chance", "cuts", "changed"}` |
| `POST /api/subs/shift` | agent 1.12.1+ (`features.subs_shift`): `ref` + `name` + `by` (seconds, + later, - earlier) → the file is rewritten (the original kept the first time), mpv playing the video reloads it; → `{"name", "manual"}` (total shift by hand, also in `subs/list` `fit.manual`). 409 for a seeding torrent's file |
| `GET /api/config/app_updates` | `{"mode": "auto"\|"manual", "last_check", "last_error", "published": {"version_code", "version_name"}}`: the phone app from GitHub releases |
| `POST /api/config/app_updates` | `{"mode": "auto"\|"manual"}`; switching to `auto` checks right away |
| `GET /api/config/shrink` | `{"encoder": "auto"\|"cpu"\|"gpu", "auto": "cpu"\|"gpu" (what auto resolves to), "while_watching": "continue"\|"pause", "detecting", "encoders": [{"id", "label", "note", "bframes"}]}`: the encoder for shrinking and what happens while somebody watches (agent 1.7+, also in `features.shrink_encoder` / `shrink_while_watching`) |
| `POST /api/config/shrink` | `{"encoder"?, "while_watching"?, "when_idle"?, "idle_minutes"?, "max_cpus"?, "pause_files"?, "busy_cores"?}` → the same as GET; a bad value is a 400 and changes nothing; `null` puts a setting back to its default. Agent 1.37+: the "only when idle" settings, see below the table |
| `GET /api/config/agent_updates` | `{"mode", "supported", "version", "available", "state": "idle"\|"downloading"\|"waiting"\|"installing"\|"failed"\|"error", "waiting_for": "stream"\|"conversion", "last_check", "last_error", "last_result": {"version", "ok", "error", "time"}}`: the agent's own updates (agent 1.6+) |
| `POST /api/config/agent_updates` | `{"mode": "auto"\|"manual"}`; switching to `auto` checks right away |
| `POST /api/agent/update` | check now and install a newer agent at the next quiet moment (also a version that was rolled back before); 409 where unsupported |
| `GET /api/config/opensubtitles` | `api_key` (whether set), `username`, `password` (whether set) |
| `POST /api/config/opensubtitles` | `{"api_key"?, "username"?, "password"?}`; empty fields don't overwrite saved ones |

Agent 1.37+ (`features.shrink_when_idle`, true while it is on): background encodes (compress, Encode, shrink, re-encode,
sound fix and the after-download shrink step; not "for Chromecast" versions) can run only when the computer is otherwise
idle. GET adds `when_idle` (bool, default false), `idle_minutes` (0-1440, default 15: the computer must have been idle
this long before an encode starts or goes on after a stop), `pause_files` (up to 20 absolute paths; while any of them
exists the computer counts as busy), `max_cpus` (1-`cpus`, default half of the logical processors: the encode and its
decode check never get more, by CPU affinity, whole cores first and cpu0's core last; libsvtav1 gets a matching `lp`,
x265 `pools`), `cpus` (logical processors), `busy_cores` (default 0.5: on Linux, processes other than the encode and the
agent using more than this many cores averaged over the last minute make the computer busy) and `cpu_check` (whether
this system measures the processor load; elsewhere only the pause files count). A busy computer stops a running
encode at once (SIGSTOP; the task's `note` says why, `paused` is true) and keeps the next file from starting; it goes on
after `idle_minutes` of continuous idleness. `max_cpus` applies only while `when_idle` is on.

