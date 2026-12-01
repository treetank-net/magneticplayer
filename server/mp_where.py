"""Where to watch: streaming services that have a title in this household's country (docs/plan-streaming.md).

Two steps, keyed by the IMDb id only (no file names or device details go anywhere):

1. Candidates: the services' own ids of the title from Wikidata (one SPARQL query per batch of titles). An id means
   only that the service has, or once had, the title somewhere, so it is never shown as availability by itself.
2. A check on the service's public title page. The agent runs at home, so a plain request from it sees what the
   household's country sees. Services whose page answers a plain request are checked here (`check: "agent"`); the
   others come back with `state: "phone"` and are checked by the phone in a WebView, which reports the result with
   POST /api/catalog/where (`report`). No login, no cookies kept, no retries against a bot check: a challenge or an
   error is `unknown`.

At most one request per service per second; results are kept on disk (where.json) for a day, `unknown` for an hour,
Wikidata candidates for a week. `ident_online: false` turns all of it off; `where_check: {"netflix": false}` turns one
service's check off.
"""
import gzip
import http.client
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import mp_ident

SPARQL = "https://query.wikidata.org/sparql"
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/130.0 Safari/537.36", "Accept-Language": "en"}
CAND_TTL = 7 * 86400
CHECK_TTL = 86400
UNKNOWN_TTL = 3600
KEEP = 3000         # titles kept in where.json
BATCH = 50          # titles per Wikidata query and per list request
GAP = 1.0           # seconds between two requests to one service

# service key → name, kind (sub = subscription, rent = rent or buy), Wikidata properties with their page URLs, and
# where its page can be checked ("agent", "phone" or None = link only). Order = the order shown.
SERVICES = {
    "netflix": {"name": "Netflix", "kind": "sub", "check": "agent",
                "props": {"P1874": "https://www.netflix.com/title/{}"}},
    "disney": {"name": "Disney+", "kind": "sub", "check": "phone",
               "props": {"P13902": "https://www.disneyplus.com/browse/{}",
                         "P7595": "https://www.disneyplus.com/movies/wd/{}",
                         "P7596": "https://www.disneyplus.com/series/wp/{}"}},
    "hbomax": {"name": "HBO Max", "kind": "sub", "check": "phone",
               "props": {"P8298": "https://play.hbomax.com/{}"}},
    "prime": {"name": "Prime Video", "kind": "sub", "check": "phone",
              "props": {"P14440": "https://www.primevideo.com/detail/{}"}},
    "apple": {"name": "Apple TV", "kind": "sub", "check": "phone",
              "props": {"P9586": "https://tv.apple.com/movie/{}", "P9751": "https://tv.apple.com/show/{}"}},
    "crunchyroll": {"name": "Crunchyroll", "kind": "sub", "check": "phone",
                    "props": {"P11330": "https://www.crunchyroll.com/series/{}"}},
    "paramount": {"name": "Paramount+", "kind": "sub", "check": None,
                  "props": {"P13147": "https://www.paramountplus.com/shows/video/{}/"}},
}
PROP_SERVICE = {p: (k, url) for k, s in SERVICES.items() for p, url in s["props"].items()}
# hosts "Open on computer" may open: the services' sites only, never an arbitrary address from a device
OPEN_HOSTS = re.compile(r"^https://([a-z0-9-]+\.)*(netflix\.com|disneyplus\.com|hbomax\.com|max\.com|primevideo\.com|"
                        r"amazon\.[a-z.]+|apple\.com|crunchyroll\.com|paramountplus\.com|skyshowtime\.com|"
                        r"player\.pl|canalplus\.com|polsatboxgo\.pl|cda\.pl|youtube\.com|tv\.google\.com|"
                        r"play\.google\.com|chili\.com|rakuten\.tv|mubi\.com)(/|$)")
IMDB = re.compile(r"tt\d{5,10}")


# ---- verifiers: one per service checked on the agent; (state, extra) from the page

