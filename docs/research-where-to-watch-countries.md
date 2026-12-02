# Research: where to watch outside Poland (no API key)

Research for `docs/plan-streaming.md`, done on 2026-12-02. The question: Poland is covered by Filmweb's public
JSON (`/api/v1/vod/film/<id>/providers/list?countryCode=PL`). What can the agent use, with no key, for households in
other countries, and which key-based sources are worth an optional setting?

How it was checked:
- **Verified** means a plain HTTP request was made on 2026-12-02 from a Polish home IP (curl, desktop Chrome
  User-Agent, no cookies, no login), one to three requests per site, at least 1.5 s apart. The test title was a
  public, well-known film: film from 1999, plus one series on moviepilot (titles and ids left out of
  this public repo). One title is a sample, not proof that every page behaves the same.
- **Page claims** means the text was read on the site or its documentation and not tested.
- Counts of Wikidata items come from `COUNT` queries on `query.wikidata.org` the same day (descriptive User-Agent).
  "with IMDb" = items that have the property and an IMDb id (P345); "all" = all items with the property.
- Requests went from Poland, so a site that shows offers by the visitor's IP may have answered for Poland, not for
  its own country. Sites that pick the country from the URL or domain (all the ones below that worked) are not
  affected.
- No captcha or Cloudflare challenge was answered or worked around; a challenge counts as "blocked" here.

## Summary

- **No single no-key source covers the world.** The workable no-key sources are country sites with their own offer
  data, all reachable from an IMDb id through Wikidata or a search:
  - Germany: **moviepilot.de** (offers JSON inside the page, with prices and rent/buy/flat flags);
  - Czechia/Slovakia: **ČSFD** ("Kde sledovat" with deep links; its robots.txt shuts out ClaudeBot but not others);
  - France, Spain, Brazil (and likely Turkey): the **AlloCiné family** (AlloCiné, SensaCine, AdoroCinema) shares one
    film id (Wikidata P1265) and lists subscription offers on the page;
  - Norway: **Filmweb.no streaming guide** (Wikidata P12222, 34k items with IMDb; links per service);
  - Japan: **eiga.com** `/movie/<id>/vods/` (Wikidata P7222; prices, subscription vs rental);
  - US, UK, Canada, Australia, New Zealand, also some offers for DE/IT/ES: **Reelgood's undocumented JSON API**
    (`api.reelgood.com/v3.0/content/...`, answered without a key; deep links for web/Android/iOS, prices, `region`).
- **Blocked by a bot challenge** for a plain request: FilmAffinity (ES), MovieMeter (NL), SensCritique (FR),
  Kinobox (CZ), reelgood.com's web pages (the API was not). A phone WebView might get through; not tested.
- **werstreamt.es** (DE/AT/CH) has the best German data (flat/rent/buy with prices per quality, date of the
  check), server-rendered, but its robots.txt forbids automated collection in so many words. Not recommended.
- **Not their own data:** MYmovies (IT) embeds a JustWatch widget; Filmstarts (DE) shows no offers in its page.
- **Wikidata ids for services** exist for the global ones (Netflix 32k titles with IMDb, Apple TV 53k, iTunes 31k,
  MUBI 20k, Kanopy 10k, Google Play 8k) and a few national broadcasters (NRK TV, SVT Play, Yle Areena, U-NEXT,
  TVING). **No property** exists for Viaplay, Videoland, RTL+, Joyn, Crave, Stan, Canal+, SkyShowtime, regional Max,
  JustWatch, Reelgood or werstreamt.es (searched by label and formatter URL). Peacock, Sky, BritBox and CBC Gem
  properties exist but are almost empty.
- **Key-based extras:** Streaming Availability API now offers **1,000 requests a month free, commercial use
  allowed, unlimited caching, attribution when shown publicly** (65 countries; lookup by IMDb id). This differs from
  `plan-streaming.md` ("100 requests a day via RapidAPI"), which should be updated. Watchmode: 2,500 credits a month
  free, non-commercial, attribution, cache refreshed within 30 days, 54 countries. TMDB watch providers: free for
  non-commercial use, JustWatch attribution mandatory, no deep links.

