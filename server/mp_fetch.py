"""Downloading a video from an ordinary http(s) link straight to the server (agent 1.45+, `features.fetch_link`).

POST /api/fetches takes the address; one worker thread downloads the queue, one file at a time, into
`<upload folder>/.mp-upload/link-<id>.part` and hands the finished file to mp_upload, so it waits under "To put away"
with a suggested folder exactly like a file sent from a phone.

The server fetches an address somebody else typed (or copied from a page), so it must not become a way into the home
network: only http/https, no user:password, and every host, redirects included, has to resolve to public addresses
only. The connection goes to the address that was checked, not to the name again (DNS rebinding).

A link often carries a secret in its query, so the address is never logged nor returned: clients see the host and the
file name. The queue (fetches.json, readable by the owner only) survives a restart; a dropped connection is resumed with
Range when the site gave an ETag or Last-Modified to compare, otherwise the file starts over.
"""
import email.message
import errno
import http.client
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
import urllib.parse

from mp_i18n import T
from mp_library import VIDEO_EXT
from mp_upload import RESERVE, STATE_DIR, UploadError, clean_name

UA = "Mozilla/5.0 (compatible; MagneticPlayer)"
TIMEOUT = 60          # seconds of silence before the connection counts as dropped
CHUNK = 256 << 10
MAX_REDIRECTS = 8
MAX_ITEMS = 100
RETRY = (10, 30, 60, 300, 900, 1800)  # waits after a dropped connection; progress starts the list over
TYPES = {"video/mp4": ".mp4", "video/x-m4v": ".m4v", "video/x-matroska": ".mkv", "application/x-matroska": ".mkv",
         "video/webm": ".webm", "video/quicktime": ".mov", "video/x-msvideo": ".avi", "video/avi": ".avi",
         "video/mpeg": ".mpg", "video/mp2t": ".ts", "video/ogg": ".ogv", "video/x-ms-wmv": ".wmv", "video/x-flv": ".flv"}
NAT64 = ipaddress.ip_network("64:ff9b::/96")


def message(code, arg=None):
    """An error code as text in the language of whoever asks (the worker thread has no language of its own)."""
    return {
        "url": lambda: T("this isn't an http(s) link", "to nie jest link http(s)"),
        "login": lambda: T("links with a user name and password aren't supported",
                           "linki z loginem i hasłem nie są obsługiwane"),
        "private": lambda: T("this address is in the home network; only links from the internet work",
                             "ten adres jest w sieci domowej; działają tylko linki z internetu"),
        "dns": lambda: T(f"no such site: {arg}", f"nie ma takiej strony: {arg}"),
        "page": lambda: T("the link opens a web page, not a video file (a login or a download button may be needed)",
                          "link otwiera stronę, a nie plik wideo (może trzeba się zalogować albo kliknąć pobieranie)"),
        "type": lambda: T("the link doesn't lead to a video file", "link nie prowadzi do pliku wideo"),
        "http": lambda: T(f"the site refused (HTTP {arg})", f"strona odmówiła (HTTP {arg})"),
        "net": lambda: T("the connection keeps dropping", "połączenie ciągle się zrywa"),
        "tls": lambda: T("the site's security certificate is invalid", "strona ma nieprawidłowy certyfikat"),
        "redirects": lambda: T("too many redirects", "za dużo przekierowań"),
        "space": lambda: T("not enough space on the server", "za mało miejsca na serwerze"),
        "disk": lambda: T("can't write to the server's disk", "nie da się zapisać na dysku serwera"),
    }.get(code, lambda: T("download failed", "pobieranie nie wyszło"))()


class FetchError(Exception):
    """`again`: worth another try later by itself."""

    def __init__(self, code, arg=None, again=False):
        super().__init__(code)
        self.code, self.arg, self.again = code, arg, again


def public_address(ip):
    a = ipaddress.ip_address(ip.split("%")[0])
    if a.version == 6:
        if a.ipv4_mapped:
            a = a.ipv4_mapped
        elif a.sixtofour:
            a = a.sixtofour
        elif a in NAT64:
            a = ipaddress.ip_address(int(a) & 0xFFFFFFFF)
    return a.is_global and not a.is_multicast


