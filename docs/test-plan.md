# Test plan for the next release

What changed since the last tag (`v1.261119.2015`) and has to be checked on real hardware before tagging, plus
wishes noted while testing. Tick an item only after seeing it work (a screenshot on the phone, the TV itself, the
agent's log). Examples use any series with several episodes in one folder and a film outside it.

Legend: `[ ]` to test, `[x]` verified (date, how), `[!]` found broken (what), `[idea]` noted, not built yet.

## Phone player

- [ ] Opening the subtitle sheet (CC) pauses the video; closing it plays on. The same for ExoPlayer's gear menu
      (audio track, speed).
- [ ] Downloading subtitles shows "Downloading…" then "Fitting…" on the row; the file appears only once fitted
      (never an unfitted version on screen first).
- [ ] NapiProjekt subtitles: named after the provider, never a hash; they load (SubRip, not `.mpl`).
- [ ] "Sync while watching" in the sheet: ±0.1/±0.5 s, Reset and Done over the picture; the shift is visible at
      once; 8 s without a tap saves it; reopening the video keeps the shift.
- [ ] A manual shift carries to the next episode's subtitles from the same provider in that folder.
- [ ] The language picked last (e.g. Polish) starts the next video; "Off" is remembered too.
- [ ] Same series, an episode without subtitles in that language: they download on their own with a toast.
- [ ] Another film without them: the bar "No subtitles in <language> — Download / No" for 12 s, playback goes on;
      "Download" fetches and turns them on, "No" hides it.
- [ ] From halfway through an episode the next one's subtitles are fetched (agent log), the same provider first;
      the next episode starts with them on.
- [ ] Embedded tracks: titles like "Spanish (Latin America)", "for the hard of hearing", "forced".

- [x] Audio: the note icon next to CC appears only with two or more audio tracks; the sheet groups tracks by language
      with the kind (lector, dubbing, audio description, commentary, original), title, channels and codec; the video
      pauses while it is open; a pick switches the track at once. (2026-11-19, emulator, v1.261119.2229, a 3-track anime file: EN 5.1, EN commentary, JA). Not yet: a file with PL lector.
- [ ] The next episode (same folder) and other videos start with the same kind of track (e.g. "original" on a file
      with PL lector + EN); a file with one track is left alone.
      Same folder: [x] JA picked in E03, E02 started with JA (2026-11-19, emulator, v1.261119.2229, a 3-track anime file: EN 5.1, EN commentary, JA). Other folders and lector files: not yet.

## Screen, TV, Chromecast

- [ ] Chromecast: the subtitles in the language picked last are on; with "Off" none are on (but can be picked).
- [ ] Samsung (DLNA): the same (CaptionInfo with the right file); with "Off" no subtitles.
- [ ] mpv on jmpc (same server and from another server): `sub_lang` picks the language, "off" turns them off.
- [ ] Missing subtitles before sending: in the same series fetched on their own (progress in the "Opening…"
      dialog); another film asks "No subtitles in <language>" with Download / Without subtitles.
- [ ] Remote: "Skip intro" while the intro plays (series with intro detection) jumps past it.
- [ ] Remote: "Next episode" starts the next one on the same target with the subtitles.
- [ ] From the credits (or the last 10 s): the countdown card on Remote and the notification "Next episode in N s"
      with Play now / Cancel; pausing stops it; seeking back hides it; at 0 the next episode starts.
- [ ] The countdown works with the phone locked (Chromecast via the Cast SDK, Samsung, mpv).
- [ ] Sending from the phone player to a TV mid-series carries the queue.
- [ ] Something else started on the TV (another phone, YouTube): our queue forgets itself, no surprise episode.

## Phone as the source (downloaded copy, computer off)

- [ ] A copy downloaded after this release keeps the fitted subtitles, intro/credits and the episode list
      (check the copy's subtitles after a shift or a new download on the computer: they follow).
- [ ] Computer off: TV fed by the phone shows the subtitles in the chosen language, "Skip intro" and the
      countdown work; the next episode is one that is also downloaded.
- [ ] Phone player on a downloaded copy without the computer: "Skip intro" and the next-episode card use the saved
      intro/credits.

## Without a network (outside, Wi-Fi off)

- [ ] Reported: playing something from "On the phone" outside seemed to fail ("the phone refused"). Reproduce in the
      emulator (download a short video, then `svc wifi disable` / `svc data disable`): the player must start from
      the phone's disk, with the saved subtitles, without errors or long waits.
- [x] Found 2026-11-19 on the emulator (v1.261119.2229): a watching buffer of an MKV did not start offline
      ("Playback stuck buffering and not loading", black, 00:00): the player reads the index (Cues) at the file's end,
      and buffers held only the start. Fixed: the buffer (and a download, before the rest) takes the last 4 MB first.
      [x] 2026-11-19, emulator, v1.261119.2327: an MKV episode watched ~1 min online (the new build took the tail first),
      then airplane mode: it plays from "On the phone" (picture, 24:11 duration). An episode buffered by an older build
      (no tail) still sticks: watch it once online to fix it.
- [ ] No "No subtitles, download?" bar and no auto-fetch attempt when the computer cannot be reached.
- [ ] The app's other tabs without the computer: no error dialogs piling up, a clear "not reachable" state.

## "On the phone": selection

- [x] A long press on a card starts selecting (checkbox, buttons hidden); a tap (de)selects; Back ends it. (2026-11-19, Pixel, v1.261119.2158)
- [ ] The bar: "N selected · size", "Watched" adds the watched ones, select all / none, delete with
      "Delete N videos from the phone? That frees X. The videos stay on the computer."
- [x] Two or more videos of one folder are grouped under the folder's name in episode order; the header's
      checkbox selects the whole group. (2026-11-19, Pixel, v1.261119.2158)
- [ ] Group headers show the size and how many are watched; a tap folds/unfolds, groups over 6 start folded.
- [x] The list/cards icon at the top switches to one line per video (2026-11-19, Pixel, v1.261119.2229); [ ] tap plays,
      long press selects, remembered after a restart.
- [x] (fixed after v1.261119.2229; seen 2026-11-19, Pixel, v1.261119.2306) single videos sit under "Other videos" when there are groups (before, under a
      group they looked like its part); a group of videos lying directly in a library folder carries that folder's
      name (was an empty "(2)"); "Season 1" gets the series' folder before it ("Breaking Bad · Season 1").

## Catalog and Remote

- [~] "Continue watching": a series whose episode was watched to the end stays, labelled "Next: S1 E5" (label seen
      2026-11-19 on the Pixel, v1.261119.2229: "Next: S1 E3"); after its
      last episode it leaves the row; a film watched to the end leaves it.
- [ ] Remote, the screen pill's menu (two or more screens): each screen with "online"/"asleep", "Wake" on an asleep
      one with a known MAC picks it and wakes it.
- [ ] The top switcher's Wake on a screen-only server no longer makes it the file server.
- [ ] Series screen, the download icon by "Episodes": this season / from the next episode to the end / the whole
      series / extras, counts and sizes without what is already on the phone, the deletion rule for the batch
      (default "manually only"), free space on the phone (Download greyed out when it does not fit); the episodes get a
      "downloading" / "on the phone" icon.
      2026-11-19, Pixel, v1.261119.2229: the dialog, its options, counts, rule chips and free space [x] (not started).
      Found: complete watching buffers counted as missing and had no icon; fixed after it (a buffer holding the whole
      video counts as on the phone and is pinned with the batch's rule without downloading).
      [x] 2026-11-19, Pixel, v1.261119.2306: buffered E1/E2 show the "on the phone" icon, the dialog says "4 episodes,
      5.9 GB · 2 already there" for the season (not started).

- [ ] Audio on the computer's screen (agent 1.13.3): a film/episode sent to mpv starts with the audio track picked
      last on the phone (the same folder's choice first: "lector", "original", a language); the Remote's "Audio"
      opens the same sheet as the phone's player (tracks by language, kind, channels, codec) and the pick there is
      remembered too (the next episode on the phone or the screen starts with it).
      [x] 2026-11-20, jmpc, agent 1.13.3 via the API: a dual-audio MKV (English default, Japanese second) opened with
      `audio: "|ja"` plays the Japanese track, with `"|en"` the English one. [x] 2026-11-20, Pixel, v1.261119.2356: the
      Remote's "Audio" on jmpc shows both tracks under English / Japanese (title, 5.1 / stereo, codec: both AAC in
      this file, checked with ffprobe), picking Japanese switches mpv to it. [ ] The phone sending the remembered
      choice when it opens the next video on the screen.

- [x] Catalog, Discover: a row "Because you watched <title>" after "Continue watching", from the title watched last
      (a film finished too), with titles like it on the disks (the same match as "Similar" on a title's screen) minus
      what was watched; hidden with fewer than 3. (Emulator, v1.261119.2356: hidden, its only watched item is an
      unrecognised folder.) 2026-11-20, Pixel, v1.261119.2356: the row after a watched series shows three titles
      with their reasons (shared cast).

## Magnets

- [ ] A magnet without `dn=` (agent 1.13.1): the card says it waits for the name; once the client has the metadata
      (≤ ~20 s after it arrives) the agent recognizes it and, when sure, moves it to its folder (journal: "unnamed
      magnet recognized"); the card shows "Recognized: moving…" or the unsure folder with "Change"; closing the card
      early still gets it placed.
      - 2026-11-22, agent 1.17.6 on jmpc, offline: `place_unnamed` with a stub torrent client and the real IMDb index
        and folders: a public-domain film (high) moved to a "films" folder, a series (medium) and a junk name (low)
        stayed with the guess saved, a torrent still named by its hash kept waiting; `/api/library/guess` for a name
        that is only the hash returns no title, so the card keeps waiting. Not seen with a real client and the app.

## Library screens

- [x] The bottom bar starts with Library, then Downloads, On the phone, Remote, Settings; the app opens on Library (2026-11-19, Pixel, v1.261119.2158);
      [ ] a server without a library (downloads only) opens on Downloads.

- [ ] "Empty trash": the disks and the trash refresh right away (no 501 after it).
- [ ] Finished and cancelled tasks have "Remove from list"; a running one does not.
- [ ] The refresh icon on the disks screen re-reads free space, the trash and the tasks.

- [ ] "Download missing subtitles": in a film's ⋮ menu (library, catalog), "Missing subtitles for the series" on a
      series' episode, the subtitles icon in a folder, "Get subtitles" on the disks screen. Languages to pick, a preview
      of what lacks them (a folder/library) or a snackbar with the count (a film/series); the task in Tasks downloads
      and fits one by one, `note` per video; videos that already have the language (file or track) are left out.
      [x] 2026-11-19 (emulator, v1.261119.2306): "Get subtitles" shows on the disks screen; library preview with EN:
      1614 items with the missing language and folder (not started).
      Agent 1.13.2: a sidecar without a language in its name ("Film.srt") counts by its text's language (common words);
      [x] checked on jmpc's files (en/pl/fr/es/de/nl/cs right, Danish/Finnish left unsure) and by the plan API: a
      film with an untagged Polish .srt is gone from the "pl" list and still on the "en" one.
      Found 2026-11-19: "Get subtitles" missing on the disks screen although the agent had `subs_get_task` — the app
      read capabilities once per process, and screens kept the older copy. Fixed: capabilities are re-read when the
      agent's version (from ping) changes, and `Api.srv` is refreshed by `info()`. Check again after an agent update.

- [ ] Catalog without the server: after one visit the catalog is kept on the phone (`files/catalog/<server>.json`);
      with the server off (or the phone away) Library still opens on Discover/Browse with a bar "Server unreachable ·
      the catalog as synced <when>", a downloaded film plays from it; Folders and the disks say the server is
      unreachable. Back online the bar goes and `?since=` refreshes it (an unchanged catalog: one small answer).
      Episode lists and downloaded marks: the item below. Positions need no sending back: they live only on the
      phone (watched offline = already saved where the catalog reads them).
      [x] 2026-11-20, emulator, v1.261119.2356: airplane mode, app restarted: Library opens on Discover with the bar
      ("synced 0 minutes ago"), drawn covers, "Continue watching" plays the buffered MKV episode offline.

- [ ] Moves are journalled (agent 1.14.0, `GET /api/library/moves?since=`): after "Free up" / load balancing moves
      a series to another disk, the phone (on its next catalog sync) keeps its positions, "watched" marks, the
      folder's audio choice and subtitle shift under the new place: "Continue watching" still shows the series.
      Downloaded copies keep their old key (they still play from "On the phone"). Moves made before the app update
      are applied on the first sync after it.
      [x] 2026-11-20, jmpc, agent 1.14.0: the journal endpoint answers (empty before the first move).
      [x] 2026-11-20, jmpc, agent 1.14.0: after the first folder of a load-balancing task finished, the journal
      lists it (from folder 8 to folder 1). [ ] The phone re-keying its positions with it.
- [ ] A shrink item checks free room first (agent 1.14.0): on a full disk it fails at once with "not enough room on
      the disk: about X MB needed, Y MB free (the trash … may hold old originals)" instead of running ffmpeg into
      ENOSPC (a task with 644 old-format files ran into a full disk: 457 items failed that way, one by one).
- [ ] The app polls the server (ping, access requests, tasks, uploads) only while it is on screen: before, a foreground
      service (the Remote's session, downloads) kept the process alive and the loop pinged every 5 s in the background.
      Back after more than 30 s the header and Library say "Connecting…" until the first answer, not "asleep" /
      "unreachable" from the old state.
- [ ] Task polling (agent 1.14.1): found 2026-11-20 on jmpc, the Pixel on an older build sent ~60 kB/s with the screen
      locked: `/api/tasks` every 15 s for the "task finished" notification, 459 kB each (one finished task with 644
      files). Now the ping carries the latest finish time and the list is read (without items, `?brief=1`) only when
      it changes; the disks screen reads the brief list every 2 s and an opened task card fetches its own items.
      Check: the notification still comes when a task finishes; the items of a task show when opened.
      [x] 2026-11-20: jmpc agent 1.14.1, `?brief=1` 1.9 kB instead of 459 kB; Pixel v1.261120.0804: the disks screen
      shows the item counts ("644 pozycje"), an opened card lists its items with their errors.
- [ ] Following tasks (the user's wish, 2026-11-20): a task started on this phone shows an ongoing progress
      notification ("45% · <item>", the bar), updated once a minute with the app in the background and every 15 s on
      screen; when it ends, the "finished" notification replaces it. Another phone gets nothing unless it taps
      "Monitor" on the task card (then the same notification; "Stop monitoring" ends it). Server asleep: "Server
      unreachable, trying again every minute", gives up after about an hour.
      [x] 2026-11-20, Pixel, v1.261120.0826: "Monitor" on the running move (another device started it) turns into
      "Stop monitoring"; the notification "Zwolnij Filmy – archiwum (TOSHIBA)", "39% · ANIME", bar 39/100, "jmpc";
      in the background the service reads `/api/tasks?brief=1` once a minute (08:49:24, 08:50:25 in the journal).
      Found with it: the screens' own polling loops (disks screen every 2 s, catalog and moves every minute, wish
      list every 30 s, and the Remote, Chromecast, DLNA, torrent files) kept running in the background while a
      service kept the process alive. Fixed after it: they all wait until the app is on screen again.
      [x] 2026-11-20, Pixel, v1.261120.0851: app sent to the background (Home) with a followed task: for 3 minutes
      the only requests from the phone were `GET /api/tasks?brief=1` at 09:06:54, 09:07:54, 09:08:54, 09:09:54.
- [ ] Library offline, continued: a series' episode list opened once online opens offline too (kept per server);
      covers of titles with a complete copy on the phone get a "downloaded" mark (a series: any episode).
      [x] 2026-11-20, Pixel, v1.261120.0826: Loki opened once online, then Wi-Fi off ("Działa 0 z 2 serwerów"): the
      title screen and its episode list (Season 1/2, E1–E5…) open from the phone.
      Found: no mark on Loki / Breaking Bad although whole episodes are on the phone: they are watching buffers, and
      the mark only counted finished downloads. Fixed after it (a buffer holding the whole video counts, as in the
      episode list). [ ] Check the marks again.
      [x] Cold start (force-stop, Wi-Fi off, mobile data on), 2026-11-20, Pixel, v1.261120.0826: the catalog (404/41,
      Continue watching) comes from the sync; the series screen and its episode list open; a whole episode plays
      from "Na telefonie" and from the episode list ("Cały film na telefonie · działa bez sieci", HEVC hardware,
      subtitles; picture and sound confirmed by the user).
      Found: no covers on a cold start (placeholders only): they were in the process memory before, not on disk.
- [~] Folders: a folder's ⋮ menu has "Move to another library folder…" (the other library folders, the same tag
      first; it shows the move preview and starts a task) and "Delete to the trash…" (the trash preview).
      [x] 2026-11-20, Pixel, v1.261120.0804: the menu on a film folder, the dialog lists the other folders with tags,
      the "filmy" ones first (cancelled; the previews not opened).
- [ ] Chromecast and the audio choice (agent 1.14.0, `convert_audio`): "Prepare" for a dual-audio film converts with
      the audio track picked last (the folder's choice first), not always the Polish/first one; the variant then plays
      on the Chromecast with that language.
      [x] 2026-11-20, jmpc, agent 1.14.1 via the API: a synthetic MKV (English AC3 440 Hz default, Japanese AC3
      1760 Hz) converted with `audio: "|ja"` gives a variant with one AAC track tagged jpn at 1760 Hz. [~] From the app
      (2026-11-20, Pixel, v1.261120.1424): "Przygotuj" on an MPEG-4 film with English and Japanese AAC, the folder's
      last choice Japanese: the variant came with Japanese ("Dźwięk w niej: japoński"). Not cast to the TV; removed.

## "All servers" (two or more servers with files)

- [ ] The top switcher has "All servers" at the top; picked, the header says "All servers ▾" with "N of M servers
      on". Picking one server leaves All. "Wake all" when two or more are asleep with a known MAC.
      [x] 2026-11-20, Pixel, v1.261120.0804 (jmpc + the laptop): the row with its subtitle, the header "Wszystkie
      serwery ▾ / Działa 2 z 2 serwerów", Downloads chips (jmpc, Laptop) switch the list and All stays on.
      Found: the merged catalog counted 387 films / 35 series against 404 / 40 on jmpc alone: copies of one title on
      the same server were folded too. Fixed after it (only other servers' copies fold). [ ] Check the counts again.
- [ ] Library in All: Discover/Browse/search over all servers at once; a title on two servers shows once (the better
      copy: resolution, Polish audio), the cover says the server and "+1", the title screen lists "On servers" with
      each copy's quality, playing picks the copy's server. Continue watching and positions stay per server.
- [x] 2026-11-20, Pixel, v1.261120.0826: the counts are right (404 films · 41 series = jmpc + the laptop's one);
      Folders without chips, "Na jmpc" / "Na Laptop" sections, the laptop's folder opens and All stays on.
- [ ] Downloads in All: a row of server chips on top, one server's list at a time. Folders in All: every server's
      library folders in one list, each server under its name; opening another server's folder keeps All on (the
      user, 2026-11-20: chips there made no sense with "All" picked).
- [ ] With the active server asleep and another one on, Library in All doesn't show the asleep pane.

- [ ] Trash on a full disk (agent 1.14.2): a disk under 5 % free sends a shrink's original to another disk's trash
      (`.mp-trash/<date>/<source folder name>/…`) and moves its own older trash days there before an encode.
      [x] 2026-11-20, laptop, unit check with a faked full disk (scratchpad vs ~/.cache): original moved, own trash
      used when there is room, an old trash day moved to make room. [ ] On jmpc with a real run.
- [x] Shrink decode check (agent 1.14.4): only the video decoder's complaints reject a result. Found 2026-11-20 on
      jmpc: the old-format run of one series' S2 extras + S4E08-09 failed 4/4 with "doesn't decode cleanly"; the
      result's picture decoded clean, the only line was "[mp3float] Header missing" from the copied MP3 audio (already
      damaged in the original). The first failing line is now logged. [x] Rerun of the 4 items on jmpc
      (2026-11-20, agent 1.14.4): 4 done, 0 errors, 1033 → 657 MB; a frame at 20:00 matches the original, same length. Also the 2 files of an older run rejected the same way: done, 0 errors, 676 MB saved.
- [x] Shrink: an item that would leave its disk under the 5 % reserve, with no other disk able to take the original,
      isn't started: "dysk zszedłby poniżej rezerwy 5%…" in the task's errors (agent 1.14.3). Unit check on the laptop (fake disk
      usage, 2026-11-20): refused with no other disk, passes when another disk has room. [x] Real disks (2026-11-20,
      laptop, two 1 GB ext4 loop images via udisks, a throwaway agent 1.14.5): with only disk A in the library the item
      was refused with that error; with disk B added it ran, the original went to A's own trash. Not on jmpc's disks.
- [x] "All servers" header: Wake / Sleep name the server they act on ("Obudź jmpc"; several asleep: "Obudź wszystkie";
      several awake: "Uśpij…" opens a list), no longer the hidden active server only. (2026-11-20, Pixel, v1.261120.1000) Seen: "Uśpij jmpc" with the laptop active; offline "Obudź wszystkie". The "Uśpij…" list (two awake servers with power control) (2026-11-20, Pixel, v1.261120.1336): laptop power control switched on for the test, "Uśpij…" opened a list "jmpc / Laptop" (nothing picked; setting restored).
- [x] Cancelling a running task asks first ("Przerwać …?", "Niech działa"); "Monitoruj" moved under the progress,
      with a bell icon. The shrink preview says the space comes back only after the trash days. (2026-11-20, Pixel, v1.261120.1000) Dialog seen, "Niech działa" kept the task running; Monitoruj with a bell under the progress.
- [x] Offline, a video with nothing of it on the phone: a dialog "Nie ma go na telefonie" (not downloaded, the server
      doesn't answer) and back, instead of a player at 00:00 reconnecting for a minute. Also from the Discover hero.
      A buffered video offline no longer waits for the server's subtitle list. (2026-11-20, Pixel, v1.261120.1000) From the Discover hero, Wi-Fi and data off after a force-stop; OK closes the player.
- [x] Player: a spinner from opening until the first picture and while buffering. (2026-11-20, Pixel, v1.261120.1000) Seen in a screen recording while a local x265 episode opened.
- [x] Resume starts at the keyframe before the saved position (then seeks are exact again): picture and sound start
      together. Check on an x265 episode resumed mid-way (before: sound ran while the picture stood still). (2026-11-20, Pixel, v1.261120.1000) Recording of a resumed x265 episode: the picture moves from the first frames.
- [x] Episode list: "Na telefonie" / "Na telefonie do 90%" / "Pobiera się na telefon" under the episode's title, in
      the accent colour (the grey icon at the end read as "watched"). (2026-11-20, Pixel, v1.261120.1000) "Na telefonie" and "Na telefonie do 90%" seen; "Pobiera się" not exercised. (2026-11-20, Pixel, v1.261120.1424) "Pobiera się na telefon" under the six episodes of a season being downloaded (removed afterwards).
- [x] "Move to…": each target folder shows its disk's free space. "On the phone" header shows the phone's free space. (2026-11-20, Pixel, v1.261120.1000) "wolne 706 GB / 321 GB" per target; "wolne na telefonie 45 GB" in the header.
- [x] Task card: errors once per reason with a count ("457 × brak miejsca na dysku"), ffmpeg's reason without temp
      paths (agent 1.14.2 `error_groups`; older tasks are grouped too). (2026-11-20, Pixel, v1.261120.1000) "457 × brak miejsca na dysku", "2 × wynik nie dekoduje się czysto…".
- [x] "All servers" → Folders: server sections keep the order of the server list (no swap after opening a folder);
      inside a folder a line above the path says "jmpc: Seriale (disk)". (2026-11-20, Pixel, v1.261120.1000) Order kept after opening the laptop's folder; "Laptop: Videos" and "jmpc: Filmy (<disk>)" above the path.
- [x] Remote / jmpc screen: a library video shows its recognised name ("Series · S2 E3", "Film (1968)") instead of the
      release's file name (agent 1.14.2). (2026-11-20, Pixel, v1.261120.1000) Remote and player/status: the film's recognised title with its year (agent 1.14.4).
- [x] A title's screen: "Na serwerach" only with two or more copies. (2026-11-20, Pixel, v1.261120.1000) Single-copy title: no row. (2026-11-20, Pixel, v1.261120.1336) Two copies (a 10-minute cut of a public-domain film copied to the laptop's library for the test): both rows shown.
- [ ] Chromecast version and audio (agent 1.14.2): for a file with two or more audio tracks the cast sheet says the
      version's sound ("Dźwięk w niej: angielski") and, when the language picked since differs, offers "Przygotuj
      ponownie: japoński" (removes the old version, prepares one with the new track).
      [~] (2026-11-20, Pixel, v1.261120.1424) "Dźwięk w niej: japoński" shown. "Przygotuj ponownie" not reached: the
      other film of that folder (to pick English) didn't play on the phone (see the UX notes).
- [x] "All servers", cover cards: the card's own line first, the server after it ("Dalej: S1 E3 · jmpc"), so a cut
      line loses the server, not the episode. (2026-11-20, Pixel, v1.261120.1000) "Dalej: S1 E1 · jmpc".
- [x] Audio sheet (player and Remote): a track's title loses the release's codec/channel claims and a bare language
      ("English: 5.1ch (AC3 640Kbps)" shows nothing extra; "Lektor PL (AC3 2.0)" → "Lektor PL"); the line under it,
      read from the file, says channels and codec. (2026-11-20, Pixel, v1.261120.1424) Phone player, an anime episode with "English: 5.1ch (AC3
      640Kbps)" / "Japanese: Stereo (FLAC 24bit)": rows "Ścieżka 1 · 5.1 · AAC", "Ścieżka 2 · stereo · AAC". Remote not checked.
- [ ] Remote's notification: another app's session (Spotify) left paused on a Chromecast ends our notification and
      foreground service after ~2 minutes (before: 10+ minutes); opening the Remote brings it back. Our own paused
      video keeps its notification.
- [x] Discover hero: a carousel of a few slides ("Nowe na twoich dyskach" ×2, "Podobne do „…”", "Najwyżej oceniany",
      "Na chybił trafił"), in a random order each time, turning every 8 s, swipeable, dots below. (2026-11-20, Pixel, v1.261120.1000) Turns by itself, dots, random first slide. UX note below: it can turn right under a tap.
- [x] "All servers", a title on two servers: "Play" on the hero / title screen and the episode list use the copy this
      phone watched last (its server and position), not always the first copy. (2026-11-20, Pixel, v1.261120.1336) Watched the laptop copy to
      1:56, reopened the merged title: "Odtwórz" resumed the laptop copy at ~2:00. The mark under "Na serwerach" stayed
      on the other copy: fixed below. Episode list not exercised (no series on two servers).
- [x] Downloads in "All servers": with one server that has a torrent client (the usual case) its list shows without
      server chips; chips only with two or more such servers. A true merged list is deferred (each client has its own
      actions and settings). (2026-11-20, Pixel, v1.261120.1000) No chips (only jmpc has a torrent client).

## Since v1.261120.1000 (agent 1.14.5 + the next app)

- [x] Shrink: a copied audio track that doesn't decode cleanly (damaged MP3 frames from an old AVI) is re-encoded to
      AAC instead of copied (agent 1.14.5; the phone's MP3 decoder stops on such frames). (2026-11-20, laptop, throwaway
      agent on a test disk) An AVI with bytes overwritten in its MP3 ("Header missing" ×3), profile `good` (copies
      MP3): "audio track(s) [0] don't decode cleanly, re-encoded", the result has AAC, 0 decoder lines, same length.
      [ ] On jmpc with a real run.
- [ ] Recognition: "<Collection 2> - 03 - <Title>" style names give the film's own title, not the collection's
      (agent 1.14.5, `ITEM_V` 4 re-identifies the catalog). Checked on names only; [ ] covers and years in the app.
- [x] Player: a damaged audio track no longer shows "the phone can't show this picture (HEVC)": a dialog "Telefon
      nie odtworzy tego dźwięku" with "Bez dźwięku" (picture only, same position), VLC, Cancel. Reproduce with the
      season 2 extra whose MP3 audio is damaged in the original. (2026-11-20, Pixel, v1.261120.1336) That extra: the dialog "(MP3)"; "Bez dźwięku"
      plays the picture (239 frames / 10 s, clean frame).
- [x] Player title: the recognised name ("Series · S2 E3", "Film (1968)") from the cached catalog, not the file name.
      (2026-11-20, Pixel, v1.261120.1336) A film: "Title (1956)"; a series extra (no episode number): the series' name.
- [x] Settings → "Okładki na telefonie": none (always from the server), tiny (~1 KB each, blurred, like a message
      preview), full; the usage line; switching to none deletes them, to tiny shrinks them. Offline cold start shows
      kept covers. (2026-11-20, Pixel, v1.261120.1336) "Miniatury": 223 covers / 203 KB after ~3 min; Wi-Fi off + cold start: blurred covers
      in every row. (2026-11-20, Pixel, v1.261120.1424) Back to "Nie zapisuj": the usage line goes away.
- [x] Discover hero: a touch holds the carousel for 15 s; a dark scrim under the text; the label is white on a dark chip.
      (2026-11-20, Pixel, v1.261120.1336) Screenshots every 3 s: the slide stood ~21-24 s after a touch, then turned every ~8 s; scrim and chip seen.
- [ ] "Play on jmpc" from a folder switches to the Remote (the launch no longer dies with the folder screen).
- [x] Server picker: "Wszystkie serwery" reads "Biblioteka, foldery i pobierania ze wszystkich". (2026-11-20, Pixel, v1.261120.1336)
- [x] People's names: well-known actors and directors showed as Wikidata ids ("Reżyseria Q25191"): Wikidata keeps
      their names only as `mul` (one label for all languages). Agent 1.14.6 asks for `mul` and retries empty names
      once per start: on jmpc 26 unnamed → 0 (API). (2026-11-20, Pixel, v1.261120.1424) "Reżyseria Christopher Nolan".
- [x] "All servers": the "Podobne do „X”" slide/row no longer offers X itself (another server's copy, same IMDb id).
      (2026-11-20, Pixel, v1.261120.1424) The row shows other titles.
- [x] "Na serwerach": the mark is on the copy "Odtwórz" will use (the one watched last), refreshed after the player.
      (2026-11-20, Pixel, v1.261120.1424) Mark on the laptop copy watched last.
- [ ] Folders search in "All servers" (or with other servers' folders listed) asks every responding server, results
      under "Na <server>"; a folder of another server opens there (path kept). Before: only the active server was asked
      (an anime series on jmpc not found with the laptop active).
- [ ] Phone player title: an unrecognised catalog item (no IMDb, e.g. a folder that holds many series) no longer names
      the video; the file name stays (was "ANIME").

## Since v1.261120.1424 (agent 1.15.0 + the next app)
- [ ] Damaged sound (agent 1.15.0): the background check (5 min after start, then daily; MP3 and small files first) decodes the sound of videos
      with MP3/MP2/AC3 tracks once, `audio-checks.json`; "Stare formaty" then lists them as "Uszkodzony dźwięk MP3 → AAC,
      obraz bez zmian"; running it copies the picture and re-encodes only those tracks; the film then plays on the phone
      with sound to the end. [x] 2026-11-20, laptop throwaway agent: a synthetic H.264 MKV with damaged MP3 frames found
      by the preview and by the background scan, fixed (AAC, no decoder errors, picture copied, original in the trash),
      a second preview empty. [x] On jmpc, the real files (9, see below). [x] The item line in the app (2026-11-20,
      emulator, v1.261120.1625, English): "Damaged sound MP3 → AAC, picture unchanged · 490 MB" among the old formats,
      with the warning about files not checked yet.
- [ ] Catalog groups (agent 1.15.0): a top folder holding several series (`ANIME/<series>/…`) gives one title per
      series, each with `group`; "Show - 01" / "Show.01." numbering counts as episodes in series folders; "Show.1-25"
      folder names lose the range. [x] 2026-11-20, jmpc via the API: 8 series from the anime folder, 7 recognised;
      no other folder of the library taken for a group. [x] 2026-11-20, Pixel, v1.261120.1530: Browse search finds a
      series from the anime folder with its own title, year, cover and "24 episodes". [ ] Player title.
- [ ] Covers: blurred kept thumbnails (and missing ones) load once the server answers again, without restarting the
      app (one ping per server every 5 s at most, retries 5 s → 60 s). [x] 2026-11-20, Pixel, v1.261120.1530: cold
      start with Wi-Fi off shows the kept "Thumbnails" covers, after Wi-Fi returns the same covers, sharp. The blurred →
      sharp swap itself not caught on screen yet.
- [ ] Covers: picking "Thumbnails" / "Full" in Settings starts saving at once for every server with a cached catalog
      (before, only the next catalog refresh in the Library saved them). Compiled only.

## Since v1.261120.1530 (agent 1.15.2 + the next app)
- [ ] A film downloaded to the phone while its torrent was still downloading into the library: the copy waits for the
      missing pieces ("Czeka na komputer") instead of taking zeros (agent 1.15.2 serves `/lib/` of a torrent in
      progress like `/media/`). Found 2026-11-20 on the Pixel: a 720p film copied in 34 s while the torrent finished
      1.5 min later; "Cały film na telefonie", offline it played to ~80% and then stood black with a spinner (online it
      played, the player falls back to the server on a parse error). [x] 2026-11-20, jmpc, agent 1.15.2, API: a
      public-domain test torrent downloading into a hidden test folder of a library folder: `/lib/` HEAD said
      `X-Ready-End` 37 of 129 MB, `X-Downloading: 1`, `Last-Modified`; a read near the end waited ~4 s for the pieces;
      finished: `X-Ready-End` = size, no `X-Downloading`, a newer `Last-Modified`. Torrent and folder removed.
      [ ] The app's download of a torrent in progress.
- [ ] Stale copies on the phone: a downloaded copy keeps the file's `Last-Modified`; when the file changed on the
      server (torrent finished after the copy, re-encode, fixed sound), the next catalog refresh drops the copy's bytes
      and downloads it again (copies from before: when the file is newer than the download). Covers the broken copy
      above. [x] 2026-11-20, emulator, v1.261120.1625 against jmpc's agent 1.15.2 (a 6 MB synthetic test file in the
      phone-uploads folder, removed afterwards): a copy made by v1.261119.2356 (no stamp), file unchanged → one HEAD
      after the catalog refresh, no download; after `touch` on the server → downloaded again ("Whole video on phone");
      `touch` once more (now with a stamp) → downloaded again. [x] The Pixel's broken copy (2026-11-20,
      Pixel, v1.261120.1625): after the install one HEAD, no download; with Wi-Fi off the copy says "Whole film on the
      phone · works offline" and plays at 90% (paused frame looked at). Whether it was re-downloaded by itself or was
      already whole before the fix isn't known.
- [ ] Damaged sound fix on jmpc's real files: 9 MP3 files, 0 errors (2026-11-20, agent 1.15.1, API); the files grew by
      ~386 MB in total (AAC came out larger than the damaged MP3). [x] 2026-11-20, jmpc: all 9 have AAC, the audio
      decodes with 0 errors, lengths as before. [x] Played on the Pixel with sound (2026-11-20, v1.261120.1625): AAC
      stereo through the speaker, picture fine, the user confirmed the sound is clean.
- [ ] Phone copies of files that vanished on the server: test files deleted on jmpc still show under Torrents →
      "Set aside this week" as "left in downloads", and copies of library `.avi` files converted to `.mkv` by an
      old-formats task now get 404 (the path changed). Wish: drop or re-link such entries/copies (seen 2026-11-20,
      Pixel, v1.261120.1625).
- [ ] Damaged sound re-encoded at 128k stereo / 256k multichannel instead of 192k / 384k (agent 1.15.3): the fixed
      files no longer grow (the sources are MP3s of ~96-128k).
- [ ] "Tidy up" no longer proposes moving films to the series folder (agent 1.15.3, catalog items re-identified): a
      single video is never matched to a series of the same name, a folder of films with their own years in the names
      ("01. Film (2001)", "02. Film 2 (2002)") isn't a series either, "2004 - Title" names keep the title and the
      year, a title that is just a number is a film (guessit read it as season 3, episode 0), and a title match with
      the right year wins over a closer-sounding one. Checked against the whole jmpc
      library offline (316 items, only the intended ones changed). [x] The app's Tidy up preview (2026-11-20, emulator,
      v1.261120.1625, agent 1.15.3): no film goes to the series folder any more, nothing is ticked beforehand.
- [ ] Duplicates: a copy that is still in the torrent client has no checkbox and says "In the torrent client: remove it
      there" (agent 1.15.3 + the next app; before, it could be ticked and was only skipped in the delete preview).
      API checked on jmpc (32 groups, none in the client right now); to see in the app with a seeding copy.
- [ ] "Get subtitles" leaves out samples, trailers and extras folders (agent 1.15.3): API on jmpc 1252 → 1115 items,
      no sample/trailer left; to see in the app.
- [ ] "Free up space" with "Up to 15% free" on a disk that already has more: the empty preview says why (agent
      1.15.3). [x] Emulator, English (2026-11-20, v1.261120.1625): "⚠ This disk is already 39% free, more than 15%…";
      Polish not seen.
- [x] "Get subtitles" from Disks / a folder: the language dialog's button says "Preview" (it only opens the preview);
      from a film's menu it still says "Download" (it starts at once). (2026-11-20, Pixel, v1.261120.1856, Polish): "Podgląd" in the dialog.
- [x] A whole "Update old formats" task on synthetic DivX 3 files (a throwaway agent on the laptop, 2026-11-20,
      emulator, v1.261120.1625): preview (2 items, the 20 MB file left out as a sample), the task card with progress,
      current file, Cancel and "Stop monitoring", the progress notification (a few seconds behind the card), the
      originals in the trash (2 files, 198 MB, "Empty trash"), the card "Done · saved 152 MB" and the final
      notification.
- [ ] The final notification of a task says what it did: "Updated N files" when an old-format/sound task made the
      files bigger (was "Shrank N files, saved -386 MB"), "Fitted: X · don't fit: Y" for Subtitles and "Looked for
      subtitles for N videos" for Get subtitles (both said "Moved N items"). In v1.261120.1856, not seen yet (needs a
      real task).
- [ ] A library folder without "name" in a hand-edited config no longer breaks the library, the catalog and the
      wish list (KeyError 'name', 500); the folder's own name is used (agent 1.15.3). Seen on the throwaway agent.
- [x] Cancelling a running task (throwaway agent, 2026-11-20, emulator, v1.261120.1625): the "Stop …?" dialog says
      what happens, ffmpeg stops, the original stays untouched, no leftovers, the progress notification turns into
      "Cancelled". [x] The item of a cancelled task now reads "skipped" instead of "waiting" for ever (agent 1.15.3,
      the same app; its note "not done: the task was stopped" isn't shown by the app).
- [x] The subtitle previews say what their number means ("N videos already have them", "N subtitle files fitted
      before, left out") instead of "Checked N folders", and "Subtitles" no longer shows the size of the subtitle
      files. (2026-11-20, Pixel, v1.261120.1856, Polish): "653 filmy już je mają", "8 plików napisów dopasowanych wcześniej,
      pominiętych", no sizes.
- [x] Previews show what they are looking at under the progress bar (agent 1.15.3 `step` + the next app), and the
      Tidy up bar moves within a library folder too (it stood at 7% for most of the preview). API on jmpc: `step`
      present, Tidy up progress 8 → 33% in 20 s. (2026-11-20, Pixel, v1.261120.1856, Polish): the Duplicates preview shows the file
      being checked under the bar. [ ] The "In the torrent client" label in Duplicates: no seeding duplicate right now.
- [x] "Subtitles" task on a video without speech (same setup): the card shows "1 error" and "no speech found in the
      sound"; the old app's notification said "Moved 0 items, 1 error" (the next app: only "1 error").

## UX tasks (`plan-ux-tasks.md`)

Before building a screen, copy its element list from `plan-ux-tasks.md` here as unticked items; tick each element
only after seeing it on the phone next to its board (EN and PL).

### Stage 1 (agent 1.16.0 + the next app): element by element, next to the boards

**A1. Disks and tidy-up: task list (replaces the actions in `DisksScreen`)**
- [x] header "Disks and tidy-up", back arrow (2026-11-20, emulator against jmpc, v1.261120.2138);
- [ ] scope bar "Scope: whole computer · Narrow…"; Narrow… opens a picker with three combinable filters (folder, category, age group) and a title search; applying it opens E2;
- [x] "Background work: N running, M waiting ›" row → C4 (2026-11-20, emulator against jmpc, v1.261120.2138);
- [x] disk bars (name, bar, "X free of Y") (2026-11-20, emulator against jmpc, v1.261120.2138);
- [ ] headings with a one-line explanation: **Tidy up · move and delete**, **Renovation · changes files, original to the trash**, **Subtitles**, **Catalog · doesn't touch files**;
- [ ] one row per task: name, one-line description, counter or state on the right in the accent colour ("2 to move", "39% / 42% free", "32 groups · 20 GB", "not needed" greyed, "14 files", "5 in 4K", "412 files", "9 files", "1113 items", "578", "11 to check" in the warning colour); a "Trash · originals after changes, 14 days · 12 GB" row;
- [ ] "ADVANCED" label and the Re-encode row at the end of Renovation;
- [x] every row opens its own screen; none expands in place (2026-11-20, emulator against jmpc, v1.261120.2138).

**A4. Duplicates**
- [x] description: removes extra copies; at least one of each group stays (2026-11-20, emulator against jmpc, v1.261120.2138);
- [ ] "WHAT IS A DUPLICATE" chips with hint: same files / same film in other versions (from the catalog);
- [x] "WHICH COPY TO KEEP": in the fitting folder / better quality / on the disk with space / I'll choose (2026-11-20, emulator against jmpc, v1.261120.2138);
- [ ] found summary; "Seeding in the torrent client: N. Shown, but deleted in the client.";
- [ ] "Checked in the background today at HH:MM · check now";
- [ ] "Preview".

**A5. Free up space**
- [ ] description: deletes titles from a disk (to the trash); doesn't re-encode or move;
- [x] "DISK" chips with free percentage (2026-11-20, emulator against jmpc, v1.261120.2138);
- [x] "HOW MUCH" chips 50 / 100 / 250 GB / to 15% free, with the "already X% free: nothing to do" warning (2026-11-20, emulator against jmpc, v1.261120.2138);
- [ ] "WHAT FIRST": watched by everyone, oldest first / largest files; skip "keep" and running series;
- [ ] "INSTEAD OF DELETING" links with amounts to Downscale, Balance and Duplicates (links only), with the note that they are separate tasks;
- [ ] "Preview".

**B1. Fix sound**
- [ ] description: tracks with damaged frames become AAC; the picture stays bit for bit;
- [ ] "Found N files", background check status ("checked X of Y films; the rest tomorrow"), time and size estimate;
- [ ] "FILES": first three with codec and error count, "… and N more";
- [ ] "SETTINGS": AAC quality (128k stereo / 256k 5.1), "Fix new files by itself" switch;
- [ ] "Originals: trash on the same disk, 14 days.";
- [ ] "Preview · N files".

**B2. Modernise old picture**
- [ ] description: formats phones and TVs can't play (or play badly) become H.264; resolution unchanged;
- [ ] "FOUND N FILES" with format and size per file; "Files the phone and Chromecast already play well are skipped.";
- [ ] "ENCODER" chips with hint (graphics card fast / processor smaller but slow and loud) and total time;
- [ ] "SOUND": unchanged if it works / always AAC;
- [ ] "Preview · N files · time".

**B3. Downscale**
- [ ] description: files bigger than the target are reduced to it; smaller ones are never enlarged;
- [ ] "TO" chips 1080p / 720p / 480p / 360p, each with a "how it looks" line;
- [ ] "FOLDERS" list with checkboxes, each with its resolution mix and saving at the chosen target;
- [ ] "Remember as the profile of these folders" switch with "New files in them will be downscaled too.";
- [ ] summary "N files · −X GB · about T h on the graphics card" or "Nothing to do in the chosen folders";
- [ ] "Preview".

**B4. Compression**
- [ ] description: same resolution, smaller file (H.265); downscale is a separate task;
- [ ] "QUALITY" chips: no visible difference / balanced / saving, with hint and summary per choice;
- [ ] "WHICH FILES": only high bitrate (over 3 GB per hour), skip H.265 and AV1, skip seeding torrents, folders picker;
- [ ] "ENCODER": graphics card / processor, daytime;
- [ ] summary and "The disk needs up to X GB free while working (originals in the trash).";
- [ ] "Preview".

**C1. Download missing subtitles**
- [ ] description: searches, downloads and fits them to the film's sound; films unchanged;
- [ ] "LANGUAGES" chips (multi-select);
- [ ] "WHICH FILMS": no subtitles at all / none in this language / only new from today; folders picker;
- [ ] "ORDER": recently added and watched / alphabetical;
- [ ] summary: "N items · about N min of work", the OpenSubtitles daily limit and days needed, "M films already have subtitles in the chosen languages"; for "new only": "New films get subtitles by themselves after they're added";
- [ ] "Preview".

**C2. Fit subtitles to the film**
- [ ] description: compares subtitles already next to the film with its speech and shifts them; downloads nothing;
- [ ] "WHICH SUBTITLES": unchecked / only for what's being watched / all again; folders picker;
- [ ] "ALONG THE WAY": text .sub to .srt; mark the ones that don't fit (don't delete); add the ones that don't fit to "Download missing"; "Original subtitles are set aside.";
- [ ] summary and "N subtitle files fitted earlier, skipped";
- [ ] "Preview".

**E2. Optimise: tasks for a scope**
- [x] header "Optimise" ("Optymalizacja"), back to where it came from (2026-11-20, emulator against jmpc, v1.261120.2138);
- [ ] scope bar "Scope: <label>", "<N files · size · missing M>", "✕ whole computer" → A1;
- [ ] the same headings and rows as A1, counters from F1 for the scope;
- [ ] a task with nothing to do in the scope: greyed, "nothing to do", not hidden; disk-wide tasks (balance, free up, trash) replaced by the one-line note that they are on the whole-computer list;
- [ ] opening a task keeps the scope (F6 scope bar instead of the folder picker); the created task carries the scope label (C4).

**Emulator run (2026-11-20, v1.261120.2138 against jmpc, EN and PL)**: A1, A4, A5, B1, B2, B4, C1, C2, E2 (folder
scope), D3, D4 (add via API, edit kind in the app → saved on the agent with `kind`/`open`, delete), D5 (⋮ menu,
Select bar) open and show live counters. Found and fixed for the next tag:
- [x] B1 examples said "0 frame errors" for checks from before 1.16 (the agent sends null): now only the codec (2026-11-20, emulator against jmpc, v1.261120.2210);
- [x] B1 preview offered an encoder choice and "saves 0 B" (sound fix copies the picture): gone; the summary is "N items · size · h of video" (2026-11-20, emulator, v1.261120.2210). The hours used a decimal point in Polish ("13.6 h"): now the phone's locale, next tag;
- [x] A4 "Seeding in the torrent client: 0" shown at zero: now hidden (2026-11-20, emulator, v1.261120.2210; jmpc has no seeding duplicates now, so the note with a count above zero is unchecked);
- [x] C1 preselected only the first subtitle language: all languages preselected (2026-11-20, emulator, v1.261120.2210).
  The counts still differ by design, as on the boards: A1 counts "no subtitles in that language" (1732), C1 opens on
  "no subtitles at all" (961) and shows 1732 after picking "no subtitles in that language".
Not checked on the emulator: D6 (needs a downloaded episode), starting a task, B3 with files above 1080p (none on
jmpc). Typing fast into text fields loses characters on the emulator (slow typing works): an emulator artefact.

**Where agent 1.16.0 differs from the boards (decide or fix later)**
- "Watched" means streamed from this server since 1.16.0 (`played.json`, empty at first). The phones don't report what
  was watched, so A5 "watched by everyone" has nothing to go on until a phone → agent watched-state sync exists.
- A5 "skip keep and running series": there is no "keep" marker and no knowledge of running series yet; the agent
  skips titles streamed in the last 14 days instead.
- A5 deletes whole titles to the trash (14 days), as the board says; with a scope it answers 400 (disk-wide only).
- B4 skips old formats (they belong to B2); counters on A1: B3 = files above 1080p, B4 = the balanced quality.
- The background scan behind the counters ffprobes every video once (niced, ionice idle, ~5 files/s at most) and
  waits while somebody watches from the same disk. The first pass on a large USB library takes a while; until then
  the counters say how many files are still unchecked.
- [ ] the first background scan on jmpc doesn't disturb a stream (watch something from a library disk during it).
- [ ] `GET /api/catalog/episodes` (stage 5 data, agent side only for now): a series on jmpc gives its seasons with
  the own episodes marked (checked locally with a public series and no files).

### Stage 2 (agent 1.17.0 + the next app): element by element, next to the boards

Checked on a throwaway agent with synthetic files only (layout into Films/Kids with empty folders removed; AVI → MKV
and AC3 5.1 → an AAC stereo default track with `.en.srt` written; pause → encode stopped, survives a restart, resume
re-attaches; cancel leaves no encode). Nothing of it ran on jmpc or the real library yet; the app part wasn't compiled
by the stage's author.

**A1 / E2 rows**
- [ ] "Folder layout" and "Balance between disks" under Tidy up, "For Chromecast" at the end of Renovation; hidden with
  an agent before 1.17 (no `layout`/`balance`/`cast_ready` in `features.jobs`).
- [ ] counters: layout "N to move", balance "39% / 42% free" (grey when nothing would move), For Chromecast "N files".
- [ ] E2 (a scope): layout and For Chromecast counted for the scope; balance replaced by the disk-wide note.
- [ ] Free up space (A5) "Instead": "Balance between disks: move X to the emptier disk" when balance has moves; opens A3.

**A2. Folder layout**
- [ ] description: moves titles into folders by catalog tags wherever they are now;
- [ ] "ARRANGE BY (LEVELS IN ORDER)" chips: kind, age group, category (anime…), genre, film series, decade; a tap adds
  or removes a level, the number on the chip is its place, the order of taps is the order of levels;
- [ ] "IT WILL LOOK LIKE" tree updated from the chosen levels (the counter is read again with `levels`);
- [ ] "AGE GROUPS" chips 0+ and 7+ → Kids, 12+ → Teens, 16+ and 18+ → Films; tapping opens the editor, a change is saved
  on the agent and the tree follows;
- [ ] "DON'T TOUCH": folders I arranged myself (names, detected), titles without a sure match (count), seeding torrents
  (unticked = moved whole through the client; deviation from the board, where it is ticked: decision 13);
- [ ] the hand-arranged folders list comes up before the first preview and is remembered after "Confirm";
- [ ] note: every title stays on its disk; moving between disks is "Balance between disks";
- [ ] primary button "Preview · about N moves"; the preview: unsure titles unticked when "without a sure match" is
  off, a torrent with several titles shown as moving together; the task runs between files of a running encode.
- [ ] on the real library: no title of a hand-arranged folder moves; the catalog still finds the titles after the move
  (no re-recognition of everything moved).

**A3. Balance between disks**
- [ ] description: moves whole titles between disks; the folder layout on each disk stays the same;
- [ ] "GOAL" chips with a hint each: even free space / one kind per disk / fill the newer disk first ("newer" = the
  largest disk);
- [ ] "NOW → AFTER" per disk with percentages and "To move: N titles · X GB · about T" for the chosen goal;
- [ ] "RULES": a series stays whole (always, shown ticked and greyed), don't move what someone watches now, a seeding
  torrent moves whole through the client and keeps seeding, backup folders on both disks;
- [ ] "Preview": the plan shows each disk before → after; a real move between the two USB disks finishes and the
  torrent keeps seeding from the new place.

**B5. For Chromecast**
- [ ] description: today "Prepare" converts at every viewing; this does it once, in the file;
- [ ] "FOUND N FILES" with the reason per title (DTS 5.1 sound, AC3 · subtitles in the file, AVI container), a series as
  "Title, N episodes", "… and N more";
- [ ] "WHAT IT DOES": the three checkboxes; "Picture not re-encoded. Files grow about 2–4%. About T per file.";
- [ ] "Preview · N files"; after the task the file casts to a Chromecast without "Prepare", with sound, and the
  `.srt` shows up as subtitles.

**C4. Background work** (agent 1.17+; an older agent keeps the old task cards)
- [ ] "RUNNING": a card per task with its scope, "running"/"paused", "N of M files · −X GB so far", progress bar,
  "Now: <file> · encoder · about T left", the slow-down reason when someone watches from the same disk;
- [ ] "Pause" / "Resume" (the encode stops and goes on from where it was, also after an agent restart);
- [ ] "Cancel…" with the inline confirmation (finished files stay, the current one returns to the original, M won't be
  done) and "No" / "Stop";
- [ ] "QUEUED": a card per task with its estimate ("Quick: starts in a break between files", the OpenSubtitles limit,
  or about T), ↑ moves it up, ✕ takes it off the queue;
- [ ] "RECENTLY": one line per finished task ("Today · <task>: N files, no errors" / "N files not done"), its errors
  grouped under it; a full disk shows "No space on <disk> (trash X) · Empty the trash and retry", which asks first,
  empties the trash and queues the failed files again;
- [ ] the bell on a running card follows the task with the notification, as before.

### Stage 4 (the same app release): Settings, search sites, On the phone, title page from the phone

**D3. Settings**
- [ ] sections SERVERS, SEARCH ("Search sites ›" with count and kinds, "Subtitle languages"), ON THE PHONE ("Space
  for copies" with "up to X · delete …", "Player"), OTHER ("Updates", "About", plus "Downloads" so older settings
  stay reachable); back returns to the list.
- Differences from the board: "Updates" shows only the app version (server updates stay in the server dialog);
  "Player" lists buffer / screen / pausing (the settings that exist), not decoder / subtitles / next episode.

**D4. Search sites**
- [ ] full screen with intro and "where they appear"; cards (tap = edit, delete);
- [ ] form: name, address with `{q}`, phrase rules, kind (torrents / video / subtitles), "In the app" / "In the
  browser" with hints, "Check", "Save"; the kind and opening mode survive a round trip through the agent (1.16+);
- [ ] reached from Settings, from the server dialog (marked "moved to Settings") and from a missing title
  ("Set up search sites ›"); back returns to where it came from;
- [ ] "In the app": a magnet goes to the server, a video file lands in the phone's Downloads (and reaches the
  server only when the Downloads watcher is on).

**D5. On the phone**
- [ ] tile tap opens D6, ▶ plays, ⋮ quick actions (play from…, on a screen, get subtitles, fit subtitles, keep for
  good, delete from phone, search subtitles on sites, details);
- [ ] "Select"/"Done" and long press; bar "N selected · size", "All", "Watched", "Subtitles XX ▾", "Delete · N";
  both the card and the compact view.
- Simplifications: the subtitle filter looks at the first language only; an item without a catalog title plays.

**D6. Title page from the phone**
- [ ] the Library title page scrolled to the tapped episode with its season open; back returns to D5;
- [ ] seasons badge, "▶ SxxEyy from m:ss", one "On a screen…" chooser, "server · disk · size" line;
- [ ] card "On this phone": count and size, delete rule, "Download the next 3", "Keep for good", "Delete from
  phone…" with confirmation; season line "subtitles: PL 2 · EN 1 · none 1"; ⋮ per episode; works offline.
- Not done: the "← Library" breadcrumb text (arrow only). The season subtitle line costs one `/api/subs/list` per
  episode, also in the normal Library: watch for slowness on long seasons.

**D1. Search: have and don't have** (agent 1.17, `features.catalog_search`; boards Szukaj)
- [ ] the search field under the Discover / Browse / Folders switch on every tab, placeholder "Search a title, actor,
  director"; one query shared by the three tabs, kept after opening a result and coming back;
- [ ] the line under the field while typing: "Searches your disks and the film database (Wikidata/IMDb)";
- [ ] "ON YOUR DISKS · N" (Discover, Browse): cover, title, "year · length · folder" (+ server in "All"), "Play"
  (a film plays on the phone, a series opens its page); a row tap opens the title page;
- [ ] Folders: "ON YOUR DISKS · N" over the file and folder results (as before), the "don't have" group below them;
- [ ] "YOU DON'T HAVE IT · FROM THE FILM DATABASE": titles from the agent's IMDb index (films and series), greyed
  cover, title, "year · kind (genre or "series") · minutes · ★", "want" when on the wishlist; nothing the catalog has;
  a spinner while it loads, "Nothing else in the film database." when empty, a note when the server has no index yet;
- [ ] a "don't have" row opens D2; back returns to the results with the query;
- [ ] "PEOPLE" (Discover, Browse): name · actor/director · "N films on your disks", tap opens the person;
- [ ] an agent before 1.17: no "don't have" group at all, the rest works;
- [ ] Polish: "NA TWOICH DYSKACH · N", "NIE MASZ · Z BAZY FILMÓW", "LUDZIE", "Odtwórz", "chcę".
- Differences from the board: people show no "M others" count (it needs a Wikidata query per person; the person page
  has them); the "don't have" group matches titles that *start* with the query (original or primary IMDb title, no
  Polish titles); the board's "On every Library tab:" prefix of the hint is a design note, not shown.

**D2. A title you don't have** (boards BrakTytulu)
- [ ] header "← You don't have it on your disks"; back returns where it came from (search, person, what next, list);
- [ ] cover beside the title, "year · minutes · ★ rating", "kind · genres · age+", "dir. <name>" (opens the person);
- [ ] "SEARCH": one button per household search site, every kind (subtitle sites too), "Set up search sites ›" in
  the same row (opens D4, back returns here); with no site only the link;
- [ ] the phrase line "Phrase: „Title Year”. Pick a result in the browser; the magnet comes back to the app and lands
  in this title (right folder from tags)." / „Fraza: „Tytuł Rok”. Wybierz wynik w przeglądarce, a magnet wróci…”
  (only with sites); each site opens per its setting ("In the app": in-app browser, "In the browser": the system
  browser), all with the same phrase "Title Year";
- [ ] "Want to watch" (filled; "On your list" once added, tap again removes) and "Paste magnet" side by side;
- [ ] the description: the lead of the Wikipedia article (Polish phone: the Polish article when there is one) with
  "Source: Wikipedia"; absent offline or without an article (agent 1.17+);
- [ ] "SIMILAR · YOU HAVE N": covers marked "on disk" / "you don't have", on-disk ones first; tap opens the title
  page or another D2 (appears after "What next" answers, up to ~10 s the first time);
- [ ] a title that is on the disks after all: header "On your disks" and "Open" instead of the search block.
- [ ] nothing below "Similar": no cast row, no "Why" line (not on the board).
- Differences from the board: the cover is the drawn one (no poster images are fetched); the board's second note
  (how "Set up search sites" behaves) is a design note, not shown.

**Emulator run before the tag (2026-11-20, local debug build of agent 1.17.0 + app, against jmpc, EN)**: seen working
on real data, previews only, nothing started or confirmed:
- [x] A1 rows "Folder layout · 68 to move", "Balance between disks · 39% / 42% free", "For Chromecast" (count equals
  B5's "Found N files");
- [x] A2: level chips with order numbers, live tree per library folder, age groups (three chips), "Don't touch" with
  the hand-arranged count, "Preview" asks for the hand-arranged folders first (list correct; cancelled, not confirmed);
- [x] A3: goals, now → after per disk, "To move: 1 title · 24 GB", rules;
- [x] B5: found files with reasons (series grouped), options, preview button;
- [x] C4 "Recently" with grouped errors and "Empty the trash and retry" (not tapped);
- [x] D1: "On your disks" and "You don't have it · from the film database" groups; D2 page with Wikipedia lead,
  "Similar · you have N", "Set up search engines ›" when there are none;
- [x] E1: seasons from IMDb with missing seasons collapsed ("you don't have it · 12 ep."), "Search the whole season",
  per-episode "Search" sheet with the phrase "Title S02E01";
- found and fixed in the agent: for some anime Wikidata lists the seasons as the "episodes" (4 instead of 89), and
  their titles were laid over IMDb's episodes 1–4: a Wikidata list shorter than the episode files on disk now counts
  as incomplete (IMDb is used) and is matched only by IMDb id.
- [x] A2 question for the owner, answered 2026-11-20: the current folders are a mess, any consistent layout is fine;
  the one exception is the Polish cartoons folder, an exclusive category (cartoons in Polish) that must stay as it is.
- [ ] Agent 1.17.1, folder specificity (the owner's idea, 2026-11-21): several fitting folders on a disk are chosen
  like CSS specificity (`bajki` + `pl` beats `bajki` for a cartoon with Polish sound; unknown language or a tie =
  stays). Checked only on synthetic units in Python. On jmpc the Polish/English cartoon folders still have only
  `bajki`: they need `pl` / `en` added (owner's OK) before the layout preview can show it. Also: MCP `set_title_tags`
  (hand tags, e.g. `pl` for a title whose dub has no language tag) not called yet.
  2026-11-21, jmpc: tags `pl`/`en` added to the two cartoon folders with the owner's OK; layout preview only (not
  run): the Polish folder untouched, English cartoons go to the English folder ("bajki + en").
- [ ] Agent 1.17.1: the Kids group = titles for children, not every low age rating (the owner's point: live-action
  comedies rated 6 went into the cartoon folders). Layout preview on jmpc (2026-11-21): only animated titles go to
  the cartoon folders now, nothing leaves them. Left: a folder holding a live-action fantasy film was matched to its
  1970s animated namesake and still goes to the cartoons; misrecognised titles with a year prefix ("1961 - Title"
  matched to the 1996 remake) — a recognition bug of its own, to fix in the catalog.
- [x] "Continue watching": a film's tile played at once instead of opening its page (the 2026-11-19 wish covered only
  series). Now every tile opens the title page; a film watched part-way shows "▶ Resume from 1:02:10" there. (2026-11-21, emulator,
  debug build of main before the tag: tile → title page with "Resume from 0:59", which resumed at 1:00)
- [ ] not seen yet: scope entry points (stage 3), pause/resume/reorder of a running task, D2 search buttons with
  engines set, PL wording of the new screens.

### Stages 3 and 5 (the next app, agent 1.16+ with `jobs_v2` and `episode_lists`): element by element, next to the boards

**Scope entry points (E2 everywhere)**: each opens "Optimise" with its scope; back returns to where it came from;
the scope bar shows the agent's label; nothing appears on an agent without `jobs_v2` or for a guest.
- [ ] Folders: ⋮ on a folder → "Optimise this folder" (also on a library folder's top level, where ⋮ used to be
  hidden);
- [ ] Library filtered by a category or age group: the `AutoFixHigh` icon in the Results header (genre or tag, and/or
  "who watches" age) and next to the tag chips in Folders → the filter becomes the scope (category and age combined);
  no icon when the filter has other parts (decade, language, person…);
- [ ] film or series page: the icon button next to ▶ (the word "Optimise" too on a wide screen) → scope = the title;
- [ ] season: ⋮ on the season header (E1) → "Optimise this season"; on an older agent the icon in the "Episodes" row
  acts on the season shown;
- [ ] a single file: ⋮ → "Optimise…" in the folder view and in an episode's ⋮ on the title page;
- [ ] selection: "Select" / "Done" on the title page header, checkboxes on episodes on the disk, bottom bar
  "Selected N" and "✨ Optimise · N ›" → scope "<title>, selected"; back while selecting ends it;
- [ ] A1 "Narrow…": FOLDER (checkboxes), CATEGORY (folder tags, then the most common genres; one), AGE GROUP (0+ … 18+,
  several), TITLE (search in the catalog, one title as a chip with ✕), the note that everything must match; Apply
  opens E2 with all of it; the old "come in a later version" note is gone;
- [ ] from "On the phone" (D6) and from another server's copy in "All": the Library of that server opens with E2;
- [ ] E2 with a series as the scope: "N files · size · missing M" (M from the episode lists).

**E1. A series in the library: have and don't have**
- [ ] header: back, breadcrumb "Library › Series" ("Select episodes" while selecting), "Select" / "Done";
- [ ] cover, title, years, seasons and episodes (counts from the catalog list), rating, tags,
  "You have N of M · size · disk";
- [ ] "▶ <episode> from <position>" and the Optimise icon button (→ E2 with the series as scope; text "Optimise" if
  the width allows);
- [ ] one collapsible header per season: "Season N · year", "have X of Y · missing E04" or "you don't have it · N ep.";
  the season of the tapped / continued episode open, the rest collapsed; a season not out yet collapsed with
  "not out yet · N ep.";
- [ ] episodes on disk: number, title (from the catalog), state (watched, position bar, size, subtitles), phone
  mark, ⋮ as before (plus "Optimise…");
- [ ] missing episodes: grey, dashed separator, "Search"; not yet aired: the air date instead;
- [ ] a missing season: collapsed, "Search the whole season" when expanded, then its episodes;
- [ ] the search sheet: phrase (editable, "Title S01E04" or "Title S02"), one button per search site, "Set up search
  engines ›" → D4 (back returns to the title), "Close";
- [ ] a magnet from a result lands in the series' folder (the magnet card says "To: <folder>"), and the episode
  appears on the page after returning to the app;
- [ ] selecting: checkboxes on episodes that exist, bottom bar "Selected N" and "Optimise N ›" → E2;
- [ ] own videos that match no catalog episode under "Other videos in the folder · N"; extras as before;
- [ ] an agent without `episode_lists` (or a series without an IMDb id): the page exactly as before (season chips);
  while the first request waits for Wikidata (up to 30 s) the old list shows, then the full one.
- Not done: the same for film series (missing parts like missing episodes): the agent has no list of a film
  series' parts yet. The magnet → series folder link is kept on the phone for two hours after the sheet opens and is
  used only when the magnet's name (or the agent's recognition) contains the series' title.


### Agent 1.17.2: recognition (2026-11-21)

- [ ] Owner's report: a film in a franchise folder was catalogued as the newest film of that franchise (the folder
  name decided), and a 1961 cartoon as its 1996 remake. Fixed in `mp_ident`/`mp_catalog` (see plan-library 15);
  old vs new over all 730 catalog names on jmpc: 8 better, none worse. `ITEM_V` 8: the catalog redoes its items
  (no ffprobe). Still to see in the app: those titles with the right poster and year after the rescan.

- [ ] Agent 1.17.2, subtitles (owner's report: a film in a collection folder found nothing until its title was typed
  by hand): a last round with the catalog's titles, year and IMDb id. Checked through the API on jmpc (2026-11-21):
  round 1 asked by the collection folder's name, round 2 by the catalog title found 25 matching results including
  Polish ones (nothing downloaded). Not seen in the app yet; the round text is now "another round with the title …".

- [ ] Agent 1.17.3+ + app, subtitle signals: each search result carries `downloads`, `machine` (machine/AI
  translation), `trusted` (trusted uploader), `fps` and `fps_off` (a frame rate other than the video's: usually another
  release, out of sync), `imdb`; the list and the automatic pick sort by language, then not machine-translated, hash
  match, same frame rate, score, trusted, downloads. The app shows "12K downloads · trusted uploader" and, in red,
  "machine translation" / "made for 24 fps, the film has another frame rate". Checked on jmpc in a separate process
  (2026-11-21, a 25 fps film: machine translations last, 23.976/24 fps ones marked); app compiled only. To see in the
  app: the badges and the order on a phone.
- [ ] Agent 1.17.6: agent and app update checks keep to their 6 h on the wall clock (waits of at most 15 min): the laptop
  agent slept from one afternoon to the next evening and then still waited out the rest of its 6 h (monotonic clock
  stops during suspend), so it never fetched a release that came out meanwhile. To see: the laptop picks up the next
  release within ~15 min of waking.
- [ ] Agent 1.17.5, subtitles: among hash matches NapiProjekt (no download quota) goes before OpenSubtitles.
  Measured on jmpc (2026-11-21, 40 random films + 12 series, search only): NapiProjekt has Polish subtitles by hash for
  18/40 films and 9/12 series episodes, OpenSubtitles title matches for 22/40 (PL) and 22/40 (EN); only 2 films had
  Polish only from free sources. BSPlayer failed for 29/40 films (and all series), Podnapisi for everything, Gestdown
  gives English for series only. Timings of free candidates compared pairwise (`mp_subsync.align` + share of lines
  starting within 0.5 s): a NapiProjekt Polish file agreed 0.99 with English hash matches of BSPlayer, and series
  pairs showed the 25↔23.976 drift (ratios 0.959/1.043). Too few files with two independent sources and cached speech
  (8 and 1) to say how well agreement predicts the speech fit: voting stays an idea.
- [ ] Agent 1.17.4, catalog checked by the file's hash (OpenSubtitles search, no downloads): 3+ subtitles for another
  film replace the name's film, agreement marks it sure. On jmpc's data three such fixes are expected (sequels
  named as earlier films, a same-name older film); see the journal "the file's hash says". To see in the app: their
  posters and years after the check. Agent 1.17.6: series as well (by their first episode).
- [ ] Episode numbers (agent 1.17.4): `Show 0205`, `Show 02.05`, `S02.E05` read as S2E05; a lone 3-4 digit number is
  read with the rest of its folder (101..112 + 201..213 = season-coded; 98, 99, 100, 101 = absolute, as in anime);
  dates, `5.1`/`DD2.0` and `H.264` are never episodes. 45 synthetic cases pass; on jmpc's library (202 folders) no
  series changed, 7 films lost a bogus episode number taken from "5.1". The new folder logic is tested only on
  synthetic names (the library has no SSEE or 100+ episode names).

## Battery: nothing runs in the background without a notification (next app after v1.261122.1912)

- [ ] The Remote tab left open, app in the background: no multicast lock (`dumpsys wifi`, "Multicast Locks held"
      without `magneticplayer-announce`) and no Chromecast discovery. Measured before the fix on the Pixel
      (v1.261121.0922): ~0.7 s CPU per minute and the lock held; Library tab in the background: ~0.1 s per minute.
- [ ] Another app's session on a Chromecast (music started from that app) is followed by the Remote's media
      notification only while our app is on screen. Found on v1.261122.1956: with the app in the background the
      notification service kept polling a music app's Chromecast session (~1.8 s CPU per minute, multicast lock held)
      for as long as the music played. After the fix: our notification goes once the app leaves the screen, the
      lock is released; our own casts (mpv, our Chromecast/DLNA playback) keep their notification.
- [x] Root cause of the warm phone, found 2026-11-22 on v1.261122.2131: media3's `SimpleBasePlayer.release()` skips
      `handleRelease()` unless `COMMAND_RELEASE` is available, so every Remote notification that went away left its
      polling loop running (every 1.5 s to the TV or the server, ~80 CPU ticks a minute, no notification, a route
      still shown in the system's output switcher) for as long as the process lived, one more per target played.
      After the fix: Remote tab with music on a Chromecast, then Home; a minute later the process uses almost no CPU
      (per-thread ticks in `/proc/<pid>/task`), no `castnet` threads, no route of ours in
      `dumpsys media_router`. Measured (2026-11-22, Pixel, v1.261122.2223) with music from another app on a
      Chromecast: 13 ticks in the first minute after Home, then 1 tick a minute (before: 80-93), no route, no
      `castnet` threads. The process stays unfrozen while the system keeps our route provider bound (another app
      looking for routes, e.g. the music app casting): memory only, no CPU.
- [ ] Seen 2026-11-22 on the Pixel (v1.261122.2243): Wi-Fi off → "no local network: all away" and the header "not on
      this network" within 12 s; Wi-Fi on → "here" after 8 s; in the background no connections and ~13 ticks a minute.
      But with the app on screen something still opened a connection every few seconds (SYN_SENT over mobile data):
      the next app makes every API call and cover load to a server that isn't on this network fail at once, only
      Home's check, the header's ping (once a minute) and Wake really ask.
      [x] Fixed (2026-11-22, Pixel, v1.261122.2306): Wi-Fi off with the app on screen, 30 samples over ~60 s of the
      phone's TCP table: 2 entries to the server (the header's once-a-minute ping), was 85.
- [x] Away from home (`Home.kt`): on mobile data only the header says "not on this network" at once, no pings to the
      server and no CPU use while the app sits in the background; Wi-Fi back on at home: "here" within a few seconds,
      no restart needed. (2026-11-22, Pixel, v1.261122.2306; the Library copy not looked at in this run)
- [ ] At home with jmpc asleep: "asleep or off" with Wake (the Chromecast next to it is remembered), not "not on this
      network". First run after the update: the neighbours are learned the first time jmpc answers.
- [ ] Another Wi-Fi with the same address range (or a hotspot from the other phone): "not on this network", the token
      isn't sent anywhere; "Check again" checks once; Wake still tries.
      Seen 2026-11-22 on the emulator (v1.261122.2306): its traffic to the server's address redirected (iptables, the
      emulator's cgroup only) to a fake agent answering with another id. Verdict "away" within 8 s of joining; the fake
      got only pings without a token (two at once, then one a minute with the app on screen); back home "here" after
      12 s. [ ] But the header said "a different server is at this address" and Downloading said "the router may have
      given jmpc a new address, pair it again": misleading at somebody else's Wi-Fi. Next app: when the server is
      away, the away message wins (the wrong-server one stays for home, where neighbours prove it's the same place);
      "Check again" not reached because of it.
- [ ] Two servers in two homes: each is "here" only in its own home; "All servers" keeps one library, titles of the
      server that is away stay listed from the copy.
- [ ] A laptop agent that travels: "here" wherever it answers, never "asleep here".
- [ ] A paused player behind another app: no HEAD requests every 3 s once the buffer is full (or the server is
      away); a background download of the buffer still finishes; back in the player the buffer line updates again.
- [ ] Server sheet, cover settings, Discover hero, covers waiting for an offline server, uploads list, subtitle
      search progress: their polling stops while the app is off screen and resumes when it is back.

## Subtitle providers that don't answer (next agent)

- [ ] A provider still connecting after 60 s (BSPlayer's servers stopped accepting connections on 2026-11-22) is
      marked "no answer in 60 s", the search goes on with the others, and for 30 min it shows "didn't answer, tried
      again at HH:MM" instead of being asked (journal: "subs: bsplayer didn't answer"). Background subtitle tasks no
      longer wait minutes per file on it.

## Subtitle fit verdict (agent 1.18.4)

- [x] Read-only on jmpc (2026-11-23): 49 subtitle files next to films with speech already measured: 27 fit before and
      after, 20 that read "unsure" or "bad" now fit (all within ±1 s at ratio 1, one at 25→23.976), 2 stay bad.
- [ ] The subtitle sheet on the phone: badges of files assessed before show "fits" when they lined up as they were.
- [ ] "Download missing subtitles" on a film with a weak-peak candidate keeps the first one (no second and third
      download), and a file that needs another frame rate is rescaled without a shift.
- [ ] "Fit to the film" with "set aside" sets aside only the really unfitting files.

## Subtitle download fails with "Object of type bool_ is not JSON serializable" (next agent)

Reported 2026-11-25 on a film from the library, downloaded while it was being played (the torrent was still
downloading). Two bugs in a row:

1. The first download's fit failed ("no speech found": the video was not complete yet), so the file had no assessment.
   A shift by hand in the player then stored only `{"manual": …}`, and `GET /api/subs/list` read `r["verdict"]`:
   KeyError, 500 for every list of that film's subtitles from then on (the player lost its subtitles). Fixed in
   `mp_api_subs.subs_list`: `fit` carries whichever of `verdict`, `z`, `manual` the assessment has (`manual` was
   documented in `api.md` but never sent; the app already reads it).
2. A later download fitted "weak" (agent 1.18.4: lines up where it is, z 3–6): `align()` compared a numpy offset,
   so `weak` was `numpy.bool_`; `Store._remember` failed in `json.dump` (the job error the app showed), left the bad
   entry in memory, and every later save of `subsync.json` (any fit or shift, on any film) failed until a restart.
   Fixed in `mp_subsync.align` (plain `bool`/`float`), with `mp_core.json_default` as a safety net in
   `Handler.send_json` and `Store._save` (numpy scalars become plain values).

- [x] Offline on jmpc (2026-11-25, the agent's own python and numpy 1.26): the old expression reproduces the exact
      error; the fixed `align()` on that film's subtitles returns `weak: True` as a plain bool and `json.dumps` works.
- [x] Via the API on jmpc after deploy (2026-11-25, agent restarted): `subs/list` of that film is 200 with
      `fit.manual`; a download of English subtitles (first hash-matched result) finished with fit `weak`, verdict
      "good", the previous default (shifted by hand) moved to `Subtitles/` keeping its `manual`; `subsync.json` saved.
- [ ] Phone: the subtitle sheet of a film shifted by hand shows the shift; a download that fits "weak" shows "fits".
- [idea] Owner, 2026-11-25: the first download happened during playback; while it was still downloading/fitting he
      tried to adjust the subtitles in the player and it felt bad; afterwards the subtitles were missing or late.
      The journal shows no race: the download (and its failed fit) ended at 18:17, the shift by hand came at 18:21,
      and the "missing" subtitles were bug 1 above. See "Subtitles UX review" below.

## Subtitles UX review (from the code, 2026-11-25; what the owner approved is built: next section)

Read: `SubsSheet.kt`, the subtitle parts of `PlayerActivity.kt`, `server/web/index.html` (search, download, player),
`mp_api_subs.py`. For the owner to decide; a hands-on pass on the phone comes later.

Errors and silent failures

- [idea] A failed subtitle list is invisible. The player starts with `subsList(...).getOrDefault(emptyList())`, the
  sheet falls back to the previous list or the downloaded copy's files, `applySubFile` keeps the old list, and the web
  player has `catch {}`. With the KeyError above the film simply played without subtitles, with no message. Proposal:
  when the server answers but the list fails, say so ("Couldn't read the subtitle list: …") with "Try again".
- [idea] Errors are shown raw ("Object of type bool_ is not JSON serializable") in one red line at the top of the
  sheet, which can be scrolled out of view on the language page, with no way to retry except tapping the row again.
  Proposal: the error on the row that failed, in plain words ("The server couldn't save the subtitles", details
  folded), with "Try again"; the agent should return a translated message for unexpected errors and log the traceback
  (today the journal had only `error: KeyError('verdict')` and nothing at all for the download job).
- [idea] A fit that could not run (verdict `error`, e.g. "no speech found" because the film was still downloading)
  shows the same toast as a normal "Subtitles on" and no badge. Proposal: "Not fitted: the film isn't complete yet"
  (or the agent's reason), and the agent fits them again once the torrent finishes (today nobody does; only "Fit to
  the film" by hand or the task).

A download while the film plays

- [idea] The download lives in the sheet: closing the sheet (Close, tapping outside, the back arrow on the language
  page, or "Sync while watching", which closes the sheet) cancels the app's polling. The agent finishes the download
  and makes it the default, but the player is never told: the film keeps the old (or no) subtitles and there is no
  message. Proposal: the download continues in the player's scope after the sheet closes, with a small status chip
  over the picture ("Downloading English subtitles… / Fitting… / On, fits"), and the new file is switched on when done.
- [idea] While a download runs, the language page still offers "Sync while watching" and the other versions for the
  file that is about to stop being the default (the new one becomes the default and the old one moves to
  `Subtitles/`, keeping its shift by hand). A shift made then applies to the old file, which then disappears from
  use: that is what "felt bad". Proposal: while downloading, the sync row and the other rows are disabled with
  "Wait for the download" (or the sync row says which file it will move), and after the download the sheet stays on
  the language page showing the new file as "in use" so the next step (sync) is on the right file.
- [idea] Only the "Download: <language>" path (`fetchSubtitles`) shows a cancel; a download picked from the search
  results has no "Cancel", only a spinner on the row and the phase text. Proposal: a cancel on the row, and the other
  results greyed but visible (today they are just not clickable, with no hint why).
- [idea] A manual shift is not carried to a newly downloaded version of the same film (`carryShift` is used only for
  automatic downloads: the next episode and the remembered language, same provider). After "these were 1 s late,
  try another version" the new one starts from the fit. Fine when it fits; when its fit is `error` or `unsure`, offer "Apply the same shift (-1.0 s)?".

State shown

- [idea] Live sync bar: the shift is saved after a pause in tapping (`SYNC_IDLE_MS`); a failed save shows a generic
  "couldn't" toast and the bar is gone, so the change is lost. Proposal: keep the bar with "Not saved, Try again".
- [idea] The sheet shows the fit only as "fits" / "doesn't fit"; `unsure`, `weak` (fitted by frame rate only) and
  `error` show nothing, and a file only shifted by hand shows its shift only on the "Sync while watching" row.
  Proposal: one status line per version: "fits", "fits (timing not checked exactly)", "not checked yet",
  "shifted by hand -1.0 s".
- [idea] Web page: the download is synchronous (no `async`, no `fit: "wait"`), so the toast says "Downloaded" before
  the fit runs, and the fit result never appears; there are no sync controls and no fit badges in the browser.
  Proposal: use the download job (phases), show the fit result, and at least the ±0.5/±0.1 buttons from the sheet.


## Subtitles UX, built (agent 1.18.8 + the next app; compiled, not tried on the phone)

The owner's order of 2026-11-25 (items 1–7 of the review above). Verified so far: py_compile, an offline test of the
agent's refit queue and job errors, the Kotlin compile check, the string checks, the web page's JS syntax.

- [ ] 1. A failed subtitle list says so. Player: a line over the picture "Couldn't read the subtitle list: …" with
      "Retry" (the film plays on; Retry reloads the video at the same position with the files as tracks). Sheet: the
      same message at the top with Retry and "Details". Web page: under the dialog's title and in the browser player,
      with "Try again". Agent: an unexpected error is a 500 with `error` in plain words + `detail`, and the traceback
      in the journal; subtitle jobs the same (a failed download job used to log nothing).
- [ ] 2. Errors on the row that failed: a search result's download (under the result), "Download: <language>" (under
      that row; another language under "Download in another language…"), a shift (under the timing row). Plain words,
      "Details" folds the agent's `detail`, "Retry" repeats it. "Download: <language>" whose every try failed says
      why instead of "No subtitles found".
- [x] 3. (2026-11-25, Pixel, v1.261125.1933: "Checking 1 of 3…", "Downloading…", "Downloaded. Fitting…", then "none of
      the subtitles found fit well… on anyway", in Polish) In the player, a download started in the sheet goes on after the sheet closes: a line over the picture
      with a spinner ("Searching…", "Checking 1 of 3…", "Downloading…", "Fitting…"), then for 6 s how it ended
      ("Subtitles on, they fit your copy", "… they line up with your copy", "… may not fit", "Not fitted yet: the
      film is still downloading…", or "Couldn't download these subtitles: …"); the new file is switched on and its
      language remembered. Opening the sheet again meanwhile shows the progress; when it ends there, the new file is
      "in use". The title card and the Remote keep the old behaviour (the download belongs to the sheet there).
- [ ] 4. While a download runs for a language: its versions, "Timing while watching" (or the ± buttons) and its row on
      the first page are disabled with "Wait for the download to finish"; the other search results can't be tapped.
- [ ] 5. A download (or "Fit") while the film is still downloading: nothing is fitted, the result says "Not fitted
      yet: the film is still downloading…", the version reads "fitted once the film finishes downloading", and within
      ~20 s of the torrent finishing the agent fits it (journal: "subtitles fitted now that the film is complete").
      Survives an agent restart (`subs-refit.json`).
- [ ] 6. Badges per version: "fit your copy", "line up with your copy" (weak), "may not fit your copy" (unsure),
      "don't fit your copy", "fitted once the film finishes downloading", plus "shifted by hand -1.0 s".
- [ ] 7. Web page: a download shows "Downloading…" / "Fitting…" on the result, then "Downloaded: <name> · <fit in
      words>", or the error with "Details" and "Try again".
- [ ] 8. Bug found 2026-11-26 (Pixel, v1.261125.1933): in the player, "Search online" stayed on "Connecting to the
      computer…" for ever. The agent got the search (POST /api/subs/search) but the sheet's progress loop waited for the
      main window to be visible (`MainVisible`, false while the player is in front), so it never asked for the job.
      Now it waits for its own screen (player or main window). Check: in the player, open subtitles, search online:
      progress and results appear; the same from the main window.
- [idea] Not built, for the owner to decide: "Cancel" for a download (a row's cancel and stopping the agent's job);
  carrying a shift by hand to a newly downloaded version of the same film (only "clearly right" when it is the same
  subtitles, which the agent already reuses; for other subtitles the old shift may be wrong, so nothing is carried:
  the old version keeps its shift in `Subtitles/` and its badge shows it); the live sync bar keeping "Not saved,
  Retry" after a failed save.

## Suggestions you don't have (G4, agent 1.18.0)

- [x] Discover: under "Because you watched" a row "Because you watched <title>: not on your disks" (PL "Podobne do
      „…”: nie ma na dyskach") with greyed covers and a reason (director, actor, genres). (2026-11-22, Pixel, v1.261122.1956)
- [ ] A tap opens the missing title's page (D2: search engines, paste a magnet, want to watch); a wishlisted title
      says "want".
- [ ] A title that reaches the disks leaves the row (at the latest after the phone's 10-minute cache).
- [ ] An older agent (no `suggest_missing`): no row, Discover as before.
- [ ] More variety (the owner's wish, 2026-11-23: the row stayed on one title): Discover's "Similar to …" and
      "After watching …" rows each take a title at random from the last ten watched (two different ones), plus
      "Because you have …" after a well rated title on the disks not watched yet; the labels no longer say "not on
      your disks" (the covers do). The picks hold for the day and change after another title is watched (back on
      Discover, or the app reopened). The title page ends with "Similar, not in your collection" (loads when scrolled
      to; the first answer 10-30 s). Also fixed: the missing-titles row kept the previous title's list when its title
      changed (produceState kept its state across keys).
- [ ] A film played from Downloads (a torrent's file) counts as watched in the library: "Continue watching" and the
      suggestion rows show its library title (matched by file name, also after the torrent was moved or removed).
      Found 2026-11-23: such a position was kept under the torrent's key only, so Discover kept an older title.
      Positions saved before this version have no file name and stay invisible.
- [ ] Discover rows (kids, genres, "Because you watched") show one card per title: a series kept per season on one
      disk and whole on another showed up three or four times side by side (seen on the Pixel, v1.261122.1956). The
      copy with most episodes is shown; "Because you watched" also leaves out other copies of the watched title.
- [ ] First load after an agent restart: the row arrives after a few seconds (Wikidata), the screen doesn't stutter.
- [ ] "All servers": the row asks the server that has the watched title.

## Player: episodes, recognised title, audio of the Chromecast version (G2, G3, G5; agent 1.18.0)

- [ ] G2: an "Episodes" button in a series episode's player (from the catalog and from a folder), none for a film with
      extras; the sheet shows the current season, chips for the others, marks now / watched / up to N % / on the
      phone; a tap switches episode, ⏭ and the countdown still work; offline for a downloaded season.
- [ ] G2: the player's title is "Series · S2 E3" / "Film (1968)" from the agent (also for a file outside the phone's
      catalog copy).
- [ ] G3: the Chromecast card says "Audio in it: <language> · <kind>"; after changing the choice (e.g. lector →
      original) "Prepare again: …" appears and the new version carries the right track; a version made before the
      agent update is recognised too.
- [ ] G5: "Play on <server>" from a folder switches to the Remote, also when the server had to be woken.
- [ ] The new texts in both languages.

## Offline sync points (G1, agent 1.18.0)

- [ ] Watch offline on a downloaded copy (a position, and one to the end), reconnect: the agent's `watch.json` has
      them, Continue watching unchanged, Free up counts the title as watched.
- [ ] Clear the app's data and pair again: positions and watched marks come back (a new pairing is a new device id:
      may not; see the open question in `docs/architecture.md`).
- [ ] Pick another subtitle version offline on a downloaded copy: shown at once with the "server gets this choice"
      toast; after reconnecting it is the server's default too.
- [ ] An offline choice older than a change made on the server: the server's subtitles stay and the copy gets them.
- [ ] Shift subtitles on the server: the downloaded copy gets the shifted file at the next sync (≤ 10 min).
- [ ] After the update every downloaded copy re-downloads its subtitles once (old copies have no `mtime`): harmless.
- [ ] Catalog delta on the Pixel: a new title appears and a removed one goes after the next refresh without a full
      download; a folder tag change brings a full catalog.
- [ ] Back home with the app on screen: one sync; no requests while the app is in the background.
- [ ] The web page and older apps against agent 1.18 still get the full catalog with `since=<version>`.

## Re-encode, advanced (stage 6: F3 + B6, agent 1.18.1)

Wish (2026-11-29, not built): an archive profile in "low-power mode": SVT-AV1 p6 or slower on 1–2 CPU threads at
`nice 19`, allowed at night (plan-library.md, storage profiles).
- [ ] measure on jmpc with the cap: time per minute of 1080p, CPU temperature, whether the fan stays quiet

Wish (2026-11-30, not built): every task profile that converts files (re-encode, shrink, after-download steps), the
heavy ones above all, gets a load setting and a temperature kill switch:
- [ ] max load: CPU (threads/cores, nice) and GPU (separately; the owner doesn't cap the GPU, it never overheated,
      the CPU fan is the noisy part)
- [ ] kill switch: pause (not lose) the encode when the CPU temperature passes X °C, resume after it cools down;
      the same optionally for the GPU
- [ ] optional "quiet hours" (e.g. turbo off / lower cap at night), as tested by hand on jmpc (2026-11-29 night: cores
      2,3, nice, no turbo; 71 °C was already too loud)

A1/E2:
- [x] an "ADVANCED" label and a "Re-encode" row at the end of Renovation (only with agent 1.18.1+) (2026-11-22, Pixel, v1.261122.1956)
- [ ] the counter "N sets" greyed out; the row opens B6; an E2 scope carries into B6

B6:
- [ ] description: several changes in one pass, the file is encoded once
- [x] "START FROM": Series archive / For Chromecast / Old VHS / Empty (2026-11-22, Pixel, v1.261122.1956); saved sets not checked yet
- [ ] files row: folder picker on the whole computer, the scope bar in a scope
- [ ] six steps: switch + name + one-line summary, only one expanded at a time
- [ ] resolution 720/480/360; codec H.265 saving / H.265 quality / H.264 compatible
- [ ] old picture: deinterlace / denoise / crop black bars; sound: fix damaged / even loudness / leave
- [ ] Chromecast: add AAC stereo / subtitles to .srt; container MKV / MP4
- [x] a step that is off reads "skipped" (2026-11-22, Pixel, v1.261122.1956)
- [ ] summary card: "N files · 1 pass instead of K · about T · −X GB", the order note, warnings
- [ ] "Save set" (a name; the set shows on the other phone) and "Preview" with the steps per file
- [x] Preview on the whole computer with Series archive: 1334 items, size before/after, CPU vs NVENC with hours,
      each file with its steps ("480p · H.265 saving", source codec and height, size → estimate) (2026-11-22, Pixel, v1.261122.1956)
- [ ] While the preview measures (up to 4 min) the line under the bar says "measuring sound and picture (up to N min
      more): <file>" instead of the last file of the walk with the bar stuck at 99 % (agent 1.18.2; seen on the
      Pixel 2026-11-22 with agent 1.18.2 hand-deployed, app v1.261122.1956)
- [x] Open question settled by the owner (2026-11-23): films may be archived too ("480p is enough for what I once
      watched"). The set is now "Archive" with "Only what was watched" on (agent 1.18.5).
- [ ] B6 "Files": "Only what was watched" (last played more than three days ago); on with "Archive", off with the other sets;
      ticking it changes the summary count; a film watched yesterday or never isn't in the preview. EN and PL.
- [ ] "For Chromecast" now makes MKV; the result plays on the Chromecast with Google TV and keeps PGS subtitles.
- [ ] a real task to the end on jmpc (GPU), including an interlaced VHS-like file and one with subtitles; survives an
      agent restart; EN and PL
- Decisions taken without the owner (2026-11-22): deleting a saved set is API-only for now (no place on the board);
  "For Chromecast" used MP4 (MKV since agent 1.18.5); the encoder is picked in the preview, as in the other tasks.

## Library cards: the title as interface text on posters (next app)

The owner (2026-11-24): don't rely on the title printed on the poster (small, decorative, blurred, foreign); show the
name as clear interface text on a dark bar at the bottom of the card.
- [ ] library home rows (`CoverCard`) and the three-column grid (results, genre, person): a card with a real poster
      shows the title in white bold on a dark bar at the bottom, up to 3 lines; long titles end with "…"
- [ ] cards without a picture and with a film frame look as before; search rows, the title page and "Similar" keep a
      clean poster (the title is printed next to or under it there)
- [ ] the "PL audio" badge and the "on this phone" mark stay visible; light and dark theme

## Internet Archive: built-in public-domain search (agent 1.19.0 + the next app)

A built-in search site for legal films (public domain / Creative Commons) from archive.org, added by the item's
`.torrent` (web seeds), never a magnet. Checked so far: the search endpoint on a throwaway agent against the real
archive.org (Night of the Living Dead, Sintel, Big Buck Bunny), the file choice on four real `.torrent` files, the
add sequence against a stub Deluge, Kotlin compile, string checks and the web page's JS syntax. Not yet on a real
Deluge, phone or browser:
- [ ] missing film's page (D2, e.g. Night of the Living Dead 1968 from the library search): "Internet Archive (public
      domain)" is the first button in SEARCH (also with no own search sites; not on a series); it opens the search
      with "Title Year" filled in and results already listed
- [ ] results: title (year), licence line (public domain / Creative Commons BY 3.0 / "no licence stated" in red with
      "Also without a stated licence" on), "whole item X GB · N downloads", "Item page" opens archive.org; "Nothing
      found" with a Polish-only title; Polish UI texts and plural forms of downloads
- [ ] Settings › Search sites: the built-in card (not editable) with "Search" opening an empty search
- [ ] "Download": the usual magnet card on the server that searched (wake, recognised folder, "Change", after
      download); the search stays open behind it
- [ ] on Deluge: the torrent appears as "Night of the Living Dead (1968)", **only one file wanted** from the start
      (Deluge file list: the ISO, OGV, MP3 and thumbnails "Skip"; the network graph doesn't show the ISO downloading
      in the first seconds), download speed from the archive.org web seeds without any peers
- [ ] on disk: `<library folder>/Night of the Living Dead (1968)/Night of the Living Dead (1968).mp4`, no leftover
      `night_of_the_living_dead_dvd/` folder (only Deluge's hidden `.parts` file may appear); the catalog shows the
      film with the year 1968, and the subtitle search finds the 1968 film, not the 1990 / 2006 ones
- [ ] watching while downloading works (sequential download with a web seed)
- [x] real Deluge, through the API (2026-11-26, jmpc, agent 1.19.0 hand-deployed; not yet from the app or the web
      page): Duck and Cover (1951), 23 files in the item, only the chosen one downloaded, renamed to
      `Duck and Cover (1951)/Duck and Cover (1951).mp4`, from the archive.org web seeds in about a minute. Not sure
      of the folder, so it went to the client's default folder. Leftovers: an old-name folder with two empty
      (0-byte) files, and a few small files sharing pieces with the film (a few hundred KB)
- [x] the codec decides, not the extension (2026-11-26, jmpc): the first pick of Duck and Cover was the largest
      `.mp4`, an old MPEG-4 Part 2 upload ("HiRes MPEG4", 320x240) that phones play badly; with the item's file
      formats it now takes the h.264 copy (368x480, Main, 53 MB). Night of the Living Dead and Sintel pick as before
- [ ] "Change" moves it and the folder memory learns the choice; the job history shows the name; adding the same
      item twice returns the same torrent without an error
- [ ] web page, Downloading tab: "Internet Archive (public domain)" dialog, search, "Download" with the sequential
      and after-download choices of the magnet form; the download lands in the recognised folder when the agent is
      sure; "Download again" in the history for an archive item; English and Polish
      (dialog and search seen in Chrome in English and Polish, licences, sizes and item links shown, 2026-12-04, agent
      1.33.0; "Download" not pressed)
- [x] web page, Downloading tab on a phone-width window: a torrent's numbers no longer squeezed into a narrow column by
      the after-download select in English (it wraps below) (2026-12-04, Chrome 412 px, page from the working tree)
- [ ] errors in plain words: no torrent client (409), item without a video file (422), archive.org down (502)
- [ ] Transmission backend (if any server uses it): `files-unwanted` and the rename work

## Back in folders and Settings (plan-navigation B12-B14, next app; compiled only)
- [x] a title page's "Open folder", Back: the title page, not the folders above it (2026-12-06, Pixel, v1.261206.2251); one folder
      deeper first not tried (the film's folder had no subfolders)
- [x] Settings › Services and keys › Subtitle languages, Back: Services and keys; Back again: Settings (2026-12-06, Pixel, v1.261206.2251)
- [ ] the folder picker (add a library folder, "Also copy to"): Back goes up a folder; at the top it closes
- [ ] Server tab tidy-up (the owner asked "are you happy with the UI?", 2026-12-06): Disks without the "Background
      work: nothing running" card (the segment says it); Downloads without the "Torrents" heading unless phone
      uploads are listed above, and without the All/From this phone chips while there are no torrents; Background
      starts with "Nothing running or waiting" when idle and has one "Clear" for the recent list instead of a ✕ on
      every line. Seen (2026-12-06, Pixel, v1.261206.2251): Disks, Background (Clear not pressed), header ⋮ tooltip "Więcej opcji";
      Downloads still showed "Torrenty" with nothing above (finished uploads counted): fixed after, compiled only
- [x] (2026-12-06, Pixel, v1.261206.2251, a throwaway agent on the laptop with a torrent client and no library folder: cold start on Server › Downloads, Back leaves the app, Remote → Back returns to Server; the switch back to Library after the first title not tried) a server with an empty library (a fresh install, or a test server with no titles): the app starts on Downloads/Server, Back there leaves the app; after the first title appears in the library (catalog refreshed) the app starts on Library again and Back from Downloads goes to Library (the owner, 2026-12-06)

## One title page (`plan-title-screen.md`, agent 1.34.0 + the next app)
- [ ] a title opened from a tile, the search, a person, "What next", the wishlist, a notification and the Downloads
      tab is the same page (same header, same section order)
- [x] a missing title: wide grey header, SEARCH card, Want to watch + What next?, Watch on, description, cast,
      both Similar rows (2026-12-06, Pixel, v1.261206.2103)
- [ ] the reasons under similar titles ("Action, Adventure": shared genres, sent in English by the agent) in the
      phone's language, on the title page, "What next", the wishlist and the suggestion rows (found on the Pixel
      2026-12-06; the wishlist says "Akcja, Animacja" (2026-12-06, Pixel, v1.261206.2151); the other places not seen yet)
- [x] a title on the disk: the same order; ▶ / Resume in the card; description (agent 1.34+) (2026-12-06, Pixel,
      v1.261206.2103: Resume, Where, Watch on, description, sound/subtitles/director, cast, Similar in your collection)
- [ ] paste a magnet on a missing title's page: back on the page it says "Waiting" / "Downloading" at once, then
      progress every few seconds
- [x] a magnet from Firefox after opening a site from a title page: the dialog says "For: <title>"; "Show title"
      opens that page in its downloading state
- [ ] a magnet whose name doesn't match the page: a suggestion, nothing attached until "It is <title>"
- [ ] a magnet without a name: "Is this <title>?" + "Yes" only
- [ ] "Change" → "Not a film or series": the download leaves the title page and the tiles, stays in Downloads
- [x] an Internet Archive download from a title page: the page shows it downloading at once
- [ ] "Cancel" asks, then the page is "not on disk" on the same scroll position
- [ ] paused / waiting / no sources / error: the right words and a next action each
- [ ] a download completes while the page is open: "Adding to the library…", then the on-disk card in place, a
      snackbar, the scroll unchanged
- [ ] "Recently added" is under "Continue watching", downloads first with bars; a finished one turns into the title
      without the row jumping (placement under "Continue watching": 2026-12-06, Pixel, v1.261206.2103; no download
      running, so the bars are not seen yet)
- [ ] the "Want to watch" tile under the hero: count, on disks / downloading / to get; opens the list
- [ ] wishlist: "Downloading" tab; a downloaded title stays on the list (on disks)
- [ ] a series: an episode being downloaded shows its progress in its row; a season download shows on each row
- [ ] "Downloaded: <name>" on the phone that added it (none with after download "ready" for the same torrent); a tap
      opens the title's page (or Downloads without a title)
- [ ] Downloads tab: "Title page" in a titled torrent's menu; "Open download" from the page and Back return to the page
- [ ] an agent before 1.34: the page, tiles and wishlist as before, no "For:" row, no notification
- Seen (2026-12-06, emulator, debug build, agent 1.34.1 on the server): a missing title's page (SEARCH card) → Internet Archive → the page says "Downloading 14 %" with ETA and
  speed, updating every few seconds → after completion the same page became the on-disk title (cover, Play, where);
  a magnet sent as from a browser after opening a search site from the page: "For: <title> (year)" + Change + "Show
  title", the page behind already "Downloading 0 %"; removing that torrent turned the page back into SEARCH.
  The magnet test used a made-up hash (no sources), not a real swarm; "Show title" and "Change" not tapped.
  Found and fixed during the test:
  - an archive.org torrent whose wanted video was complete stayed at 99.8 % for good (the client also counts the
    skipped neighbours' bytes in the shared edge pieces) and the fill never ran (it waits for a missing edge piece of
    the video itself): agent 1.34.1 marks such a torrent complete and pauses it (`mp_iafill`, test in
    `test_torrents.py`); the page showed "No sources · 99 %" meanwhile;
  - the "completed" state lived only in memory: a download that completed during an agent restart showed SEARCH for a
    while and sent no "Downloaded"; 1.34.1 catches up jobs it saw downloading (`dl_seen`) on its first look;
  - "Download" in the Internet Archive list opened from a title page left the list on top: it now closes, so the user
    is back on the title (seen working).
  - a download completing showed SEARCH again for up to a minute: the server's list dropped a torrent that had just
    reached 100 % until its next tick (≤ 20 s), and the phone stopped polling fast once the server said `in_catalog`
    although its own catalog didn't have the title yet. 1.34.1 reports it "done" at once; the app polls every 10 s for
    10 minutes after a completion (unit test for the server part; the app part not seen yet).
  - "Downloaded: Dementia 13 (1963)" arrived on the emulator after an archive.org download; a tap opened the title's
    page (seen).
  - after both fixes (2026-12-06 02:26, emulator, agent 1.34.1): Night Tide (1961) from Internet Archive, the list
    closed on "Download", the page went "Downloading N %" → (archive.org end filled by the agent) → "Adding to the
    library…" → the on-disk title with Play 9 s later, never SEARCH in between; "Downloaded: Night Tide (1961)"
    arrived within a minute. Not looked at: the snackbar and the scroll position. Last app change after this run, not
    seen yet: no "No sources" for an archive.org item at ≥ 99 % (the agent finishes it from archive.org).

## Compression of a file that is still seeding (agent 1.34.2 + the next app)

The owner's wish (2026-12-06): improving one film usually means its seeding can end; a warning, and after accepting
it seeding ends and the compression runs. Before: a single title still seeding gave "0 items · 0 B, nothing to do"
with no reason (left out by `skip_seeding`).
- [ ] Compression, scope one title that still seeds: the preview shows "Still seeding: 1 (…)" with the explanation
  and "End seeding and compress" (unit tests only so far).
- [ ] After the button: the item is listed with "Seeding ends before compressing"; starting it removes the torrent
  from Deluge (files stay, ratio in the agent log) and the encode runs.
- [ ] An after-download run of that torrent copes with it gone ("Not in the torrent client any more").
- [ ] Same in Polish.

## Encode: codec, quality, size and hours in one task (agent 1.35.0 + the next app)

The owner's wish of 2026-12-06 (below, "Encoding options for everyone"), built in the fix batch without a prototype:
"Encode" replaces "Compression" and "Downscale" on the task list when the agent has `encode`. Checked so far: unit
tests, and one throwaway local agent (laptop, SVT-AV1): plan "Encode to AV1, 720p" → a task outside its hours waits
with "Waiting for its hours" → `POST …/hours null` → encode, check, swap (2026-12-06). Not yet on the Pixel or jmpc.
- [x] Task list: "Encode" instead of "Compression" and "Downscale"; its counter is HEVC at the file's own size
  (2026-12-06, Pixel, v1.261206.2103: "Koduj · 4 pliki", the other two gone).
- [x] Screen: codec chips with notes, sizes, quality, filters, encoder, "Kiedy" with own hours and steppers (22:00 →
  23:00), Back from the preview returns to it (2026-12-06, Pixel, v1.261206.2103).
- [ ] Found on the Pixel (2026-12-06), fixed for the next release: the preview said "0,0 h wideo" (the window `hours`
  overwrote the video length in the plan, and agent 1.35.0 copied a plan's video length into **every** encode task
  as its window, so a Compression/Modernise task would stop at its first file; agent 1.36.0: `run_hours`, checked on
  a throwaway agent: Compression runs to the end, Encode with a window waits and runs after "Any time"); AV1's
  summary said "about ?" before the first trial (now without a time).
- [ ] Codec chips HEVC / AV1 / H.264 with their notes; picture size "As it is" / 1080p…360p ("never enlarged");
  quality; "Skip files already in <codec>…"; encoder; "When": any time / night / day / own hours with steppers.
- [ ] The summary changes with codec and size (`by` counters); the "default filters" note appears when they differ.
- [ ] AV1 on jmpc (no SVT-AV1, GTX 970 without AV1): the first preview says it checks the encoders, then only the
  processor (libaom) with the "very slow" note. Run it on one short file only (hours per film); daytime, not at night.
- [ ] HEVC → H.264 on one file (`compat`): allowed to grow, plays on the TV.
- [ ] Hours: a task made at 23:00 with "day" waits ("Waiting for its hours", paused) and starts at 9:00 by itself; a
  running encode outside its hours stops (SIGSTOP) and continues; "Any time" on the card lifts the limit.
- [ ] Running card and notification: while checking the result the bar moves without a value and says "Checking the
  result…" instead of 99 % (agent 1.34.2's `phase`).
- [ ] Same in Polish.

## Background encodes only when the computer is idle (agent 1.37.0)

For a server that also runs other long or timed jobs: `when_idle`, `idle_minutes`, `pause_files`, `max_cpus` (and
API-only `busy_cores`) in `/api/config/shrink`, the web page's Library tab ("Background encodes"). Off by default.
- [x] Unit tests: busy detection (pause file, other processes' load over a minute, the encode's and the agent's own
  trees left out), the idle time before going on, processor choice (whole cores, cpu0's core last), `taskset`,
  SVT-AV1 `lp` / x265 `pools`, validation (2026-12-15).
- [x] Throwaway agent on the server with the deployed 1.37.0 code and the SVT-AV1 ffmpeg, a 2-minute public-domain
  1080p clip in its own test library, `idle_minutes` 1, `busy_cores` 1.5 (a long research job was using a core):
  the new file waited for a minute of idleness ("Waiting: the computer is busy…"), then `taskset -c 2,3,6,7 … libsvtav1
  -preset 8 … lp=3` (Cpus_allowed_list 2-3,6-7, ~3.3 cores, ~35 fps); a pause file stopped it (SIGSTOP) within a
  second; removing it resumed it 61 s later; two `yes` processes stopped it after ~10 s; it then stayed stopped while
  other jobs kept the computer busy and went on once they were idle for a minute; the decode check and swap worked
  (AV1, 164 → 45 MB) (2026-12-15).
- [ ] Production on a real library file, with the research queue's own pause file.
- [ ] An agent restart while an encode is stopped as busy: it stays stopped until the idle time has passed.
- [ ] The web card in a browser (EN and PL): load, save, a bad value shows the agent's error.
- [ ] Android app: the settings aren't in the app yet (out of scope for 1.37.0); the task card shows the agent's
  `note` ("Waiting: the computer is busy…") as it does for other holds.

## Casting with on-the-fly transcoding (agent 1.38.0 + the next app)

A Chromecast that can't play a file (AV1 on the Chromecast with Google TV) gets HLS made while it plays: "Play now
(transcoding)" first, "Prepare full version" second (`docs/architecture.md`).
- [x] Unit tests (`server/tests/test_live.py`, stub ffmpeg): start and buffer, reuse/replace, stop and idle cleanup,
  VOD playlist (whole film, ENDLIST, a <0.5 s tail left out), waiting vs restarting at a far segment, a late request
  not pulling ffmpeg back, throttle (SIGSTOP/SIGCONT), pruning, filling a gap after a seek back, the film's real end
  short of the list, adoption at agent start, tickets in the path, stopping the cast ends the session (2026-12-15).
- [x] Throwaway agent on jmpc (port 8799, own test folder, NVENC) with a 7-minute public-domain 1080p AV1 10-bit
  cut (Sintel, made with the SVT-AV1 ffmpeg, English .srt sidecar) on the "Chromecast with Google TV 4K", via
  `/api/cast/play` with `live: true` (2026-12-15):
  - click to picture 10-14 s (the agent waits for 3 segments, ~1-2 s at 5-7× speed; the rest is the Cast app
    launch), the receiver reports `application/x-mpegurl`, BUFFERED, the real length (7:00);
  - smooth: the position advanced 10.0 s per 10 s in every sample over 3+ minutes, no 503 in the agent log;
  - subtitles: the .srt as a WebVTT track, active (`current_subtitle_tracks [1]`);
  - a seek past the transcoded part (0:20 → 5:40, ready to 3:00) restarted ffmpeg there, playing again in ~5 s;
  - a seek back into the made part (→ 0:20 / 1:00) played again in 2-3 s with no restart; with a gap ahead the agent
    started filling it within a second and stopped that run when it met the later run ("filled 192 - 340 s");
  - the end of the film without a restart at the end (1.38.0 before the tail fix restarted ffmpeg at 420 s);
  - "Stop" (`/api/cast/cmd stop`) ended the session: no session dir, no ffmpeg, no `magneticplayer-ffmpeg-*` unit;
  - an agent restart during a transcode: the same ffmpeg (same PID) kept running, the session was adopted and the
    same ticket URL served the playlist and further segments.
- [x] Web page (EN and PL, Playwright against the throwaway agent): the cast dialog shows the device's verdict,
  "Prepare full version" with the hint, and "▶ Play now (transcoding)" + "Play as is" per device; the Remote's
  Chromecast card shows "Transcoding on the fly · ready up to 2:48 (2:38 ahead)" and a second bar (2026-12-15).
- [x] Production jmpc on 1.38.0: `features.live_transcode` 4, NVENC; the Encode task untouched (2026-12-15).
- [ ] Starting from the web page by a click (only the API call it makes was exercised) and stopping from the Remote.
- [ ] Android app: "Play now (transcoding)" on the cast card for a Chromecast that can't play the file, the
  "Transcoding…" status while it buffers, the Remote's note (ready up to, ahead), the Cast SDK notification, stop
  ends the server's session (compiled only; the emulator sees no Chromecast, so it can only be tried on a phone).
- [ ] A real archived film from the library (long, 5.1, several audio tracks: the remembered audio choice), and a
  paused film: ffmpeg stops 300 s ahead, the session ends 30 min after the last request.
- [ ] The archive encoder pauses while a live transcode runs (`busy() == "stream"`) and goes on after.
- [ ] An agent restart while the Chromecast plays a live film (only checked without a Chromecast).

## Server tab (`plan-navigation.md` step 2, the next app; agent 1.16+ with `jobs_v2`)

The owner's decision of 2026-12-06 ("maybe merge Downloads with the server"), variant A of the prototype
(`docs/ux-navigation.html`, 2b): the Downloads tab becomes **Server** with segments like the Library's. Compiled only.
- [x] A household member on an agent with `jobs_v2`: the tab is called "Server" (server icon), segments Downloads ·
  Background (N) · Disks; a guest or an older agent keeps a plain "Downloads" tab. (2026-12-06, Pixel, v1.261206.2151): the member's side
  (jmpc), not a guest or an older agent.
- [ ] Downloads: as before (server chips in "All", files screen, uploads, Back from the files screen).
- [ ] Background: the task queue (pause, resume, order, errors) without its own header; Back goes to the previous tab.
- [ ] Disks: the task list with disks and tidy-up; a task screen opens over it and Back returns to the list; a preview
  (plan) opens over it, "Start" → the Background segment and "Task started".
- [ ] The Library's "Disks and tidy-up" card, "Optimise" on a title page / folder / tag, and a started folder plan
  all land on the Server tab (Disks or Background), and Back returns to where they came from.
- [ ] The header pill: while a task runs or waits, "<task> 51 %" (+N when more); a tap opens Background; it disappears
  when nothing is left; not shown in "All" or with the server asleep.
- [ ] Task notifications (finished, and the ongoing one) open the Server tab's Background, on that task's server.
- [ ] A server with a library but no torrent client: no Downloads segment, the tab opens on Background.
- [x] Same in Polish ("Serwer", "Pobieranie · W tle (N) · Dyski") (2026-12-06, Pixel, v1.261206.2151); Background lists recent tasks,
  Disks shows scope, disks and tidy-ups.
- [ ] Seen on the Pixel (2026-12-06): an old task's per-file reason in English ("the result doesn't decode
  cleanly…"). Not a bug: a task keeps the language of whoever started it (`lang`, here "en" from an English test);
  the reason is not translated for a reader in another language (minor; would need message keys).

## Discover rows ordered by what the household opens (`plan-navigation.md` decision 4; agent 1.36.0 + the next app)

Under the fixed rows (hero, Want to watch, moods, Continue watching, Recently added) a pool: Because you watched,
the two "not on your disks" rows, Kids, every genre with 3+ titles, actors and directors with 3+ titles, From your
list. Opening a title page sends its genres, first three actors, director and "kids" to its server
(`POST /api/catalog/interest`); the pool is sorted by the household's counts (log-scaled), a base weight and a draw that
changes once a day; at most 7 rows. Unit tests for the agent's counts; the app compiled only.
- [ ] Discover shows at most 7 rows under "Recently added"; the next day the order of the rows nobody opened changes.
- [ ] Open three titles of one genre (or with one actor) on the Pixel → back on Discover after a restart of the
  screen, that genre's (actor's) row is among the first; the wife's phone sees the same (household, not per phone).
- [ ] "Directed by …" / "Reżyseria: …" row opens the person's page.
- [ ] `GET /api/catalog/interest` on jmpc shows only keys (genres, names), no titles or devices.
- [ ] An older agent (no `catalog_interest`): Discover still works, rows in the day's order.
- [ ] Same in Polish.

## Icon names on a long press (`plan-navigation.md` decision 5, the next app)

Every icon-only button with a name (53 `IconButton`s, the title page's On computer / Cast / To phone, Optimise, the
Remote's buttons, Play on "On the phone") shows its name in a tooltip when held (`Tips.kt`). Compiled only.
- [ ] Long press on the title page's Cast and To phone icons, the Remote's −60 s / +60 s, the header's ⋮: the name
  appears above the button and a tap still does what it did (the header's ⋮ shows "menu": (2026-12-06, Pixel, v1.261206.2151)).
- [ ] The Server tab's icon (server) and "To phone" (download to the phone) no longer look alike.
- [ ] TalkBack reads each button once (the tooltip doesn't add a second name).
- [ ] Same in Polish.

## Noted wishes
- [todo] A title added from the library shows up in the library at once (the owner, 2026-12-06). A magnet or an
  Internet Archive download started from a missing title's page (or a suggestion, the wishlist) should turn that page,
  and the title's tile in the library, into "downloading 34 %, ~12 min" right away, then "on disk" when it finishes,
  without leaving the screen or waiting for a refresh; the new title's details (cover, description, subtitles found
  after the download) arrive the same way. From the code (not tried): the torrent job keeps its `guess` but not the
  IMDb id of the page it came from, the catalog knows only files on disk, and a finished download does not call
  `Library.invalidate()`, so the catalog sees it at its next walk (`RESCAN`, 30 min) unless something else changes.
  - Agent side done, unit tests only (2026-12-06, not deployed, no version bump): `POST /api/torrents` takes `imdb`
    (+ `kind`, `season`, `episode`); without it a sure recognition is used; every `/api/catalog` answer (also `same`)
    carries `downloads` (state, progress, ETA, per-episode progress), plus `GET /api/catalog/downloads?imdb=`;
    `features.catalog_downloads`; a completed torrent (any) makes the catalog redo the items under it and walk at once,
    and after download's client move does the same (`mp_dlstate.py`, `tests/test_dlstate.py`).
  - App: an HTML prototype (kept outside the repo) waited for the owner's approval (open questions at its bottom); no
    Kotlin yet. To see on hardware after both: a magnet from a missing title's page shows "downloading" on the page
    within seconds, the tile in "Downloading", then the normal title page within ~30 s of completion.
  - The owner's decisions (2026-12-06): (1) "Want to watch" stays when the title is on disk and after watching it (a
    wish stays a wish); maybe a server/phone setting to drop watched ones later (todo, not built). (2) Watching while
    downloading is out of scope now; the status card keeps a slot for it. (3) Check what the "<name> ready"
    notification covers (finding below). (4) No separate "Downloading" row: downloads go first in "Recently added"
    with progress bars, then the recent titles. (5) Downloads without a sure IMDb id stay only on the Downloads tab.
    (6) Most magnets come from an outside browser, so the remembered title page is the main path: the app remembers
    the title pages a search was opened from (bounded in time), matches them with the magnet's name and shows
    "For: <title>" in the magnet dialog, with Change / clear; a name that does not match only gets a suggestion.
  - Prototype v2 (2026-12-06): one title page instead of `TitleScreen` + `MissingScreen`, fixed section order, only
    the status card changes with the state (not on disk / downloading / added / on disk / partly / another server /
    phone); every element of both screens mapped in a table in the prototype (outside the repo; the plan has the list). Agent additions for it,
    unit tests only: `POST /api/torrents/<id>/title` (set, change or clear the title after the magnet was added;
    clearing keeps the automatic recognition off) and `/api/catalog/title` gives `about` for titles on disk too.
  - Found in the code (2026-12-06): watching while downloading exists only from Downloads → the torrent's files
    (sequential download on by default, "watchable: about X of Y", playing an `InTorrent` file, the agent serves
    downloaded pieces only); missing: an entry from the title page, a "enough buffered" start, and what happens at the
    end of the downloaded part is not checked. The "<name> ready" notification (`AfterdlNotify`) comes only from an
    after-download run: after download on (off by default), the source on, a video of 50 MB+, the run started by
    this phone; it fires when the whole run ends (with seeding to the end that can be days), per video. So it does
    not cover every download.
  - Approved 2026-12-06 and built: the plan is `docs/plan-title-screen.md` (decisions 7–13 there: the "Want to
    watch" tile, "Recently added" moved up, nameless magnets only suggested, 5 pages for 2 h, two Similar rows,
    "Copy here" later, a "Downloaded" notification); acceptance items in "One title page" above.
- [built, see "Encode" above] Encoding options for everyone, not the owner's setup (the owner, 2026-12-06). Compression and downscaling are
  one ffmpeg run, so one task: codec (H.264 / H.265 / AV1), quality preset, optional resolution, encoder (CPU / GPU,
  whatever the server has), and when it may run (any time at low priority, at night, set hours). `nice` lowers only
  CPU priority; a GPU encoder (NVENC, VAAPI) has no priority, so hours are the way to keep it out of the day. AV1 is
  its own codec (AOMedia, royalty-free, ~20-30 % smaller than H.265 at the same quality), not a kind of H.265; it
  needs a decoder on the playing device (old Chromecasts and older TVs have none), so the plan has to say where an
  AV1 file won't play. The advanced re-encode (F3 + B6) already combines resolution + codec + sound; it is the base.
- [todo] Transcoding while playing (the owner, 2026-12-06; not a priority). Today a file the target can't play gets a
  prepared version ahead of time ("Prepare", `.mp-cast/`). Where on-the-fly HLS would help: Chromecast with a file
  nobody prepared (start at once instead of waiting for the whole encode), and phones whose decoders can't take the
  file (HEVC 10-bit, AV1, the Pixel's XviD/DivX case); which phones those would be is not known yet. The servers
  already have hardware encoders (NVENC, VAAPI).
  The owner again, 2026-12-15, now that the whole collection is being archived in AV1 (the household Chromecast
  plays no AV1): casting an AV1 film should say it has to be prepared, and better still play at once while it is
  transcoded, with a buffer (HLS written by ffmpeg as it goes; seeking past the transcoded part restarts it there).
  Preparing every archived film ahead of time would eat the space the archive saves, so on-the-fly is the way.
- [todo] Household profiles (the owner, 2026-12-06: "kinda"): separate watched marks and positions per person,
  maybe a kids' profile using the folder tags. Makes most sense together with access from outside the home.
- [todo] Access from outside the home (the owner, 2026-12-06), with profiles and SyncPlay (watching together in
  sync, mainly useful away from home). Options: a tunnel the household already trusts (Tailscale / WireGuard, see
  `network-and-security.md`) vs a Plex-like broker (the server registers with a public service that tells clients
  its address, with a relay when no direct connection works). Needs its own security review before anything ships.
- [todo] Collections at every level (the owner, 2026-12-06): what a household watches "by": a film series (a spy
  series, a detective's mysteries), a franchise or shared universe (a comic-book universe), a person (an actor
  people talk about), the owner's own folder groupings. One kind of page for all: "you have X of Y", the missing
  ones greyed with search, order (release / story), "next in this collection". Already there: the person page with
  missing films, topics (Wikidata P921), the film series id (P179, agent 1.17+) without the list of its parts, folders
  of films treated as a collection. Missing: the parts of a series (Wikidata: films with P179 = X, ordered by P1545
  or the date), franchise / universe (P8345, P1434), own groupings as named collections, collections in Discover.
- [todo] Internet Archive: the owner picks the file (2026-11-26). An item often has no good copy: Duck and Cover's
  h.264 copies are 368x480 without the aspect ratio (shown narrow, should be 4:3), the 4:3 ones are old MPEG-4 Part 2
  or Ogg. So "Download" lists the item's video files (format, codec class, resolution, size; the automatic choice
  preselected; a note on a portrait picture or an old codec) and the owner chooses; a wrong aspect is then fixed by a
  re-encode, which needs a "display as 4:3 / 16:9" option (and re-encoding a seeding torrent's file must leave the
  original for the client).
- [todo] Subtitle timing with cuts, from Whisper (the owner, 2026-11-25/26; tried by hand on Night of the Living Dead
  1968, archive.org's DVD copy). Every subtitle found for it was off by steps, not by a steady drift: the copy is cut
  differently (steps of 1-9 s at about 20, 24, 39, 59, 77 min). The speech-detection fit (`mp_subsync`) can't see
  that, and on an old mono film it confuses music and radio with dialogue. What worked, checked against five lines
  the owner timed by ear (+-1 s): all within 1.4 s except one quiet line (-2.4 s), "ideal, good enough":
  - faster-whisper `small.en` word timestamps; the first words of each subtitle line matched to the heard words
    (within -60..+10 s); a piecewise-constant offset over the matched lines (Viterbi, a penalty per change), a change
    placed in the largest gap between two matched lines, overlaps trimmed (no two lines on screen at once);
  - pitfalls met: faster-whisper's `vad_filter` put words 5-6 s early where speech was sparse (use
    `vad_filter=False`); decoding the whole audio track at once lost ~15 s spread over the film (AAC frames that
    decode to nothing), so times drifted: decode with `-af aresample=async=1:first_pts=0` (or cut short pieces with
    `-ss`); PyAV in faster-whisper 1.2.1 fails (`metadata_errors`): pass a numpy array;
  - speed: laptop CPU (4 threads, int8) ~6x real time; jmpc GTX 970 (float32) 12-18x: the whole film in 7 min, a
    dozen one-minute pieces in under a minute. CTranslate2 4.x no longer runs on Maxwell ("invalid device ordinal");
    3.24 (CUDA 11, faster-whisper 0.10) does;
  - plan: run it when the normal fit is unsure and the film is identified (title + year), on pieces where the
    subtitles have speech; the owner's own sync points (+-1 s) decide where a cut goes when Whisper heard nothing.
  - second film, His Girl Friday 1940 (archive.org copy, two Criterion DVD subtitles, both "very off" for the owner;
    the normal fit found one offset of -18 s and marked it unsure): a 6.4 s cut at 9:37, smaller steps of 0.3-1.1 s
    later, from -12.3 s at the start to -23.3 s at the end; median error 0.14 s over 1006 matched lines, 26 over
    1 s. Overlapping dialogue is common: DVD subtitles split a two-speaker line into two cues with the same times, so
    (a) only the first cue of such a pair is a timing sample (the second speaker talks later: using it pulled every
    offset ~0.4 s late) and (b) overlaps present in the original must stay (trimming them cut the first speaker to
    0.3 s). Whole film on jmpc's GPU: 92 min in 8.3 min. Not yet checked by ear.
  - model and sampling (the owner's idea): film time = sub time x (1 + tempo) + offset per stretch, one tempo for the
    film; listen only to 1-min pieces where the subtitles are dense (10 spread over the film), fit, then bisect
    between two pieces in different stretches (densest unheard piece in the middle third) until the two lines around
    the cut are < 2 min apart. Results against the full-film Whisper, jmpc GPU:
    His Girl Friday: 13 of 92 min heard, 82 s in all (vs 8.3 min), tempo -0.10%, one cut of -6.3 s at 9:56, median
    error 0.29 s (full film 0.14), 90% of lines within 0.85 s;
    Night of the Living Dead: 26 of 95 min heard, 155 s, 4 cuts, median 0.40 s (full 0.29), 90% within 1.4 s, but
    one cut falls in a 4.6-min stretch without dialogue and lands 8 s off (the full film needed the owner's ear there
    too). Next: place such a cut by the audio itself (silence, `silencedetect`) or a scene change (`scdet`), since
    an edit is usually made at a scene change.
  - the owner's rules for the built-in version: (a) a lone line Whisper heard clearly in a long stretch without
    dialogue keeps its own time when it fits neither neighbour (cuts on both sides), else the cut goes on the side
    that keeps it where it was heard; (b) timing target: a line may show up to ~0.5 s before its speech (at the start
    of the speech is ideal), never noticeably after it and never long before; (c) a line may stay on screen longer
    (up to the next one) when lines don't overlap: a setting (config / MCP agent), not fixed; (d) machines without a
    GPU keep working: the first analysis is the speech-detection fit, Whisper only where it is available and fast
    enough (measure CPU-only too).
- [ ] Agent 1.43.0: second pass of the Whisper re-timing on hard copies (`mp_refine`: every line by its own heard
  phrase, up to 12 probes into gaps Silero skipped, original overlaps kept, the first pass stands when it isn't
  better; `refined` in the result). Verified offline on jmpc (2026-12-16, `pipeline.py` with live Whisper): cam
  recording 126 → 161-165 of 186 anchors in the owner's window (two runs, 9 min, 10 probes), over 2 s 9 → 1, no
  reversals or overlaps; deployed on jmpc 21:11; the 1968 horror
  doesn't run it (349 of 455, as before). Not yet: the owner's eye on the cam recording, the app showing the result.
- [ ] Agent 1.40.0: Whisper re-timing for heavily cut copies (cost of a cut chosen per film from held-out lines,
  weak stretches merged only in the result, whole film when the stretches don't predict, cuts back placed in a long
  enough gap; numbers in `subtitle-timing.md`). Verified offline on jmpc (2026-12-16, `tools/subs-eval/pipeline.py`,
  real Whisper): the 1968 horror 3 runs 0.27-0.28 s median, 78-81 % in the owner's window; a cam recording 0.27 s,
  70 %. Not yet: through the agent itself on the cam recording's file (then the owner's eye on a few scenes), the
  app's summary fields. Owner (2026-12-16): 4-8 minutes is too long, next step is shorter probes.
- [ ] Agent 1.22.0: the OpenSubtitles.org archive on archive.org as a provider without limits (`osarchive`, the owner:
  "archive.org is an open source, so we build it in"), first in the automatic subtitles' providers; ads at the start
  and end of downloaded files are removed. Verified on jmpc (2026-11-26, API): index of 5,587,429 subtitles, 725 MB
  (first version 1.2 GB), built by itself after the agent started; search for Plan 9 (pl, en) gave 5 Polish and 11
  English from the archive next to OpenSubtitles' own; a Polish one downloaded from the archive in 17 s, MPL2
  converted to SRT, the ad line gone, fitted to the English baseline "good". Not exercised: a series episode, the
  automatic subtitles taking it after a real download, the app showing the provider name, `languages`.
  Owner's wish (2026-11-26): keep the index off the full system disk: `osarchive.dir`. Verified on jmpc (API): set to
  a hidden folder on a USB data disk, the index moved there by itself (no new download), Plan 9 search from it in
  4.4 s. Not exercised: the disk unplugged (the provider should say "unavailable" and build nothing).
- [ ] Agent 1.21.3: subtitle languages by person (the owner: "the one who plays decides which subtitles come, the
  one who downloads too, but the player most"): `sub_langs` with a torrent, `want=` on the subtitle list, `sub_lang` of
  mpv, a synced choice; the player's languages go first and jump the queue. Verified on jmpc (2026-11-26, API):
  `GET /api/subs/list?…&want=fr` on Plan 9 prepared French subtitles fitted to the English baseline in ~5 s (one
  OpenSubtitles download), a second run kept French and Polish. Not exercised: `sub_langs` with a real torrent. App
  (next release): send the phone's subtitle languages (last choice, then the order in Settings) with every magnet
  and archive.org download, and `want=` with its subtitle language when it opens a film.
- [ ] Agent 1.21.2: automatic subtitles take OpenSubtitles only as a backup (the owner: it has the best files, but
  its daily limit is spent; never the first choice): `subflow.backup` (`["opensubtitlescom"]`), at most `backup_max`
  (1) download per language and film, only when nothing from the free services fitted. Found on the way: for the
  archive.org films tested (Charade, Bicycle Thieves, Plan 9, The Little Shop of Horrors) the free services had
  nothing at all, every file came from OpenSubtitles. Verified on jmpc (2026-11-26, API): Carnival of Souls with no
  subtitle files: the free services found nothing, one OpenSubtitles download each for English (rhythm, good) and
  Polish (fitted to it, good). To check: the limit message when OpenSubtitles' downloads are used up (the film
  stays without subtitles, nothing breaks).
- [ ] Owner's wish (2026-11-26): picking a subtitle language in the player shows the files already there (they're
  usually downloaded with the film now) and searches for new ones only after a "Search for more" button, not at once.
- [ ] Agent 1.23.0: after download (`mp_afterdl`, `docs/plan-after-download.md`), off by default. Stub tests pass
  (`server/tests/test_afterdl.py`: the old library left alone, the "right away" recipe step by step, shrink ending
  seeding first, an unsure folder left in place, the sources filter, settings validation and effect labels). To see
  on jmpc: a season gives one run per episode; a real shrink and a real cast_ready to the end; a client move to
  another disk (subtitles added to a folder torrent follow it). Seen on jmpc (2026-11-26, a test instance on port
  8799 with its own folders and the real Deluge, Duck and Cover from archive.org added straight in Deluge): source
  "client", one run (the item's unwanted files ignored); move by Deluge while seeding (a one-item move task, 5 s),
  the run's path and ref followed; subs (no English subtitles found: skipped), cast_ready (nothing to do), seed_end
  (ratio 0 in the test recipe: removed from Deluge, files kept), shrink ("already small"); the test agent restarted
  with shrink waiting and went on; history texts in Polish with `Accept-Language: pl`. A recognition that wasn't sure
  left the film in place (first run). Bugs found and fixed on the way: unwanted files of an archive.org torrent
  counted as videos, a partial `recipes` setting lost the other kind, step options missing from a hand-written
  recipe, `cast_ready` in place not ending seeding, texts stored only in English, seeding ended twice in one tick.
- [x] App: after download screens (stage 2 of `docs/plan-after-download.md`, `AfterDownload.kt`, shown with
  `features.afterdl`, not for guests), seen on the Pixel (2026-11-26, v1.261126.2206, agent 1.23.0, Polish): Settings
  row and page, Films recipe with tags, shrink screen with the original option, a change saved to the server and
  restored, a real archive.org run (Duck and Cover into a hidden test folder, test recipe "end seeding: pause") in
  the Downloads tab and its history; then removed with data and the settings restored. The end-seeding tile had no
  colour of its own (vanished into the card): fixed after the tag. Then (same day, same build): English, a risky order with
  both warnings and the one-tap "Move below seeding" (order changed on the server, warnings gone), templates and the
  confirmation before replacing steps; every screen of the app in light mode (tabs, after download pages, history,
  title page, browse, folders, Remote) looked right. Not seen: a season row, Retry/Skip/Cancel. Built: Settings → After download (on/off, sources, Films / Series
  episodes recipes), the recipe (template chips, step cards with effect tags, warning box with one-tap fixes,
  up/down, add/remove), one screen per step, the Downloads tab section (runs of the last 24 h, a season as one row
  with counts, refresh every 8 s) and a run's history (timeline, events, Retry / Skip / Cancel). To see on the Pixel:
  every screen in EN and PL, a save redraws effects, a template replaces steps after confirming, a real run's
  history. Not yet: history from a film's card, questions to the downloader's phone.
- [ ] App: the title page's play button showed "Res…" next to four icon buttons ("Resume from 1:23:45"):
  smaller text on up to two lines. Compiled only.
- [ ] Agent 1.24.0 + app: a file's after-download history on its title page (`GET /api/afterdl?root=&path=`,
  `features.afterdl_file`): an "After download" card with the newest run, a tap opens the full history; hidden for
  guests and files with no runs. Server: unit test of `runs_of`; app compiled only.
- [x] Agent 1.25.0: the shrink step asks the downloader's phone (`ask`, its own `answer_after_h`, default 6 h → yes,
  "auto"), right after the download; `GET /api/afterdl/mine`, action `answer`; downloads from the client are not
  asked. Runs listed newest first with a season's episodes in order (1.24.0 had reversed the whole list). Unit tests
  only (stubs); deployed on jmpc and the laptop (2026-11-26). Seen (2026-11-26, Pixel, v1.261126.2301, agent 1.25.1,
  a public-domain archive.org film in a hidden test folder): the notification "Shrink …? 51 MB → about 36 MB on the
  processor, ~2 min. No answer: yes at 00:40" with Shrink / No; "No" from the notification reached the server, the
  step was skipped (not "auto"), the question notification went away and the summary came; the history (asked,
  answer, skipped) and the step screen's Question section (switch, 1/3/6/12/24 h) as in the prototype. Found and
  fixed in 1.25.1: right after the download the estimate saw the file as seeding ("nothing to gain"), so nothing was
  asked and the step encoded without asking; now estimated as if seeding had ended, and a step that had nothing to
  ask about asks before encoding if there is work by then. The summary had no text when every step was skipped (fixed
  in the app after the tag). Not exercised on hardware: no answer → yes, "Change", the background worker with the app
  closed (it would encode on jmpc during the AV1 measurements).
- [ ] The owner's wish (2026-11-26): collection folders (Bond, Anime inside Films) out of after download until
  cataloguing by collection is designed.
- [ ] Next app + agent 1.22.1 (built 2026-11-26, not seen on a phone yet):
  - the language page of the subtitle sheet searches the internet only after "Search for more" when files (or an
    embedded track) in that language are already there; with none it searches at once as before;
    seen on the emulator (2026-11-26, debug build of 34dafa3 + fix, agent 1.22.1 on jmpc): a film with a Polish file
    showed it and "Search for more", no search request reached the server until the button, then it searched;
  - the player's `want=pl` reached the server after Polish was picked once (emulator, same day); the wait for a
    file the server prepares was not exercised (it would have written subtitles into the library);
  - the player sends its language as `want=` with the subtitle list; when it has none in that language it waits up
    to a minute for the server's prepared file and turns it on, the phone's own search only after that;
  - magnets and archive.org downloads send `sub_langs` (the last picked language, then the settings' order, up to 3);
  - `subflow.hide_descriptions` (config/MCP, off by default): `/sub` serves subtitles without `[door slams]`,
    `(laughs)`, `♪ …`; empty cues dropped. Not on mpv on the server (it reads the file).
- [x] By ear (owner, 2026-11-26): The Little Shop of Horrors (English, rhythm) and Bicycle Thieves (Polish fitted to
  the Italian baseline) "both perfect".
- [ ] Agent 1.21.1: archive.org downloads no longer stop at 99.9% (`mp_iafill`): the edge pieces shared with a
  regenerated file are fetched over HTTP and the file checked by archive.org's MD5. Verified on jmpc (2026-11-26,
  through the agent's log and API): Bicycle Thieves (1 MB), Plan 9 from Outer Space (110 KB, its start was zeros and
  the file didn't open) and The Little Shop of Horrors (380 KB, the owner's phone couldn't open it) all matched their
  MD5, were reported complete and paused, and the automatic subtitles then ran by themselves for all three. Film
  language from Wikidata / archive.org: Bicycle Thieves (no language tag) got an Italian baseline (rhythm, good) and
  the Polish file fitted to it. The subtitle queue now resumes after an agent restart. To check: the films open on
  the phone (The Little Shop of Horrors), by ear: its English subtitles and the Italian / Polish ones of Bicycle
  Thieves.
- [ ] Agent 1.21.0: subtitles timed by the rhythm of speech, translations fitted to a baseline, automatic subtitles
  after a download (`mp_rhythm`, `mp_subflow`, `/api/subs/auto`, `/api/config/subtitles`, MCP subtitle settings). The
  owner's rules (2026-11-26): Silero on the whole film when there's no Whisper, for any language; what counts is the
  line appearing at the start of its speech, not its length; subtitles written as sound descriptions are left out of
  timing with an allowance for wrong marks; a translation follows the film's own subtitles (their cut map), not cut
  again when it already fits this copy, only tempo and a shift; the baseline from an attached file, the film's own
  track or a service without a daily limit; the target = the language last picked on purpose; every choice set via
  config/MCP. Verified on jmpc (2026-11-26, offline scripts against full-film Whisper, and once through the API):
  rhythm alone: His Girl Friday 0.14 s median (1.9% over 1 s), Detour 0.21 s (1.7%), Charade 0.20-0.24 s with no line
  over 1 s (also a file for another frame rate), Night of the Living Dead 0.49 s, rightly "unsure". Polish files
  within 0.4 s of the heard English lines: 69-95% (old fit 42-88%), Night 37% (24%); two wrong-film Polish files (a
  remake, a same-named film) left untouched as "unsure". `POST /api/subs/auto` on Charade: 9 s, English by rhythm
  (100% within 0.4 s), Polish by the "copy" hypothesis (74% within 0.4 s, 98% within 1 s). To check: the flow by
  itself after a download finishes (done in 1.21.1, see above); Carnival of Souls checked offline (2026-11-26:
  three English files incl. one for the hard of hearing, all "good", 0.18-0.24 s median against heard words, no line
  over 1 s against the Whisper-built truth); the app reloading a newer subtitle file during
  playback; a Polish-language film; Windows.
- [ ] Owner's wish (2026-11-26, built in agent 1.22.1, no switch in the app yet): a setting that hides sound descriptions (`[door slams]`, `(laughs)`) from the shown
  subtitles, off by default, in config/MCP.
- [ ] Agent 1.20.0: subtitles re-timed by Whisper cut by cut (`mp_retime`, `POST /api/subs/retime`, automatic after an
  "unsure" fit). Verified on jmpc through the API (2026-11-26), not in the app: a fresh film, Detour 1945 from
  archive.org (68 min), with Criterion Blu-ray subtitles downloaded through `/api/subs/download`: the fit said
  "unsure" (-75 s, pieces from -75 to -84 s) and started the re-timing by itself; the first run recognised 0 lines (the
  lines were looked for ±60 s from their own time, the file was 75 s off: now around the fit's offset), the retry: 6
  cuts, tempo -0.05%, 19.5 min heard in 94-98 s on the GTX 970, CPU only (int8, ~4 cores) 22 min heard in 310 s.
  Against full-film Whisper (653 lines): median 0.29 s (0.15 s of it the deliberate lead), 90% within 0.8 s; the
  full-film re-timing 0.14 s. Same code on the earlier films, with the "third point" check (a heard piece off the line
  → listen around it): Night of the Living Dead median 0.38 s, all five of the owner's lines within 1.5 s ("Don't look
  at it" -0.9 s, the full-film version had -2.4 s), 191 s; His Girl Friday 0.29 s, 111 s. To check: by ear on the
  phone (Detour), a download from the phone that triggers it, the subtitle list/badges after a re-timing (`by:
  whisper`), what the app shows while it runs; a Whisper venv install on another computer (no installer yet).
- [ ] Agent 1.19.1: subtitle fit with Silero VAD and a cut check (the owner: "use silence at the first analysis",
  keep machines without a GPU working). Verified on jmpc through `POST /api/subs/fit` (2026-11-26, API only): His Girl
  Friday re-timed subtitles "good" (z 8.2, offset -0.05), the original DVD subtitles "unsure" with `cuts` (the first
  10 minutes at -12 s, the rest at -18 s) instead of the "good" -18 s for all that Silero alone gave; 18 s for the
  first fit of a 92-min film on the CPU (sound decode + Silero, model fetched), 1.6 s from the cache. Measured before:
  webrtcvad took a film score for speech; decoding without `aresample=async=1` lost ~15 s over Night of the Living
  Dead, so every fit of that copy drifted (fixed for both detectors). To check: a fresh download on the phone shows
  the fit badge; a Windows agent gets `onnxruntime` (or falls back to webrtcvad without errors).
- [todo] Subtitles when none exist anywhere (2026-11-26, Duck and Cover 1951 from archive.org): OpenSubtitles had
  150 results for the words "duck" and "cover" (The Mighty Ducks, Duck Amuck, Cover-Up…), none for this film, so
  "no subtitles" was right. Two sources then: Whisper transcribing the film itself (English films; a 9-min film is
  ~30 s on jmpc's GPU), and for archive.org items their own speech-recognition subtitles in the item
  (`<id>.asr.srt`), which the archive.org add could fetch along with the film.
- [todo] Identify the film from the library catalog before searching subtitles (the owner, 2026-11-25): the search
  mixed several films of the same title (1968, 1990, 2006 3D, a RiffTrax edition) because the year was lost (the
  folder name came from the .torrent). Keep title/year from the add, filter by IMDb id, ask "which film?" when
  unsure ("Recognised as … · Change"), rank commentary/3D/other editions last, and when nothing fits offer another
  search instead of switching on a bad file.
- [todo] Encoder speed as a choice with known effects (the owner, 2026-11-23): a re-encode/archive job lets one pick
  faster/slower (x265 preset, SVT-AV1 preset, VVenC preset) and shows, before starting, what each costs: size vs the
  source, hours of encoding, and quality (VMAF) per source kind, from a measured table shipped with the agent (codec
  benchmark on the server, 2026-11-23: 6 source kinds × NVENC/x265/SVT-AV1/VVenC presets and qualities) plus a short
  trial encode of a few samples of the user's own files. Reason: an archive made in a fast preset that turns out bad
  leaves nothing to go back to, so the quality has to be known (and checked on the result) before the original goes.
  Approved safeguard: every encoded file is checked with VMAF at a few places against its original before the
  original goes to the trash; below the threshold the original stays and the item ends as "skipped: quality". The
  trash (`trash_days`) stays the second line of defence, not the first.
- [todo] Encode on the graphics card to keep the processor free (the owner, 2026-11-23): the point is not speed but
  smooth streaming and playback while a job runs. Agent 1.18.6: NVIDIA encodes (shrink, re-encode, Chromecast version)
  also decode on the card (`-hwaccel cuda`). Checked on the server with the agent's own commands on 30 s clips
  (2026-11-23, GTX 970): H.264 1080p 6.4 → 2.4 s of processor per 30 s, all frames kept; XviD on the card too; 10-bit
  HEVC falls back to the processor (the GTX 970 can't decode it) and still finishes. Not yet seen in a real task.
  Next: NVENC "best" settings for archives (p7, multipass, lookahead; measured in the night benchmark), threads/time
  windows for processor encoders.
- [todo] Load balancing as a job (the user, 2026-11-20): spreading series and films over the disks with the same
  tags so they fill evenly, as a task on the disks screen (a preview like "Free up", optional, maybe suggested when a
  disk passes ~90%). First run done by hand 2026-11-20: 14 folders (~320 GiB) moved from the full disk to the other
  one with "Free up" + an explicit pick (a folder tagged also `anime` and a series being watched were left out).
  Needs: keeping extra tags (a folder with `filmy`+`anime` must not land in a folder that has only `filmy`), and the
  trash: shrink originals stay in the source disk's trash for `trash_days`, so a shrunk disk does not get its room back.
- [idea] Library and servers (stage 2 of docs/plan-multi-server.md, "a shared library from all servers: later"):
  the top switcher gets "All" next to each server; with "All" Library and Downloads merge every reachable server
  (titles marked with their server, e.g. "jmpc · Series (TOSHIBA)"), with one server picked they filter to it.
  "Wake all" for moving files between computers and browsing every library at once.
  Screen-only servers stay out of that (the switcher already shows them greyed out as "screen only").

- [~] The catalog's "New on your disks" row: sometimes something else, e.g. a carousel "Because you watched <title>"
  (from the disks: done, see "Catalog and Remote") or suggestions that are not on the disks (to download by magnet).
- [~] (step 1 done: the catalog on disk, see "Library screens") A library usable without the computer: the catalog cached on the phone (maybe without covers), with what is
  downloaded marked and playable. Moments when the phone reaches a server again are sync points: refresh the cached
  catalog, send positions and watched marks made offline, refresh downloaded copies' subtitles. Incremental, like
  commit hashes: the agent keeps a change counter (or hash) per library and per item, the phone sends the last one it
  saw and gets only what changed since (the whole catalog only the first time or when it is small).
- [todo] Two season 2 extras of one re-encoded series failed: their AVI originals are truncated (the header promises
  more than is there). The check was fixed in agent 1.10.1; the two files only need a new shrink run on that folder.
  2026-11-20: the rerun failed with "no space left" (the disk was full); the series is moved to the other disk by the
  load balancing run, the rerun goes after it.
- [later] The folder browser plays a single file (no next-episode card, no queue); the catalog's series screen is the
  way to watch a series. An episode picker inside the player will cover the rest.
- [~] Audio choice on screens: mpv done (agent 1.13.3, see "Catalog and Remote"); Chromecast still plays the file's
  default track (its receiver switches tracks only in HLS/DASH, a direct file has one audio for it).
  Agreed sheet, for reference: a button next to CC, tracks grouped by language with the file's title
  (lector, dubbing, audio description, commentary), channels (5.1, stereo) and codec; the video pauses while open.
  The choice is remembered as a kind ("original", "Polish lector", "dubbing"), not a track number: per folder in a
  series, otherwise a general preference ("original with subtitles", "lector when there is one"). The kind comes from
  the track title; "original" is the film's language from recognition (TMDB); a track without a title counts only
  by language. mpv and Chromecast get the same choice; DLNA cannot switch tracks (the file's default plays).
- [todo] Details of a running task (the owner, 2026-12-16, during a 1659-file archive encode). The running card shows
  only the count, the space saved so far and the current file. Tapping it should open the task's file list: done
  files with size before → after and the percent saved, the current one with its progress, failures with the reason,
  and what is still queued (with a search or filter for long lists). `GET /api/tasks` already returns all of it in
  `items` (`state`, `size`, `new_size`, `saved`, `path`); only the screen (app and web) is missing.
  Prototype `docs/ux-task-details.html` (D1 a "Files ›" row on the task card, D2 the details page with filters and
  search, D3 the file menu, D4 a finished task). Owner, 2026-12-16: a "Details" button before "Pause" instead of a
  "Files ›" row (it doesn't repeat the card's numbers); per-file progress is a natural next step, not required; skip
  and retry for one file: yes; the estimate-vs-result sentence: fine. A skip reason belongs to the task's goal ("the
  result was bigger" only where the task saves space; an upscale some day would have its own).
  - [ ] built (agent 1.42.0 + app; agent unit tests, the app compiled only): "Details" before "Pause" on a running
    card, a tap on a queued card or a finished line opens the task's files: progress, done / freed / left, "Done
    files: X instead of Y estimated (±N %)", filter chips with counts (only the non-empty ones), a search over 8
    files, groups Now / Failed · skipped / Done (newest first) / Queued (size → about the estimate); a waiting file's
    menu "Skip this file" (the task goes on, the bar still ends at 100 %, the time left keeps its pace), a failed or
    skipped file's "Try this file again" (a new task of one file); "Retry the failed (N)" on a finished task; system
    Back returns to Background work; EN and PL. The file menu has no "open the title / folder" yet (Background work
    has no route to the catalog). The web page has no Background work view at all, so nothing there
- [todo] The web page shows no tasks at all: after "Start" a task can only be followed in the app. A Background work
  view (running, queued, finished, the same details) would be the web counterpart (noticed 2026-12-16).
- [todo] A title's page says when something happens to it in the background or it waits in a task's queue (the
  owner, 2026-12-16, with the task details): e.g. "Encoding to AV1 · 41%" or "Queued in Encode to AV1", linking to
  the task's details.
  - [ ] built (agent 1.42.0 `GET /api/tasks/touching` + app; compiled only): under the copy's actions on an on-disk
    title's page, "In the background: <task> · encoding", "Waiting in a task: <task>" or "In a paused task: <task>"
    (owner only); the task's own percent is left out (2 % of a 1659-file task would read as the file's). Not a link
    to the details yet
- [todo] Download again from a title on disk (the owner, 2026-12-16, after downloading a cam recording by mistake).
  On the "on disk" title page every search element disappears (Internet Archive, the sites, Paste magnet). Wanted,
  simply: a "Download again" button on that page that opens the same SEARCH card as a missing title's. The owner's
  decision: no detection of the copy's quality (cam, resolution) and no automatic steps after the download.
  Prototype `docs/ux-subs-timing.html`, part C. Owner, 2026-12-16: the copies of a title are listed on its page the
  way a series lists its episodes (a "Copies" section: quality, codec, size, where; ⋮ play this one, make it the
  default, open folder, delete from the disk); nothing is removed by itself (C4, C5).
  - [ ] built (compiled only, not seen on a phone yet): "Download again" under "Open folder" on an on-disk film
    (not for guests) opens the same search card as a missing title's; a "Copies · N" section on a film with 2+ copies
    on the same server, newest first: quality · cam/TS tag from the file name or the codec (probed lazily) · size,
    server · disk, "plays by default" in green, the file name; tap/▶ plays that copy on the phone; ⋮ Play, Play this
    one by default (remembered per phone, per server and title; the newest by default; the title page then shows that
    copy), Open folder, Delete from the disk… (the library trash plan: confirm with the trash days, or the reason it
    can't, e.g. still in the torrent client); EN and PL. Series keep their episodes list
- [todo] Subtitle timing by Whisper from the app and the web page (the owner, 2026-12-16). The agent has it
  (`POST /api/subs/retime`, agent 1.20+, Whisper on jmpc's GPU), but neither the app nor the web page calls it, and
  the automatic run only re-times "unsure" fits. A cam recording's subtitles fitted "bad" (z 3.8-3.9, all three
  candidates; the room sound is noisy) and were left out of sync. Wanted: a "Fit to speech (Whisper)" action in the
  subtitle sheet for any file, also one judged "bad", with progress and the result (cuts, matched lines).
  Prototype `docs/ux-subs-timing.html`, parts A and B. Owner, 2026-12-16: no "Stop" button for now. Needed in the
  agent: keep the re-timed file's original next to the film as `earlier-YYYYMMDD-HHMM`, so undo = choosing it.
  Slow start of the same film on the Pixel: the agent served it at ~900 MB/s locally during the archive encode, so
  the delay is on the phone or Wi-Fi side; not measured on the phone (adb was off).
- [idea] The folder browser as the place for jobs on its files: shrink, missing subtitles (both there), and more as
  they come. Zip archiving gives videos almost nothing (already compressed), so no.

## UX notes (observed while testing)

Written down as seen, also when unsure whether it is a problem at all. Reviewed with the owner on 2026-11-20
(the approved fixes are numbered in `plan-12-points.md`); each note says where it went. From 2026-11-22 new findings
are fixed as they come and reported, not only noted.

- [replaced: stage 1 job screens] 2026-11-20, "Old formats" preview (emulator, jmpc): ~2 minutes of "Preparing the preview…" with the bar standing at
  the start (the damaged-sound check spends up to 90 s); nothing says what it is doing or how long it takes.
- [replaced: stage 1 job screens (B1-B4)] 2026-11-20, "Old formats" preview: every one of 494 items is ticked, and the button reads "Shrink" (the screen is
  "Update old formats"); one tap starts ~40 h of CPU work. Damaged-sound items sit among the picture conversions
  with nothing grouping them (the job grouping prototype `docs/ux-jobs.html` covers this).
- [replaced: A1 task list] 2026-11-20, "Disks and tidy-up": five tool buttons ("Tidy up", "Duplicates", "Old formats", "Subtitles", "Get
  subtitles"); "Subtitles" next to "Get subtitles" doesn't say the first one fits subtitles already on the disk.
- [fixed 2026-11-22: the disk card offers it under 15 % free] 2026-11-20, "Disks and tidy-up": "Free up space" is offered on a disk with 718 GB of 1.8 TB free.

- [fixed: agent 1.15.0] 2026-11-20, catalog: a library folder's subfolder that holds many series (e.g. `ANIME/<series>/…`) is one unrecognised
  item named after that subfolder; the series inside don't get their own titles in Discover/Browse. (Addressed by agent
  1.15.0; how to show the group, a category or a tag, is in the prototype `docs/ux-jobs.html`.)
- [open: the file-hash check of agent 1.17.4+ may correct it; recheck] 2026-11-20, catalog: an anime series without a year in its names was matched to a 2022 title of the same name (the
  original is from the 1990s).
- [open bug] 2026-11-20, phone player: an MKV with an MPEG-4 ASP picture and two 5.1 AAC tracks played with a black picture and
  "Dźwięk: Brak" (no audio track offered), with no audio-error dialog. An old format ("Stare formaty" fixes the
  picture); why no audio track is offered is not known yet.
- [fixed] 2026-11-20, covers in "Miniatury" mode: after a start without the server, the blurred thumbnails stay when the server
  comes back; sharp covers return only after the app is restarted. (Addressed in the next app.)
- [fixed: a touch holds the turning for 15 s] 2026-11-20, Discover hero carousel: it can turn to the next slide just as "Odtwórz" is tapped, so another title
  starts than the one looked at (seen offline: tapped on one film, the dialog named another).
- [fixed: dark label background and fade] 2026-11-20, Discover hero: the small pink label over a bright cover is hard to read.
- [fixed: new description] 2026-11-20, server picker: "Wszystkie serwery" is described as "pobieranie po jednym serwerze", which no longer
  matches Downloads with a single torrent server (no chips).
- [plan G2] 2026-11-20, phone player: the title is still the release's file name ("… (1080p BluRay x265 …).mkv"), while the
  Remote now shows the recognised name.
- [plan G5] 2026-11-20, playing on jmpc from a folder: the app stays on the folder; the Remote has to be opened by hand.

- [approved fix 17] 2026-11-20, Remote, Audio sheet: a track's own title can contradict the detail line under it ("English: 5.1ch
  (AC3 640Kbps)" over "5.1 · AAC": the file really has AAC; the title is the release's). Which one to trust is unclear.
- [approved fix 11] 2026-11-20, Remote on jmpc: the title shown is the raw file name with release tags
  ("[group].Title.02.Episode [1080p.BRrip.x264.Dual-Audio].mkv"), not the recognised series/episode as in the catalog.
- [approved fix 9] 2026-11-20, tasks: item errors are cut from the front ("ffmpeg failed: e left on device Error writing trailer of
  /media/…/.Film.mp-shrink.part.mkv: No space left on device"): starts mid-word, shows a hidden temp path, and 457
  identical errors are listed one per file instead of one reason.
- [approved fix 3] 2026-11-20, shrink / "Update old formats": the preview promises space saved, but originals go to the trash on the
  same disk for 14 days, so the disk fills up during a big run; nothing on the preview or the task says so.
- [approved fix 19] 2026-11-20, Remote: after leaving the Remote (app in the background, nothing of ours playing) its session service
  stayed in the foreground for 10+ minutes (another app's paused cast session on the TV was selected).
- [approved fix 13; plan G3] A Chromecast variant keeps the audio track it was prepared with: after switching the language on the phone,
  casting the same film again uses the old variant (no "Prepare" offered, it already exists). Unclear whether a
  second variant per language, or a hint "prepared with English audio", is wanted.
- [approved fix 15] "All servers": a title on two servers resumes only on the copy where it was watched (positions are per server);
  the merged cover may open the other copy from zero. Flagged in the prototype as a simplification.
- [approved fix 12] "All servers" in Downloads and Folders is a chip row, not a merged list: it reads like a filter, while Library
  really merges. Could confuse; check with the user.
- [approved fix 16] 2026-11-20, "All servers", Continue watching: the server prefix cuts the next-episode label to "jmpc · Dalej: S1 …"
  (with one server it read "Dalej: S1 E3"); with several servers the prefix may matter less than the episode.
- [approved fix 1] 2026-11-20, "All servers": "Uśpij" (suspend) in the header acts on the active server only, while the header says
  "All servers"; it disappears when the Downloads chip picks the laptop (no power control), which hints at the hidden
  active server.
- [approved fix 8] 2026-11-20, folder ⋮ "Move to…": the target list shows names and tags but not the free space of each disk, so
  picking where a big folder fits needs a trip to "Disks".
- [done 2026-11-23: no `mp-test-*` file is left on the server's disks or downloads] 2026-11-20, Downloads: "Odłożone w tym tygodniu" lists the test files `mp-test-*.avi/.mkv` ("left in downloads");
  test leftovers from an earlier session, to be removed from the server's downloads with the user's yes.
- [approved fix 18] 2026-11-20, Discover: the hero still says "Nowe na twoich dyskach" (new on your disks); item 7 added "Because you
  watched" as a row, the hero kept its old role. Unclear whether the hero should also change.
- [approved fix 10] 2026-11-20, "All servers", Folders: the server whose folder was opened last moves to the top of the list (it
  becomes the active one), so the sections swap places between visits; inside a folder nothing says which server
  it is on (the path shows "/").
- [approved fix 2] 2026-11-20, task card: "Monitor" sits right next to "Cancel" on a running task; a slip cancels a five-hour move
  (cancel has no confirmation).
- [approved fix 14] 2026-11-20, a title's screen: "Na serwerach" (on servers) with one row also shows when the title is on one
  server only; it says nothing new there.
- [approved fix 1] 2026-11-20, "All servers" with every server away: the header button says "Obudź" (wake) and wakes only the active
  server; "Wake all" lives in the switcher sheet.
- 2026-11-20, offline: an episode that is not on the phone opens the player, which sits at 00:00 / 00:00 with a
  spinning pause button and no message (watched for 28 s). The list doesn't say which episodes are on the phone
  apart from the buffer bar; tapping one that isn't should say "not on the phone, server unreachable" instead.
- 2026-11-20, offline: the hero offers "Odtwórz" for a film that is only on the server.
- 2026-11-20, offline: covers are blank on a cold start (not kept on disk).
- 2026-11-20, "Tidy up" (emulator, jmpc): 31 of 33 items are "unsure" moves between the films and cartoons folders
  (Filmy ↔ Bajki, Anime → Bajki), shown unticked because the folder the user chose wins. They fill the list and hide
  the few real suggestions; maybe a collapsed "Unsure" section, or leave Filmy ↔ Bajki out entirely.
- 2026-11-20, "Tidy up" and "Duplicates" previews take ~50 s to 2 min with no hint of what is being checked. Next app:
  the name of the file or folder being checked under the bar.
- 2026-11-20, "Subtitles" (fit) preview: all 578 items ticked, "about 289 min of work", and "38 MB" (the size of the
  subtitle files, which says nothing here). Fitting keeps the originals, so less risky than "Old formats", but one
  tap still queues hours of work.
- 2026-11-20, "Get subtitles": the language dialog's button said "Download" although it only opens a preview (fixed
  in the next app: "Preview"); 1115 items "about 1115 min", which OpenSubtitles' daily limit spreads over
  days. Maybe start with films that have none at all, or let the user pick a folder first.
- 2026-11-20, "Free up space" with "Up to 15% free" on a disk that is 39% free: the preview says only "Nothing to
  do." and "Skipped (4)", not that the disk already has more than 15% free. Fixed: a warning says so (agent 1.15.3).
- 2026-11-20, "Subtitles" preview with the videos right in the library folder (no subfolders): "Checked 0 folders".
  The number isn't folders at all: for "Subtitles" it counts subtitle files fitted before (left out), for "Get
  subtitles" the videos that already have them ("Checked 664 folders" on jmpc). Fixed in the next app: "N subtitle
  files fitted before, left out" / "N videos already have them", and no subtitle-file size in the summary.

## Where to watch (`plan-streaming.md`, in progress)

- [ ] Wish (2026-12-01): a title page, a magnet and the wishlist show which streaming services have the title in the
  household's country (checked by the agent on the services' public pages, no keys, no subscription list) and open
  the service's app on it on the phone, or its page in the computer's browser. No playback of the services in our
  player.

Agent 1.26.0 (`mp_where.py`):
- [x] `GET /api/catalog/where` on a throwaway agent on the laptop: Netflix checked live from the home IP (a series on
      Netflix PL → `here` with `ads`; a public-domain film with a stale Netflix id → `not_here`), other services
      `phone`; the batched form answers from the cache with `pending`; `/where/open` refuses a non-service address
      (2026-12-01, laptop, API only)
- [x] the same on jmpc after deploy; `features.where_to_watch`, `where_open` true there; `/api/config/where` answers
      (2026-12-02, jmpc, agent 1.26.0, API only)
- [x] "Open on computer" on the laptop (throwaway agent, Xfce): `xdg-open` → `exo-open` opened the Netflix page in
      Firefox on the screen (2026-12-01, laptop, API call, window seen with `wmctrl`)
- [ ] the same on jmpc's screen (Cinnamon), and that it wakes the screen

App (`Where.kt`, release v1.261202.0843 on the emulator against jmpc agent 1.26.0):
- [x] title page, not on the disks: "Watch on" row under the buttons; Netflix from the agent ("also with ads"),
      Apple TV faded "not checked" (2026-12-02, emulator, v1.261202.0843)
- [x] Disney+ "checking…" then here / gone. On the emulator it first stayed "not checked": a title Disney+ doesn't offer
      in Poland redirects to the home page `/pl-pl` (desktop and mobile alike, checked with Chrome), not to the 404
      page the rule knew; an available one ends at `/pl-pl/browse/entity-…` titled "Oglądaj <title> | Disney+".
      Fixed (home page → `not_here`): a Disney+ series → `here` and the sheet "available in your country"; a film
      Disney+ doesn't offer here → "checking…", then left out; both results reached the agent's cache (2026-12-02, emulator, v1.261202.0920)
- [x] while the agent answers the first time (Wikidata + the services' pages, ~20 s seen once) the row shows
      "Watch on · checking…" instead of nothing (2026-12-02, emulator, v1.261202.0920)
- [x] Settings shows "not checked yet, the link only" for services the phone has no check for (HBO Max, Prime
      Video, Apple TV, Crunchyroll), not "checked by the phone" (2026-12-02, emulator, v1.261202.0920)
- [x] title page on the disks: the same row above the Episodes / What next buttons; a service with `not_here` is
      left out (2026-12-02, emulator, v1.261202.0843)
- [x] tapping a service: the sheet with "Open in the browser" (no Netflix app on the emulator) and "Open on jmpc"
      (2026-12-02, emulator, v1.261202.0843); "Open on jmpc" not tapped (codec tests on jmpc)
- [x] without the app the browser opens on the title page (`ACTION_VIEW` → Chrome) (2026-12-02, emulator, v1.261202.0843)
- [ ] with the service's app installed: "Open in the <service> app" opens the app on the title (phone)
- [ ] a bot check: the yellow "<service> wants to check you're human · Check" line, the full-screen page, Done →
      checked again
- [ ] magnet: "Also on <service> · Open" under the recognised title; tapping it stops the auto-close
- [x] wishlist: a Netflix badge on a title Netflix has here, none on a title with only unchecked services (2026-12-02, emulator, v1.261202.0843)
- [ ] wishlist: badges of a title checked for the first time appear while the list is open (the polling)
- [x] Settings → Search → "Services and keys": OpenSubtitles row, the switch and per-service switches; Netflix
      off and on again saved on the server (`/api/config/where`) (2026-12-02, emulator, v1.261202.0843)
- [x] Wish (2026-12-01): "Want to watch" also on the page of a title on the disks (button next to Episodes / What
      next; it turns into "On your list" and the title shows on the wishlist as "on a disk") (2026-12-02, emulator, v1.261202.0843);
      the owner hasn't tried the wishlist itself yet (Library → the chips under the carousel → "Want to watch (N)")

Agent 1.27.0 + app (all services, Filmweb):
- [ ] Wish (2026-12-02): every service prepared as data ("like the search engines with {q}"), the hidden WebView for
      those that need a browser; Filmweb as the main source, the page checks as a backup; know which services other
      countries have (the customer won't be only Polish)
- [x] Filmweb on a throwaway agent on the laptop (country PL): a film with a subscription on Netflix and nine rent
      stores from 8.90 zł; a series on Disney+ and a Polish store; a series on HBO Max, Canal+ and Netflix; an Apple TV+
      series on Apple TV (2026-12-02, laptop, API only, before Filmweb became the only answer when it knows the title)
- [x] the same on jmpc after deploy: `country` PL guessed from the time zone (the system runs in English: the first
      guess from `LANG` said US, fixed), the "filmweb" row; a film → Netflix subscription and ten stores from 8.90 zł,
      another → Prime Video and ten stores; titles cached by 1.26 are fetched again with the Filmweb id
      (2026-12-02, jmpc, agent 1.27.0, API only)
- [x] title page: subscriptions as chips, the stores as one "Rent or buy from … (N)" chip that opens into the stores
      with their prices; the sheet of a store says "Rent from … · buy from …"; the note under the row names filmweb.pl
      (2026-12-02, emulator, v1.261202.1032, agent 1.27.0, Polish UI)
- [x] a title Filmweb doesn't know (outside Poland, or switched off): the page checks as in 1.26; with Filmweb off in
      Settings, an anime series: Disney+ and Crunchyroll "checking…", then Disney+ left out (`not_here`) and Crunchyroll
      shown, both from the agent's rules, both reported to the agent (2026-12-02, emulator, v1.261202.1032); Prime Video
      on the phone not seen yet (no title on the disks with a Prime Video id)
- [x] found by this test: Filmweb's search matched the series to a later film of the same name (no date in Wikidata)
      and its empty list hid the phone's result. Agent 1.27.1: the year from P577 or P580 (a series' start), no search
      without a year, also the search's matched title (Filmweb keeps a romanised original title), an empty Filmweb
      list isn't the answer; older matches looked up again. The series now gets Crunchyroll from Filmweb
      (2026-12-02, jmpc, agent 1.27.1, API)
- [ ] wishlist badges and the magnet line only for a subscription or a free offer, never for a store
- [x] Settings: "Country: Poland", the Filmweb row and its switch (off saved on the server) (2026-12-02, emulator,
      v1.261202.1032)

Agent 1.28.0 + app (other countries, `docs/research-where-to-watch-countries.md`):
- [x] moviepilot.de for Germany on a throwaway agent on the laptop (country DE): a series with only shops on
      moviepilot and HBO Max found by the page check, a Netflix series, a public-domain film rented on Amazon from
      0.99 €; "Disney Plus" mapped to Disney+; a 0.01 € placeholder price dropped (2026-12-02, laptop, API only)
- [ ] the app with country DE: EUR prices, "Offers from moviepilot.de and the services' own pages", the Settings row

Agent 1.29.0 + app (the AlloCiné family):
- [x] allocine.fr / sensacine.com / adorocinema.com on a throwaway agent on the laptop (countries FR, ES, BR): HBO Max
      and Canal+ in France, HBO Max, Prime Video and Filmin in Spain, Prime Video, Claro TV+, HBO Max and Looke in
      Brazil; "-pvc" channels counted as the service; DE "Amazon Prime" mapped to Prime Video (2026-12-02, laptop,
      API only)
- [ ] the app with country FR: "Offers from allocine.fr and the services' own pages", the Settings row, an AlloCiné
      offer opens the service's own link

Agent 1.30.0 + app (Norway, Japan):
- [x] filmweb.no and eiga.com on a throwaway agent on the laptop (countries NO, JP): Metropolis (1927) in Norway on
      Altibox and Telia Play, in stores (Apple TV, Prime Video, Rakuten TV, SF Anytime, YouTube); a film in Japan on
      Prime Video and U-NEXT, FOD rental 330-385 yen, Apple TV purchase 2,100 yen; affiliate tags and the Prime Video
      redirect removed from the links (2026-12-02, laptop, API only)
- [ ] the app with country JP: yen prices, "Offers from eiga.com and the services' own pages"

Agent 1.31.0 + app (Reelgood: US, CA, GB, AU, NZ):
- [x] Reelgood on a throwaway agent on the laptop (countries US, GB): Metropolis (1927) found by its search (not the
      2001 namesake) with Kanopy, hoopla, Pluto TV, Tubi and stores in the US, Prime Video and BFI Player in the UK; a
      1959 series found as a show, offers from its episodes (2026-12-02, laptop, API only)
- [ ] the app with country US: dollar prices, "Offers from reelgood.com and the services' own pages"

Agent 1.33.3 (subtitle downloads):
- [x] downloading subtitles works again: since agent 1.22.1 a second `_CUE` regex in `mp_subs` replaced the one the
      empty-file check and the ad stripping used, so every download of an SRT with 10+ cues failed ("ms() missing 4
      required positional arguments"); Italian subtitles downloaded for a film over the API on the server, unit tests
      added (2026-12-05, server, API)
- [ ] the same from the app's subtitle sheet

Agent 1.33.4 (archive.org torrents that stop at 99.95 %):
- [x] a large archive.org torrent missing only its last piece is completed over HTTP by `mp_iafill` (since agent
      1.21.1 progress was rounded to one decimal, so 99.95 % read as 100: the fill skipped it as finished, it stayed at
      99.95 % for good and automatic subtitles ran on a file with its last 1 MB missing); percent now says 100 only
      when complete (`mp_torrents.pct`), unit tests added; on the server a 2 GB item re-added through the API stopped
      at 99.95 %, 3 minutes later 1 MB fetched from archive.org, MD5 matched, the torrent at 100 % and paused
      (2026-12-05, server, API)

App (other countries' apps in "Watch on", their filters read from the makers' APKs, not on a device):
- [x] the Prime Video app doesn't take an Amazon US/UK store link (`www.amazon.*/gp/video/detail/amzn1.dv.gti.…`,
      `cmd package resolve-activity`), the rewritten `app.primevideo.com/detail?gti=…` opens the film's page in it
      (2026-12-04, Pixel, by `am start`)
- [ ] the same from an offer's button in the released app (the rewrite itself checked only on sample links)
- [ ] Hulu, Peacock, ITVX, NRK TV etc.: the button names the app when it is installed (only with such an app on a
      phone; YouTube is on every phone: a YouTube rental offer from NO/US says "YouTube")
- [ ] the first monthly applinks run after this change: the new apps get snapshot entries, no PROBLEM lines for the
      made-up `expect` links

Agent 1.32.0 + app (a VPN doesn't mix another country in; the owner's wish, 2026-12-02: Netflix seen from Czechia
must not say "available" while the household is in Poland, with a VPN on the phone or on the server):
- [x] agent: behind another country it skips its page checks and says `away`, a phone check `from` another country
      isn't kept, back home it checks again (2026-12-02, unit tests only)
- [x] the app with the server "away" (jmpc's household country set to CZ for a few minutes, the traffic leaves from
      PL): Netflix and Apple TV "not checked", the red line under "Watch on", "Country: Czechia" and the red line in
      Settings → Services and keys (2026-12-02, emulator, v1.261202.1313, PL only)
- [x] the app with the phone "away" (same setup, a Disney+ title): the phone's red line, no WebView check
      (2026-12-02, emulator, v1.261202.1313)
- [x] fixed after that test: the phone-checked service said "checking…" for ever while away, now "not checked"; the
      "checked on the services' own pages, from home" line hidden while the server is away without a listing site
      (2026-12-04, emulator, v1.261202.1344, a Disney+ title: Disney+, Netflix, Apple TV "not checked", both red lines)
- [ ] a real VPN on the phone and on the server when the owner has one
- [x] Prime Video and Max open in their apps on the title (2026-12-04, Pixel, v1.261204.1945: "Crunchyroll (Prime
      Video)" on a series opened the Prime app's page of that series, the gti fetched by the phone; HBO Max opened the
      Max app on the film)
- [x] agent 1.33.0: a title Filmweb knows still gets the page checks of services Filmweb doesn't follow; a series
      with only "Crunchyroll (Prime Video)" on Filmweb now also shows "Crunchyroll" (the phone checked its page: here)
      and that button opens the Crunchyroll app on the series; the channel's button the Prime app (2026-12-04, Pixel,
      v1.261204.1945 + agent 1.33.0 hand-deployed)
- [ ] the service's app opens on the title from "Watch on" (next app): Prime Video (was the browser: the app takes only
      `app.primevideo.com/detail?gti=…`, the phone now fetches the gti), Max (`www.hbomax.com` → `play.hbomax.com`, the
      app opened on the film by hand, 2026-12-04, Pixel), Prime Video store offers into the Prime app too, Player and
      CDA through their apps; without the app or when the gti fetch fails, the browser. A channel inside Prime Video
      ("Crunchyroll (Prime Video)") opens the Prime app (v1.261204.1919 sent it to the Crunchyroll app, which refused
      it, and Firefox opened: 2026-12-04, Pixel). MUBI, SkyShowtime, Polsat Box Go, Canal+ through their apps (read from
      their APKs, not on the test phone); Rakuten TV films through `deeplinkmobile.rakuten.tv/movies/<slug>` (the
      rewrite checked on the emulator with the app, 2026-12-04; the app button itself not yet)
- [x] monthly check of the apps' link filters (`tools/applinks`, schedule-only CI job `applinks`): offline run on 13
      apps (7 pulled from the Pixel, 6 from APKMirror) reproduces the filters found by hand and the expected links,
      and reports a changed filter (2026-12-04, laptop). The first run on the `vps2` runner: APKMirror answers 403 to
      the VPS's IP for every app (2026-12-04), so APKPure's direct download became the source (from the
      laptop: MUBI, Rakuten, CDA and Player with the pinned signers and unchanged filters, 2026-12-04); APKMirror
      stays as the fallback. First scheduled run on the runner with APKPure (2026-12-04): 12 of 13 downloaded,
      but APKPure has only the Android TV builds of Max and SkyShowtime (reported as changes; such a build is now
      `UNAVAILABLE`, checked on its SkyShowtime file) and no Crunchyroll (`UNAVAILABLE`, not a failure); the third run
      passed (2026-12-04, `vps2`): 9 apps checked, Max, Disney+ (its APKPure file is the TV build: version code
      1796250390, armeabi-v7a and xhdpi splits only), SkyShowtime and Crunchyroll unavailable from the runner, so
      those four only from home or a phone (`adb pull` + `--apk`)

## Since agent 1.38.1

- [x] an AV1 file cast with on-the-fly transcoding on a server whose card can't decode AV1 (GTX 970): plays from the
      start and after a seek (2026-12-16, agent 1.38.1, Chromecast with Google TV, 2-min SVT-AV1 p6 CRF 38 clip: playing
      ~16 s after the request from the start, ~12 s from a fresh transcode at 30 s, seek to 80 s in ~2 s, transcode
      ~10x real time, picture sharp per the owner; started through the API, not from the app). Agent 1.38.0 failed on the first segment (ffmpeg's `av1` decoder with `-hwaccel cuda`);
      by hand, dav1d + NVENC transcoded a 2-minute 1080p AV1 clip in 10.5 s (2026-12-16, jmpc). Same for "Prepare"
      of an AV1 file.


## Archive encoding by time, quality and space (`plan-archive-tradeoff.md`, in progress)

Screens approved as the prototype `docs/ux-archive.html` (2026-12-16). Owner wishes noted on the way: the picture size
offers only heights below the tallest file of the selection (down to 144p, "unchanged" is in practice a 4K ceiling);
no "must play on" filter (background/live transcoding covers TVs without AV1); measuring may pause the running
encode, the goal is no processor noise; underclocked processors (the profile follows the clock cap).
- [x] profile on jmpc: 6 points × 4 samples, the running encode paused only for each point and resumed after
      (ffmpeg state `T` during a point, task note "Paused for a moment…"); `GET /api/encode/profile` shows hardware,
      clock cap 3000 MHz, encoders measured / from research (2026-12-16, jmpc, agent 1.39.0). Found on the way:
      VMAF paired frames by time (Matroska's 1 ms timestamps: 64 instead of 94), NVENC first measured outside
      VMAF 93 (extrapolated to smaller than SVT p8; now CQ 30/38 bracket it), "complete" ignored sample numbers
- [ ] the agent restarted in the very second a task starts its next file: the new agent stopped the fresh ffmpeg as
      "no task owns" it and the file began again a minute later (seen 2026-12-16 11:33, older than 1.39; harmless,
      a minute lost)
- [ ] tradeoff for a scope: SVT-AV1 p6 default; numbers close to a real encode of the same files (size ± 15%,
      time ± 25%). Sliders vs the plan's preview of the same setting agree (1748 vs 1749 files, 610 vs 613 GB freed,
      jmpc, 2026-12-16); a real encode not compared yet
      — the running task created before 1.39 (old estimate): its first 7 done files came out 3-60% bigger than
        estimated, +23% in total (7.0 vs 5.7 GB). Says nothing about the 1.39 model yet; compare once a 1.39 task runs
- [x] web page Encode screen (Library › "Encode…", folder › "Encode this folder"): sliders with locks, picture heights
      of the scope, sound, encoder by hand, measurements page, hours, preview → plan; in a browser against jmpc,
      PL and EN, no JS errors (2026-12-16, headless Chrome, agent 1.39.0). "Start" not pressed (it queues a real task)
- [ ] app Encode screen (agent with `encode_tradeoff`; older agents keep the old Encode screen): the same sections as
      the web page, sliders with locks (lock one, move another, the third follows), result card and plot, "Encoder:"
      sub-page (pick by hand → sliders show its result, "Back to the sliders"), "Measurements" sub-page (polls every
      5 s, pause/measure/measure again), system Back leaves a sub-page first; Preview → the plan screen without the
      processor/graphics card switch (a plan with `setting`), Start queues the task with that point and CRF
      — owner on their phone: "looks pretty good" (2026-12-16, v1.261216.1152); the parts above not checked one by one yet
      — owner: the locked slider could still be moved; now the locked line is disabled (app and web, agent 1.39.1;
        web checked in headless Chrome against jmpc, the app compiled only)
- [ ] codec install from the measurements sub-page (agent 1.41.0, `features.encode_codecs`; web page and app): on a
      Linux server whose ffmpeg lacks SVT-AV1 or libvmaf (a VM or a throwaway agent, not jmpc: its ffmpeg is a hand
      install with both), "Install" shows the steps and a progress bar with MB, Cancel stops it and "Resume" goes on
      from the `.part`; at the end `~/.local/opt/ffmpeg-svt/bin` → the new build (only `ffmpeg`, `ffprobe`,
      licence), `magneticplayer.json` next to it, the hardware line shows the new ffmpeg with libvmaf "yes", the
      encoder list gains SVT-AV1, the profile says "hardware or ffmpeg changed" and measures again, "Prepare"/live
      transcoding still use the card (NVIDIA: a driver too old for the newest branch makes it fall back to the next
      older one, agent log "doesn't drive the graphics card"); an agent restart keeps using it; "Remove" goes back
      to the system ffmpeg. An error shows its details. A server with a hand install in that folder shows "update it
      by hand"; Windows shows "Linux only for now"; an older agent keeps the "later version" note.
      Checked so far: unit tests with a fake GitHub, and one real install from GitHub into a scratch folder on the
      laptop (n9.1 autobuild, checksum OK, libsvtav1 + libvmaf, ~200 MB unpacked; card check not run)
      — deployed on jmpc (2026-12-16): the hand install is recognised (`installed.by: hand`, nothing missing, no
        Install button), the running encode re-attached after the restart; the app compiled with it (not seen on a phone)
- [ ] ETA of an AV1 p6 task no longer ~2.2× too short
- [ ] encode with `setting` (point + CRF), `audio_fix`, `loudness`, height from `options.heights` (240/144 for a
      360p selection)

### File integrity

- [ ] Check files on a phone in Polish and English. Limit the scope to one folder, select a subset and confirm
      that only those files run. An older server hides the action.
- [ ] Include a clean clip, damaged H.264 and AAC, and an unreadable container. Check the errors-only filter,
      paths and reasons. Cancel a long check. Compare original hashes before and after.
- [ ] Encode a clip with broken NAL units. Even if FFmpeg exits successfully the original stays in place.
      An encoder failure on a clean file should have its own reason.

### Sending files and links by hand (agent 1.45.0)

- [x] Web page: two files picked at once arrive intact, a text file is refused, progress and "To put away" in PL and EN
      (2026-12-21, headless Chrome, throwaway agent on the laptop). A 59 MB public-domain film from a link on
      archive.org downloads to the end; a home network address is refused.
- [x] Web page: dropping a file on it (from the Library tab too), Cancel, closing the page mid-file (the browser warns)
      and picking the same file again: goes on from where it stopped, identical bytes; "Move" to the suggested folder
      (2026-12-21, headless Chrome through a slow proxy).
- [x] App (emulator, Android 13, debug build, 2026-12-21/22): "File or link" → one and two files from the system picker
      (`Download/` and `Movies/`); progress visible at once above "To put away", Cancel, sending again goes on from the
      same place. The server stopped mid-file and the app's process killed → opening Downloads with the server back
      sends the rest at once, identical bytes.
- [x] App: Share → "Send to server" from the Files app with two files; "Download from a link": wrong text's error, a link
      shared as text from another app, progress, Remove. PL and EN.
- [x] An older agent (1.44.0, no `fetch_link`): only "Send a file from the phone".
- [x] App on a real phone: a 7.8 GB file sent over Wi-Fi from a Samsung (2026-12-22).
- [ ] App on a real phone: Share from the gallery; a file that isn't a
      video; the 15-minute retry without opening the app; a link in the clipboard fills the dialog.
- [ ] A link download interrupted by an agent restart (so far only in `test_fetch.py`); a guest sees neither button.

### A subtitle download the server remembers (agent 1.46.0 + the next app)

Seen in use: fitting subtitles to a 7.8 GB film took 4 minutes with no progress shown, was given up twice, and the second
try waited for the first and did the work again. 2 min 40 s of it was reading the whole file for a subtitle track it
doesn't have.

- [x] Server (`test_subjobs.py`, throwaway agent on the laptop, a public-domain film shifted by 3 s, a stub subtitle
      provider, 2026-12-22): the same request while it runs returns the same job; `pct` and `eta`; a film that was just
      sent is analysed by itself; the fit asked for again takes ~2.5 s instead of a minute.
- [x] Web page (headless Chrome, PL and EN): the window opened during a job shows it, also after closing and opening it
      again, and says how it ended.
- [x] App (emulator, debug build): the line on the title's page and in the subtitle sheet; the player opened during a job
      shows it over the picture and loads the subtitles when it ends.
- [x] App: Back while typing in the Library's search closes the keyboard, the next Back clears the search (EN, Back key;
      also after returning from a result). On a busy emulator two quick Backs sometimes left the app (they queue up);
      at a normal pace each one is one step.
- [x] App (emulator, PL): a download that ended while nobody looked is told on the title's page; one started elsewhere with
      the page open appears by itself; the sheet closed and opened again during a job; a result tapped in the sheet.
- [ ] On a real phone: Back by gesture while typing; the whole flow on a big film on jmpc's USB disk (how long the fit
      takes now, whether the time left is near the truth from the start).
- [x] App (emulator): a failed download's message on the title's page.
- [ ] A failed download's message in the sheet; an older agent (no `subs_jobs`); a guest.