## 1. Country by country

"Services that matter" is a short orientation list from general knowledge of the markets (not measured here), so
the agent knows which logos to expect. The source columns are what was checked.

### Germany, Austria, Switzerland (DE/AT/CH)

Services: Netflix, Prime Video, Disney+, WOW (Sky), RTL+, Joyn, MagentaTV, Apple TV, Paramount+, ARD/ZDF
Mediathek (free); stores: Apple TV, Prime Video Store, Google Play/YouTube, Sky Store, maxdome Store, CHILI, Rakuten
TV, Videobuster, freenet Video.

**moviepilot.de** (Webedia) — **recommended for DE**.
- Movie page `https://www.moviepilot.de/movies/<slug>`, series `https://www.moviepilot.de/serie/<slug>`.
- Verified: the page is server-rendered Next.js; the `<script id="__NEXT_DATA__">` JSON holds
  `props.initialProps.pageProps.listOfLists.item.serializedAttributes.offers[]` (path for the movie; for the series
  the same `offers` list sits elsewhere in the tree, so search for it). Each offer has `name`, `url` (deep link,
  partly affiliate-tagged), `offersFlat`, `buyable`, `rentable`, `priceBuy`, `priceRent`, `priceFlat`,
  `resolutions`, `languages`. The test film: MagentaTV, Apple TV (rent 3.99 / buy 4.99), Amazon Video (3.99 / 8.99),
  maxdome Store, Google Play. The test series: Netflix with `offersFlat: true` and a `netflix.com/title/<id>`
  link. The series page also contains the IMDb id.
- IMDb → moviepilot: Wikidata **P5786** (movie, 50,934 items with IMDb) and **P5925** (series, 5,515). Verified on
  wikidata.org that the formatter URLs are `https://www.moviepilot.de/movies/$1` and `.../serie/$1`.
- robots.txt (verified): movie pages allowed; `/api/`, `/suche`, `/movies/*/sidebar_watch.partial` and
  `/streaming/*/*/*` disallowed. So: read the title page only, no search, no API.
- Germany only (the offers are German shops). Austria and Switzerland: not checked; probably German offers.

**werstreamt.es** — best data, but not usable in good faith.
- Verified: search `https://www.werstreamt.es/filme-serien/?q=<title>` is server-rendered (`data-contentid`,
  `href="film/details/<id>/<slug>/"`, year). The detail page `https://www.werstreamt.es/film/details/<id>/<slug>/`
  contains the IMDb id and, per provider (`data-ext-provider-name`: Prime Video, Apple TV, CHILI, HBO Max, MagentaTV,
  maxdome, Rakuten TV, Sky Store, YouTube Store, freenet Video), columns Flatrate / Leihen / Kaufen with prices per
  SD/HD/4K and "Stand: 01.12.2026". Outbound links are POST forms (`film/go/<id>/<offer>/`), not plain URLs.
- No Wikidata property (searched).
- **robots.txt (verified) says: "The collection of content and other data on this site through automated means
  ... is prohibited except (1) for the purpose of search engine indexing or with express written permission".**
  That is an explicit ban, unlike the other sites here. Only with the operator's permission.

**Filmstarts.de** (Webedia, same id as AlloCiné, Wikidata P8531 / P1265): verified that the movie page has CSS
for provider buttons but no offer data for the test film (only a DVD tile). Not a source; moviepilot carries
Webedia's German offer data.

### Czechia and Slovakia (CZ/SK)

Services: Netflix, HBO Max, Disney+, SkyShowtime, Prime Video, Oneplay (ex-Voyo + O2), Apple TV, iVysílání (ČT,
free), Kuki/Skylink in SK; stores: Apple TV, Google Play/YouTube, Rakuten TV, Prime Video Store.

