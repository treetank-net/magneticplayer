# One title page: a title in the library, whatever its state

Approved by the owner on 2026-12-06 from the prototype boards (the HTML prototype, in Polish, is kept outside the repo). Agent side: agent 1.34 (`mp_dlstate.py`). App side: `TitlePage.kt` (the
page, the not-on-disk body, the status card, the shared state words), `CatalogScreens.kt` (`TitleScreen`, Discover,
the wishlist), `TitleState.kt` (downloads per title, `MagnetHint`, navigation requests), `MagnetActivity.kt` ("For:"),
`Stage35.kt` (episode rows), `MainActivity.kt` (Downloads tab, intents), `AfterdlNotify.kt` ("Downloaded").

## Goal

A title opened from anywhere is one page, and the page shows what is happening to the title now. The owner's words:
the views must be consistent and the transitions in the app smooth. "Smooth" means **intuitive, not animated**: the
user always knows where they are and what happens next. Every step below is judged by these rules:

1. **After any action, the user lands where they would expect.** Paste a magnet, start an Internet Archive download,
   cancel, add to or remove from the wishlist: the user is back on the title they acted on, which shows what is
   happening to it now, with the next obvious action at hand.
2. **One title = one place.** From a tile, the search, a person, the wishlist, "What next", the Downloads tab, a
   notification or the magnet dialog, the same title opens the same page.
3. **The same thing has the same name, look and position everywhere**: status words ("Downloading", "Waiting",
   "Paused", "No sources", "Checking", "Download error", "Adding to the library…"), the progress bar, the
   want-to-watch toggle, "Watch on".
4. **No dead ends.** Every state says what can be done next: no sources → what to try; error → open the download,
   search again; on disk → play.
5. **Nothing changes silently under the finger.** A state change never swaps the screen and never resets the scroll:
   the page stays, only its status card changes. A row whose order changes because a download finished keeps the item
   in view (stable keys).

Animations are optional and secondary (`animateContentSize` on the status card at most).

## The owner's decisions (2026-12-06)

1. "Want to watch" is not removed when the title is on disk, nor after watching it: a wish stays a wish. Maybe later
   a server or phone setting to drop watched ones (todo, not built).
2. Watching while downloading is out of scope; the status card keeps a slot for it (not shown in the app yet).
3. The "<name> ready" notification covers only after-download runs (finding in `test-plan.md`).
4. No separate "Downloading" row: downloads go first in "Recently added", with progress bars.
5. Downloads without a sure IMDb id stay only on the Downloads tab.
6. Magnets mostly come from a browser outside the app, so the remembered title page is the main path.
7. Variant 1: a fixed "Want to watch" tile under the hero in Discover (the chip in the mood row goes).
8. "Recently added" moves right under "Continue watching", downloads first.
9. A magnet without a name gets only a suggestion "Is this X?" + Yes, never an automatic link.
10. The app remembers the 5 most recent title pages a search was opened from, for 2 hours each.
11. Two "Similar" rows on every title page (in your collection, not in your collection); the full list stays under
    "What next?".
12. "Copy here" from another server: later (todo).
13. A separate "Downloaded: <name>" notification for every download the app added, not tied to after-download
    steps; skipped when an after-download run for that torrent will send its own "ready".

## The page

Fixed order of sections; only the status card (2) changes with the state, and the sections that need a file
(episodes on the disk, audio and subtitles) appear when there is one.

