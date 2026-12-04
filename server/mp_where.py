"""Where to watch: streaming services that have a title in this household's country (docs/plan-streaming.md).

Keyed by the IMDb id only (no file names or device details go anywhere). Two kinds of sources:

1. **Filmweb** (the main source in Poland, agent 1.27+): filmweb.pl's public JSON API lists, per title, every VOD
   service in Poland that has it (~60 services, Polish ones included) with a link to the title, subscription / rent /
   buy and prices. The IMDb → Filmweb id comes from Wikidata (P5032) or, without one, from Filmweb's search by the
   original title and year (both from Wikidata). Its list is the whole answer when it has offers.
   **moviepilot.de** (Germany, agent 1.28+): the title page's data lists services and shops with prices; its id comes
   from Wikidata (P5786, P5925). It misses services, so its offers are joined with the page checks below.
2. **The services' own pages** (the backup, and the only source outside Poland): the services' ids of the title come
   from Wikidata; a rule list per service (`SERVICES[...]["rules"]`, data, not code) reads the title's public page and
   says `here`, `not_here` or `unknown`. Services whose page answers a plain request are checked by the agent
   (`check: "agent"`); the others come back as `state: "phone"` with their rules, and the phone checks them in a
   hidden WebView and reports with POST /api/catalog/where (`report`). An id alone is never shown as availability.

The agent runs at home, so its requests see what the household's country sees. The country (Filmweb is used for PL)
comes from `where_country` in the config or the system locale. No login, no cookies kept, no retries against a bot
check. At most one request per source per second; results are kept on disk (where.json) for a day, `unknown` for an
hour, Wikidata candidates and Filmweb ids for a week. `ident_online: false` or `where: false` turns all of it off;
`where_check: {"netflix": false}` turns one service's check (or "filmweb") off.
"""
import gzip
import html
import http.client
import io
import json
import locale
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import mp_ident

SPARQL = "https://query.wikidata.org/sparql"
FILMWEB = "https://www.filmweb.pl/api/v1"
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/130.0 Safari/537.36", "Accept-Language": "en"}
CAND_TTL = 7 * 86400
CAND_VERSION = 8   # 5: moviepilot ids; 6: ids of the joined sources ("sid"); 7: Filmweb.no and eiga.com ids;
                   # 8: Filmweb's Prime Video channels under their own keys (its offers are fetched again)
CHECK_TTL = 86400
UNKNOWN_TTL = 3600
PROVIDERS_TTL = 7 * 86400
KEEP = 3000         # titles kept in where.json
BATCH = 50          # titles per Wikidata query and per list request
GAP = 1.0           # seconds between two requests to one site
FILMWEB_COUNTRIES = {"PL"}   # Filmweb lists only a handful of services elsewhere (US, GB: 7)
P_FILMWEB = "P5032"
MOVIEPILOT = "https://www.moviepilot.de/"
# Wikidata ids of the title on the sites below, by id family: property → kind (film or series)
REELGOOD = "https://api.reelgood.com/v3.0/"
REELGOOD_CURRENCY = {"US": "USD", "CA": "CAD", "GB": "GBP", "AU": "AUD", "NZ": "NZD"}
SOURCE_IDS = {"moviepilot": {"P5786": "film", "P5925": "series"},
              "allocine": {"P1265": "film", "P1267": "series"},    # AlloCiné, SensaCine, AdoroCinema share them
              "filmwebno": {"P12222": "film"}, "eiga": {"P7222": "film"}}
# Listing sources: a site that lists the services of a country for a title. "complete": its list is the whole answer
# (the services' pages aren't asked); otherwise its offers are joined with the page checks (moviepilot missed a
# subscription service a series was on, 2026-12-02; the AlloCiné family lists subscriptions only). The joined ones
# read one public title page ("pages": by kind) with "parser" (robots.txt allows these pages, not their APIs/searches).
SOURCES = {
    "filmweb": {"name": "Filmweb", "host": "filmweb.pl", "countries": FILMWEB_COUNTRIES, "complete": True},
    "moviepilot": {"name": "moviepilot", "host": "moviepilot.de", "countries": {"DE"}, "complete": False,
                   "ids": "moviepilot", "parser": "moviepilot", "currency": "EUR",
                   "pages": {"film": MOVIEPILOT + "movies/{}", "series": MOVIEPILOT + "serie/{}"}},
    "allocine": {"name": "AlloCiné", "host": "allocine.fr", "countries": {"FR"}, "complete": False,
                 "ids": "allocine", "parser": "allocine",
                 "pages": {"film": "https://www.allocine.fr/film/fichefilm_gen_cfilm={}.html",
                           "series": "https://www.allocine.fr/series/ficheserie_gen_cserie={}.html"}},
    "sensacine": {"name": "SensaCine", "host": "sensacine.com", "countries": {"ES"}, "complete": False,
                  "ids": "allocine", "parser": "allocine",
                  "pages": {"film": "https://www.sensacine.com/peliculas/pelicula-{}/",
                            "series": "https://www.sensacine.com/series/serie-{}/"}},
    "adorocinema": {"name": "AdoroCinema", "host": "adorocinema.com", "countries": {"BR"}, "complete": False,
                    "ids": "allocine", "parser": "allocine",
                    "pages": {"film": "https://www.adorocinema.com/filmes/filme-{}/",
                              "series": "https://www.adorocinema.com/series/serie-{}/"}},
    "filmwebno": {"name": "Filmweb.no", "host": "filmweb.no", "countries": {"NO"}, "complete": False,
                  "ids": "filmwebno", "parser": "filmwebno",
                  "pages": {"film": "https://www.filmweb.no/streamingguide/film/{}"}},
    "eiga": {"name": "eiga.com", "host": "eiga.com", "countries": {"JP"}, "complete": False,
             "ids": "eiga", "parser": "eiga", "pages": {"film": "https://eiga.com/movie/{}/vods/"}},
    # no IMDb ids: found by its search (English title, year within ±1); "{cc}" = the country, lower case
    "reelgood": {"name": "Reelgood", "host": "reelgood.com", "countries": set(REELGOOD_CURRENCY), "complete": False,
                 "ids": "reelgood", "parser": "reelgood", "search": True,
                 "pages": {"film": REELGOOD + "content/movie/{}?availability=onAnySource&region={cc}",
                           "series": REELGOOD + "content/show/{}?availability=onAnySource&region={cc}"}},
}

# Rules: a page is {status, url (after redirects), title, text}; the first rule whose fields all match gives the state.
# Fields: "status" (a number or a list), "url" / "title" / "text" (regexes, case-insensitive, searched); "ads": a regex
# on the text that marks the plan with ads. On the agent "text" is the page's HTML, on the phone the page's visible text.
# Nothing matching = "unknown". How each rule was found: the probe table in docs/plan-streaming.md.
CHALLENGE_RULES = [
    {"title": r"just a moment|attention required|checking your browser|cierpliwości|chwileczkę|einen moment|un instant",
     "state": "challenge"},
    {"text": r"performing security verification|przeprowadzanie weryfikacji zabezpieczeń|verify you are human",
     "state": "challenge"},
]