**ČSFD** (`csfd.cz`, `csfd.sk`) — **recommended for CZ/SK**, with a caveat.
- Verified: `https://www.csfd.cz/film/<id>/` redirects to `/film/<id>-<slug>/prehled/`; the page has a
  server-rendered box "Kde sledovat" (`div#vod-items.film-vod-list`) with `a.vod-badge-link` items carrying the
  service name (`title`, `data-ga-event="vod-service-<slug>|film|vod"`) and a deep link: Prime Video
  (`primevideo.com/detail/amzn1.dv.gti...`), Apple TV (through a click-tracker URL wrapping `tv.apple.com/cz/...`),
  Rakuten.tv, YouTube Movies. No prices, no rent/buy/subscription split.
- IMDb → ČSFD: Wikidata **P2529** (317,516 items with IMDb; includes series, episodes and seasons). Formatter
  `https://www.csfd.cz/film/$1` (verified).
- robots.txt (verified): `User-Agent: ClaudeBot  Disallow: /` (also CCBot and others); for `*` only search pages
  (`/hledat`, `/search`) are disallowed. The MagneticPlayer agent is not ClaudeBot, but the operator's attitude to
  automated reading is clear; keep it to on-demand, one page per title. After the robots check this research made
  no further ČSFD requests.
- The Slovak mirror `csfd.sk` was not fetched; it is expected to list Slovak offers (not verified).

**Kinobox.cz**: Wikidata **P12096** exists (count query timed out). Verified: the film page answered 403 with a
Cloudflare "Attention Required" page. Not usable from the agent.

**SerialZone** (Wikidata P8278, 3,513 with IMDb): series database, not probed.

### France

Services: Netflix, Canal+ (myCANAL), Prime Video, Disney+, HBO Max, Paramount+, Apple TV, France.tv, TF1+, M6+,
Arte; stores: Canal VOD, Orange VOD, Apple TV, Google Play, Prime Video Store, Rakuten TV, Pathé Home.

**AlloCiné** — **recommended for FR (subscriptions)**.
- Verified: `https://www.allocine.fr/film/fichefilm_gen_cfilm=<id>.html` and its subpage
  `/film/fichefilm-<id>/streaming/` list "En SVOD / Streaming par abonnement" with providers encoded in attributes,
  e.g. `data-affiliation-type=svod&data-provider=hbo-max&data-entity-id=<id>` (the test film: HBO Max, myCANAL).
  Links are obfuscated as `class="ACr<base64 with 'ACr' inserted>"` (an anti-scraping habit of Webedia sites), so the
  agent gets the provider name, not a ready deep link. Rent/buy live on separate subpages `/vod-dvd/` and
  `/telecharger-vod/` (linked from the page, not fetched).
- IMDb → AlloCiné: Wikidata **P1265** (film, 65,642 with IMDb), **P1267** (series, 8,024).
- robots.txt (verified): film pages allowed; `/rechercher/` and `/ws/...` disallowed.

**SensCritique**: Wikidata **P10100** (8,779 with IMDb). Verified: both the film page and robots.txt answered 403
"Just a moment..." (Cloudflare). Not usable from the agent.

**Télérama** (Wikidata P14058): not probed.

### Spain

Services: Netflix, Prime Video, Movistar Plus+, Disney+, HBO Max, SkyShowtime, Filmin, Atresplayer, Apple TV,
RTVE Play (free); stores: Apple TV, Google Play, Prime Video Store, Rakuten TV.

**SensaCine** (AlloCiné family) — **recommended for ES (subscriptions)**.
- Verified: `https://www.sensacine.com/peliculas/pelicula-<id>/` (same numeric id as AlloCiné) carries
  `data-affiliation-type=svod&data-provider=movistar` and `...=amazon`; a `/streaming/` subpage exists.
- IMDb → id: AlloCiné's **P1265** worked for this title (the ids are shared across the Webedia sites). Only one title
  was checked, so treat it as "probably the same id"; a 404 means fall back.

**FilmAffinity**: Wikidata **P480** (96,370 with IMDb). Verified: 403 Cloudflare "Attention Required". Not usable.

**Reelgood API** (below) returned subscription offers for `es` in its `regional_availability` for the test film.

