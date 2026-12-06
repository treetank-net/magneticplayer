"""Routes: the catalog (films and series instead of folders), people, what to watch next, the wishlist. Each function
is a route of mp_routes.ROUTES: (req = the Handler, a = the App, method, p = path, q = query lists, qd = query
values, path parameters)."""
import mp_dlstate
import mp_i18n
import mp_platform
from mp_power import wake_screen
from mp_core import ApiError
from mp_i18n import T


# ---- catalog: films and series instead of folders (mp_catalog.py)
def catalog(req, a, qd, **_):
    # agent 1.34+ (features.catalog_downloads): every answer carries the titles being downloaded, whole; they never
    # change the catalog's version, so a progress change doesn't turn a "same" answer into a whole catalog
    downloads = a.downloads.public()
    since = qd.get("since") or ""
    if since and since == str(a.catalog.version):  # apps before agent 1.18 send the bare version
        return req.send_json({"version": a.catalog.version, "same": True, "downloads": downloads})
    if "." in since:  # agent 1.18+ (features.catalog_delta): the cursor of the phone's last answer
        lang = mp_i18n.lang()
        cursor = f"{a.catalog.epoch(lang)}.{a.catalog.version}"
        if since == cursor:
            return req.send_json({"version": a.catalog.version, "cursor": cursor, "same": True, "downloads": downloads})
        return req.send_json(dict(a.catalog.public(lang, since=since), downloads=downloads))
    return req.send_json(dict(a.catalog.public(mp_i18n.lang()), downloads=downloads))


def downloads(req, a, qd, **_):
    """GET /api/catalog/downloads[?imdb=tt…] (agent 1.34+): the same entries alone, for a title page that watches one
    download more often than the library polls the catalog."""
    imdb = qd.get("imdb") or None
    if imdb and not mp_dlstate.valid_imdb(imdb):
        raise ApiError(T("bad IMDb id", "zły numer IMDb"), 400)
    return req.send_json({"items": a.downloads.public(imdb), "server": a.cfg.get("id")})


def title(req, a, qd, **_):
    try:
        return req.send_json(a.catalog.title(qd.get("imdb", ""), mp_i18n.lang()))
    except ValueError:
        raise ApiError(T("bad IMDb id", "zły numer IMDb"), 400)


# the local IMDb index by title (agent 1.17+)
def search(req, a, qd, **_):
    return req.send_json(a.catalog.search(qd.get("q", ""), qd.get("limit") or 20))


def episodes(req, a, qd, **_):
    return req.send_json(a.series_episodes(qd.get("imdb", "")))


def person(req, a, qd, **_):
    try:
        return req.send_json(a.catalog.person(qd.get("id", ""), mp_i18n.lang()))
    except ValueError:
        raise ApiError(T("bad person id", "zły identyfikator osoby"), 400)


def next_titles(req, a, qd, **_):
    return req.send_json(a.catalog.next(qd.get("imdb", ""), mp_i18n.lang()))


# "Because you watched <title>: not on your disks" from the local IMDb index (agent 1.18+, features.suggest_missing)
def suggest(req, a, qd, **_):
    try:
        return req.send_json(a.catalog.suggest(qd.get("imdb", ""), mp_i18n.lang(), qd.get("limit") or 20))
    except ValueError:
        raise ApiError(T("bad IMDb id", "zły numer IMDb"), 400)


# where to watch (agent 1.26+, features.where_to_watch, docs/plan-streaming.md)
def where(req, a, qd, **_):
    ids = [i for i in (qd.get("imdb") or "").split(",") if i]
    if len(ids) > 1:
        return req.send_json(a.where.many(ids))
    try:
        return req.send_json(a.where.title(ids[0] if ids else ""))
    except ValueError:
        raise ApiError(T("bad IMDb id", "zły numer IMDb"), 400)


def where_report(req, a, **_):
    try:
        return req.send_json(a.where.report(req.body(), req.device_name()))
    except ValueError:
        raise ApiError(T("bad report", "złe zgłoszenie"), 400)


def where_open(req, a, **_):
    url = req.body().get("url")
    if not a.where.can_open(url):
        raise ApiError(T("only a streaming service's page can be opened", "otworzyć można tylko stronę serwisu streamingowego"), 400)
    wake_screen()
    if not mp_platform.open_browser(url):
        raise ApiError(T(f"{a.name()} has no screen to open it on", f"{a.name()} nie ma ekranu, na którym można to otworzyć"), 409)
    return req.send_json({"ok": True})


def interest(req, a, **_):
    return req.send_json({"keys": a.interest.scores()})


def interest_add(req, a, **_):
    keys = req.body().get("keys")
    if not isinstance(keys, list):
        raise ApiError(T("keys must be a list", "keys to lista"), 400)
    a.interest.add(keys)
    return req.send_json({"ok": True})


def wishlist(req, a, **_):
    return req.send_json({"items": a.wishlist.list(a.catalog, mp_i18n.lang())})


def wishlist_add(req, a, **_):
    try:
        a.wishlist.add(req.body(), req.device_name())
    except ValueError:
        raise ApiError(T("bad IMDb id", "zły numer IMDb"), 400)
    return req.send_json({"items": a.wishlist.list(a.catalog, mp_i18n.lang())})


def wishlist_remove(req, a, **_):
    a.wishlist.remove(str(req.body().get("imdb") or ""))
    return req.send_json({"items": a.wishlist.list(a.catalog, mp_i18n.lang())})
