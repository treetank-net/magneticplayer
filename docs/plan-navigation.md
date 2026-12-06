# Plan: a navigation map that makes sense

Status: proposal (2026-12-06), waiting for the owner's decisions below. The HTML prototype (Polish, current map next
to the proposed one) is kept outside the repo, like the other `ux-*.html` boards.

## Why

The owner (2026-12-06): it was hard to get to "Want to watch"; the views stopped being consistent; the screen with
the server's running compression is almost impossible to reach for someone who doesn't know the menus. Wanted: a
full map of the app's views, rearranged so it is logical; screen contents checked for things that belong elsewhere,
information overload and too much scrolling.

The goal is the same as in `plan-title-screen.md`: **intuitive** (the user always knows where they are and what
happens next), **one thing = one place, one name**, no dead ends. This plan applies those rules to the whole app.

## The map today (from the code, 2026-12-06)

```
Header: server name ▾ (ServerSheet) · status · Wake/Suspend · ⋮ (unlock screen, change server, servers and pairing)
├─ Library
│   ├─ Discover ── hero · Want-to-watch tile · mood chips · ~11 cover rows (≈5 screens)
│   ├─ Browse ──── age · genres · topics · language · decades · folder tags · people (≈2.5 screens) → Results
│   ├─ Folders ─── servers · "Disks and tidy-up" card · folder cards (✎ settings, 🗑 remove) → folder → files
│   │                └─ Disks and tidy-up (A1, ≈2.5 screens, 15 rows) → job screen → preview → Background work
│   ├─ title page (TitleScreen / MissingBody) → person, Results, What next, Optimise (E2) → job → preview
│   └─ Want to watch (only from the Discover tile and the last Discover row)
├─ Downloads ── uploads to file · torrents · "After download" runs (below the fold) · uploads filed this week
│   └─ files of a torrent · after-download run (replaces the whole tab)
├─ On the phone ── copies → phone title page (its own stack)
├─ Remote ── target chips (2nd tap on a chip = server menu) · remote · mpv extras
└─ Settings ── Servers (fills the first screen) · Search · On the phone · Other (Downloads, After download, Updates, About)
    └─ server details: a 2-3 screen dialog (updates, encoder, devices, rename, remove)
```

Activities outside: the on-phone player, the magnet dialog, Google's Cast controller, the Internet Archive search
and the in-app browser (full-screen dialogs).

## What is wrong (grouped; file:line in the 2026-12-06 review notes)

1. **Things you can't find.**
   - Background work (running compression, its progress, errors) only via Library → Folders → "Disks and tidy-up"
     card → "Background work"; the card hides when a tag filter or search is on. The task notification opens the
     app on whatever tab was last open.
   - Want to watch: one tile on Discover; nothing in Browse, Folders, the title page or the phone tab.
   - Internet Archive search: only from a missing title or Settings › Search engines; not from Downloads.
   - Search engines setup: Settings, or a missing title's page.
   - "What next" opens by itself when a film ends; there is no button for it.