### Italy

Services: Netflix, Prime Video, Disney+, NOW (Sky), Paramount+, Apple TV, TIMVision, Mediaset Infinity, RaiPlay
(free); stores: Apple TV, Google Play, Prime Video Store, CHILI, Rakuten TV.

- **MYmovies** (Wikidata P4780, 54,695 with IMDb): verified that the page's streaming box says "Powered by JustWatch"
  (a JustWatch widget). Not an independent source and the owner has ruled JustWatch out.
- **ComingSoon.it** (P7132, 2,789) and **cinematografo.it** (P11346): not probed.
- No Italian site with its own offer data was found. **Reelgood API** had Italian subscription data for the test
  title (`regional_availability.it`); RaiPlay has Wikidata **P11119** (349 with IMDb).

### United Kingdom and Ireland

Services: Netflix, Prime Video, Disney+, NOW (Sky), Sky, Apple TV, Paramount+, BBC iPlayer, ITVX, Channel 4, BritBox
(within ITVX), MUBI; stores: Apple TV, Prime Video Store, Google Play/YouTube, Sky Store, Rakuten TV, CHILI.

- No UK site with its own per-title offer data was found (not exhaustive; the big UK guides use JustWatch or their
  own editorial lists).
- **Reelgood API** — verified with `region=gb`: HBO Max, Amazon Prime (subscription), NOW TV (subscription), Apple
  TV, Amazon, CHILI, Sky Store (rent 3.49). **Recommended for UK.** Ireland: not checked (no `ie` in the test title's
  `regional_availability`).
- Wikidata: Sky programme/series ids exist (P14918/P14919, ~30 items each); BritBox UK (P11153) has 0 items.

### Netherlands and Belgium

Services: Netflix, Videoland, Prime Video, Disney+, HBO Max, SkyShowtime, NPO Start/NPO Plus, Pathé Thuis, (BE:
Streamz, VRT MAX, GoPlay); stores: Apple TV, Google Play, Pathé Thuis, Prime Video Store.

- **MovieMeter** (Wikidata P1970, 77,564 with IMDb; P10432 series): verified 403 "Just a moment..." (Cloudflare).
- No Wikidata property for Videoland or Streamz; NPO Start not found either.
- No usable no-key source found. Candidates for a phone-WebView probe: MovieMeter; otherwise per-service checks
  (Netflix etc.) only.

### Nordics (Norway, Sweden, Denmark, Finland)

Services: Netflix, HBO Max, Viaplay, Disney+, SkyShowtime, Prime Video, TV 2 Play (NO/DK), TV4 Play (SE), Ruutu
(FI), public broadcasters NRK TV, SVT Play, DRTV, Yle Areena (free); stores: SF Anytime, Blockbuster (DK/NO), Apple
TV, Google Play, Rakuten TV, Viaplay Store.

**Filmweb.no streaming guide** (not related to Filmweb.pl) — **recommended for NO**.
- Verified: `https://www.filmweb.no/streamingguide/film/<id>` is server-rendered (Next.js) with provider links
  `a.*_StreamingProvider` (logo `alt` = service name): Apple TV, Blockbuster, Prime Video, Rakuten TV, SF Anytime,
  TV 2 Play (`play.tv2.no/film/<slug>-<id>.html`), YouTube. No price or rent/buy split found in the HTML.
- IMDb → id: Wikidata **P12222** (34,481 with IMDb). robots.txt (verified): `Allow: /`.
- Sweden, Denmark, Finland: no equivalent site found. Public broadcasters have Wikidata ids: NRK TV **P9979** (6,118
  with IMDb), SVT Play **P6817** (1,040), Yle Areena **P3414** (3,795), DRTV **P13369** (37). Their pages are
  free-to-view players, so an id is close to "available here" (still check the page). Viaplay: no property.

### United States and Canada