# service key → name, kind (sub = subscription), Wikidata properties with their page URLs ("{cc}" = the country's
# lower-case code, for stores that are per country), where its page is checked ("agent", "phone" or None = link only)
# and the rules. Order = the order shown.
SERVICES = {
    "netflix": {"name": "Netflix", "kind": "sub", "check": "agent",
                "props": {"P1874": "https://www.netflix.com/title/{}"},
                "rules": [{"status": 404, "state": "not_here"},
                          {"status": 200, "text": r'"isAvailable":false', "state": "not_here"},
                          {"status": 200, "text": r'"isAvailable":true', "state": "here",
                           "ads": r'"isPlayableOnAdsPlan":true'}]},
    "disney": {"name": "Disney+", "kind": "sub", "check": "phone",
               "props": {"P13902": "https://www.disneyplus.com/browse/{}",
                         "P7595": "https://www.disneyplus.com/movies/wd/{}",
                         "P7596": "https://www.disneyplus.com/series/wp/{}"},
               # not offered in this country: a redirect to the country's home page (/pl-pl); a stale id: a 404 page
               "rules": [{"title": r"cannot be found", "state": "not_here"},
                         {"url": r"^https://www\.disneyplus\.com/[a-z]{2}-[a-z]{2}/?(\?.*)?$", "state": "not_here"},
                         {"url": r"/browse/entity-", "title": r"\| Disney\+$", "state": "here"}]},
    "hbomax": {"name": "HBO Max", "kind": "sub", "check": "agent",
               "props": {"P8298": "https://play.hbomax.com/{}"},
               # play.hbomax.com answers 301 to www.hbomax.com/show/<uuid> (here) or to the home page (not here)
               "rules": [{"url": r"^https://www\.hbomax\.com/([a-z]{2}/[a-z]{2}/?)?(\?.*)?$", "state": "not_here"},
                         {"status": 200, "url": r"^https://www\.hbomax\.com/(?:[a-z]{2}/[a-z]{2}/)?[a-z-]+/[0-9a-f-]{36}",
                          "state": "here"}]},
    "prime": {"name": "Prime Video", "kind": "sub", "check": "phone",
              "props": {"P14440": "https://www.primevideo.com/detail/{}"},
              "rules": [{"title": r"to nie powinno się zdarzyć|page not found|this shouldn't happen", "state": "not_here"},
                        {"title": r"^Prime Video: ", "text": r"okres próbny|free trial|subskrybuj|subscribe|wypożycz|"
                                                            r"\bkup\b|\brent\b|\bbuy\b|dołączon|included with prime",
                         "state": "here"},
                        {"text": r"niedostępn|currently unavailable|not available in your location", "state": "not_here"}]},
    "apple": {"name": "Apple TV", "kind": "sub", "check": "agent",
              "props": {"P9586": "https://tv.apple.com/{cc}movie/{}", "P9751": "https://tv.apple.com/{cc}show/{}"},
              # the country's store (/pl/): 404 = not in it; "Watch X - Apple TV" = on Apple TV+; a store page without
              # an offer on the web (rent or buy in the app) stays unknown
              "rules": [{"status": 404, "url": r"^https://tv\.apple\.com/[a-z]{2}/", "state": "not_here"},
                        {"status": 200, "url": r"^https://tv\.apple\.com/[a-z]{2}/", "title": r"^\W*Watch ",
                         "state": "here"}]},
    "crunchyroll": {"name": "Crunchyroll", "kind": "sub", "check": "phone",
                    "props": {"P11330": "https://www.crunchyroll.com/series/{}"},
                    # behind Cloudflare; the series page's title after it loads (not confirmed on a phone yet)
                    "rules": [{"title": r"^(watch|oglądaj|obejrzyj) .+ [-|] crunchyroll", "state": "here"},
                              {"text": r"not available in your region|niedostępn", "state": "not_here"}]},
    "paramount": {"name": "Paramount+", "kind": "sub", "check": None,
                  "props": {"P13147": "https://www.paramountplus.com/shows/video/{}/"}},
}
PROP_SERVICE = {p: (k, url) for k, s in SERVICES.items() for p, url in s["props"].items()}
# Filmweb's provider ids of services that also have a key above, and of the common Polish ones (the app's colours)
FILMWEB_KEYS = {2: "netflix", 1: "hbomax", 42: "disney", 8: "prime", 10: "apple", 44: "skyshowtime", 6: "player",
                20: "canalplus", 34: "polsatboxgo", 65: "cda", 7: "tvpvod", 89: "mubi", 9: "itunes",
                66: "prime_store", 47: "rakuten", 11: "chili"}
# The services Filmweb follows: its silence about one of them means "not there". Others (e.g. Crunchyroll: Filmweb has
# only "Crunchyroll (Prime Video)", a channel inside Prime Video, kept under its own key) are still checked on their
# own pages when Filmweb knows the title.
FILMWEB_TRACKED = set(FILMWEB_KEYS.values())
# hosts "Open on computer" may open besides the links the agent itself handed out: the services' sites only
OPEN_HOSTS = re.compile(r"^https://([a-z0-9-]+\.)*(netflix\.com|disneyplus\.com|hbomax\.com|max\.com|primevideo\.com|"
                        r"amazon\.[a-z.]+|apple\.com|crunchyroll\.com|paramountplus\.com|skyshowtime\.com|"
                        r"player\.pl|canalplus\.com|polsatboxgo\.pl|cda\.pl|youtube\.com|tv\.google\.com|"
                        r"play\.google\.com|chili\.com|rakuten\.tv|mubi\.com|vod\.tvp\.pl)(/|$)")
# moviepilot's offer names (lower case) → our keys; the rest get "mp-<name>"
MOVIEPILOT_KEYS = {"netflix": "netflix", "amazon prime video": "prime", "prime video": "prime", "amazon prime": "prime",
                   "amazon video": "prime_store", "disney+": "disney", "disney plus": "disney", "apple tv+": "apple", "wow": "wow",
                   "rtl+": "rtlplus", "joyn": "joyn", "joyn plus+": "joyn", "magenta tv": "magentatv",
                   "google play": "googleplay", "youtube": "youtube", "maxdome store": "maxdome",
                   "sky store": "skystore", "chili": "chili", "rakuten tv": "rakuten", "paramount+": "paramount",
                   "paramount plus": "paramount", "mubi": "mubi", "crunchyroll": "crunchyroll", "hbo max": "hbomax"}
# the AlloCiné family's provider slugs → our keys ("amazon" is Prime Video for a subscription, the store otherwise);
# the rest get "ac-<slug>"
ALLOCINE_KEYS = {"netflix": "netflix", "hbo-max": "hbomax", "hbo-max-pvc": "hbomax", "max": "hbomax",
                 "mycanal": "canalplus", "canal-plus": "canalplus", "disney-plus": "disney", "disney": "disney",
                 "apple-tv-plus": "apple", "apple-tv": "apple", "itunes": "itunes", "paramount-plus": "paramount",
                 "crunchyroll": "crunchyroll", "mubi": "mubi", "rakuten-tv": "rakuten", "skyshowtime": "skyshowtime",
                 "google-play": "googleplay", "youtube": "youtube", "movistar": "movistar", "filmin": "filmin",
                 "globoplay": "globoplay", "clarotv": "clarotv"}
# Filmweb.no's provider names (the logo's alt) → our key and kind; it doesn't say subscription or rent, so the kind
# comes from the service. Prime Video is mostly a store there (its subscription is left to the page check); the rest
# get "no-<name>" as a subscription unless the name looks like a store.
FILMWEBNO_KEYS = {"netflix": ("netflix", "sub"), "prime video": ("prime_store", "rent"), "disney+": ("disney", "sub"),
                  "max": ("hbomax", "sub"), "hbo max": ("hbomax", "sub"), "skyshowtime": ("skyshowtime", "sub"),
                  "viaplay": ("viaplay", "sub"), "tv 2 play": ("tv2play", "sub"), "telia play": ("teliaplay", "sub"),
                  "altibox": ("altibox", "sub"), "nrk tv": ("nrktv", "free"), "filmoteket": ("filmoteket", "free"),
                  "mubi": ("mubi", "sub"), "crunchyroll": ("crunchyroll", "sub"), "paramount+": ("paramount", "sub"),
                  "apple tv+": ("apple", "sub"), "apple tv": ("itunes", "rent"), "youtube": ("youtube", "rent"),
                  "google play": ("googleplay", "rent"), "rakutentv": ("rakuten", "rent"),
                  "rakuten tv": ("rakuten", "rent"), "sf anytime": ("sfanytime", "rent"),
                  "blockbuster": ("blockbuster", "rent"), "vega hjemmekino": ("vega", "rent"),
                  "viaplay store": ("viaplaystore", "rent")}
