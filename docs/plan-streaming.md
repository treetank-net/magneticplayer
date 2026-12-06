# Plan: where to watch (streaming services)

The owner's idea (2026-12-01): a title the household wants to watch may be on a streaming service (Netflix, Disney+,
Crunchyroll, HBO Max, Prime Video…). MagneticPlayer should say where it can be watched in the household's country and
open the service's own app on that title, on the device that will play it. It adds one row and one button to screens
that already exist. It is not a new screen and not a new player.

## Decisions (owner, 2026-12-01)

- **Only availability and a hand-off.** Playback of the services in our player (with the user's credentials) is out
  of scope for good:
  - the services stream with Widevine DRM, so playing them in our player means circumventing DRM (EU InfoSoc art. 6,
    US DMCA §1201) or impersonating their client (breaks every service's terms);
  - the agent would keep passwords to other people's accounts;
  - accounts get banned for unofficial clients;
  - this is the territory of the unofficial Kodi add-ons.
- **No "my subscriptions".** A subscription may have lapsed and no service has an API to check it, so the app doesn't
  ask which services the user pays for and doesn't say "in your plan". It says where the title is, and the service's
  app tells the user whether they can play it.
- **Services per streaming device.** The device that plays the title is the phone (below); whether its service app
  is installed decides only the button's label, never what is shown.
- **Hand-off to the phone only** (2026-12-01). The link opens the title's page in the service's app on the phone;
  from there the user streams or casts with the service's own app. No starting apps on TVs (adb over the network was
  the only general way). Our mpv on the computer can't play DRM streams.
- **No JustWatch.** It has no public API; the owner agrees to stay away from it.
- **Keys live in one menu.** Optional keys (OpenSubtitles, Streaming Availability API, TMDB, any later one) are
  gathered in one Settings menu "Services and keys", not scattered over the screens that use them.
- **No API keys required.** Most users, the owner included, won't have a TMDB key, so availability must work without one.
  The agent checks the services themselves (below). Optional keys (below) are an extra source, never a requirement.

## How the agent finds out (no keys)

Two steps, both keyed by the IMDb id the catalog already has. No file names or device details are sent anywhere.

1. **Candidates from Wikidata.** The services' own ids of a title come from Wikidata, fetched in the same style as
   the other catalog queries (`mp_catalog`, `ident_online`). The properties were checked on 2026-12-01; formatter URLs
   are in Wikidata (P1630):

   | service | property | page |
   |---|---|---|
   | Netflix | P1874 | `https://www.netflix.com/title/$1` |
   | Disney+ | P7595 (movie), P7596 (series) | `https://www.disneyplus.com/movies/wd/$1`, `…/series/wp/$1` |
   | Crunchyroll | P11330 (series; P4110 is deprecated) | `https://www.crunchyroll.com/series/$1` |
   | HBO Max (Max in 2023–2025) | P8298 | `https://play.hbomax.com/$1` (redirects to `hbomax.com` now) |
   | Prime Video | P14440 (P8055 is the old amazon.com one) | `https://www.primevideo.com/detail/$1` |
   | Apple TV | P9586 (movie), P9751 (show) | `https://tv.apple.com/movie/$1`, `…/show/$1` |
   | Paramount+ | P13147 | |
   | Hulu | P6466, P6467 | US only, not checked |

   An id alone means only that the service has, or once had, the title somewhere. In a sample of 12 films with a
   Netflix id, 10 pages answered 404 from Poland. Ids are candidates, never shown as availability without a check.
2. **A check on the service's public page.** One verifier per service reads the title's public page (no login) and
   answers `here`, `not_here` or `unknown`. Two places run them:
   - **the agent**, for services whose page answers a plain HTTP request (Netflix). It runs at home, so it sees what
     the household's country sees; no country setting and no geo database are needed;
   - **the phone** (owner, 2026-12-01), for services that need a real browser: a hidden WebView loads the page and
     reads the result. Bot checks (Cloudflare) usually pass on their own in a real browser. When a service shows a
     challenge the user has to answer, the app says "Crunchyroll wants to check you're human · Open" and shows the
     page; the user answers it, the WebView keeps the service's cookie and later checks go through. Nothing solves a
     challenge automatically. The phone sends its results to the agent (`POST /api/catalog/where`), so other devices
     and the web page get them from the cache. The phone checks only while the user looks at a title (title page,
     magnet), not in the background.

   What a first probe from Poland showed (2026-12-01, a handful of requests by hand; "browser" = desktop Chrome,
   standing in for the phone's WebView):

   | service | what the page says | verdict |
   |---|---|---|
   | Netflix | 404 = not in this country; 200 with `"isAvailable":true/false` in the page's data (also `isPlayableOnAdsPlan`, `availabilityStartTime`) | **works**, three clear states |
   | HBO Max | plain HTTP: `play.hbomax.com/<id>` answers 301 to `www.hbomax.com/<type>/<uuid>` when the title is offered here, to `www.hbomax.com/` (the home page) when not (2026-12-02) | **works on the agent** |
   | Disney+ | plain HTTP: every id redirects to `/browse/entity-<uuid>` with 200. Browser: an available title shows its page (title, seasons, description; a Disney+ original series was used), a stale id a 404 page "The page you were looking for cannot be found". A real id of a title not offered in this country redirects to the country's home page (`/pl-pl`); an offered one ends at `/pl-pl/browse/entity-…` titled "Oglądaj <title> \| Disney+" (2026-12-02, mobile and desktop alike) | **works on the phone** |
   | Prime Video | plain HTTP: 200 for one title, 503 "Website Temporarily Unavailable" (bot protection) for the next. Browser: always 200; the page text says what can be done (rent, buy, a free trial of a channel, included); a stale id shows "This shouldn't happen" (2026-12-02) | phone, from the page text |
   | Crunchyroll | plain HTTP: 403 Cloudflare challenge. Browser: the challenge passed by itself (200), but after 8 s both a surely available series and a stale id showed only the site's shell; the 2026-12-02 probe got stuck on the challenge page | phone, rules on the title; weakest of all |
   | Apple TV | plain HTTP on `tv.apple.com/<cc>/…`: 404 = not in this country's store; a title "Watch <title> - Apple TV" = on Apple TV+; store titles (rent/buy) show no price on the web (2026-12-02) | **works on the agent** for Apple TV+ |
   | Paramount+ | not offered in Poland; not probed | link only |

   Rules for the verifiers:
   - at most one request per service per second, on demand (title page) or, on the agent only, in a slow background
     pass (wishlist);
   - results cached on disk per title for a day (`unknown` for an hour);
   - a browser User-Agent and nothing else: no login, no cookies kept, no bypassing a challenge (a Cloudflare page
     or a 503 means `unknown`, never a retry loop);
   - a verifier that keeps answering `unknown` for a week switches itself off and says so in the agent's status.

   This reads public pages, so it is scraping. It is low volume and for personal use, but against the letter of most
   services' terms. The worst realistic outcome is the home IP being challenged by that service's website (the apps
   use other endpoints). Each verifier can be turned off in the config (`watch_check: {"netflix": false}`).

**Rules as data (agent 1.27).** Every verifier is a list of rules in `mp_where.SERVICES`, not code: a page is its
HTTP status, final address, title and visible text, and the first rule whose fields all match (regexes, case
ignored) gives the state; shared rules recognise bot-check pages. Services checked on the phone get their rules in
the offer (`rules`), so the app has one generic hidden-WebView check and a new service is a change on the agent only.
A rule on the status is the agent's alone (a WebView doesn't see it).

**Filmweb, the main source in Poland (owner, 2026-12-02: "Filmweb as the main verifier, the probe as a backup").**
filmweb.pl's site reads its own public JSON API (`/api/v1`), no key or login:
- `/vod/providers/list?countryCode=PL`: 64 services (subscriptions, stores, TV apps, free ones);
- `/vod/film/<id>/providers/list?countryCode=PL`: the title's offers with the service, a link to the title on it,
  dates and payments (subscription, rent, buy, free; price in grosze);
- `/live/search?query=` and `/title/<id>/info` for titles without an id.

The Filmweb id comes from Wikidata (P5032, about 60 000 titles), else from a search by the original title and year
(±1). When Filmweb knows the title its list is the answer for the services it follows: their pages and the phone are
not asked, and those it doesn't list aren't shown. Services Filmweb doesn't follow are still checked on their pages
(agent 1.33): Filmweb has Crunchyroll only as "Crunchyroll (Prime Video)", a channel inside Prime Video (provider
72, like SkyShowtime, Viaplay or MGM+ "(Prime Video)"), so a series on Crunchyroll itself was missing. That channel is
an offer of its own (`fw72`, its link opens the Prime Video app), and Crunchyroll's page is checked by the phone. When it doesn't know it, fails, or is switched off, the page checks above run as
before. Only Poland: for other countries the same API lists a handful of services (US, GB) or none (DE, CZ, FR). One
request per second to filmweb.pl, cached like the checks. It is the same kind of scraping as the page checks, of one
site instead of many. Other countries: see the open questions.

**moviepilot.de, Germany (agent 1.28).** The first country from the research below. Its title pages
(`/movies/<id>`, `/serie/<id>`, id from Wikidata P5786 / P5925; robots.txt allows them, not its API or search) carry
the offers in the page's Next.js data: services and shops with deep links, flat (subscription) / rent / buy and prices
(a series' per season: the lowest is shown). Affiliate tags are removed from the links. It missed a subscription a
series was on (2026-12-02), so unlike Filmweb it isn't the whole answer: its offers are joined with the page checks
(a service it lists wins over a page check). A listing source is a row of `mp_where.SOURCES` with `complete` true or
false; the next countries go the same way.

**The AlloCiné family: allocine.fr (France), sensacine.com (Spain), adorocinema.com (Brazil), agent 1.29.** One
Webedia site per country with the same page layout and the same ids (Wikidata P1265 for films, P1267 for series, one
id across the three sites). The title's `/vod/` page lists the services as `data-affiliation-type` (`svod` =
subscription, `vod` = rent or buy) with the service's slug; no prices. Their links are obfuscated affiliate
redirects, so they aren't used: the offer opens the service's own link from Wikidata when there is one, else the
source's title page. Joined with the page checks, like moviepilot. A slug with `-pvc` is the service as a channel
inside Prime Video; it counts as the service itself.

**Filmweb.no, Norway, and eiga.com, Japan (agent 1.30).** Films only (Wikidata P12222 and P7222), joined like the
others. Filmweb.no's streaming guide (`/streamingguide/film/<id>`, not related to filmweb.pl) links each service's
title page but doesn't say subscription or rent: the kind comes from the service (`FILMWEBNO_KEYS`; Prime Video is
taken as its store, its subscription is left to the page check; a library service such as Filmoteket is "free").
eiga.com's `/movie/<id>/vods/` has one row per service with badges (subscription, free, rental, sell) and the rental or
purchase price in yen; a subscription row's price is the plan's, so it isn't shown. Its Prime Video button goes
through an affiliate redirect whose `u=` parameter is the Amazon page: that page is the link.