def check_netflix(sid, fetch):
    """netflix.com/title/<id>: 404 = not in this country; 200 with "isAvailable":true/false in the page's data."""
    status, _url, body = fetch(f"https://www.netflix.com/title/{sid}")
    if status == 404:
        return "not_here", {}
    if status != 200:
        return "unknown", {}
    m = re.search(r'"isAvailable":(true|false)', body)
    if not m:
        return "unknown", {}
    if m.group(1) == "false":
        return "not_here", {}
    extra = {}
    if '"isPlayableOnAdsPlan":true' in body:
        extra["ads"] = True
    return "here", extra


VERIFIERS = {"netflix": check_netflix}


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
        return e.code, url, ""
    except (OSError, ValueError, EOFError, http.client.HTTPException):
        return 0, url, ""


def _sparql(query, timeout=30):
    u = SPARQL + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    with urllib.request.urlopen(urllib.request.Request(u, headers=mp_ident.UA), timeout=timeout) as r:
        return json.load(r)["results"]["bindings"]


def candidates_query(imdbs):
    values = " ".join(f'"{i}"' for i in imdbs)
    props = " ".join(f"wdt:{p}" for p in PROP_SERVICE)
    return ("SELECT ?imdb ?p ?v WHERE { VALUES ?imdb { " + values + " } ?i wdt:P345 ?imdb. VALUES ?p { " + props
            + " } ?i ?p ?v }")


def parse_candidates(rows, imdbs):
    """SPARQL rows → {imdb: {service: link}} (the first property listed for a service wins: newer ids first)."""
    found = {i: {} for i in imdbs}
    for b in rows:
        imdb = (b.get("imdb") or {}).get("value")
        p = ((b.get("p") or {}).get("value") or "").rsplit("/", 1)[-1]
        v = (b.get("v") or {}).get("value")
        if imdb not in found or p not in PROP_SERVICE or not v:
            continue
        key, url = PROP_SERVICE[p]
        order = list(SERVICES[key]["props"])
        old = found[imdb].get(key)
        if old is None or order.index(p) < order.index(old[0]):
            found[imdb][key] = (p, url.format(urllib.parse.quote(v, safe="/-_.")))
    return {i: {k: link for k, (_, link) in d.items()} for i, d in found.items()}