# eiga.com's row ids (vod-detail-<slug>) → our keys; the rest get "jp-<slug>". "amazon": Prime Video or its store
EIGA_KEYS = {"netflix": "netflix", "disney": "disney", "disneyplus": "disney", "apple": "itunes",
             "appletvplus": "apple", "crunchyroll": "crunchyroll", "unext": "unext", "hulu": "hulu", "fod": "fod",
             "dmmtv": "dmmtv", "abema": "abema", "lemino": "lemino", "telasa": "telasa", "wowow": "wowow"}
# Reelgood's source names → our keys; the rest get "rg-<name>". access_type: 0 free, 1 free with a TV provider's
# login (left out), 2 subscription, 3 rent or buy. Kinds by access type, the key by name: a store and a subscription
# of one brand have different names (amazon_buy, amazon_prime).
REELGOOD_KEYS = {"netflix": "netflix", "amazon_prime": "prime", "amazon_buy": "prime_store", "hbo_max": "hbomax",
                 "max": "hbomax", "disney_plus": "disney", "apple_tv_plus": "apple", "apple_tv": "itunes",
                 "paramount_plus": "paramount", "paramount_plus_premium": "paramount", "crunchyroll": "crunchyroll",
                 "mubi": "mubi", "google_play": "googleplay", "youtube_purchase": "youtube", "youtube": "youtube",
                 "vudu": "fandango", "vudu_free": "fandango_free", "hulu_plus": "hulu", "hulu": "hulu",
                 "peacock": "peacock", "peacock_premium": "peacock", "tubi_tv": "tubi", "plutotv": "plutotv",
                 "roku_channel": "rokuchannel", "kanopy": "kanopy", "hoopla": "hoopla", "starz": "starz",
                 "amc_plus": "amcplus", "now_tv": "nowtv", "bbc_iplayer": "iplayer", "itvx": "itvx",
                 "channel4": "channel4", "britbox": "britbox", "sky_store": "skystore", "bfi_player": "bfiplayer",
                 "crave": "crave", "stan": "stan", "fubo_tv": "fubo", "bfi_player_free": "bfiplayer_free", "binge": "binge", "rakuten_tv": "rakuten", "chili": "chili"}
REELGOOD_KINDS = {0: "free", 2: "sub", 3: "rent"}
EIGA_KINDS = {"subscription": "sub", "free": "free", "rental": "rent", "sell": "rent"}

# names of services that have no row in SERVICES, for sources that give only a slug
EXTRA_NAMES = {"canalplus": "Canal+", "clarotv": "Claro TV+", "globoplay": "Globoplay", "movistar": "Movistar Plus+",
               "filmin": "Filmin", "googleplay": "Google Play", "youtube": "YouTube", "itunes": "Apple TV (store)",
               "prime_store": "Prime Video (store)", "mubi": "MUBI", "rakuten": "Rakuten TV", "skyshowtime": "SkyShowtime",
               "ac-looke": "Looke", "ac-telecine": "Telecine", "ac-francetv": "france.tv", "ac-tf1-plus": "TF1+",
               "ac-m6-plus": "M6+", "ac-arte": "Arte", "ac-atresplayer": "Atresplayer", "ac-rtve-play": "RTVE Play",
               "apple": "Apple TV", "fandango": "Fandango at Home", "fandango_free": "Fandango at Home (free)",
               "hulu": "Hulu", "peacock": "Peacock", "tubi": "Tubi", "plutotv": "Pluto TV", "rokuchannel": "The Roku Channel",
               "kanopy": "Kanopy", "hoopla": "hoopla", "starz": "Starz", "amcplus": "AMC+", "nowtv": "NOW",
               "iplayer": "BBC iPlayer", "itvx": "ITVX", "channel4": "Channel 4", "britbox": "BritBox",
               "skystore": "Sky Store", "bfiplayer": "BFI Player", "bfiplayer_free": "BFI Player (free)", "fubo": "Fubo", "crave": "Crave", "stan": "Stan", "binge": "Binge",
               "chili": "CHILI", "paramount": "Paramount+"}
AFFILIATE = re.compile(r"^(tag|at|ct|affiliate|partner_id|utm_[a-z]+|subId\d|adid|cid|rid|from|uo|PAffiliateID|"
                       r"itsct|itscg|irmp|irad)$")
IMDB = re.compile(r"tt\d{5,10}")
STATE_ORDER = {"here": 0, "phone": 1, "unknown": 2, "not_here": 3}
KIND_ORDER = {"sub": 0, "free": 1, "rent": 2}


def _system_zone():
    """The IANA time zone of the system ("Europe/Warsaw"), or None (Windows, or no zone set)."""
    try:
        return open("/etc/timezone").read().strip() or None
    except OSError:
        pass
    try:
        p = os.path.realpath("/etc/localtime")
        return p.split("/zoneinfo/", 1)[1] if "/zoneinfo/" in p else None
    except OSError:
        return None


def guess_country(zone=None, zonetab="/usr/share/zoneinfo/zone.tab"):
    """The household's country, or None. The time zone first (Europe/Warsaw → PL): many people run their system in
    English, so the language says little about where they are. Then the region parts of the locale (money, address),
    then the language's (pl_PL.UTF-8 → PL)."""
    zone = zone or os.environ.get("TZ", "").lstrip(":") or _system_zone()
    if zone:
        try:
            with open(zonetab, encoding="utf-8") as f:
                for line in f:
                    cols = line.split("\t")
                    if len(cols) >= 3 and not line.startswith("#") and cols[2].strip() == zone:
                        return cols[0]
        except OSError:
            pass
    for v in (os.environ.get("LC_MONETARY"), os.environ.get("LC_ADDRESS"), os.environ.get("LC_ALL"),
              os.environ.get("LC_MESSAGES"), os.environ.get("LANG"), (locale.getlocale() or (None,))[0]):
        m = re.match(r"[a-z]{2,3}_([A-Z]{2})\b", v or "")
        if m:
            return m.group(1)
    return None


# ---- rules

def match_rules(rules, page):
    """(state, extra) of the first rule that matches `page` ({status, url, title, text}); ("unknown", {}) if none."""
    for r in rules:
        ok = True
        for f in ("status", "url", "title", "text"):
            if f not in r:
                continue
            if f == "status":
                ok = page.get("status") in (r[f] if isinstance(r[f], list) else [r[f]])
            else:
                ok = re.search(r[f], page.get(f) or "", re.I) is not None
            if not ok:
                break
        if ok:
            extra = {"ads": True} if r.get("ads") and re.search(r["ads"], page.get("text") or "", re.I) else {}
            return r["state"], extra
    return "unknown", {}


def page_title(body):
    m = re.search(r"<title[^>]*>(.*?)</title>", body or "", re.S | re.I)
    return html.unescape(m.group(1)).replace("‎", "").strip() if m else ""


def check_page(key, link, fetch):
    """The agent's check of one service's title page with its rules: (state, extra)."""
    status, url, body = fetch(link)
    if not status:
        return "unknown", {}
    page = {"status": status, "url": url, "title": page_title(body), "text": body}
    state, extra = match_rules(CHALLENGE_RULES + SERVICES[key]["rules"], page)
    return ("unknown", {}) if state == "challenge" else (state, extra)


# ---- network

EGRESS_URL = "https://www.cloudflare.com/cdn-cgi/trace"
EGRESS_TTL = 900


def egress_country(fetch):
    """The country this machine reaches the internet from ("loc=" of Cloudflare's trace page), None if unknown. A
    service's own page answers for that country, which a VPN changes; the listing sources take the country in the
    request and don't care."""
    status, _u, body = fetch(EGRESS_URL)
    m = re.search(r"^loc=([A-Z]{2})$", body or "", re.M) if status == 200 else None
    return m.group(1) if m and m.group(1) not in ("XX", "T1") else None


