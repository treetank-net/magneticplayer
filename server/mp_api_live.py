"""Routes: casting with on-the-fly transcoding (mp_live, agent 1.38+). Each function is a route of mp_routes.ROUTES:
(req = the Handler, a = the App, method, p = path, q = query lists, qd = query values, path parameters).

The playlist and its segments live under /hls/<session>/<ticket>/: the ticket sits in the path, so the playlist's
relative segment names carry it to the receiver without a query string on every line. The route is public; the
handler checks the ticket (scope `h:<session>`) itself."""
import os
import subprocess
import time
import urllib.parse

import mp_live
import mp_media
from mp_core import ApiError, lan_ip
from mp_i18n import T


def scope(sid):
    return f"h:{sid}"


def playlist_url(a, base, sid):
    ticket, exp = a.devices.ticket(scope(sid))
    return f"{base}/hls/{sid}/{urllib.parse.quote(ticket)}/index.m3u8", exp


def start(a, b, base):
    """Starts (or reuses) the live session for the ref in `b`: its status + `url`, `content_type`, `subs` (the same
    sidecar WebVTT list a ticket gives) and `title`."""
    from mp_api_media import _audio_desc, _pref_index  # one audio choice with "Prepare"
    full = a.resolve_ref(b)
    if not a.ref_complete(b):
        raise ApiError(T("the video is still downloading; transcoding works once it is complete",
                         "film jeszcze się pobiera; przekodowanie zadziała, gdy będzie cały"), 409)
    try:
        info = mp_media.probe(full)
    except (ValueError, OSError, subprocess.TimeoutExpired) as e:
        raise ApiError(T(f"can't read the file: {e}", f"nie da się odczytać pliku: {e}"), 422)
    idx = _pref_index(info, b.get("audio")) if b.get("audio") else None
    track = mp_media.pick_audio(info, index=idx)
    try:
        title = a.catalog.title_for(full)
    except Exception:  # noqa: BLE001 (a title is a nicety)
        title = None
    title = title or os.path.basename(full)
    ref = {k: b[k] for k in ("torrent_id", "file_index", "root", "path") if b.get(k) is not None}
    try:
        st = a.live.start(full, title, info, track["index"] if track else None, float(b.get("start") or 0), ref,
                          _audio_desc(track, info) if track else None)
    except mp_live.LiveError as e:
        raise ApiError(str(e), e.status)
    url, exp = playlist_url(a, base, st["id"])
    subs = a.ticket_urls(b, base)["subs"]
    return {**st, "url": url, "expires": exp, "content_type": "application/x-mpegURL", "subs": subs}


def wait_startable(a, sid, timeout=60):
    """Waits until enough is transcoded to load the playlist; the last status."""
    end = time.time() + timeout
    st = a.live.status(sid)
    while st and not st["startable"] and st["state"] != "error" and time.time() < end:
        time.sleep(0.5)
        st = a.live.status(sid)
    return st


def live_start(req, a, **_):
    return req.send_json(start(a, req.body(), req.base_url()))


def live_status(req, a, qd, **_):
    st = a.live.status(qd.get("id") or None)
    if st and qd.get("id"):
        s = a.live.get(qd["id"])
        if s:
            s.last = time.time()  # a client following it keeps a paused session alive
    return req.send_json(st or {"state": "none"})


def live_stop(req, a, **_):
    b = req.body()
    return req.send_json({"ok": a.live.stop(b.get("id") or None)})


def hls(req, a, method, sid, tk, name, **_):
    """The playlist (`index.m3u8`) or a segment (`s00012.ts`) of a live session; 404 for a bad ticket too."""
    if not a.devices.check_ticket(urllib.parse.unquote(tk), scope(sid)):
        raise ApiError(T("invalid ticket", "zły bilet"), 401)
    if name == "index.m3u8":
        text = a.live.playlist(sid)
        if text is None:
            raise ApiError(T("this transcode has ended", "to przekodowanie już się skończyło"), 404)
        body = text.encode()
        req.send_response(200)
        req.send_header("Content-Type", "application/vnd.apple.mpegurl")
        req.send_header("Content-Length", str(len(body)))
        req.send_header("Cache-Control", "no-store")
        req.end_headers()
        if method != "HEAD":
            req.wfile.write(body)
        return
    n = int(name[1:-3])
    s = a.live.get(sid)
    if s:  # the film counts as watched for shrink tasks (App.watched), as a stream does
        with a.stream_lock:
            w = a.watch.setdefault(os.path.realpath(s.full), {"active": 0, "last": 0.0, "read": 0.0})
            w["last"] = w["read"] = time.time()
    try:
        path = a.live.segment(sid, n) if method != "HEAD" or not s else (s.path(n) if s.ready(n) else None)
    except mp_live.LiveError as e:
        raise ApiError(str(e), e.status)
    if not path:
        if not s or not 0 <= n < s.end:
            raise ApiError(T("no such segment", "nie ma takiego fragmentu"), 404)
        req.extra_headers.append(("Retry-After", "2"))
        raise ApiError(T("not transcoded yet, try again", "jeszcze nieprzekodowane, spróbuj za chwilę"), 503)
    try:
        with open(path, "rb") as f:
            body = f.read()
    except OSError:  # deleted behind the receiver meanwhile
        raise ApiError(T("no such segment", "nie ma takiego fragmentu"), 404)
    req.send_response(200)
    req.send_header("Content-Type", "video/mp2t")
    req.send_header("Content-Length", str(len(body)))
    req.send_header("Cache-Control", "no-store")
    req.end_headers()
    if method != "HEAD":
        req.wfile.write(body)


def cast_live(req, a, b):
    """/api/cast/play with "live": the agent starts the transcode, waits for a short buffer and casts the playlist."""
    port = req.server.server_address[1]
    base = f"http://{lan_ip()}:{port}"
    st = start(a, b, base)
    st2 = wait_startable(a, st["id"])
    if not st2 or st2["state"] == "error":
        raise ApiError((st2 or {}).get("error") or T("the transcode didn't start", "przekodowanie nie ruszyło"), 500)
    subs = [{"url": x["vtt"], "lang": x["lang"]} for x in st["subs"]]
    out = a.casts.play(str(b.get("device") or ""), st["url"], st["title"], "application/x-mpegURL", subs,
                       float(b.get("start") or 0) or None)
    return {**out, "live": a.live.status(st["id"])}


def cast_status(req, a, **_):
    """/api/cast/status + `live` on entries playing this server's live session."""
    out = a.casts.status()
    for x in [out, *out.get("all", [])]:
        sid = x.pop("hls", None)
        if sid and a.live.get(sid):
            x["live"] = a.live.status(sid)
    return req.send_json(out)