Services: Netflix, Prime Video, Hulu, Disney+, HBO Max, Peacock, Paramount+, Apple TV, Starz, AMC+, free ad-supported
(Tubi, Pluto TV, Roku Channel, Plex, Freevee), library services (Kanopy, Hoopla); stores: Apple TV/iTunes, Prime
Video Store, Fandango at Home (ex-Vudu), Google Play/YouTube, Microsoft. Canada adds Crave, CBC Gem.

**Reelgood** (undocumented API) — **recommended for US/CA**.
- Verified: `https://api.reelgood.com/v3.0/content/movie/<slug>-<year>?availability=onAnySource&region=us`
  answered 200 JSON without a key. `availability[]` items have `source_name` (`amazon_buy`, `apple_tv`, `plutotv`,
  `vudu`...), `access_type` (0 = free, 2 = subscription, 3 = rent/buy, as seen in this sample), `rental_cost_hd`,
  `purchase_cost_hd`, and `source_data.links` with **web, Android, Android TV and iOS deep links**. A
  `regional_availability` map listed `us, ca, gb, au, nz, de, it, es` for this title, and `region=gb` returned British
  offers (verified). Search: `https://api.reelgood.com/v3.0/content/search/content?terms=<title>&region=us` (200,
  slug, year).
- The response had no IMDb id, so the mapping is by title + year search. No Wikidata property for Reelgood.
- The website `reelgood.com/movie/...` answered 403 with a captcha page; its robots.txt (verified) carries
  `Content-Signal: search=yes,ai-train=no,use=reference` for `*`. The API is not documented or offered for public use:
  it may change or close any time. Low volume, on demand only.
- Hulu: Wikidata **P6466** movie (1,637 with IMDb) and **P6467** series (1,558). Peacock **P11815** (41). Tubi
  **P7760/P7761** (3,135 / 378). Kanopy **P7985** (9,811). Hoopla **P5680** (4,116). Fandango at Home **P7334**
  (6,511). Movies Anywhere **P5990** (1,201). CBC Gem **P11370** (15). No property for Crave.

### Brazil (and Latin America)

Services: Netflix, Prime Video, HBO Max, Disney+, Globoplay, Paramount+, Apple TV, Claro TV+, Mercado Play (free),
ViX; stores: Apple TV, Google Play, Prime Video Store, Claro.