def _fetch(url, timeout=15):
    """(status, final url, text) of a public page; network errors → (0, url, ""). Asked gzipped: Netflix's plain
    (chunked) answer of ~2.4 MB broke off midway for urllib (IncompleteRead), the gzipped one (~150 KB) didn't."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=dict(BROWSER_UA, **{"Accept-Encoding": "gzip"})),
                                    timeout=timeout) as r:
            body = r.read(4 << 20)
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.GzipFile(fileobj=io.BytesIO(body)).read(16 << 20)
            return r.status, r.geturl(), body.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.geturl() or url, ""
    except (OSError, ValueError, EOFError, http.client.HTTPException):
        return 0, url, ""


def _sparql(query, timeout=30):
    u = SPARQL + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    with urllib.request.urlopen(urllib.request.Request(u, headers=mp_ident.UA), timeout=timeout) as r:
        return json.load(r)["results"]["bindings"]


def candidates_query(imdbs):
    values = " ".join(f'"{i}"' for i in imdbs)
    props = " ".join(f"wdt:{p}" for p in list(PROP_SERVICE) + [P_FILMWEB]
                     + [p for ids in SOURCE_IDS.values() for p in ids])
    return ("SELECT ?imdb ?p ?v WHERE { VALUES ?imdb { " + values + " } ?i wdt:P345 ?imdb. VALUES ?p { " + props
            + " } ?i ?p ?v }")


def names_query(imdbs):
    """Original title, English label and year (release, or a series' start) of titles without a Filmweb id (for
    Filmweb's search)."""
    values = " ".join(f'"{i}"' for i in imdbs)
    return ("SELECT ?imdb ?t ?l ?d WHERE { VALUES ?imdb { " + values + " } ?i wdt:P345 ?imdb. "
            "OPTIONAL { ?i wdt:P1476 ?t } OPTIONAL { ?i rdfs:label ?l FILTER(lang(?l) = \"en\") } "
            "OPTIONAL { ?i wdt:P577|wdt:P580 ?d } }")


def parse_candidates(rows, imdbs):
    """SPARQL rows → {imdb: {"cand": {service: link}, "fw": filmweb id or None, "sid": {id family: [kind, id]}}} (the
    first property listed for a service wins: newer ids first). Links may hold "{cc}" (see `localize`)."""
    found = {i: {} for i in imdbs}
    fw = {i: None for i in imdbs}
    sid = {i: {} for i in imdbs}
    prop_ids = {p: (fam, kind) for fam, ids in SOURCE_IDS.items() for p, kind in ids.items()}
    for b in rows:
        imdb = (b.get("imdb") or {}).get("value")
        p = ((b.get("p") or {}).get("value") or "").rsplit("/", 1)[-1]
        v = (b.get("v") or {}).get("value")
        if imdb not in found or not v:
            continue
        if p == P_FILMWEB:
            if v.isdigit():
                fw[imdb] = int(v)
            continue
        if p in prop_ids:
            fam, kind = prop_ids[p]
            # a film id wins over a series one (an item with both is a film)
            if re.fullmatch(r"[a-z0-9-]{1,120}", v) and (fam not in sid[imdb] or kind == "film"):
                sid[imdb][fam] = [kind, v]
            continue
        if p not in PROP_SERVICE:
            continue
        key, url = PROP_SERVICE[p]
        order = list(SERVICES[key]["props"])
        old = found[imdb].get(key)
        if old is None or order.index(p) < order.index(old[0]):
            found[imdb][key] = (p, url.replace("{}", urllib.parse.quote(v, safe="/-_.:")))
    return {i: {"cand": {k: link for k, (_, link) in d.items()}, "fw": fw[i], "sid": sid[i]}
            for i, d in found.items()}


def parse_names(rows):
    """names_query rows → {imdb: {"titles": [...], "year": int or None}}."""
    out = {}
    for b in rows:
        imdb = (b.get("imdb") or {}).get("value")
        if not imdb:
            continue
        e = out.setdefault(imdb, {"titles": [], "year": None})
        if (b.get("l") or {}).get("value"):
            e["en"] = b["l"]["value"]
        for f in ("t", "l"):
            t = (b.get(f) or {}).get("value")
            if t and t not in e["titles"]:
                e["titles"].append(t)
        m = re.match(r"(\d{4})", (b.get("d") or {}).get("value") or "")
        if m:
            y = int(m.group(1))
            e["year"] = y if e["year"] is None else min(e["year"], y)
    return out


def localize(link, country):
    """"{cc}" in a link → the country's store ("pl/"), or nothing without a country."""
    return link.replace("{cc}", f"{country.lower()}/" if country else "")


def _norm(t):
    return re.sub(r"[^0-9a-ząćęłńóśźżäöüéèà]+", "", (t or "").lower())


def parse_filmweb_offers(rows, providers, now_iso):
    """Filmweb's /vod/film/<id>/providers/list → our offers (state here), one per service, cheapest prices."""
    out = {}
    y = now_iso[:4]
    soon = (str(int(y) + 1) + now_iso[4:]) if y.isdigit() else ""
    for o in rows if isinstance(rows, list) else []:
        if not isinstance(o, dict) or o.get("status") not in (0, None):
            continue
        if (o.get("start") or "") > now_iso or (o.get("end") and o["end"] < now_iso):
            continue
        pid = o.get("vodProvider")
        p = providers.get(pid) or {}
        link = o.get("link") or p.get("link") or ""
        if not link.startswith("https://"):
            continue
        key = FILMWEB_KEYS.get(pid, f"fw{pid}")
        pays = [x for x in o.get("payments") or [] if isinstance(x, dict)]
        rents = [x["price"] / 100 for x in pays if x.get("rent") and isinstance(x.get("price"), (int, float))]
        buys = [x["price"] / 100 for x in pays if x.get("buy") and isinstance(x.get("price"), (int, float))]
        kind = ("free" if any(x.get("free") for x in pays) else
                "sub" if not pays or any(x.get("subscription") for x in pays) else "rent")
        offer = out.get(key) or {"service": key, "name": p.get("displayName") or SERVICES.get(key, {}).get("name")
                                 or f"VOD {pid}", "kind": kind, "state": "here", "link": link, "source": "filmweb"}
        if KIND_ORDER[kind] < KIND_ORDER[offer["kind"]]:
            offer.update(kind=kind, link=link)
        for f, vals in (("rent_from", rents), ("buy_from", buys)):
            if vals:
                offer[f] = min([offer[f]] + vals) if f in offer else min(vals)
                offer["currency"] = "PLN"
        # an end over a year away is a placeholder (2049-12-31 seen), not a real "leaving on"
        if o.get("end") and o["end"] < soon:
            offer["until"] = min(offer.get("until") or "9999", o["end"][:10])
        out[key] = offer
    return list(out.values())


def _clean_link(url):
    """An offer's link without affiliate tags, https; None if it isn't a web address."""
    if not isinstance(url, str) or not re.match(r"^https?://", url):
        return None
    u = urllib.parse.urlsplit(url.replace("?", "&").replace("&", "?", 1) if url.count("?") > 1 else url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if not AFFILIATE.match(k)]
    path = re.sub(r"/ref=moviepilot\b.*$", "", u.path)
    return urllib.parse.urlunsplit(("https", u.netloc, path, urllib.parse.urlencode(q), ""))


def _offer_lists(o):
    """Every "offers" list of dicts inside a parsed JSON tree."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "offers" and isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                yield v
            else:
                yield from _offer_lists(v)
    elif isinstance(o, list):
        for v in o:
            yield from _offer_lists(v)


def parse_allocine_offers(page, url, cand):
    """An AlloCiné-family title page (HTML) → our offers (state here): the provider buttons'
    `data-affiliation-type=svod|vod&data-provider=<slug>` (svod = subscription, vod = rent or buy). Their links are
    hidden behind an affiliate redirect, so the link is the service's own title page from Wikidata when there is one,
    else this title page. Names from the provider tiles. None if the page isn't a title page."""
    if not page or "<title" not in page:
        return None
    names = {}
    for m in re.finditer(r'svod_providers/square-([a-z0-9-]+)\.svg"[^>]*>\s*<div class="provider-tile-text">\s*'
                         r'<div class="provider-tile-primary">([^<]{1,60})<', page):
        names.setdefault(m.group(1), html.unescape(m.group(2)).strip())
    out = {}
    for m in re.finditer(r'data-affiliation-type=(svod|vod)&(?:amp;)?data-provider=([a-z0-9-]{1,40})', page):
        typ, slug = m.groups()
        slug = re.sub(r"-pvc$", "", slug)     # "-pvc": the service as a channel in Prime Video
        kind = "sub" if typ == "svod" else "rent"
        key = ALLOCINE_KEYS.get(slug) or "ac-" + slug
        if slug == "amazon":
            key = "prime" if kind == "sub" else "prime_store"
        if key in out and KIND_ORDER[out[key]["kind"]] <= KIND_ORDER[kind]:
            continue
        svc = SERVICES.get(key) or {}
        name = (svc.get("name") or EXTRA_NAMES.get(key) or names.get(slug) or names.get(slug + "-pvc")
                or slug.replace("-", " ").title())
        out[key] = {"service": key, "name": name, "kind": kind, "state": "here",
                    "link": (cand.get(key) if key in cand and "{cc}" not in cand[key] else None) or url,
                    "source": "allocine"}
    return list(out.values())


def parse_moviepilot_offers(page, url=None, cand=None):
    """moviepilot.de's title page (HTML) → our offers (state here): the offers list in the page's Next.js data. A
    series' prices are per season (`data`): the lowest is kept. None if the page has no such data."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page or "", re.S)
    if not m:
        return None
    try:
        tree = json.loads(m.group(1))
    except ValueError:
        return None
    lists = list(_offer_lists(tree))
    if not lists:
        return [] if '"listOfLists"' in m.group(1) else None
    out = {}
    for o in lists[0]:
        name = str(o.get("name") or "").strip()
        parts = [o] + [x for x in (o.get("data") or {}).values() if isinstance(x, dict)]
        link = next((c for c in (_clean_link(x.get("url")) for x in parts) if c), None)
        if not name or not link:
            continue
        flat = any(x.get("offersFlat") for x in parts)
        low = name.lower()
        key = MOVIEPILOT_KEYS.get(low) or ("apple" if low == "apple tv" and flat else "itunes" if low == "apple tv"
                                           else "mp-" + re.sub(r"[^a-z0-9]+", "-", low).strip("-"))
        offer = {"service": key, "name": name, "kind": "sub" if flat else "rent", "state": "here", "link": link,
                 "source": "moviepilot"}
        for f, keys in (("rent_from", ("priceRent", "seasonPriceRent")), ("buy_from", ("priceBuy", "seasonPriceBuy"))):
            # under 0.50 is a placeholder (0.01 seen for a whole series), not a price
            vals = [x[k] for x in parts for k in keys if isinstance(x.get(k), (int, float)) and x[k] >= 0.5]
            if vals:
                offer[f] = min(vals)
                offer["currency"] = "EUR"
        if key in out and KIND_ORDER[out[key]["kind"]] <= KIND_ORDER[offer["kind"]]:
            continue
        out[key] = offer
    return list(out.values())


def parse_filmwebno_offers(page, url=None, cand=None):
    """Filmweb.no's streaming guide page (HTML) → our offers (state here): the provider links (`…_StreamingProvider`
    with the service's logo; "Store" in the logo's file name = the store). No kinds or prices on the page: the kind
    comes from FILMWEBNO_KEYS. None if the page isn't a guide page."""
    if not page or "StreamingProviderList" not in page:
        return [] if page and "Streamingguide" in page[:20000] else None
    out = {}
    for m in re.finditer(r'<a class="[^"]*_StreamingProvider"[^>]*href="([^"]+)"[^>]*>\s*<img[^>]*src="([^"]*)"'
                         r'[^>]*alt="([^"]*)"', page):
        link = _clean_link(html.unescape(m.group(1)))
        name = html.unescape(m.group(3)).strip()
        if not link or not name:
            continue
        low = name.lower()
        key, kind = FILMWEBNO_KEYS.get(low) or ("no-" + re.sub(r"[^a-z0-9]+", "-", low).strip("-"),
                                                "rent" if re.search(r"store|kino|anytime", low) else "sub")
        if key == "itunes" and "store" not in m.group(2).lower():
            key, kind = "apple", "sub"
        svc = SERVICES.get(key) or {}
        out.setdefault(key, {"service": key, "name": svc.get("name") or EXTRA_NAMES.get(key) or
                             {"RakutenTv": "Rakuten TV"}.get(name, name),
                             "kind": kind, "state": "here", "link": link, "source": "filmwebno"})
    return list(out.values())