**Reelgood, US, Canada, UK, Australia, New Zealand (agent 1.31).** Its JSON API (`api.reelgood.com/v3.0/content/…`,
undocumented, no key; the owner accepted that it may stop working, 2026-12-02) has no IMDb ids, so the title is found
by its search: the English title from Wikidata, then the original one, the same title and a year within ±1. The match
(`found`) is kept; no match is searched again after a week. A film's `availability` has the kind (free,
subscription, rent or buy) and SD/HD prices (the lowest is shown, in the country's currency); a show has it per
episode only, so the first episode's link is used and prices per episode aren't shown. "Free with a TV provider's
login" offers are left out. Joined with the page checks.

**Where the traffic leaves from (agent 1.32).** Two kinds of data behave differently with a VPN or a proxy. The
listing sources take the country in the request (`countryCode=PL`, `region=us`, a country's own site), so they
answer for the household's country wherever the request comes from. A service's own page answers for the country of
the IP address that asks: the agent's checks (Netflix, HBO Max, Apple TV) for the server's, the phone's WebView
checks for the phone's. So the agent and the app ask Cloudflare's trace page (`loc=`) where they reach the internet
from (the agent every 15 minutes, the phone every 10). The agent behind a VPN in another country skips its page
checks (the answer says `away`, the app and Settings say why), and a phone check from another country is not kept
(the app sends `from`, and doesn't run its WebView checks while away). The household's country itself never comes
from the IP address: the config, else the time zone, else the locale.

**A VPN for the torrent client (idea, not planned).** If the owner gets a VPN (Mozilla VPN, Proton VPN), the clean
setup is the torrent client alone behind it (bound to the VPN's interface, stopping when the VPN drops), the agent's
own traffic not. A VPN hides the household's IP from the swarm and the ISP, but the VPN provider then sees the
connections ("no logs" is its promise). With the whole server behind the VPN, the check above keeps "where to watch"
correct.

**ČSFD (Czechia, Slovakia).** Its robots.txt blocks AI crawlers by name but allows title pages for everyone else,
which the agent is. Title pages are behind a proof-of-work bot check (Anubis) for a plain request, though, and the
agent doesn't get around bot checks: possible later as a phone-side source (the hidden WebView runs the check like a
browser).

**Country.** `where_country` in the config, else the system's time zone (Europe/Warsaw → PL; many systems run in English, so the language says little), else the locale's region; it picks Filmweb (PL only) and the
country part of Apple TV's links. Set in Settings (`POST /api/config/where {"country"}`).

**Titles without a Wikidata id** (most Polish services: Player, Canal+ Online, SkyShowtime, Polsat Box Go, CDA
Premium, and titles a service added recently): the phone's WebView searches the service's public search page by the
title and year (owner, 2026-12-01) and opens the best match to confirm it. Only services with a search that works
without a login; Netflix's needs one, so Netflix stays on Wikidata ids. A match found this way is cached like an id
from Wikidata. Which services have a usable public search is probed service by service (stage 4 below).

## Wide coverage (owner, 2026-12-01)

Every service with a public title page is welcome, not only the big subscriptions:
- **subscriptions:** Netflix, HBO Max, Disney+, Prime Video, Apple TV, SkyShowtime, MUBI, Crunchyroll, Curiosity
  Stream (the services a commercial where-to-watch API lists for Poland), plus Player, Canal+ Online, Polsat Box Go,
  CDA Premium;
- **rent or buy:** YouTube (Movies), Google TV (the former Play Movies), CHILI, Rakuten TV, Apple TV, Prime Video
  Store. The offer row shows them apart from subscriptions ("Rent from 14.99 zł") when the page gives a price.

Each service is one verifier (agent or phone) and, without a Wikidata id, one search (phone). A service is added only
after a probe like the one above, and the table in this file says how it was checked.

**Optional key-based sources**, for those who want completeness without the scrapers (never required):
- Streaming Availability API (movieofthenight): 65 countries including Poland, lookup by IMDb id; its own pricing
  page (checked 2026-12-02) says 1,000 requests a month free, commercial use allowed, caching allowed, attribution
  when shown publicly. With the agent's day-long cache that covers a household's lookups;
- TMDB watch providers (JustWatch data, attribution required).

A key, when set, answers first; the verifiers fill what it doesn't know.

## Agent (1.26.0, `server/mp_where.py`; Filmweb, rules and country in 1.27.0)

- Candidates from Wikidata (one SPARQL query per batch of up to 50 titles; for Disney+ the newer browse id P13902 wins
  over the old ones) and verifiers: one small function per service checked on the agent (`VERIFIERS`), tested
  against canned pages in `server/tests/test_where.py`. Netflix's page is fetched gzipped: the plain chunked answer
  (~2.4 MB) broke off midway for urllib.
- `GET /api/catalog/where?imdb=tt…` (`features.where_to_watch`) → `{imdb, checked_at, offers: [{service, name, kind:
  "sub"|"rent", state: "here"|"phone"|"unknown"|"not_here", link, ads?}]}`, sorted in that order of states. `phone`:
  the agent can't check this service, the phone checks `link` in its WebView. The first answer for a title waits for
  the agent's checks (a few seconds), later ones come from the cache.
- `GET /api/catalog/where?imdb=tt1,tt2,…` (up to 50) for lists: `{items: {imdb: offers}, pending: [...]}` from the
  cache only, the rest filled in the background.
- `POST /api/catalog/where` `{imdb, service, state: "here"|"not_here", link?, ads?}`: a phone's result (with `link`
  also a page it found by search), cached like the agent's own; the latest answer wins.
- `POST /api/catalog/where/open` `{url}` ("Open on computer", `features.where_open`): wakes the screen and opens the
  page in the default browser of the graphical session (`xdg-open`; Windows `os.startfile`). Only the services' sites
  (`mp_where.OPEN_HOSTS`), never an arbitrary address.
- `ident_online: false` turns it off; `where_check: {"netflix": false}` turns one service's check off.
- The agent keeps no subscriptions. Its home IP is the country for the page checks; `where_country` (1.27) only picks
  the sources (Filmweb in PL) and the links' country.
- 1.27: offers also carry `source` (`filmweb`, `agent`, `phone` or `wikidata`), and Filmweb's `kind` `free`/`sub`/`rent` with `rent_from`,
  `buy_from`, `currency` and `until`; `rules` on `phone` offers.

## App

**Where it shows (existing screens, one row each):**

1. **Title page** (`CatalogScreens.kt`, on the disks or not): a row "Watch on" with the services that have the title
   here (logo, "with ads" when the page says so). A small "Checking…" while the agent checks. Nothing when no service
   has it. `unknown` shows as a faded logo "couldn't check".
2. **Magnet screen** (`MagnetActivity.kt`): once recognition gives an IMDb id and a service has the title here, one
   line above "Download": "Also on Netflix · Open". Download stays the main button and nothing is asked.
3. **Wishlist and Discover rows** ("not on your disks"): a small logo on the card, from the batched cache-only
   endpoint.
4. **Web page** (`server/web/index.html`): the same row on the title view. Low priority.

**Hand-off.** Tapping a logo opens the title on the phone:
- **This phone:** `ACTION_VIEW` on the service's link. An installed app that owns the domain (Android App Links)
  opens on the title, otherwise the browser does. Whether the app is installed is checked with `PackageManager`
  (`<queries>` for the services' package names, checked on the phone at implementation), only to label the
  button "Open in Netflix" vs "Open in the browser". It never filters what is shown.
  Read from the installed apps on a Pixel (2026-12-04, `dumpsys package` and `cmd package query-activities`):
  Netflix (`www.netflix.com/…/title/`), Disney+ (`www.disneyplus.com`, any path), Crunchyroll, Player
  (`deeplink.player.pl/deeplink/`) and CDA take our links as they are. Two don't: Max takes only `play.hbomax.com` /
  `play.max.com` (any path), so the app swaps the host of a `www.hbomax.com` link; Prime Video takes
  `app.primevideo.com/detail`, but only with the title's gti (`?gti=amzn1.dv.gti.…`), the web page's id gives an error
  in the app, so the phone fetches the title's page once (its `pageTitleId`) when the logo is tapped. When that fails,
  or the app refuses the link, the browser opens the web link. The link's host picks the app, not the offer's service:
  a channel inside Prime Video ("Crunchyroll (Prime Video)") has a primevideo.com link only the Prime app takes.
  Apps not on the phone, read from their APKs (APKMirror, the makers' signatures checked with `apksigner`, manifests
  with `aapt2`, code with jadx; 2026-12-04): Canal+ (`com.canal.android.canal`) takes any `www.canalplus.com` path;
  MUBI (`com.mubi`) `mubi.com/…/films/…` and `/series/…`; Polsat Box Go (`pl.cyfrowypolsat.cpgo`) `polsatboxgo.pl/wideo/…`
  and similar; SkyShowtime (`com.skyshowtime.skyshowtime.google`) `www.skyshowtime.com/watch/asset/…`. Rakuten TV
  (`tv.wuaki`) takes only `deeplinkmobile.rakuten.tv`: `…/movies/<slug>` with the web page's slug opens the film
  (checked on the emulator with the makers' APK: the app loaded the movie from its API), so the phone rewrites a
  `www.rakuten.tv/<cc>/movies/<slug>` link; shows go to the browser. TVP VOD (`com.tvp.vodtv.mobile`, React Native)
  takes only `vod.tvp.pl/deeplink…`, but `/deeplink` + the web path opened only its home screen (emulator): its links
  stay in the browser, since an app that takes a link and lands elsewhere is worse than the browser. Apple TV
  and Paramount+ weren't downloadable (APKMirror answered 403).
  Other countries' apps, read the same way (2026-12-04): Hulu, Peacock, NOW, WOW, ITVX, Channel 4, Stan, Crave,
  Pluto TV, TV 2 Play, NRK TV, Hulu Japan (`www.hulu.jp`, its own key `hulujp` picked by the link's host), YouTube and
  Google TV take their services' web links; Telia Play only by its site's assetlinks. Amazon's US/UK/DE store pages
  (`www.amazon.*/gp/video/detail/amzn1.dv.gti.…`) aren't taken by the Prime Video app, but the gti is in the link, so
  the phone rewrites them to `app.primevideo.com/detail?gti=…` without fetching anything. Link shapes the agent gets
  from aggregators (allocine and its family) lead to the aggregator's own page, so those offers stay in the browser.
  Apps change their link filters with updates, so `tools/applinks/applinks.py` re-reads them once a month (GitLab
  pipeline schedule on the 3rd at 04:00, job `applinks`): the newest APK of each app in `tools/applinks/apps.json`
  from APKPure by package name (APKMirror as the fallback; it answers 403 to the runner's IP), the maker's signature
  pinned (a repackaged file fails), only the manifest read, never installed or run. The job fails, and its owner gets
  a mail, when a filter differs from `tools/applinks/snapshot.json`, a link the phone sends (`expect`) no longer
  matches, or one the phone rewrites (`not`) now matches as it is. A changed filter is a hint only: a rewrite still
  needs a test in the app (Prime Video's app took the web id and then showed an error). After checking, refresh the
  snapshot with `--write` (or take `snapshot.json` from the job's artifacts).
- **On computer** (owner, 2026-12-01): the agent opens the service's page in the computer's default browser in the
  graphical session, as "On computer" does for mpv (Chrome on Linux plays Netflix and Disney+ with Widevine, at a
  lower resolution). The user logs in and presses play there.

**Not doing:** "in your plan" or any subscription list, playback in our player, "continue watching" across services
(Google TV does that from data the services give only to Google), per-episode availability.

## Order of work

1. Agent: `mp_where.py` with Wikidata candidates and the Netflix verifier (the only one proven), endpoint, tests.
   Done in agent 1.26.0.
2. App: the title page row with hand-off on this phone. Written with steps 3 (Disney+ only), 5 and the settings menu:
   `Where.kt` (row, sheet "this phone / On <server>", hidden-WebView checks with the "check you're human" dialog,
   the magnet line, wishlist badges, Settings → Services and keys); not on a phone yet.
3. Phone verifiers in a hidden WebView, with the "check you're human" step: Disney+ (proven in a browser), then
   Crunchyroll and Prime Video after a probe on the phone; HBO Max on the agent if its redirect holds; Apple TV and
   Paramount+ after a probe. Agent 1.27: HBO Max and Apple TV on the agent, Prime Video and Crunchyroll on the phone,
   all as rules; Filmweb as the main source in Poland, with rent and buy prices (the app groups the stores into one
   "Rent or buy from …" chip).
4. Search on the phone for titles without an id, service by service, starting with the Polish ones.
5. Magnet screen line; wishlist and Discover logos.
6. Web page; "Open on computer".

Each step is a release of its own.

## Other countries (research 2026-12-02)

`docs/research-where-to-watch-countries.md`: no single no-key source covers the world; each country has its own
site with offer data, reachable from the IMDb id through Wikidata: moviepilot.de (DE), ČSFD (CZ/SK), the AlloCiné
family (FR/ES/BR), Filmweb.no (NO), eiga.com (JP), and Reelgood's undocumented API for US/UK/CA/AU/NZ. None found for
NL/BE, SE/DK/FI, IT, UA: there the per-service page checks are the only no-key answer. Each would be one module like
the Filmweb one, chosen by `where_country`. Germany (moviepilot) done in agent 1.28, France, Spain and Brazil (the AlloCiné family) in 1.29, Norway and Japan in 1.30,
the Reelgood countries in 1.31. ČSFD: see above.

## Noted, not planned (owner, 2026-12-06: "no big need for now")

- **TVP VOD on its own.** TVP VOD and CHILI come only from Filmweb (`FILMWEB_KEYS` 7 and 11), with the kind from
  Filmweb's payment flags (free / subscription / rent). TVP VOD's model: a free part with ads (more of it when logged
  in) and a paid VOD+ without ads (premieres, some channels); every Polish viewer can use the free part. A title
  Filmweb doesn't list on TVP VOD gets no TVP VOD row. Possible later: check `vod.tvp.pl`'s public search from the
  agent (no login, a Polish address), as a source of its own, if it tells free from VOD+ reliably. CHILI seen on jmpc
  as rent only (4 titles); TVP VOD not seen yet in any checked title.

## Open questions for the owner

None at the moment.