**AdoroCinema** (AlloCiné family) — **recommended for BR**.
- Verified: `https://www.adorocinema.com/filmes/filme-<id>/` (AlloCiné's id again) carries
  `data-affiliation-type=svod&data-provider=hbo-max-pvc` and `data-affiliation-type=vod&data-provider=amazon`
  (so rent/buy is marked `vod`); a `/vod/` subpage exists.
- IMDb → id: AdoroCinema's own property **P7777** (3,524 with IMDb), or AlloCiné's **P1265** (65,642), which matched
  for the test title.
- Globoplay: Wikidata **P12356** (136 with IMDb).
- Other Latin American countries: no source found.

### Ukraine

Services: Netflix, Megogo, Sweet.TV, Kyivstar TV, Prime Video, Apple TV, Takflix (Ukrainian films).

- No Ukrainian aggregator found. Megogo has Wikidata **P2826** (2,793 with IMDb). Russian sites (Kinopoisk P2603,
  Kinorium P8847) are not appropriate for Ukraine and were not probed.
- Recommendation: per-service checks (Netflix, Megogo by Wikidata id); no aggregator.

### Japan

Services: U-NEXT, Netflix, Prime Video, Disney+, Hulu Japan, ABEMA, DMM TV, Lemino, FOD, TVer (free); stores:
Apple TV, Google Play, Prime Video Store, Rakuten TV.

**eiga.com** (映画.com) — **recommended for JP**.
- Verified: `https://eiga.com/movie/<id>/vods/` lists the services carrying the title with the offer type and
  price: e.g. "レンタル 440円 Amazon Prime Video", "見放題 (subscription) Hulu", with "今すぐ見る" (watch now) links. The
  main movie page promotes U-NEXT (affiliate) and links to `/vods/`.
- IMDb → id: Wikidata **P7222** (9,395 with IMDb; drama series **P13959**). robots.txt (verified): `/movie/` is not
  disallowed (only `/search/`, `/redirect/`, `/jump/` and theatre pages).
- **Filmarks** (P13904, 3,053 with IMDb) also shows VOD availability (page claims, not probed).
- Japanese services with Wikidata ids: U-NEXT **P14567** (7,297 with IMDb), FOD **P14596** (722), TVer **P11595**
  (162), ABEMA **P14599** (22).

### Australia and New Zealand

Services: Netflix, Stan, Disney+, Prime Video, Binge, Foxtel Now, Paramount+, Apple TV, ABC iview, SBS On Demand
(free); NZ: Neon, TVNZ+, ThreeNow.

- No local site with offer data found. **Reelgood API** lists `au` and `nz` (verified in `regional_availability`,
  not fetched with `region=au`).
- No Wikidata property for Stan, Binge, Neon or iview.

### South Korea (bonus, from the property search)

TVING has Wikidata **P11960** (1,933 with IMDb); not otherwise researched.

## 2. Wikidata properties for services' title ids

Counts: items with the property and an IMDb id (P345) / all items with the property, 2026-12-02. Properties already
in `plan-streaming.md` are repeated for the numbers.

| service | property | with IMDb / all | notes |
|---|---|---|---|
| Netflix | P1874 | 32,351 / 32,786 | global |
| Apple TV movie | P9586 | 52,862 / 53,100 | `umc.cmc...` ids, global |
| Apple TV show | P9751 | 2,761 / 2,903 | |
| iTunes movie | P6398 | 30,861 / 30,940 | US-store numeric id; the same id works in other stores (`itunes.apple.com/<cc>/movie/id...`) |
| Google Play Movies & TV | P6562 | 8,366 / 8,389 | rent/buy store |
| Disney+ movie / series / browse | P7595 / P7596 / P13902 | 1,963 / 737 / 2,843 | |
| HBO Max | P8298 | 705 / 718 | no regional Max properties exist |
| Prime Video GTI / ID | P14462 / P14440 | 3,640 / 235 | GTI is the global id (`amzn1.dv.gti...`) |
| Paramount+ | P13147 | 207 / 211 | |
| Crunchyroll series | P11330 | 1,209 / 1,325 | |
| MUBI | P7299 | 20,257 / 20,504 | global |
| Hulu movie / series | P6466 / P6467 | 1,637 / 1,558 | US |
| Peacock | P11815 | 41 / 41 | US, almost empty |
| Tubi movie / series | P7760 / P7761 | 3,135 / 378 | free, US/CA/AU and others |
| Fandango at Home (Vudu) | P7334 | 6,511 / 6,630 | US store |
| Movies Anywhere | P5990 | 1,201 / 1,214 | US |
| Kanopy | P7985 | 9,811 / 9,892 | library service |
| Hoopla | P5680 | 4,116 / 4,263 | library service |
| JioHotstar | P11049 | 319 / 329 | India |
| SonyLIV | P9465 | 66 / 66 | India |
| Sky programme / series | P14918 / P14919 | 33 / 28 | UK/IE, almost empty |
| BritBox (UK) | P11153 | 0 / 0 | empty |
| CBC Gem | P11370 | 15 / 17 | CA |
| Globoplay | P12356 | 136 / 148 | BR |
| RaiPlay | P11119 | 349 / 594 | IT, free |
| SVT Play | P6817 | 1,040 / 1,414 | SE, free |
| NRK TV | P9979 | 6,118 / 7,512 | NO, free |
| Yle Areena | P3414 | 3,795 / 4,732 | FI, free |
| DRTV | P13369 | 37 / 49 | DK, free |
| France Télévisions | P13024 | 72 / 82 | FR, free |
| U-NEXT | P14567 | 7,297 / 8,251 | JP |
| FOD | P14596 | 722 / 913 | JP |
| TVer series | P11595 | 162 / 287 | JP, free |
| ABEMA | P14599 | 22 / 232 | JP |
| TVING | P11960 | 1,933 / 2,334 | KR |
| Viki | P10344 | 494 / 513 | Asian drama, global |
| Megogo | P2826 | 2,793 / 2,873 | UA and others |
| Ivi | P11682 | 686 / 699 | RU |
| Okko | P14727 | 7 / 8 | RU |

**No property found** (searched both by English label over all external-id properties and by formatter URL) for:
Viaplay, Videoland, RTL+, Joyn, Crave, Stan, Binge, Canal+ / myCANAL, SkyShowtime, Movistar Plus+, Filmin, NOW (Sky),
Pathé Thuis, Streamz, Oneplay/Voyo, Rakuten TV (only an adult-maker property in Japan), CHILI, JustWatch, Reelgood,
werstreamt.es. These services can only be reached through an aggregator (sections 1 and 3) or by search on the
phone.

Country review/aggregator sites, for the IMDb → site mapping in section 1:

| site | property | with IMDb / all |
|---|---|---|
| Filmweb.pl (reference) | P5032 | 59,860 / 60,377 |
| ČSFD | P2529 | 317,516 / 326,332 |
| Kinobox.cz | P12096 | count timed out |
| AlloCiné film / series | P1265 / P1267 | 65,642 / 8,024 |
| AdoroCinema film | P7777 | 3,524 / 3,542 |
| Filmstarts | P8531 | 4,025 / 4,054 |
| moviepilot film / series | P5786 / P5925 | 50,934 / 5,515 |
| SensCritique | P10100 | 8,779 / 14,454 |
| FilmAffinity | P480 | 96,370 / 97,210 |
| MYmovies | P4780 | 54,695 / 54,814 |
| ComingSoon.it film | P7132 | 2,789 / 2,804 |
| MovieMeter film / series | P1970 / P10432 | 77,564 / 489 |
| Filmweb.no | P12222 | 34,481 / 34,494 |
| eiga.com movie | P7222 | 9,395 / 10,060 |
| Filmarks | P13904 | 3,053 / 3,226 |
| SerialZone | P8278 | 3,513 / 3,709 |
| Kinopoisk | P2603 | 253,667 / 254,446 |
| TMDB movie / TV (for the TMDB key route) | P4947 / P4983 | 286,377 / 60,959 |
| YouTube video (some full films) | P1651 | 18,867 / 81,194 |

Source for every property id: `https://www.wikidata.org/wiki/Property:P<number>`; the label and formatter URL (P1630)
of each were read from `query.wikidata.org` on 2026-12-02.

## 3. Key-based sources (optional extras)

| source | free tier | countries | lookup by IMDb | links / prices | terms (cache, attribution, use) |
|---|---|---|---|---|---|
| **Streaming Availability API** (Movie of the Night) | 1,000 requests a month, no payment info, all endpoints | 65 | yes, `GET /shows/{id}` accepts `tt...` | deep links; prices for rent/buy; types subscription, free, rent, buy, addon; per country | cache "as long as you need"; attribution if the data is shown publicly; commercial use allowed on all plans; hard quota (blocked until next cycle) |
| **Watchmode** | Developer plan: 2,500 credits a month, no card | 54 (436 services) | yes, via `/search/` or the published id map | web links and deeplinks | free plan: non-commercial, attribution; refresh or delete cached data within 30 days; delete on cancel |
| **TMDB watch providers** (JustWatch data) | free for non-commercial use | per country (many) | via TMDB `find` by IMDb id | provider list per country (flatrate, rent, buy, ads, free); **no deep links**, only a link to TMDB's page | must attribute **JustWatch**; TMDB logo and notice "This product uses the TMDB API but is not endorsed or certified by TMDB"; purge cached content when the license ends; commercial use needs an agreement |

Sources (read 2026-12-02; the free-tier numbers are page claims, not tested):
- Streaming Availability: <https://docs.movieofthenight.com/> (65 countries, free plan without payment info),
  <https://www.movieofthenight.com/about/api/pricing> (1,000/month free, paid $49/25k, $99/100k, $299/1M; caching,
  attribution, commercial use), <https://docs.movieofthenight.com/resource/shows> (IMDb/TMDB ids, `streamingOptions`
  per country, deep links, prices). **Note:** `plan-streaming.md` says "via RapidAPI, 100 requests a day"; the vendor's
  own pages now describe a direct plan with 1,000 a month. Update the plan and the Settings text when this is
  implemented.