def _yen(text):
    m = re.search(r"([0-9][0-9,]*)円", text or "")
    return int(m.group(1).replace(",", "")) if m else None


def parse_eiga_offers(page, url=None, cand=None):
    """eiga.com's /movie/<id>/vods/ page (HTML) → our offers (state here): one row per service
    (`<li id="vod-detail-<slug>">`) with badges (subscription, free, rental, sell) and a price; a subscription's price
    is the plan's, not the title's, so only rental and sell prices are kept (JPY). The link: the row's button, with an
    affiliate redirect's `u=` target taken out. None if the page has no service list."""
    if not page or 'id="vod-list"' not in page:
        return None
    k = page.find('id="vod-list"')
    e = page.find('id="vod-introduce"', k)
    out = {}
    for li in re.split(r'<li id="vod-detail-', page[k:e if e > 0 else None])[1:]:
        slug = li.split('"', 1)[0]
        badges = [EIGA_KINDS[b] for b in re.findall(r'stream-badge--([a-z]+)"', li) if b in EIGA_KINDS]
        name = re.search(r'vod-service-row__name">([^<]{1,60})<', li)
        href = re.search(r'vod-service-row__cta[^>]*href="([^"]+)"', li)
        if not badges or not name:
            continue
        kind = min(badges, key=KIND_ORDER.get)
        link = html.unescape(href.group(1)) if href else url
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
        if "sjv.io" in link and q.get("u"):
            link = q["u"][0]
        link = _clean_link(re.sub(r"/c_txt=[^/?]*", "", link)) or url
        key = ("prime" if kind == "sub" else "prime_store") if slug == "amazon" else EIGA_KEYS.get(slug, "jp-" + slug)
        if key == "itunes" and kind == "sub":
            key = "apple"
        svc = SERVICES.get(key) or {}
        offer = {"service": key, "name": svc.get("name") or EXTRA_NAMES.get(key) or html.unescape(name.group(1)).strip(),
                 "kind": kind,
                 "state": "here", "link": link, "source": "eiga"}
        price = _yen(re.search(r'vod-service-row__price">([^<]*)<', li).group(1)
                     if 'vod-service-row__price">' in li else "")
        if kind == "rent" and price:
            offer["rent_from" if "rent" in [EIGA_KINDS.get(b) for b in re.findall(r'stream-badge--(rental)"', li)]
                  else "buy_from"] = price
            offer["currency"] = "JPY"
        out.setdefault(key, offer)
    return list(out.values())