2. **Admin mixed into browsing.** The Folders segment holds folder administration (add, ✎ settings dialog, 🗑 next
   to the tap target, storage profile, replication) and the whole "Disks and tidy-up" area. Persistent server
   automation (fix new files' sound, subtitles for new files, folder profiles, trash days) lives inside job screens
   and dialogs, with no Settings page.
3. **Too many doors to the same thing, with different words.**
   - Making files smaller: Compression, Downscale, Re-encode, the folder's shrink icon and its storage profiles
     ("Good / Compact / Small"), "Shrink now…" in the folder dialog, the after-download "Shrink" step: 8 doors,
     5 option models, 3 names for the top quality ("Bez widocznej różnicy", "H.265 jakość", "jak oryginał").
   - Subtitles: "Subtitles…" sheet, "Get missing subtitles" (4 forms), "Fit to the film", "Search subtitles" on the
     Remote.
   - Picking a server or a screen: about 10 places; two different "where to play" components (ScreenChooser and the
     player's own dialog).
   - "After download" means three things: the per-torrent stop/suspend choice, its default in Settings › Downloads,
     and the server's step recipes.
   - Wake appears in 6 places, pairing in 3, updates in 3.
4. **The same state, different words.** Downloads tab vs title page: "pobiera" / "Pobieranie 42 %", "gotowe,
   udostępnia" / "Pobrane", "w kolejce" / "Czeka", "100.0% z 4 GB" (raw double) / "99 %"; "No sources" only on the
   title page. Delete: "Usuń razem z plikami" vs "Anuluj pobieranie", same action.
5. **Long screens.** Discover ≈5 screens; a series title page ≈4 (8+ with seasons open); Settings' first screen is
   only servers; "Disks and tidy-up" ≈2.5; the server dialog 2-3 screens inside an AlertDialog.
6. **Overloaded spots.** Title page status block: up to 7 parts before "Want to watch" (series summary, play row with
   4-5 unlabeled icons, download card, phone copies, after-download, servers, where + folder). The Downloads tab
   mixes four streams (uploads, torrents, after-download runs, uploads again). Torrent status line: up to 7 tokens.
7. **Dead ends and silent states.**
   - Back on a tab's top screen closes the app; the Remote has no way back to the title.
   - "Open the download to see why" leads to a file list with no reason (no error field on `Torrent`).
   - A running task doesn't show the verify step (a full decode of the result, minutes on a long film): the bar
     sits at 99 % with "0 s left".
   - Six notification kinds open the app with no destination.
   - Finished compression notifies "Moved N items" (`Tasks.kt` falls to `lib_notif_moved`).
8. **Jargon.** zadanie, podgląd, zakres, zawęź, renowacja, H.265, sekwencyjne, seed/ratio, Deluge, mpv, sesja
   graficzna, token, DLNA, metadane z magneta, agent, install.sh.

## Proposed map

Principle: **tabs are for what you do** (watch, get, carry, control), **the server is a place**, settings are only
preferences. Everything about the machine (disks, running work, tidy-up, devices, updates) moves out of the browsing
screens into one server page.

```
Header: server name ▾ · status · [activity pill: "⟳ Kompresja 51 %" / "↓ 2"] · ⋮
│        tap the name → Server page; the pill → Background work (or Downloads)
├─ Library
│   ├─ Discover ── hero · rows capped at 6 ("More" opens Browse) · no duplicate kids/top-rated rows
│   ├─ Browse ──── as today, + filters and sort on Results as a sheet (not a hidden cycle)
│   ├─ My list ─── Want to watch (its own segment; also reachable from the title page heart's long-press)
│   └─ Folders ─── folders and files only (browsing); admin moves to the Server page
│   └─ title page: one layout (see below)
├─ Downloads ── one list: each torrent card carries its after-download steps inline; "Paste magnet" and
│               "Search Internet Archive" as two FAB actions; phone→server uploads as one banner ("3 to file") → own
│               screen
├─ On the phone ── unchanged
├─ Remote ── + "Title page" link on the remote; Back returns to the tab you came from
└─ Settings ── preferences only:
    Playback (buffer, screen, Chromecast apps) · Subtitles (languages + OpenSubtitles, one page)
    · Downloads (sequential, magnets go to, after-download default renamed "When a torrent finishes")
    · On this phone (space, covers) · Search engines · About and updates (merged)
Server page (new; from the header name, the ServerSheet, notifications):
    status, wake/suspend · Background work (running, queued, recent with per-file errors) · Disks and tidy-up
    (A1, with whole-disk tasks under their own heading) · Automation on the server (after-download recipes,
    fix new files' sound, subtitles for new files, folder profiles, trash days) · Library folders (admin: add,
    edit, profile, replication) · Devices and pairing · Updates of this server · Remove server
```

### Title page: one order for every state

1. Cover, title, year/length/rating, chips.
2. **Status card** (the one from `plan-title-screen.md`): on disk / downloading / not on disk / no sources / error,
   always in the same place, same words as the Downloads tab.
3. **Action row with labels**: Play (or Resume from 1:02:10) · On screen… · To phone · ♡ Want to watch · ⋮
   (Optimise…, Subtitles…, Open in VLC, Open folder). No icon-only buttons in the main row.
4. Watch on (services).
5. Series: seasons and episodes.
6. Description, details, cast, similar.
7. **"Files and copies"** (collapsed by default): where it is (server, disk, size), copies on other servers, on this
   phone, the after-download run. Today these are 4 separate cards above "Want to watch".

### Downloads tab: one stream

- Torrent card: name, bar, **one status line in title-page words** ("Pobieranie 42 % · zostało 12 min"), the
  after-download steps as pills under it, ⋮ (Title page, Pause/Resume, When it finishes…, Remove…). Sequential moves
  to ⋮ › "Watch while downloading". "No sources" shown here too. Delete wording the same as the title page.
- The files screen gets the same ⋮; its tip stops pointing at a menu it doesn't have; a failed download says why
  (agent: add the client's error message to the torrent list).

### Making files smaller: one door

Follows the owner's 2026-12-06 wish ("Encoding options for everyone", test-plan "Noted wishes"): one task
**Encode** (Koduj) with codec (H.264 / H.265 / AV1), quality (three named levels, the same names everywhere),
optional resolution, encoder (what the server has), and when it may run. Compression, Downscale and the folder
shrink profiles become presets of it; Fix sound, For Chromecast and Modernise stay as simple tasks. The after-
download "Shrink" step uses the same quality names.

### Background work visible from anywhere

- Header activity pill while anything runs; tapping it opens Background work.
- Running card shows the phase: encoding / **checking the result** / replacing; errors counted while running;
  recent tasks open into their per-file list.
- Every notification opens its own place (task → Background work, after-download → the title or the run,
  access request → devices).

## Decisions needed from the owner

1. **Server page** as the home of disks, background work, tidy-up, automation, folder admin, devices and updates,
   reached from the header's server name. (Alternative: a sixth tab "Server".)
2. **My list** as a fourth Library segment (Discover · Browse · My list · Folders), or keep it as the tile + a
   heart on the title page only.
3. **Compression and downscaling as one "Encode" task** — this reverses decision 3 of `plan-ux-tasks.md`
   ("Downscale is its own task and appears nowhere else"). The owner's 2026-12-06 words suggest one task; confirm.
4. **Discover capped at ~6 rows**; which rows stay (proposal: Continue watching, Recently added, Want to watch,
   Similar to the last watched, one genre row rotating, Not on your disks).
5. **Title page actions labelled** (Play · On screen… · To phone · ♡) instead of icons; Optimise moves into ⋮.

## The owner's answers (2026-12-06)

1. Server page: doubts, "maybe the most logical", **but maybe merge Downloads with the server**. Taken as: the
   Downloads tab becomes the **Server** tab (Serwer). Downloads are what the server is doing, like encoding and
   tidy-up, so they live together: Downloads (first, as today) · Background work · Disks and tidy-up · Automation ·
   Library folders · Devices and pairing · Updates. The header's activity pill and every server notification lead
   into this tab; the header's server name still switches servers. To confirm on the prototype.
2. **No "My list" segment.** Want to watch stays a tile on Discover (and the heart on the title page).
3. **Yes: compression and resolution change are one task** ("it's one ffmpeg run anyway"). Replaces decision 3 of
   `plan-ux-tasks.md`.
4. Discover: **rotating rows** instead of a fixed set (taken as: a few fixed rows on top, Continue watching,
   Recently added, Want to watch, and the rest drawn from the pool of genre/similar/people rows, different on each
   visit or day). To confirm.
5. Icons stay when the intent is clear and the place is right; they can be more intuitive than text where space is
   short. So: no switch to text buttons; instead one icon per meaning everywhere, a long-press tooltip with the name
   on every icon-only button, and text only where an icon would be ambiguous (e.g. "Optimise" is fine as the wand;
   the download-to-phone icon vs download-on-server must not look alike).

Built (agent 1.36.0 + the next app): (4) Discover's pool of rows under the fixed ones, ordered by the household's opens
(`GET/POST /api/catalog/interest`, `CatalogInterest.kt`) and a daily draw, at most 7. The fixed rows stay in place for
now; moving them by opens is the next step if the pool works.

Built (next app): (5) the long-press name on every icon-only button (`Tips.kt`: `Tip`, `TipIconButton`); the Server
tab's server icon keeps it apart from "download to the phone".

Follow-up (same day): (1) the Server tab is laid out **like the Library: segments**, or as collapsible sections;
"there are probably many options" — both variants go on the prototype. (4) Yes, and the fixed rows may move too:
**row order follows what the household opens** (often opens a franchise/genre/person → that row moves up). (5)
Agreed.

## Fixes that need no decision (do first)

- [ ] Finished compression/downscale/modernise/re-encode/fix-sound/Chromecast notifications say what was done, not
  "Moved N items" (`Tasks.kt`).
- [ ] Running task phase: agent exposes `phase` (encode / verify / replace); app shows "Sprawdzam wynik…" instead
  of 99 % with 0 s left.
- [ ] Downloads tab and files screen: percent formatted like the title page (no "100.0%").
- [ ] Texts that name buttons that don't exist: "przyciskiem „Na ekran”", "przycisk ekranu", the subtitles snackbar
  "(Biblioteka → Dyski → Zadania)", the files screen tip about the torrent menu, the empty wishlist text about the
  actor page.
- [ ] Untranslated content descriptions ("menu", "-60 s" and the other remote buttons).
- [ ] First run: "requires a newer server" shown when there is no server at all; the Remote's mpv text with no
  server.
- [ ] Back button: B1-B5, B10, B11, B15, B16 from the table below.
- [ ] Notifications with no destination open their place.

## The phone's Back button (review of 2026-12-06)

Rule: **Back returns to the screen the user actually came from**, and leaves the app only from the Library's start.
What the code does today (only one tab is composed at a time; handlers never catch Back from a hidden screen, so the
problems are missing history, not wrong handlers):

| # | Problem | Fix |
|---|---|---|
| B1 | No tab history: Back on any tab's top screen leaves the app, also right after the app switched tab itself (cast → Remote, plan started → Background work, "Open folder" from On the phone) | a small saved tab stack in `MainScreen`; programmatic jumps push the tab they came from; on a non-Library tab with an empty stack Back goes to Library, then exits |
| B2 | "Downloaded" notification without a title → files screen → Back jumps to Library (`TorrentsTab` sets `fromTitle = true` for every `TorrentNav.open`) | carry the source in `TorrentNav.open`; only the title page's "Open download" sets `fromTitle` |
| B3 | Title page opened from Downloads ⋮, a notification or the magnet dialog lands on top of the old Library stack and clears the open folder/plan; Back walks the old stack | remember where it came from; popping that page returns there (or to the other app) |
| B4 | `MainActivity` is recreated on rotation and `tab` isn't saved: back from the landscape player lands on Library (or the launch intent's tab, whose `"tab"` extra is never removed) | save `tab`; remove the extra after reading; `setIntent` in `onNewIntent` |
| B5 | Back during the credits (last minute) opens Library "What next" even when the film was started from On the phone, Downloads or a folder; its ✕ goes to the old Library stack | offer "What next" only when playback ends, not on Back; carry the origin tab |
| B6 | A started plan opens Background work through the whole-machine task list: Back goes through a screen never visited | Back from Background work opened this way returns to the screen the plan started from |
| B7 | Scroll and screen state lost: Discover/Browse come back at the top after a title; title page scroll, open season, Results sort/filters reset (`key(entries.size)`); Downloads list after files/run; On the phone scroll and folded groups | `rememberSaveableStateHolder` per stack entry and per tab; list states above early returns |
| B8 | Library folder/plan/task screens and the phone title page are lost on a tab switch, while the film stack survives | the same per-tab state holder |
| B9 | Back drops typed text silently: search engine form, OpenSubtitles form, folder edit dialog, server name, add-server, ages/manual dialogs | "Discard changes?" when something changed; dialogs not dismissed by a tap outside while edited |
| B10 | Magnet dialog: Back while sending cancels the send (a tap outside is already blocked) | ignore Back while sending, or send in a process-wide scope |
| B11 | Library search with text, or Browse/Folders segment: Back leaves the app | Back clears the search, then returns to Discover |
| B12 | "Open folder" from a title page: Back walks up every folder level | Back at the entry folder returns to the title page |
| B13 | Settings › "Subtitle languages" opened from "Services and keys": Back skips to the main page | parent per Settings page |
| B14 | Folder picker dialog: Back closes it instead of going up a folder | `BackHandler(path.isNotEmpty())` inside |
| B15 | Task, access and after-download notifications open `MainActivity` without `CLEAR_TOP|SINGLE_TOP`: over the player a second `MainActivity` may start | add the flags (as the "Downloaded" notification does) |
| B16 | The in-app browser stays on top after the magnet dialog's "Show title" | clear `InAppBrowser.url` and `ArchiveSearch.req` when opening a title or tab from an intent |
| B17 | Predictive back is on by default (`targetSdk` 36) without saying so | `android:enableOnBackInvokedCallback="true"`; later `PredictiveBackHandler` on the film stack |

B12, B13 and B14 built (next app). The owner's decision of 2026-12-06 on the home tab: while the active server's library is empty (only a torrent client, or a catalog with no titles), the app starts on Downloads and Back leaves it from there; once the first download lands in the library, Library is home again (remembered per server at each catalog refresh, `CatalogCache.libraryEmpty`). Built (next app). B1-B5, B10, B11, B15, B16 need no decision and go with the first batch of fixes; B7-B8 are a larger refactor
(state holders) done with step 2 of the order below.

## Order of work (after the decisions)

1. The fixes above (one release), with the Encode task moved into it (the owner, 2026-12-06: "most of it is there
   already"): agent 1.35.0 `encode` + the app's "Encode" screen; hours, AV1, H.264 for compatibility.
2. Header activity pill + Server page with Background work and Disks moved there; notifications deep-link. Built
   (next app, `ServerTab.kt`) as variant A: the Downloads tab is the Server tab with segments Downloads ·
   Background (N) · Disks for a household member on a `jobs_v2` agent; the "More" segment (automation, folders,
   devices, updates) comes with step 3.
3. Settings reorganised (preferences only), server dialog → Server page sections.
4. Title page action row and "Files and copies"; Downloads tab one stream with title-page words.
5. Discover rows rotating by what the household opens; Results filter/sort sheet (no My list segment: decision 2).

Each step: element list into `test-plan.md` first, phone screenshot after (the rules at the end of
`plan-ux-tasks.md`).