1. Header: wide cover (the file's art, or a drawn grey one), back, breadcrumb, Select/Done (episodes on the disk);
   title, Polish title, year · minutes · rating (votes), badges (age, quality, seasons, episodes), chips (genres,
   topics, folder tags).
2. **Status card** (see States).
3. "Want to watch" toggle and "What next?" side by side, on every state.
4. Episodes (a series with a folder on the disk): seasons E1, rows that update in place while downloading.
5. "Watch on" (where to watch).
6. Description (Wikipedia lead, source); agent 1.34+ also for titles on the disk.
7. Details: audio, subtitles (with a file), directed by (links).
8. Cast (with roles).
9. Collection: reserved place in the order, empty until "Collections at every level" (nothing shown now).
10. Similar in your collection.
11. Similar, not in your collection.

### States (the status card)

| state | card | next actions |
|---|---|---|
| not on disk | SEARCH: Internet Archive (films), the household's sites, "Set up search engines ›", the phrase; "Paste magnet" | search, paste |
| downloading | "Downloading 34 %", bar, "~12 min left · 2.1 MB/s", "Open download", "Cancel" | open the torrent, cancel |
| waiting / paused / checking | the state word, bar | "Resume" (paused), open, cancel |
| no sources (downloading, 0 B/s for over a minute) | "No sources · 34 %", "Nobody shares it right now; it goes on when someone does", | open download, search again |
| download error | "Download error", what the client said | open download, search again |
| downloaded, being added | "Downloaded", "Adding to the library…" | (play comes by itself within seconds) |
| on disk | ▶ Play / Resume from …, Computer · TV · To phone · More, Optimise; On this phone; After download; On servers; Where; Open folder | play |
| partly on disk (series) | "You have N of M · size · disk" + the on-disk card; the episode being downloaded under it | play, the episode rows |
| on another server ("All") | the on-disk card of that server's copy, "On servers" | play from there |
| on the phone | "On this phone" card with its own ▶ | play offline |

Cancel asks first ("Cancel the download? The torrent and what was downloaded so far are deleted.") and then the
page is "not on disk" again, on the same scroll position.

### Element table (from the code; T = today's `TitleScreen`, M = today's `MissingScreen`)

| element | today | on the one page |
|---|---|---|
| wide cover, back, breadcrumb, Select/Done | T | 1 header; a missing title gets the same wide header (drawn, grey) |
| small grey cover 110×160 + label "You don't have it" / "On your disks" | M | gone: the header and the status card say the same |
| title, Polish title | T M | 1 |
| year · minutes · rating (votes) | T M | 1; votes for a missing title too |
| badges: age, quality, seasons, episodes | T | 1; quality only with a file |
| kind/genres/age line | M | 1 as badges and chips |
| chips: genres, topics, #tags | T | 1; topics for a missing title too, tags only with a file |
| "You have N of M · size · disk" | T | 2 (series) |
| MediaActions (Play/Resume/"S1 E3 from", Computer, TV, To phone, ⋮) | T | 2 on disk |
| Optimise (E2) | T | 2, next to ▶ |
| OnThisPhoneCard (D6) | T | 2 |
| AfterdlFileCard | T | 2 |
| CopiesOnServers ("All") | T | 2 |
| Where (server · disk · size) | T | 2 |
| Open folder / Episodes | T | 2 |
| "Open" when the missing title is on the disks | M | gone: the page itself becomes the on-disk page |
| SEARCH: Internet Archive, the sites, "Set up search engines ›", phrase | M | 2 not on disk |
| Paste magnet | M | 2 not on disk |
| Want to watch / On your list | T M | 3 on every state |
| What next? | T | 3 on every state (missing titles too) |
| seasons E1 / EpisodeList | T | 4 |
| WhereRow | T M | 5, at the same height everywhere |
| description + source | M | 6, also on disk (agent 1.34+) |
| Audio, Subtitles | T | 7, with a file |
| Directed by | T M | 7 |
| Cast with roles | T | 8, missing titles too (from `/api/catalog/title`) |
| — | | 9 collection (reserved) |
| Similar in your collection | T | 10 on every state |
| "Similar · you have N" (from `/api/catalog/next`) | M | 10 + 11; the full list under "What next?" |
| Similar, not in your collection | T | 11 on every state |
| SelectionBar (episodes → Optimise) | T | unchanged |

## Transitions (how the rules above are met)

- **One page for every state.** The stack entry is `{"k": "title", "id"?, "imdb"?}`; an old `missing` entry opens the
  same page. The page finds the catalog item by id, else by IMDb id, else shows the title from
  `/api/catalog/title`. When the item appears or goes, the same composable re-binds: no new screen, the scroll stays.
- **Not on disk → downloading, at once.** The magnet dialog (or the Internet Archive pick) sends the title with the
  download; on success the phone keeps a local "waiting" entry for that title (`CatDownloads.optimistic`) that the
  page and the tiles show immediately, until the server's list confirms it (or 2 minutes pass). While the page shows a
  download it asks `GET /api/catalog/downloads?imdb=` every 5 s.
- **Back from the magnet dialog or the browser** lands on the same page in its new state: the dialog is its own
  activity on top; the Library's stack survives switching tabs and coming back from another app.
- **Downloaded → on disk.** "Adding to the library…" until the catalog has the item (the Library polls every 10 s
  while a download is in flight); then the page re-binds to the item in place and a snackbar says
  "<title> is in the library".
- **Tiles and episode rows** use stable keys (the torrent id for a download, the item id for a title); the
  "Recently added" row keeps the first visible tile in place when one is added before it.
- **Notifications and the Downloads tab** open the title's page: "Downloaded: <name>" with a title opens it, a
  torrent row with a known title has "Title page" in its menu, and "Open download" on the page opens that torrent's
  files; Back from there returns to the title page.
- **The magnet dialog** has a "For:" row: the title of the matching remembered page (or the server's sure recognition)
  with "Change"; a name that doesn't match gets a suggestion "You searched from <title>, but this name says something
  else" + "It is <title>"; a magnet without a name gets "Is this <title>?" + "Yes". "Change" lists the remembered
  pages, the recognised title and "Not a film or series". When the dialog has a title its main button is "Show title"
  (the page), else "Show" (Downloads) as before.

## API used

| app | agent |
|---|---|
| `GET /api/catalog` `downloads` (every answer, also `same`) | 1.34+ `features.catalog_downloads` |
| `GET /api/catalog/downloads?imdb=` | 1.34+ |
| `POST /api/torrents` with `imdb`, `kind`, `season`, `episode` | 1.34+ (older agents ignore the fields) |
| `POST /api/torrents/<id>/title` | 1.34+ |
| `GET /api/catalog/title` `about` for titles on the disk | 1.34+ |
| `GET /api/afterdl/mine` `downloaded` | 1.34+ `features.downloaded_notify` |
| `POST /api/torrents/<id>/action` (`remove_data` = cancel, `resume`) | old |

Without `catalog_downloads` the page, tiles and wishlist behave as today (no download states, no "For:" row); without
`downloaded_notify` there is no "Downloaded" notification.

## Order of work

1. Agent: `downloaded` in `/api/afterdl/mine`, titles in `downloads` (index), version 1.34.0, tests, docs.
2. App data: `CatDownload`, `CatDownloads` (per server, live, with optimistic entries), parsing in every catalog
   answer, `catalogDownloads`, `setTorrentTitle`, `imdb` with the add calls.
3. `MagnetHint`: the 5 recent title pages for 2 h, matching; the dialog's "For:" row, suggestion, "Change" sheet.
4. The one title page (replaces `TitleScreen` and `MissingScreen`), the status card, cancel.
5. Discover: the "Want to watch" tile, "Recently added" under "Continue watching" with downloads first; wishlist
   "Downloading" tab; E1 episode rows with download progress.
6. Navigation: open a title from a notification and from the Downloads tab, "Open download" and Back, the Library
   stack kept across tabs.
7. "Downloaded: <name>" notification.
8. Compile check, unit tests, test-plan items; then the phone.

## Out of scope

Watching while downloading (the slot only), "Copy here" from another server, collections, a setting to drop
watched titles from the wishlist, the episode list of a series that is not on the disk at all, searching the film
database from the magnet dialog's "Change" (the remembered pages and the recognition only, for now).

## Acceptance

Copied to `test-plan.md` ("One title page") as unticked items.

- [ ] a title opened from a tile, the search, a person, "What next", the wishlist, a notification and the Downloads
      tab is the same page (same header, same section order)
- [ ] a missing title: wide grey header, SEARCH card, Want to watch + What next?, Watch on, description, cast,
      both Similar rows
- [ ] a title on the disk: the same order; ▶ / Resume in the card; description (agent 1.34+)
- [ ] paste a magnet on a missing title's page: back on the page it says "Waiting" / "Downloading" at once, then
      progress every few seconds
- [ ] a magnet from Firefox after opening a site from a title page: the dialog says "For: <title>"; "Show title"
      opens that page in its downloading state
- [ ] a magnet whose name doesn't match the page: a suggestion, nothing attached until "It is <title>"
- [ ] a magnet without a name: "Is this <title>?" + "Yes" only
- [ ] "Change" → "Not a film or series": the download leaves the title page and the tiles, stays in Downloads
- [ ] an Internet Archive download from a title page: the page shows it downloading at once
- [ ] "Cancel" asks, then the page is "not on disk" on the same scroll position
- [ ] paused / waiting / no sources / error: the right words and a next action each
- [ ] a download completes while the page is open: "Adding to the library…", then the on-disk card in place, a
      snackbar, the scroll unchanged
- [ ] "Recently added" is under "Continue watching", downloads first with bars; a finished one turns into the title
      without the row jumping
- [ ] the "Want to watch" tile under the hero: count, on disks / downloading / to get; opens the list
- [ ] wishlist: "Downloading" tab; a downloaded title stays on the list (on disks)
- [ ] a series: an episode being downloaded shows its progress in its row; a season download shows on each row
- [ ] "Downloaded: <name>" on the phone that added it (none with after download "ready" for the same torrent); a tap
      opens the title's page (or Downloads without a title)
- [ ] Downloads tab: "Title page" in a titled torrent's menu; "Open download" from the page and Back return to the page
- [ ] an agent before 1.34: the page, tiles and wishlist as before, no "For:" row, no notification