def parse_reelgood_offers(page, url=None, cand=None, currency=None):
    """Reelgood's /content/movie|show/<slug> (JSON) → our offers (state here): `availability` for a film, the
    episodes' availability for a show (the first episode's link; prices per episode aren't shown). Prices: the lowest of
    SD and HD rent and buy. None if it isn't such an answer."""
    try:
        d = json.loads(page or "")
    except ValueError:
        return None
    if not isinstance(d, dict) or "slug" not in d:
        return None
    film = "availability" in d
    rows = d.get("availability") or []
    if not film:
        eps = d.get("episodes") or {}
        eps = eps.values() if isinstance(eps, dict) else eps
        for ep in sorted((e for e in eps if isinstance(e, dict)), key=lambda e: e.get("sequence_number") or 0):
            rows += [dict(a, _ep=True) for a in ep.get("availability") or [] if isinstance(a, dict)]
    out = {}
    for a in rows:
        kind = REELGOOD_KINDS.get(a.get("access_type"))
        name = str(a.get("source_name") or "")
        sd = a.get("source_data") or {}
        link = _clean_link(sd.get("web_link") or (sd.get("links") or {}).get("web"))
        if not kind or not name or not link:
            continue
        key = REELGOOD_KEYS.get(name) or "rg-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if key == "itunes" and kind != "rent":
            key = "apple"
        old = out.get(key)
        if old and KIND_ORDER[old["kind"]] <= KIND_ORDER[kind]:
            continue
        svc = SERVICES.get(key) or {}
        offer = {"service": key, "name": svc.get("name") or EXTRA_NAMES.get(key) or name.replace("_", " ").title(),
                 "kind": kind, "state": "here", "link": link, "source": "reelgood"}
        if kind == "rent" and film:
            for f, keys in (("rent_from", ("rental_cost_sd", "rental_cost_hd")),
                            ("buy_from", ("purchase_cost_sd", "purchase_cost_hd"))):
                vals = [a[k] for k in keys if isinstance(a.get(k), (int, float)) and a[k] >= 0.5]
                if vals:
                    offer[f] = min(vals)
            if currency and ("rent_from" in offer or "buy_from" in offer):
                offer["currency"] = currency
        out[key] = offer
    return list(out.values())


def reelgood_match(hits, titles, year):
    """Reelgood's search items → [kind, slug] of the hit with the same title and a year within ±1, or None."""
    want = {_norm(t) for t in titles if t}
    for h in hits or []:
        if not isinstance(h, dict) or h.get("content_type") not in ("m", "s") or not h.get("slug"):
            continue
        m = re.match(r"(\d{4})", h.get("released_on") or "")
        if _norm(h.get("title")) in want and m and abs(int(m.group(1)) - year) <= 1:
            return ["film" if h["content_type"] == "m" else "series", h["slug"]]
    return None


PARSERS = {"moviepilot": parse_moviepilot_offers, "allocine": parse_allocine_offers,
           "filmwebno": parse_filmwebno_offers, "eiga": parse_eiga_offers,
           "reelgood": parse_reelgood_offers}     # _source_check adds the currency


