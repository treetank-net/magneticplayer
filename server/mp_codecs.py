"""Installing codecs for the agent itself (agent 1.41+, stage 4 of docs/plan-archive-tradeoff.md).

When this server's ffmpeg lacks SVT-AV1 or libvmaf, the owner can let the agent download a static ffmpeg build for
itself: BtbN FFmpeg-Builds (GPL, a release branch such as n8.1, from the newest dated `autobuild-*` release on GitHub,
so the URL doesn't change while it downloads). Only `ffmpeg`, `ffprobe` and the licence are unpacked, into
`~/.local/opt/ffmpeg-svt/<build>/bin`, with `bin` a symlink to it: the same folder and layout as the manual steps in
docs/install-and-maintenance.md ("AV1 with SVT-AV1"). No root, nothing changes for other programs: the agent puts that
`bin` first on its own PATH (os.environ, inherited by every ffmpeg/ffprobe it starts), now and at every start while
`magneticplayer.json` (the mark of an install made here) is next to it. A hand-made install in the same folder (no
mark) keeps working through the systemd drop-in as before and is never touched here.

Steps (one background thread, lowest processor priority): find the asset in the release listing, download it (resumed
from the `.part` after a break or a cancel), check its SHA-256 against the release's `checksums.sha256` (and against
the digest GitHub lists for the asset, when it lists one), unpack, run the new `ffmpeg -encoders` / `-filters` (must
have libsvtav1 and libvmaf), and when the graphics card encodes with the current ffmpeg, check that it still does with
the new one (a newer ffmpeg can need a newer NVIDIA driver: then the next older release branch is tried). Then the
agent switches to it: the encoder detection runs again and the Profiler sees a changed ffmpeg and measures again.
Encodes already running keep the ffmpeg they started with.

Linux x86_64 (and arm64, untried) only; elsewhere the status says "not supported yet".
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request

from mp_core import ApiError
from mp_i18n import T

BASE_DIR = os.path.expanduser("~/.local/opt/ffmpeg-svt")
MARK = "magneticplayer.json"
API_URL = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases?per_page=10"
SOURCE = {"name": "BtbN/FFmpeg-Builds", "url": "https://github.com/BtbN/FFmpeg-Builds", "license": "GPL"}
NEED = ("libsvtav1", "libvmaf")
ARCH = {"x86_64": "linux64", "amd64": "linux64", "aarch64": "linuxarm64", "arm64": "linuxarm64"}
TRIES = 2          # release branches tried, newest first (the second when the card's driver is too old for the first)
SPACE = 8          # free space needed: this many times the download (ffmpeg + ffprobe unpacked are ~6x the archive)
KEEP = ("bin/ffmpeg", "bin/ffprobe", "LICENSE.txt")
STATES = ("idle", "resolving", "downloading", "verifying", "unpacking", "checking", "done", "error", "cancelled")


class Cancelled(Exception):
    pass


class Failed(Exception):
    """A step failed: `msg` in plain words for the owner, `detail` the technical reason."""

    def __init__(self, msg, detail=None):
        super().__init__(msg)
        self.detail = detail


def target():
    """The build's platform tag ("linux64", "linuxarm64") or None where installing isn't supported."""
    if not sys.platform.startswith("linux"):
        return None
    return ARCH.get(platform.machine().lower())


def asset_rx(tag):
    """Assets of a release branch (nX.Y), static GPL build: e.g. ffmpeg-n8.1.4-41-gffe6cbcbb3-linux64-gpl-8.1.tar.xz."""
    return re.compile(rf"^ffmpeg-n(\d+)\.(\d+)[^/]*-{re.escape(tag)}-gpl-\1\.\2\.tar\.xz$")


def pick_assets(releases, tag):
    """From a GitHub release listing: (release tag, checksums URL, [asset, …] newest branch first) of the newest dated
    `autobuild-*` release that has both a checksum file and a build for `tag`; None when there is none.
    An asset: {"name", "url", "size", "digest" (hex or None), "branch" (major, minor)}."""
    rx = asset_rx(tag)
    for rel in releases or []:
        if not str(rel.get("tag_name", "")).startswith("autobuild-") or rel.get("draft") or rel.get("prerelease"):
            continue
        assets = rel.get("assets") or []
        sums = next((a for a in assets if a.get("name") == "checksums.sha256"), None)
        found = []
        for a in assets:
            m = rx.match(a.get("name") or "")
            if not m:
                continue
            dg = str(a.get("digest") or "")
            found.append({"name": a["name"], "url": a.get("browser_download_url"), "size": int(a.get("size") or 0),
                          "digest": dg[7:].lower() if dg.startswith("sha256:") else None,
                          "branch": (int(m.group(1)), int(m.group(2)))})
        if sums and found:
            found.sort(key=lambda a: a["branch"], reverse=True)
            return rel["tag_name"], sums.get("browser_download_url"), found
    return None


def checksum_of(text, name):
    """The SHA-256 of `name` in a `sha256sum` listing, or None."""
    for line in (text or "").splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[1].lstrip("*") == name and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            return parts[0].lower()
    return None


def facts_of(ffmpeg, run=subprocess.run):
    """{"version", "encoders": [video encoder names], "vmaf": bool} of an ffmpeg binary (a path or "ffmpeg")."""
    out = {"version": None, "encoders": [], "vmaf": False}
    try:
        v = run([ffmpeg, "-hide_banner", "-version"], capture_output=True, text=True, timeout=30).stdout
        out["version"] = (v.splitlines() or [""])[0].replace("ffmpeg version ", "").split(" ")[0] or None
        e = run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30).stdout
        out["encoders"] = sorted({m.group(1) for m in re.finditer(r"^ V\S*\s+(\S+)", e, re.M)})
        fl = run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30).stdout
        out["vmaf"] = bool(re.search(r"\blibvmaf\b", fl))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return out


def missing_of(facts):
    out = []
    if "libsvtav1" not in (facts.get("encoders") or []):
        out.append("libsvtav1")
    if not facts.get("vmaf"):
        out.append("libvmaf")
    return out


def path_first(bindir):
    """Puts `bindir` first on this process's PATH (every ffmpeg the agent starts looks it up there)."""
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and os.path.normpath(p) != os.path.normpath(bindir)]
    os.environ["PATH"] = os.pathsep.join([bindir, *parts])