- Watchmode: <https://api.watchmode.com/> (plans, 54 countries / 436 services, caching FAQ, free plan
  non-commercial with attribution).
- TMDB: <https://developer.themoviedb.org/reference/movie-watch-providers> ("JustWatch Attribution Required ... If we
  find any usage not complying with these terms we will revoke access to the API"; "not going to return full deep
  links"), <https://developer.themoviedb.org/docs/faq> (free for non-commercial, logo and notice),
  <https://www.themoviedb.org/api-terms-of-use> (purge cached content on termination; commercial use needs an
  agreement). Using TMDB's provider data means using JustWatch's data under attribution; the owner ruled out
  JustWatch itself (no public API), so this stays an optional key the user brings, as already planned.

Not covered: JustWatch's own partner API (excluded by the owner), Simkl, Trakt (Trakt has no availability data of its
own).

## 4. Recommendation

| country | best no-key source | IMDb → id | backup (no key) | optional key |
|---|---|---|---|---|
| Poland | Filmweb.pl JSON | P5032 / Filmweb search | per-service checks (Netflix, HBO Max, Disney+...) | Streaming Availability |
| Germany (AT/CH: try the same) | moviepilot.de page JSON (`__NEXT_DATA__` offers) | P5786 / P5925 | Reelgood API `region=de` (thin), per-service checks | Streaming Availability |
| Czechia, Slovakia | ČSFD "Kde sledovat" | P2529 | per-service checks | Streaming Availability |
| France | AlloCiné page (`data-provider`, SVOD) | P1265 / P1267 | per-service checks | Streaming Availability |
| Spain | SensaCine page | P1265 (shared id) | Reelgood API `region=es` | Streaming Availability |
| Italy | Reelgood API `region=it` | title search | per-service checks (RaiPlay P11119) | Streaming Availability |
| UK, Ireland | Reelgood API `region=gb` (IE unverified) | title search | per-service checks | Streaming Availability |
| Netherlands, Belgium | none found | | per-service checks; MovieMeter in a phone WebView (to probe) | Streaming Availability |
| Norway | Filmweb.no streaming guide | P12222 | NRK TV id (P9979) | Streaming Availability |
| Sweden, Denmark, Finland | none found | | SVT Play / DRTV / Yle Areena ids + per-service checks | Streaming Availability |
| US | Reelgood API `region=us` | title search | per-service checks (Hulu, Tubi, Kanopy ids) | Streaming Availability or Watchmode |
| Canada | Reelgood API `region=ca` | title search | per-service checks | Streaming Availability |
| Brazil | AdoroCinema page | P7777 or P1265 | Globoplay id (P12356), per-service checks | Streaming Availability |
| Ukraine | none found | | Megogo id (P2826), per-service checks | Streaming Availability |
| Japan | eiga.com `/movie/<id>/vods/` | P7222 | U-NEXT id (P14567), per-service checks | Streaming Availability |
| Australia, New Zealand | Reelgood API `region=au` / `nz` | title search | per-service checks | Streaming Availability |

Notes for an implementation:
- Agent 1.27 has the country (`where_country`, else the system's time zone, else the locale), so a source per
  country fits the existing `FILMWEB_COUNTRIES` pattern: one source module per site, chosen by the country.
- Each source is scraping an unofficial surface and can break; keep the rules from `plan-streaming.md` (one request
  per site per second, day-long cache, no challenge bypass, switch off after a week of `unknown`).
- Respect robots.txt: werstreamt.es forbids automated collection (do not use without permission); moviepilot forbids
  `/api/` and search (use title pages only); ČSFD excludes ClaudeBot by name.
- Reelgood's API is the widest no-key source but the most fragile legally and technically (undocumented, affiliate
  links, captcha on the website). Treat it as best effort.