class Where:
    def __init__(self, path, cfg, ident, log, fetch=None, sparql=None, egress=None):
        self.path, self.cfg, self.ident, self.log = path, cfg, ident, log
        self.fetch, self.sparql = fetch or _fetch, sparql or _sparql
        self.egress_fn = egress or (lambda: egress_country(_fetch))
        self.egress_at, self.egress_cc = 0, None
        self.lock = threading.Lock()
        self.svc_locks = {k: threading.Lock() for k in list(SERVICES) + list(SOURCES)}
        self.last = {}
        self.filling = set()
        self.providers = {}         # Filmweb's services by id, with the time they were fetched
        self.providers_at = 0
        try:
            with open(path) as f:
                self.db = json.load(f)
        except (OSError, ValueError):
            self.db = {}

    # ---- storage
    def _save(self):
        with self.lock:
            if len(self.db) > KEEP:
                for k in sorted(self.db, key=lambda k: self.db[k].get("at", 0))[:len(self.db) - KEEP]:
                    del self.db[k]
            data = json.dumps(self.db)
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w") as f:
                f.write(data)
            os.replace(tmp, self.path)
        except OSError as e:
            self.log("where: can't save:", e)

    def online(self):
        return bool(self.ident.online) and self.cfg.get("where", True) is not False

    def country(self):
        c = self.cfg.get("where_country")
        return c.upper() if isinstance(c, str) and re.fullmatch(r"[A-Za-z]{2}", c) else guess_country()

    def _enabled(self, key):
        return (self.cfg.get("where_check") or {}).get(key, True) is not False

    def _filmweb(self):
        return self._source_on("filmweb")

    def _joined(self):
        """The joined sources on for this country."""
        return [k for k, src in SOURCES.items() if not src["complete"] and self._source_on(k)]

    def egress(self):
        """The country the agent reaches the internet from (cached a quarter of an hour), None if unknown."""
        if time.time() - self.egress_at > EGRESS_TTL:
            try:
                cc = self.egress_fn()
            except Exception:  # noqa: BLE001 (unknown: the checks run as before)
                cc = None
            if cc != self.egress_cc and cc and cc != self.country():
                self.log(f"where: this machine reaches the internet from {cc}, not {self.country()} (a VPN?): "
                         "the services' own pages aren't checked")
            self.egress_cc, self.egress_at = cc, time.time()
        return self.egress_cc

    def _away(self):
        """The other country the agent's traffic leaves from (a VPN, a proxy), None when it is home or unknown."""
        cc = self.egress()
        return cc if cc and cc != self.country() else None

    def _searching(self):
        """A source on for this country that finds titles by its own search (Reelgood)."""
        return any(src.get("search") and self._source_on(k) for k, src in SOURCES.items())

    def _search_due(self, key, e2):
        return (SOURCES[key].get("search") and (e2.get("names") or {}).get("year") is not None
                and not (e2.get("found") or {}).get(key)
                and time.time() - (e2.get("found_at") or {}).get(key, 0) > CAND_TTL)

    def _source_on(self, key):
        return self.country() in SOURCES[key]["countries"] and self._enabled(key)

    @staticmethod
    def _check_of(key):
        s = SERVICES[key]
        return s["check"] if s.get("rules") else None

    def settings(self):
        """For the app's "Services and keys": the switch, the sources and each service's check and where it runs."""
        rows = [{"service": k, "name": src["name"], "host": src["host"], "check": "agent", "source": True,
                 "complete": src["complete"], "on": self._enabled(k)}
                for k, src in SOURCES.items() if self.country() in src["countries"]]
        rows += [{"service": k, "name": s["name"], "check": self._check_of(k), "on": self._enabled(k)}
                 for k, s in SERVICES.items()]
        return {"enabled": self.cfg.get("where", True) is not False, "online": bool(self.ident.online),
                "country": self.country(), "egress": self.egress(), "services": rows}

    def set_settings(self, d, save):
        """{"enabled"?: bool, "checks"?: {service or source: bool}, "country"?: "PL"|""} → settings()."""
        if "enabled" in d:
            self.cfg["where"] = bool(d["enabled"])
        if "country" in d:
            c = d["country"]
            if c in ("", None):
                self.cfg.pop("where_country", None)
            elif isinstance(c, str) and re.fullmatch(r"[A-Za-z]{2}", c):
                self.cfg["where_country"] = c.upper()
            else:
                raise ValueError("bad country")
        checks = d.get("checks") or {}
        if not isinstance(checks, dict) or any(k not in SERVICES and k not in SOURCES for k in checks):
            raise ValueError("unknown service")
        if checks:
            cur = dict(self.cfg.get("where_check") or {})
            for k, v in checks.items():
                if v:
                    cur.pop(k, None)
                else:
                    cur[k] = False
            self.cfg["where_check"] = cur
        save(self.cfg)
        return self.settings()

    # ---- polite requests: one at a time per site, GAP apart
    def _polite(self, site, fn, *a):
        with self.svc_locks[site]:
            wait = self.last.get(site, 0) + GAP - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                return fn(*a)
            finally:
                self.last[site] = time.time()

    # ---- step 1: Wikidata
    def _candidates(self, imdbs):
        now = time.time()
        with self.lock:
            # "cv": candidates fetched with the Filmweb id (1.27); older entries are fetched again
            # a search source switched on (another country): names for titles that have none yet
            searching = self._searching()
            need = [i for i in imdbs if now - (self.db.get(i) or {}).get("cand_at", 0) > CAND_TTL
                    or (self.db.get(i) or {}).get("cv") != CAND_VERSION
                    or (searching and "names" not in (self.db.get(i) or {}) and not (self.db.get(i) or {}).get("found"))]
        for n in range(0, len(need), BATCH):
            part = need[n:n + BATCH]
            want = []
            try:
                got = parse_candidates(self.sparql(candidates_query(part)), part)
                names = {}
                nofw = [i for i in part if got[i]["fw"] is None]
                want = (nofw if self.country() in FILMWEB_COUNTRIES else part if self._searching() else [])
                if want:
                    names = parse_names(self.sparql(names_query(want)))
            except Exception as e:  # noqa: BLE001 (network: try again in an hour)
                self.log("where: Wikidata failed:", e)
                with self.lock:
                    for i in part:
                        e2 = self.db.setdefault(i, {})
                        if "cand" not in e2:
                            e2["cand_at"] = now - CAND_TTL + 3600
                continue
            with self.lock:
                for i in part:
                    e2 = self.db.setdefault(i, {})
                    if (e2.get("cv") or 0) < 4:
                        # an older version's Filmweb match may be wrong (before 4: matched without a year or without
                        # the search's matched title): look again
                        for k in ("fw", "fwres", "fw_search_at", "names"):
                            e2.pop(k, None)
                    if (e2.get("cv") or 0) < 8:
                        e2.pop("fwres", None)
                    e2.pop("mp", None)
                    e2.pop("mpres", None)
                    e2["sid"] = got[i]["sid"]
                    e2["cand"], e2["cand_at"], e2["at"], e2["cv"] = got[i]["cand"], now, now, CAND_VERSION
                    if got[i]["fw"] is not None:
                        e2["fw"] = got[i]["fw"]
                    if i in want:
                        e2["names"] = names.get(i) or {}     # {}: asked, Wikidata has none
        if need:
            self._save()

    # ---- step 2a: Filmweb
    def _fw_json(self, path):
        status, _u, body = self.fetch(FILMWEB + path)
        if status != 200:
            raise OSError(f"Filmweb {status}")
        return json.loads(body)

    def _providers(self):
        if self.providers and time.time() - self.providers_at < PROVIDERS_TTL:
            return self.providers
        rows = self._polite("filmweb", self._fw_json, "/vod/providers/list?countryCode=" + self.country())
        self.providers = {p["id"]: p for p in rows if isinstance(p, dict) and "id" in p}
        self.providers_at = time.time()
        return self.providers

    def _fw_search(self, names):
        """Filmweb's id for a title without one in Wikidata: its search by the original title, the year within ±1."""
        year = names.get("year")
        if year is None:
            # without a year a namesake wins too often (a series matched a later film of the same name)
            return None
        for t in names.get("titles", [])[:2]:
            hits = self._polite("filmweb", self._fw_json, "/live/search?query=" + urllib.parse.quote(t))
            for h in (hits.get("searchHits") or [])[:4]:
                if h.get("type") not in ("film", "serial") or not h.get("id"):
                    continue
                info = self._polite("filmweb", self._fw_json, f"/title/{int(h['id'])}/info")
                # matchedTitle: the name the search matched, in any language (a romanised original title on the
                # title itself, the English one only there)
                same = _norm(t) in (_norm(info.get("originalTitle")), _norm(info.get("title")), _norm(h.get("matchedTitle")))
                if same and abs((info.get("year") or 0) - year) <= 1:
                    return int(h["id"])
        return None

    def _filmweb_check(self, imdb):
        with self.lock:
            e2 = dict(self.db.get(imdb) or {})
        if self._fresh(e2.get("fwres")):
            return
        fid = e2.get("fw")
        try:
            if fid is None:
                if not e2.get("names") or time.time() - e2.get("fw_search_at", 0) < CAND_TTL:
                    return
                fid = self._fw_search(e2["names"])
                with self.lock:
                    e3 = self.db.setdefault(imdb, {})
                    e3["fw_search_at"] = time.time()
                    if fid:
                        e3["fw"] = fid
                if not fid:
                    return
            prov = self._providers()
            rows = self._polite("filmweb", self._fw_json,
                                f"/vod/film/{int(fid)}/providers/list?countryCode={self.country()}")
            offers = parse_filmweb_offers(rows, prov, time.strftime("%Y-%m-%dT%H:%M:%S"))
            res = {"state": "here", "t": time.time(), "offers": offers}
        except Exception as e:  # noqa: BLE001 (a changed API must not break the answer; the backup checks still run)
            self.log("where: Filmweb failed:", e)
            res = {"state": "unknown", "t": time.time(), "offers": (e2.get("fwres") or {}).get("offers", [])}
        with self.lock:
            self.db.setdefault(imdb, {})["fwres"] = res

    # ---- step 2a': joined sources (moviepilot, the AlloCiné family): one title page each
    def _source_page(self, key, e2):
        src = SOURCES[key]
        kind_id = (e2.get("sid") or {}).get(src["ids"]) or (e2.get("found") or {}).get(key)
        if not kind_id or kind_id[0] not in src["pages"]:
            return None
        return src["pages"][kind_id[0]].replace("{cc}", self.country().lower()).format(
            urllib.parse.quote(kind_id[1], safe="-"))

    def _rg_json(self, url):
        status, _u, body = self.fetch(url)
        if status != 200:
            raise OSError(f"Reelgood {status}")
        return json.loads(body)

    def _source_search(self, imdb, key, e2):
        """Reelgood: the title's slug by its search (the English title first), kept in "found"."""
        names = e2["names"]
        titles = ([names["en"]] if names.get("en") else []) + [t for t in names.get("titles", []) if t != names.get("en")]
        got = None
        for t in titles[:2]:
            q = urllib.parse.urlencode({"terms": t, "region": self.country().lower()})
            hits = self._polite(key, self._rg_json, REELGOOD + "content/search/content?" + q)
            got = reelgood_match((hits or {}).get("items"), [t] + titles, names["year"])
            if got:
                break
        with self.lock:
            e3 = self.db.setdefault(imdb, {})
            e3.setdefault("found_at", {})[key] = time.time()
            if got:
                e3.setdefault("found", {})[key] = got
        return got

    def _source_check(self, imdb, key):
        with self.lock:
            e2 = dict(self.db.get(imdb) or {})
        url = self._source_page(key, e2)
        old = ((e2.get("srcres") or {}).get(key) or {})
        if self._fresh(old):
            return
        if not url and self._search_due(key, e2):
            try:
                if self._source_search(imdb, key, e2):
                    with self.lock:
                        e2 = dict(self.db.get(imdb) or {})
                    url = self._source_page(key, e2)
            except Exception as e:  # noqa: BLE001 (a changed API must not break the answer)
                self.log(f"where: {key} search failed:", e)
        if not url:
            return
        try:
            status, _u, body = self._polite(key, self.fetch, url)
            if key == "reelgood":
                offers = (parse_reelgood_offers(body, url, None, REELGOOD_CURRENCY.get(self.country()))
                          if status == 200 else None)
            else:
                offers = PARSERS[SOURCES[key]["parser"]](body, url, e2.get("cand") or {}) if status == 200 else None
            if status in (404, 410):
                offers = []
            if offers is None:
                self.log(f"where: {key} answered {status} without offer data")
            for o in offers or []:
                o["source"] = key
        except Exception as e:  # noqa: BLE001 (a changed page must not break the answer)
            self.log(f"where: {key} failed:", e)
            offers = None
        res = ({"state": "unknown", "t": time.time(), "offers": old.get("offers", [])} if offers is None
               else {"state": "here", "t": time.time(), "offers": offers})
        with self.lock:
            self.db.setdefault(imdb, {}).setdefault("srcres", {})[key] = res

    # ---- step 2b: the services' pages (the backup)
    def _check(self, imdb, key, link):
        try:
            state, extra = self._polite(key, check_page, key, link, self.fetch)
        except Exception as e:  # noqa: BLE001 (a changed page must not break the answer)
            self.log(f"where: {key} check failed:", e)
            state, extra = "unknown", {}
        with self.lock:
            e2 = self.db.setdefault(imdb, {})
            e2.setdefault("res", {})[key] = dict(extra, state=state, t=time.time(), by="agent")

    def _fresh(self, r):
        if not r:
            return False
        ttl = UNKNOWN_TTL if r.get("state") == "unknown" else CHECK_TTL
        return time.time() - r.get("t", 0) < ttl

    def _fw_ok(self, e2):
        """Filmweb knows the title and lists offers: it is the whole answer for the services it follows
        (FILMWEB_TRACKED), their pages aren't asked. An empty list isn't trusted (a wrong match, or a service Filmweb doesn't follow): the pages are checked then."""
        fr = e2.get("fwres") or {}
        return self._filmweb() and fr.get("state") == "here" and bool(fr.get("offers"))

    def _agent_todo(self, e2):
        """The agent's checks still needed for one title: Filmweb, then the services Filmweb doesn't list."""
        todo = []
        if self._filmweb() and not self._fresh(e2.get("fwres")) and (
                e2.get("fw") is not None or (e2.get("names") and time.time() - e2.get("fw_search_at", 0) > CAND_TTL)):
            todo.append(("filmweb", None))
        for k in self._joined():
            if ((self._source_page(k, e2) or self._search_due(k, e2))
                    and not self._fresh((e2.get("srcres") or {}).get(k))):
                todo.append((k, None))
        if self._away():
            # away: a service's page would answer for the other country; the listing sources still run
            return todo
        fw_ok = self._fw_ok(e2)
        country = self.country()
        for k, link in (e2.get("cand") or {}).items():
            if fw_ok and k in FILMWEB_TRACKED:
                continue
            if (self._check_of(k) == "agent" and self._enabled(k)
                    and ("{cc}" not in link or country) and not self._fresh((e2.get("res") or {}).get(k))):
                todo.append((k, localize(link, country)))
        return todo

    def _run_checks(self, imdb):
        with self.lock:
            e2 = dict(self.db.get(imdb) or {})
        todo = self._agent_todo(e2)
        did = bool(todo)
        if any(k in SOURCES for k, _ in todo):
            for k, _ in todo:
                if k == "filmweb":
                    self._filmweb_check(imdb)
                elif k in SOURCES:
                    self._source_check(imdb, k)
            with self.lock:
                e2 = dict(self.db.get(imdb) or {})
            todo = [t for t in self._agent_todo(e2) if t[0] not in SOURCES]
        for k, link in todo:
            self._check(imdb, k, link)
        if did:
            self._save()

    # ---- answers
    def _answer(self, imdb):
        with self.lock:
            e2 = self.db.get(imdb) or {}
            cand, res = dict(e2.get("cand") or {}), dict(e2.get("res") or {})
            fr = dict(e2.get("fwres") or {})
            joined = [dict((e2.get("srcres") or {}).get(k) or {}) for k in self._joined()]
            fw_ok = self._fw_ok(e2)
        country = self.country()
        offers = [dict(o) for o in fr.get("offers", [])] if self._filmweb() else []
        listed = {o["service"] for o in offers}
        for r in joined:
            for o in r.get("offers", []):
                if o["service"] not in listed:
                    offers.append(dict(o))
                    listed.add(o["service"])
        for key, s in SERVICES.items():
            if key not in cand or key in listed or (fw_ok and key in FILMWEB_TRACKED):
                continue
            r = res.get(key) if self._fresh(res.get(key)) else None
            check = self._check_of(key)
            if r:
                state = r["state"]
            elif check == "phone" and self._enabled(key):
                state = "phone"
            else:
                state = "unknown"
            link = localize(cand[key], country)
            o = {"service": key, "name": s["name"], "kind": s["kind"], "state": state, "link": link,
                 "source": (r or {}).get("by") or "wikidata"}
            if r and r.get("ads"):
                o["ads"] = True
            if state == "phone":
                o["rules"] = s["rules"] + CHALLENGE_RULES
            offers.append(o)
        offers.sort(key=lambda o: (STATE_ORDER[o["state"]], KIND_ORDER.get(o["kind"], 3),
                                   o.get("rent_from") or o.get("buy_from") or 0))
        checked = [r.get("t", 0) for r in res.values()] + [x["t"] for x in [fr] + joined if x.get("t")]
        away = self._away()
        return {"imdb": imdb, "country": country, "offers": offers, **({"away": away} if away else {}),
                "sources": [{"source": k, "name": SOURCES[k]["name"], "host": SOURCES[k]["host"],
                             "complete": SOURCES[k]["complete"]} for k in SOURCES if self._source_on(k)],
                "checked_at": int(max(checked)) if checked else None}

    def title(self, imdb):
        """One title, waiting for Wikidata and the agent's checks (a few seconds the first time)."""
        if not IMDB.fullmatch(imdb or ""):
            raise ValueError("bad imdb id")
        if not self.online():
            return {"imdb": imdb, "offers": [], "checked_at": None, "offline": True}
        self._candidates([imdb])
        self._run_checks(imdb)
        return self._answer(imdb)

    def _needs_work(self, i):
        e2 = self.db.get(i) or {}
        return (time.time() - e2.get("cand_at", 0) > CAND_TTL or e2.get("cv") != CAND_VERSION
                or bool(self._agent_todo(e2)))

    def many(self, imdbs):
        """Up to BATCH titles from the cache only; the unknown ones are filled in the background (`pending`)."""
        ids = list(dict.fromkeys(i for i in imdbs if IMDB.fullmatch(i or "")))[:BATCH]
        if not self.online():
            return {"items": {}, "pending": [], "offline": True}
        with self.lock:
            pending = [i for i in ids if i not in self.filling and self._needs_work(i)]
            self.filling.update(pending)
        if pending:
            threading.Thread(target=self._fill, args=(pending,), daemon=True, name="where-fill").start()
        with self.lock:
            busy = set(self.filling)
        items = {i: self._answer(i)["offers"] for i in ids if i not in busy}
        return {"items": items, "pending": [i for i in ids if i in busy]}

    def _fill(self, ids):
        try:
            self._candidates(ids)
            for i in ids:
                self._run_checks(i)
        finally:
            with self.lock:
                self.filling.difference_update(ids)

    def report(self, d, device=""):
        """A phone's check (or a link it found by search): {imdb, service, state: here|not_here, link?, ads?, from?}.
        "from": the country the phone reaches the internet from; a check from another country is not kept."""
        imdb, key, state = str(d.get("imdb") or ""), str(d.get("service") or ""), d.get("state")
        if not IMDB.fullmatch(imdb) or key not in SERVICES or state not in ("here", "not_here"):
            raise ValueError("bad report")
        frm = str(d.get("from") or "").upper()
        if frm and frm != self.country():
            self.log(f"where: a phone's {key} check from {frm}, not {self.country()} (a VPN?): not kept")
            return self._answer(imdb)
        link = d.get("link")
        if link is not None and not (isinstance(link, str) and OPEN_HOSTS.match(link) and len(link) < 500):
            raise ValueError("bad link")
        now = time.time()
        with self.lock:
            if not link and key not in ((self.db.get(imdb) or {}).get("cand") or {}):
                raise ValueError("no link for a service the agent doesn't know for this title")
            e2 = self.db.setdefault(imdb, {})
            if link:
                e2.setdefault("cand", {})[key] = link
                e2.setdefault("cand_at", now)
            r = {"state": state, "t": now, "by": "phone"}
            if d.get("ads"):
                r["ads"] = True
            e2.setdefault("res", {})[key] = r
            e2["at"] = now
        self._save()
        return self._answer(imdb)

    def can_open(self, url):
        """A service's site, or a link this agent handed out itself (Filmweb's and moviepilot's links go to many small
        services)."""
        if can_open(url):
            return True
        if not isinstance(url, str) or len(url) >= 500 or not url.startswith("https://"):
            return False
        with self.lock:
            return any(o.get("link") == url for e2 in self.db.values()
                       for r in [e2.get("fwres") or {}] + list((e2.get("srcres") or {}).values())
                       for o in r.get("offers", []))


def can_open(url):
    return isinstance(url, str) and len(url) < 500 and bool(OPEN_HOSTS.match(url))