class Where:
    def __init__(self, path, cfg, ident, log, fetch=None, sparql=None):
        self.path, self.cfg, self.ident, self.log = path, cfg, ident, log
        self.fetch, self.sparql = fetch or _fetch, sparql or _sparql
        self.lock = threading.Lock()
        self.svc_locks = {k: threading.Lock() for k in SERVICES}
        self.last = {}
        self.filling = set()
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

    def _enabled(self, key):
        return (self.cfg.get("where_check") or {}).get(key, True) is not False

    def settings(self):
        """For the app's "Services and keys": the switch, each service's check and where it runs."""
        return {"enabled": self.cfg.get("where", True) is not False, "online": bool(self.ident.online),
                "services": [{"service": k, "name": s["name"], "check": s["check"], "on": self._enabled(k)}
                             for k, s in SERVICES.items()]}

    def set_settings(self, d, save):
        """{"enabled"?: bool, "checks"?: {service: bool}} → settings(); `save` writes the config."""
        if "enabled" in d:
            self.cfg["where"] = bool(d["enabled"])
        checks = d.get("checks") or {}
        if not isinstance(checks, dict) or any(k not in SERVICES for k in checks):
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

    # ---- step 1: Wikidata
    def _candidates(self, imdbs):
        now = time.time()
        with self.lock:
            need = [i for i in imdbs if now - (self.db.get(i) or {}).get("cand_at", 0) > CAND_TTL]
        for n in range(0, len(need), BATCH):
            part = need[n:n + BATCH]
            try:
                got = parse_candidates(self.sparql(candidates_query(part)), part)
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
                    e2["cand"], e2["cand_at"], e2["at"] = got[i], now, now
        if need:
            self._save()

    # ---- step 2: the services' pages
    def _check(self, imdb, key, link):
        sid = link.rstrip("/").rsplit("/", 1)[-1]
        lock = self.svc_locks[key]
        with lock:
            wait = self.last.get(key, 0) + GAP - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                state, extra = VERIFIERS[key](urllib.parse.unquote(sid), self.fetch)
            except Exception as e:  # noqa: BLE001 (a changed page must not break the answer)
                self.log(f"where: {key} check failed:", e)
                state, extra = "unknown", {}
            self.last[key] = time.time()
        with self.lock:
            e2 = self.db.setdefault(imdb, {})
            e2.setdefault("res", {})[key] = dict(extra, state=state, t=time.time(), by="agent")

    def _fresh(self, r):
        if not r:
            return False
        ttl = UNKNOWN_TTL if r.get("state") == "unknown" else CHECK_TTL
        return time.time() - r.get("t", 0) < ttl

    def _run_checks(self, imdb):
        with self.lock:
            e2 = dict(self.db.get(imdb) or {})
        todo = [(k, link) for k, link in (e2.get("cand") or {}).items()
                if SERVICES[k]["check"] == "agent" and k in VERIFIERS and self._enabled(k)
                and not self._fresh((e2.get("res") or {}).get(k))]
        for k, link in todo:
            self._check(imdb, k, link)
        if todo:
            self._save()

    # ---- answers
    def _answer(self, imdb):
        with self.lock:
            e2 = self.db.get(imdb) or {}
            cand, res = dict(e2.get("cand") or {}), dict(e2.get("res") or {})
        offers = []
        for key, s in SERVICES.items():
            if key not in cand:
                continue
            r = res.get(key) if self._fresh(res.get(key)) else None
            if r:
                state = r["state"]
            elif s["check"] == "agent" and self._enabled(key):
                state = "unknown"
            elif s["check"] == "phone" and self._enabled(key):
                state = "phone"
            else:
                state = "unknown"
            o = {"service": key, "name": s["name"], "kind": s["kind"], "state": state, "link": cand[key]}
            if r and r.get("ads"):
                o["ads"] = True
            offers.append(o)
        order = {"here": 0, "phone": 1, "unknown": 2, "not_here": 3}
        offers.sort(key=lambda o: order[o["state"]])
        checked = [r.get("t", 0) for r in res.values()]
        return {"imdb": imdb, "offers": offers, "checked_at": int(max(checked)) if checked else None}

    def title(self, imdb):
        """One title, waiting for Wikidata and the agent's checks (a few seconds the first time)."""
        if not IMDB.fullmatch(imdb or ""):
            raise ValueError("bad imdb id")
        if not self.online():
            return {"imdb": imdb, "offers": [], "checked_at": None, "offline": True}
        self._candidates([imdb])
        self._run_checks(imdb)
        return self._answer(imdb)

    def many(self, imdbs):
        """Up to BATCH titles from the cache only; the unknown ones are filled in the background (`pending`)."""
        ids = list(dict.fromkeys(i for i in imdbs if IMDB.fullmatch(i or "")))[:BATCH]
        if not self.online():
            return {"items": {}, "pending": [], "offline": True}
        now = time.time()
        with self.lock:
            pending = [i for i in ids if now - (self.db.get(i) or {}).get("cand_at", 0) > CAND_TTL
                       or any(SERVICES[k]["check"] == "agent" and k in VERIFIERS and self._enabled(k)
                              and not self._fresh(((self.db.get(i) or {}).get("res") or {}).get(k))
                              for k in ((self.db.get(i) or {}).get("cand") or {}))]
            pending = [i for i in pending if i not in self.filling]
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
        """A phone's check (or a link it found by search): {imdb, service, state: here|not_here, link?, ads?}."""
        imdb, key, state = str(d.get("imdb") or ""), str(d.get("service") or ""), d.get("state")
        if not IMDB.fullmatch(imdb) or key not in SERVICES or state not in ("here", "not_here"):
            raise ValueError("bad report")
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


def can_open(url):
    return isinstance(url, str) and len(url) < 500 and bool(OPEN_HOSTS.match(url))