def check_url(url):
    """The address ready to be requested (spaces and accents escaped, no fragment), or FetchError."""
    url = str(url or "").strip()
    try:
        u = urllib.parse.urlsplit(url)
        host, port = u.hostname, u.port
        if u.scheme.lower() not in ("http", "https") or not host or len(url) > 8000 or re.search(r"[\x00-\x1f\x7f]", url):
            raise ValueError
        if ":" not in host:
            host = host.encode("idna").decode()
    except ValueError:  # UnicodeError too
        raise FetchError("url")
    if u.username is not None or u.password is not None:
        raise FetchError("login")
    host = f"[{host}]" if ":" in host else host
    return urllib.parse.urlunsplit((u.scheme.lower(), host + (f":{port}" if port else ""),
                                    urllib.parse.quote(u.path or "/", safe="/%:=&~+!$,;'@()*[]"),
                                    urllib.parse.quote(u.query, safe="/%:=&?~+!$,;'@()*[]"), ""))


def _dial(host, port, timeout):
    """A socket to `host`, only when all its addresses are public, to one of the addresses just checked."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as e:
        raise FetchError("dns", host, again=getattr(e, "errno", None) == socket.EAI_AGAIN)
    if not found or not all(public_address(f[4][0]) for f in found):
        raise FetchError("private")
    err = None
    for family, kind, proto, _, addr in found:
        s = socket.socket(family, kind, proto)
        s.settimeout(timeout)
        try:
            s.connect(addr)
            return s
        except OSError as e:
            s.close()
            err = e
    raise err


class _Http(http.client.HTTPConnection):
    def connect(self):
        self.sock = _dial(self.host, self.port, self.timeout)


class _Https(http.client.HTTPSConnection):
    def connect(self):
        s = _dial(self.host, self.port, self.timeout)
        try:
            self.sock = self._context.wrap_socket(s, server_hostname=self.host)
        except BaseException:
            s.close()
            raise


def open_url(url, headers):
    """GET with redirects, each hop checked like the first → (response, connection, final address)."""
    for _ in range(MAX_REDIRECTS + 1):
        url = check_url(url)
        u = urllib.parse.urlsplit(url)
        c = (_Https if u.scheme == "https" else _Http)(u.hostname, u.port, timeout=TIMEOUT)
        try:
            c.request("GET", u.path + (f"?{u.query}" if u.query else ""),
                      headers={"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity", **headers})
            r = c.getresponse()
        except BaseException:
            c.close()
            raise
        if r.status not in (301, 302, 303, 307, 308):
            return r, c, url
        where = r.getheader("Location")
        c.close()
        if not where:
            raise FetchError("http", r.status)
        try:  # http.client gives header bytes as latin-1
            where = where.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
        url = urllib.parse.urljoin(url, where)
    raise FetchError("redirects")


def pick_name(disposition, ctype, *urls):
    """The file's name: from Content-Disposition, else from the address; the type adds a missing extension.
    FetchError when nothing says it is a video."""
    names = []
    if disposition:
        try:
            disposition = disposition.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
        m = email.message.Message()
        m["Content-Disposition"] = disposition.replace("\r", " ").replace("\n", " ")
        names.append(m.get_filename() or "")
    names += [urllib.parse.unquote(urllib.parse.urlsplit(u).path).rsplit("/", 1)[-1] for u in urls]
    clean = []
    for n in names:
        try:
            clean.append(clean_name(n))
        except UploadError:
            pass
    for n in clean:
        if os.path.splitext(n)[1].lower() in VIDEO_EXT:
            return n
    ext = TYPES.get(ctype)
    if not ext:
        raise FetchError("type")
    return clean_name((clean[0] if clean else "video") + ext)


class Fetches:
    def __init__(self, uploads, path, log):
        self.uploads, self.path, self.log = uploads, path, log
        self.cond = threading.Condition()
        self.current = None  # id being downloaded now
        try:
            with open(path) as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            self.items = []
        for j in self.items:  # a restart in the middle: carry on
            if j["state"] in ("running", "waiting"):
                j.update(state="queued", next=0)

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="fetch").start()

    def _save(self):
        """Called with the lock held."""
        tmp = self.path + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.items, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    def _get(self, fid):
        return next((j for j in self.items if j["id"] == fid), None)

    # ---- API
    def add(self, url, device=None):
        try:
            url = check_url(url)
            try:  # a typed home address is refused at once; a name is looked up by the worker
                if not public_address(urllib.parse.urlsplit(url).hostname):
                    raise FetchError("private")
            except ValueError:
                pass
        except FetchError as e:
            raise UploadError(message(e.code, e.arg), 400)
        target, _ = self.uploads.dirs()
        with self.cond:
            j = next((j for j in self.items if j["url"] == url), None)
            if j:  # the same link twice: one download, a failed one starts again
                if j["state"] == "error":
                    j.update(state="queued", next=0, tries=0, error=None)
            else:
                if len(self.items) >= MAX_ITEMS:
                    raise UploadError(T("too many downloads waiting", "za dużo pobierań w kolejce"), 409)
                u = urllib.parse.urlsplit(url)
                j = {"id": secrets.token_hex(8), "url": url, "host": u.hostname, "dir": target, "device": device,
                     "name": urllib.parse.unquote(u.path).rstrip("/").rsplit("/", 1)[-1] or u.hostname,
                     "size": None, "check": None, "at": time.time(), "state": "queued", "error": None, "next": 0, "tries": 0}
                self.items.append(j)
                self.log("download from a link queued:", j["id"], "from", j["host"])
            self._save()
            self.cond.notify_all()
            return self._view(j)

    def _view(self, j):
        try:
            got = os.path.getsize(self._part(j))
        except OSError:
            got = 0
        err = j.get("error")
        return {"id": j["id"], "name": j["name"], "host": j["host"], "device": j["device"], "size": j["size"],
                "received": got, "rate": j.get("rate", 0) if j["state"] == "running" else 0, "at": j["at"],
                "state": j["state"], "error": message(*err) if err else None}

    def list(self):
        with self.cond:
            return [self._view(j) for j in self.items]

    def action(self, fid, action):
        if action not in ("retry", "remove"):
            raise UploadError(T("no such action", "nie ma takiej akcji"), 400)
        with self.cond:
            j = self._get(fid)
            if not j:
                raise UploadError(T("no such download", "nie ma takiego pobierania"), 404)
            if action == "retry":
                if j["state"] in ("error", "waiting"):
                    j.update(state="queued", next=0, tries=0, error=None)
            else:
                self.items.remove(j)  # the worker notices and deletes the part itself
                if self.current != fid:
                    self._drop(j)
            self._save()
            self.cond.notify_all()
        return {"ok": True}

    def active(self):
        """Names nothing, only says whether the computer should stay awake and not restart."""
        with self.cond:
            return self.current is not None

    # ---- the worker
    @staticmethod
    def _part(j):
        return os.path.join(j["dir"], STATE_DIR, f"link-{j['id']}.part")

    def _drop(self, j):
        try:
            os.remove(self._part(j))
        except OSError:
            pass

    def _loop(self):
        while True:
            with self.cond:
                now = time.time()
                todo = [j for j in self.items if j["state"] in ("queued", "waiting") and j["next"] <= now]
                if not todo:
                    later = [j["next"] - now for j in self.items if j["state"] == "waiting"]
                    self.cond.wait(max(1, min(later)) if later else None)
                    continue
                j = todo[0]
                j.update(state="running", error=None, rate=0)
                self.current = j["id"]
                self._save()
            self.step(j)

    def step(self, j):
        """One attempt at one download, with its outcome written down."""
        err = None
        try:
            self._download(j)
        except FetchError as e:
            err = e
        except ssl.SSLCertVerificationError:
            err = FetchError("tls")
        except (http.client.HTTPException, ssl.SSLError, ConnectionError, TimeoutError, socket.timeout):
            err = FetchError("net", again=True)
        except UploadError:
            err = FetchError("disk")
        except OSError as e:
            err = FetchError("space") if e.errno == errno.ENOSPC else FetchError("disk") if e.filename \
                else FetchError("net", again=True)
        except Exception as e:  # noqa: BLE001 (one odd site must not stop the queue)
            self.log("download from a link:", j["id"], repr(e))
            err = FetchError("other")
        with self.cond:
            self.current = None
            if j not in self.items:  # removed meanwhile
                self._drop(j)
                return
            if err is None:
                self.items.remove(j)
            elif err.again and j["tries"] < len(RETRY):
                j.update(state="waiting", next=time.time() + RETRY[j["tries"]], tries=j["tries"] + 1, error=[err.code, err.arg])
            else:
                j.update(state="error", error=[err.code, err.arg])
                self.log("download from a link failed:", j["id"], "from", j["host"], err.code, err.arg or "")
            try:
                self._save()
            except OSError as e:
                self.log("fetches.json:", e)

    def _download(self, j):
        part = self._part(j)
        if not os.path.isdir(j["dir"]):  # the disk isn't mounted: don't build the folder under its mount point
            raise FetchError("disk")
        os.makedirs(os.path.dirname(part), exist_ok=True)
        try:
            have = os.path.getsize(part)
        except OSError:
            have = 0
        head = {}
        if have and j.get("check"):
            head = {"Range": f"bytes={have}-", "If-Range": j["check"]}
        r, c, final = open_url(j["url"], head)
        try:
            if r.status == 416:  # nothing after `have`: complete already, or a different file now
                m = re.fullmatch(r"bytes \*/(\d+)", r.getheader("Content-Range") or "")
                if m and int(m.group(1)) == have == j["size"]:
                    return self._finish(j, part)
                self._drop(j)
                raise FetchError("net", again=True)
            if r.status in (408, 425, 429) or r.status >= 500:
                raise FetchError("http", r.status, again=True)
            if r.status not in (200, 206):
                raise FetchError("http", r.status)
            m = re.fullmatch(r"bytes (\d+)-\d+/(\d+)", r.getheader("Content-Range") or "") if r.status == 206 else None
            if r.status == 206 and not (m and int(m.group(1)) == have and int(m.group(2)) == j["size"]):
                self._drop(j)
                raise FetchError("net", again=True)
            if not m:
                have = 0
                ctype = (r.getheader("Content-Type") or "").split(";")[0].strip().lower()
                if ctype in ("text/html", "application/xhtml+xml"):
                    raise FetchError("page")
                name = pick_name(r.getheader("Content-Disposition"), ctype, final, j["url"])
                tag = r.getheader("ETag") or ""
                with self.cond:
                    j.update(name=name, size=r.length, check=tag if tag.startswith('"') else r.getheader("Last-Modified"))
                    self._save()
            self._receive(j, r, part, have, bool(m))
        finally:
            c.close()
        self._finish(j, part)

    def _receive(self, j, r, part, have, resume):
        total, got = j["size"], have
        t0, n0, checked = time.time(), got, -1
        with open(part, "ab" if resume else "wb") as f:
            while True:
                if got >> 26 != checked:  # at the start and every 64 MB: others write to this disk too
                    checked = got >> 26
                    if shutil.disk_usage(j["dir"]).free < RESERVE + (total - got if total else 0):
                        raise FetchError("space")
                b = r.read1(CHUNK)
                if not b:
                    break
                if got == 0 and re.match(rb"\s*(<!doctype html|<html)", b[:200], re.I):
                    raise FetchError("page")
                f.write(b)
                got += len(b)
                now = time.time()
                if now - t0 >= 2:
                    j.update(rate=int((got - n0) / (now - t0)), tries=0)
                    t0, n0 = now, got
                    f.flush()
                if j not in self.items:  # removed by somebody
                    return
        if total is not None and got != total:
            raise FetchError("net", again=True)
        if not got:
            raise FetchError("type")
        j["size"] = got

    def _finish(self, j, part):
        with self.cond:
            if j not in self.items:
                return
        name = self.uploads.take(part, j["name"], j["dir"], "l-" + j["id"], j["size"], j["device"], j["host"])
        self.log("downloaded from a link:", name, "→", j["dir"])