def path_drop(bindir):
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and os.path.normpath(p) != os.path.normpath(bindir)]
    os.environ["PATH"] = os.pathsep.join(parts)


def _low_priority():
    """This thread only, at the lowest processor and disk priority (Linux: nice is per thread)."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)
    except (AttributeError, OSError):
        pass


class Codecs:
    """`on_change()` runs after the agent's ffmpeg changed (installed or removed). `card_check(ffmpeg)` → None when the
    graphics card encodes with that ffmpeg as it does with the current one (or there is no card encoder), else the
    reason it doesn't."""

    def __init__(self, log, on_change=None, card_check=None, base=BASE_DIR, api_url=API_URL, urlopen=None,
                 run=subprocess.run):
        self.log, self.on_change, self.card_check = log, on_change or (lambda: None), card_check or (lambda ff: None)
        self.base, self.api_url, self.run = base, api_url, run
        self.urlopen = urlopen or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout))
        self.lock = threading.Lock()
        self.thread = None
        self.cancel_ev = threading.Event()
        self.job = self._job("idle")
        self._facts = None

    @staticmethod
    def _job(state):
        return {"state": state, "asset": None, "release": None, "done_bytes": 0, "total_bytes": 0, "progress": None,
                "error": None, "detail": None, "started": None, "finished": None}

    # ---- where things are

    def bindir(self):
        return os.path.join(self.base, "bin")

    def mark(self):
        """The record of an install made here, or None."""
        try:
            with open(os.path.join(self.base, MARK)) as f:
                d = json.load(f)
            return d if isinstance(d, dict) and d.get("dir") else None
        except (OSError, ValueError):
            return None

    def _local_ffmpeg(self):
        p = os.path.join(self.bindir(), "ffmpeg")
        return p if os.path.isfile(p) and os.access(p, os.X_OK) else None

    def use_at_start(self):
        """At agent start: an ffmpeg installed here goes first on the agent's PATH."""
        if target() and self.mark() and self._local_ffmpeg():
            path_first(self.bindir())
            self.log(f"codecs: using the ffmpeg installed by the agent in {self.bindir()}")

    def current(self):
        """The ffmpeg the agent runs now: {"path", "version", "svtav1", "vmaf", "local"} (kept while the file is the same)."""
        path = shutil.which("ffmpeg")
        real = os.path.realpath(path) if path else None
        try:
            key = (real, os.stat(real).st_mtime) if real else None
        except OSError:
            key = None
        if not self._facts or self._facts[0] != key:
            f = facts_of(path, self.run) if path else {"version": None, "encoders": [], "vmaf": False}
            self._facts = (key, f)
        f = self._facts[1]
        local = bool(real and self.mark() and real.startswith(os.path.realpath(self.base) + os.sep))
        return {"path": path, "version": f["version"], "svtav1": "libsvtav1" in f["encoders"], "vmaf": f["vmaf"],
                "local": local}, f

    # ---- status and actions

    def status(self):
        tag = target()
        cur, facts = self.current()
        miss = missing_of(facts)
        mk = self.mark()
        inst = None
        if mk:
            inst = {"by": "agent", "dir": self.base, "version": mk.get("version"), "asset": mk.get("asset"),
                    "release": mk.get("release"), "installed_at": mk.get("installed_at"), "active": cur["local"]}
        elif os.path.exists(self.bindir()):
            inst = {"by": "hand", "dir": self.base, "version": None, "asset": None, "release": None,
                    "installed_at": None, "active": bool(cur["path"] and os.path.realpath(cur["path"]).startswith(
                        os.path.realpath(self.base) + os.sep))}
        job = dict(self.job)
        running = job["state"] in ("resolving", "downloading", "verifying", "unpacking", "checking")
        out = {"supported": bool(tag), "reason": None if tag else T(
                   "installing codecs from the app works on Linux (x86_64) only for now",
                   "instalacja koderów z aplikacji działa na razie tylko na Linuksie (x86_64)"),
               "platform": f"{sys.platform}-{platform.machine().lower()}", "ffmpeg": cur, "missing": miss,
               "installed": inst, "source": SOURCE, "adds": list(NEED),
               "can_install": bool(tag) and not running and (not inst or inst["by"] == "agent"),
               "can_remove": bool(mk) and not running, "job": job}
        job["step"] = self._step_text(job["state"])
        return out

    @staticmethod
    def _step_text(state):
        return {
            "resolving": T("Looking for the build…", "Szukam wydania…"),
            "downloading": T("Downloading…", "Pobieram…"),
            "verifying": T("Checking the checksum…", "Sprawdzam sumę kontrolną…"),
            "unpacking": T("Unpacking…", "Rozpakowuję…"),
            "checking": T("Checking the encoders…", "Sprawdzam kodery…"),
            "done": T("Installed: the server measures its encoders again.", "Zainstalowane: serwer mierzy kodery od nowa."),
            "error": T("The install failed.", "Instalacja się nie udała."),
            "cancelled": T("Cancelled (the download resumes where it stopped).", "Anulowane (pobieranie wznowi się od miejsca przerwania)."),
        }.get(state)

    def action(self, b):
        what = (b or {}).get("action")
        if what == "install":
            self.install()
        elif what == "cancel":
            self.cancel()
        elif what == "remove":
            self.remove()
        else:
            raise ApiError(T("action must be install, cancel or remove", "action to install, cancel albo remove"), 400)
        return self.status()

    def install(self):
        if not target():
            raise ApiError(T("installing codecs from the app works on Linux (x86_64) only for now",
                             "instalacja koderów z aplikacji działa na razie tylko na Linuksie (x86_64)"), 409)
        with self.lock:
            if self.thread and self.thread.is_alive():
                return
            if os.path.exists(self.bindir()) and not self.mark():
                raise ApiError(T(f"an ffmpeg installed by hand is already in {self.base}: update it by hand",
                                 f"w {self.base} jest już ffmpeg zainstalowany ręcznie: zaktualizuj go ręcznie"), 409)
            self.cancel_ev.clear()
            self.job = self._job("resolving")
            self.job["started"] = int(time.time())
            self.thread = threading.Thread(target=self._run, daemon=True, name="codecs-install")
            self.thread.start()

    def cancel(self):
        self.cancel_ev.set()

    def remove(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ApiError(T("an install is running: cancel it first", "trwa instalacja: najpierw ją anuluj"), 409)
            mk = self.mark()
            if not mk:
                raise ApiError(T("there is no ffmpeg installed by the agent", "nie ma ffmpeg zainstalowanego przez agenta"), 409)
            path_drop(self.bindir())
            for p in (os.path.join(self.base, MARK), self.bindir()):
                if os.path.islink(p) or os.path.isfile(p):
                    os.remove(p)
            d = os.path.join(self.base, os.path.basename(mk["dir"]))
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
            shutil.rmtree(os.path.join(self.base, "dl"), ignore_errors=True)
            try:
                os.rmdir(self.base)  # only when nothing else is left
            except OSError:
                pass
            self.job = self._job("idle")
            self._facts = None
        self.log("codecs: the ffmpeg installed by the agent was removed; back to the system one")
        self.on_change()

    # ---- the install

    def _get(self, url, timeout=60, headers=None):
        req = urllib.request.Request(url, headers={"User-Agent": "magneticplayer-agent", **(headers or {})})
        return self.urlopen(req, timeout)

    def _run(self):
        _low_priority()
        j = self.job
        try:
            self._install()
            j["state"] = "done"
        except Cancelled:
            j["state"] = "cancelled"
            self.log("codecs: install cancelled")
        except Failed as e:
            j.update(state="error", error=str(e), detail=e.detail)
            self.log(f"codecs: install failed: {e} ({e.detail})")
        except Exception as e:  # noqa: BLE001 — the owner sees it, the agent goes on
            j.update(state="error", error=T("The install failed.", "Instalacja się nie udała."), detail=repr(e))
            self.log(f"codecs: install failed: {e!r}")
        j["finished"] = int(time.time())

    def _install(self):
        j = self.job
        tag = target()
        try:
            with self._get(self.api_url, 30, {"Accept": "application/vnd.github+json"}) as r:
                releases = json.loads(r.read())
        except (OSError, ValueError) as e:
            raise Failed(T("GitHub didn't answer with the list of builds", "GitHub nie podał listy wydań"), repr(e)) from None
        found = pick_assets(releases if isinstance(releases, list) else [], tag)
        if not found:
            raise Failed(T("no static ffmpeg build for this computer in the newest releases",
                           "w najnowszych wydaniach nie ma statycznego ffmpeg dla tego komputera"), f"{SOURCE['url']} {tag}")
        rel, sums_url, assets = found
        j["release"] = rel
        try:
            with self._get(sums_url, 30) as r:
                sums = r.read().decode("utf-8", "replace")
        except OSError as e:
            raise Failed(T("couldn't download the release's checksums", "nie udało się pobrać sum kontrolnych wydania"), repr(e)) from None
        dl = os.path.join(self.base, "dl")
        os.makedirs(dl, exist_ok=True)
        reasons = []
        for a in assets[:TRIES]:
            self._check_cancel()
            want = checksum_of(sums, a["name"])
            if not want:
                raise Failed(T("the release lists no checksum for the build", "wydanie nie podaje sumy kontrolnej tej wersji"), a["name"])
            if a["digest"] and a["digest"] != want:
                raise Failed(T("the build's checksums disagree", "sumy kontrolne wersji się nie zgadzają"),
                             f"{a['name']}: checksums.sha256 {want}, GitHub {a['digest']}")
            free = shutil.disk_usage(self.base).free
            if a["size"] and free < a["size"] * SPACE:
                raise Failed(T(f"not enough free space: {a['size'] * SPACE >> 20} MB needed",
                               f"za mało wolnego miejsca: potrzeba {a['size'] * SPACE >> 20} MB"), f"{self.base}: {free >> 20} MB free")
            j.update(asset=a["name"], total_bytes=a["size"], done_bytes=0, progress=0)
            path = self._download(a, dl)
            j["state"] = "verifying"
            got = self._sha256(path)
            if got != want:
                os.remove(path)  # a broken download: the next try starts over
                raise Failed(T("the download doesn't match its checksum (try again)",
                               "pobrany plik nie zgadza się z sumą kontrolną (spróbuj jeszcze raz)"), f"{a['name']}: {got} != {want}")
            j["state"] = "unpacking"
            d = self._unpack(path)
            j["state"] = "checking"
            ff = os.path.join(d, "bin", "ffmpeg")
            facts = facts_of(ff, self.run)
            miss = missing_of(facts)
            if miss:
                shutil.rmtree(d, ignore_errors=True)
                raise Failed(T("the downloaded ffmpeg lacks " + ", ".join(miss), "pobrany ffmpeg nie ma " + ", ".join(miss)),
                             f"{a['name']}: {facts.get('version')}")
            why = self.card_check(ff)
            if why:
                reasons.append(f"{a['name']}: {why}")
                self.log(f"codecs: {a['name']} doesn't drive the graphics card ({why}); trying an older branch")
                shutil.rmtree(d, ignore_errors=True)
                os.remove(path)
                continue
            self._activate(d, a, rel, facts, want)
            os.remove(path)
            return
        raise Failed(T("the graphics card doesn't encode with the new ffmpeg (its driver may be too old)",
                       "karta graficzna nie koduje z nowym ffmpeg (sterownik może być za stary)"), "; ".join(reasons))

    def _check_cancel(self):
        if self.cancel_ev.is_set():
            raise Cancelled()

    def _download(self, a, dl):
        """Downloads an asset into `dl`, resuming its `.part`; other `.part` files (older builds) are dropped."""
        j = self.job
        j["state"] = "downloading"
        final = os.path.join(dl, a["name"])
        part = final + ".part"
        for f in os.listdir(dl):
            if f.endswith(".part") and f != os.path.basename(part):
                os.remove(os.path.join(dl, f))
        if os.path.exists(final) and (not a["size"] or os.path.getsize(final) == a["size"]):
            j.update(done_bytes=os.path.getsize(final), progress=100)
            return final
        errors = 0
        while True:
            self._check_cancel()
            have = os.path.getsize(part) if os.path.exists(part) else 0
            if a["size"] and have >= a["size"]:
                break
            try:
                with self._get(a["url"], 60, {"Range": f"bytes={have}-"} if have else None) as r:
                    status = getattr(r, "status", None) or r.getcode()
                    if have and status != 206:
                        have = 0  # the server sends the whole file: start over
                    total = have + int(r.headers.get("Content-Length") or 0) if status in (200, 206) else a["size"]
                    if total:
                        j["total_bytes"] = total
                    with open(part, "ab" if have else "wb") as f:
                        done = have
                        while chunk := r.read(1 << 18):
                            f.write(chunk)
                            done += len(chunk)
                            j["done_bytes"] = done
                            if j["total_bytes"]:
                                j["progress"] = min(99, int(done * 100 / j["total_bytes"]))
                            if self.cancel_ev.is_set():
                                raise Cancelled()
                if not a["size"]:
                    break
            except (OSError, urllib.error.URLError) as e:
                errors += 1
                if errors >= 4:
                    raise Failed(T("the download keeps breaking off (try again later)",
                                   "pobieranie ciągle się przerywa (spróbuj później)"), repr(e)) from None
                self.cancel_ev.wait(5 * errors)
        os.replace(part, final)
        j["progress"] = 100
        return final

    @staticmethod
    def _sha256(path):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
        return h.hexdigest()

    def _unpack(self, path):
        """Unpacks ffmpeg, ffprobe and the licence into `base/<build>` (a fresh name next to any older folder)."""
        name = os.path.basename(path)[:-len(".tar.xz")]
        dest = os.path.join(self.base, name)
        k = 1
        while os.path.exists(dest):
            dest = os.path.join(self.base, f"{name}.{k}")
            k += 1
        tmp = dest + ".unpack"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        try:
            with tarfile.open(path, "r:xz") as tf:
                for m in tf:
                    self._check_cancel()
                    parts = m.name.split("/", 1)
                    if len(parts) != 2 or parts[1] not in KEEP:
                        continue
                    if not m.isfile() or m.name.startswith("/") or ".." in m.name.split("/"):
                        raise Failed(T("the archive looks wrong", "archiwum wygląda podejrzanie"), m.name)
                    out = os.path.join(tmp, parts[1])
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    src = tf.extractfile(m)
                    with open(out, "wb") as f:
                        shutil.copyfileobj(src, f, 1 << 20)
                    os.chmod(out, 0o755 if parts[1].startswith("bin/") else 0o644)
            if not os.path.isfile(os.path.join(tmp, "bin", "ffmpeg")):
                raise Failed(T("the archive has no ffmpeg", "w archiwum nie ma ffmpeg"), os.path.basename(path))
            os.replace(tmp, dest)
        except (tarfile.TarError, EOFError, OSError) as e:
            raise Failed(T("couldn't unpack the build", "nie udało się rozpakować wersji"), repr(e)) from None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return dest

    def _activate(self, d, a, rel, facts, sha):
        """`base/bin` → the new build, the mark written, the agent's PATH and encoder detection switched to it; an older
        build installed here is removed (running encodes keep their open binary)."""
        old = self.mark()
        link = self.bindir()
        tmp = link + ".new"
        if os.path.lexists(tmp):
            os.remove(tmp)
        os.symlink(os.path.join(os.path.basename(d), "bin"), tmp)
        os.replace(tmp, link)
        mk = {"dir": d, "asset": a["name"], "release": rel, "version": facts.get("version"),
              "sha256": sha, "installed_at": int(time.time()), "source": SOURCE["url"]}
        mtmp = os.path.join(self.base, MARK + ".tmp")
        with open(mtmp, "w") as f:
            json.dump(mk, f, indent=1)
        os.replace(mtmp, os.path.join(self.base, MARK))
        if old and os.path.normpath(old.get("dir", "")) != os.path.normpath(d):
            od = os.path.join(self.base, os.path.basename(old["dir"]))
            if os.path.isdir(od):
                shutil.rmtree(od, ignore_errors=True)
        path_first(link)
        self._facts = None
        self.log(f"codecs: installed {a['name']} from {rel} ({facts.get('version')}); the agent uses it now")
        self.on_change()
