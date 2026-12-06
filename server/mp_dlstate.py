"""Downloads in the catalog (agent 1.34+, `features.catalog_downloads`): a title being downloaded shows up as
"downloading 34 %, ~12 min" on its page and its library tile, then as the title on the disk as soon as it is done.

A download is tied to a title by its IMDb id: the one the app sends with the magnet or the Internet Archive item (the
page it was started from), else the recognition's (mp_ident) when it is sure (confidence "high", not just a folder
remembered from an earlier choice). Downloads without an id stay in the torrent list only.

The entries are small and go whole with every catalog answer (`downloads`, also with `same: true` and in `delta`
answers): a progress change never bumps the catalog's version, so polling stays cheap. `GET /api/catalog/downloads`
returns the same list alone, for a page that watches one title more often.

When a torrent completes (any torrent, not only the app's), the catalog redoes the items under it (a file walked while
it was still downloading kept the size it was allocated with, so it would not be probed again) and walks the library
right away (`Library.invalidate()`), so the finished title appears within seconds instead of at the next walk.

Agent 1.34+ (`features.downloaded_notify`): every download a phone added gets a "Downloaded: <name>" notification on
that phone when it completes (`downloaded` in `GET /api/afterdl/mine`). An after download run for the same torrent
ends with its own "<name> ready", so such a download says so (`afterdl: true`) and the phone stays quiet; whether a run
was started is known only after the after download tick, hence `settle()` right after it.
"""
import os
import re
import threading
import time

import mp_ident
from mp_library import HIDDEN_TAGS, VIDEO_EXT, can_see, current_viewer

IMDB = re.compile(r"tt\d{7,9}")
SETTLE_MAX = 5 * 60   # after download not decided by then (a start retried): notify anyway
DONE_KEEP = 15 * 60   # a finished download stays in the list this long ("done", then the catalog item takes over)
CATCH_UP = 6 * 3600   # a job completed while the agent was down, added within this long, is caught up after a restart
LIST_TTL = 3          # seconds the client's torrent list is reused between requests
EPS_TTL = 20          # seconds a series torrent's per-episode progress is reused
STATES = {"Downloading": "downloading", "Queued": "queued", "Paused": "paused", "Checking": "checking",
          "Allocating": "checking", "Moving": "moving", "Error": "error", "Seeding": "done"}


def valid_imdb(x):
    x = str(x or "").strip()
    return x if IMDB.fullmatch(x) else None


def sure(g):
    """Whether a recognition (mp_ident.guess) is sure enough to tie a download to its IMDb id."""
    return bool(g) and bool(valid_imdb(g.get("imdb"))) and g.get("confidence") == "high" \
        and "your earlier choice" not in (g.get("why") or [])


def job_imdb(job):
    """(IMDb id, "app" | "guess") of a job, or (None, None). `imdb_off`: the user said it is no title (the magnet
    dialog's "Not a title"), so not even a sure recognition ties it to one."""
    if job.get("imdb_off"):
        return None, None
    if valid_imdb(job.get("imdb")):
        return job["imdb"], "app"
    for g in (job.get("guess"), job.get("auto_guess")):
        if sure(g):
            return g["imdb"], "guess"
    return None, None


def norm_eta(eta):
    try:
        eta = int(eta)
    except (TypeError, ValueError):
        return None
    return eta if eta > 0 else None  # Deluge: 0 = unknown, Transmission: -1 / -2


def state_of(t):
    if t["progress"] >= 100:
        return "done"
    return STATES.get(t.get("state"), "downloading")


class Downloads:
    def __init__(self, app, log):
        self.app, self.log = app, log
        self.lock = threading.Lock()
        self.seen = None      # torrent ids complete at the last tick (None: not yet looked)
        self.done = {}        # torrent id → when it completed (in memory: after a restart the catalog walks anyway)
        self.eps = {}         # torrent id → (time, [{season, episode, progress}])
        self._list = (0.0, [])
        self._settle = {}     # torrent id → when it completed, until after download decided about it

    # ---- the client's torrents

    def _torrents(self):
        now = time.time()
        with self.lock:
            if now - self._list[0] < LIST_TTL:
                return self._list[1]
        try:
            out = self.app.backend.list()
        except Exception:  # noqa: BLE001 — the client not answering: no downloads shown, the catalog still answers
            out = []
        with self.lock:
            self._list = (now, out)
        return out

    # ---- every ~20 s (SleepGuard)

    def tick(self, torrents):
        with self.lock:
            self._list = (time.time(), torrents)
        complete = {t["id"].lower() for t in torrents if t["progress"] >= 100}
        if self.seen is None:  # first look: what is complete now is the library as it was
            self.seen = complete
            # except the app's downloads that completed while the agent was restarting (agent 1.34.1): a recent job
            # this code saw downloading (`dl_seen`) and without `done_at` is caught up (catalog, "Downloaded"); any
            # other is only stamped, silently (older jobs completed long ago, before this code ran)
            now, late = time.time(), []
            for t in torrents:
                job = self.app.jobs.get(t["id"].lower()) if t["id"].lower() in complete else None
                if job is None or job.get("done_at"):
                    continue
                if job.get("dl_seen") and now - float(job.get("added") or 0) < CATCH_UP:
                    late.append(t)
                else:
                    self.app.jobs.set_meta(t["id"].lower(), done_at=float(job.get("added") or now))
            if late:
                self.completed(late)
        else:
            new = [t for t in torrents if t["id"].lower() in complete - self.seen]
            self.seen = complete
            if new:
                self.completed(new)
        for job in self.app.jobs.all():
            t = next((t for t in torrents if t["id"].lower() == job["id"]), None)
            if t is None or t["progress"] >= 100:
                continue
            if not job.get("dl_seen"):
                self.app.jobs.set_meta(job["id"], dl_seen=True)  # seen downloading: caught up after a restart
            if not job.get("imdb_off") and not valid_imdb(job.get("imdb")) and not sure(job.get("guess")) \
                    and "auto_guess" not in job:
                self._recognise(job, t)

    def completed(self, torrents):
        """Torrents that just completed: the catalog redoes what lies under them and walks the library now."""
        now = time.time()
        paths = []
        for t in torrents:
            self.done[t["id"].lower()] = now
            if self.app.jobs.get(t["id"].lower()) is not None:
                self.app.jobs.set_meta(t["id"].lower(), done_at=now)
                self._settle[t["id"].lower()] = now
            if t.get("save_path") and t.get("name"):
                paths.append(os.path.join(t["save_path"], t["name"]))
            self.log("download complete, catalog walks now:", t.get("name"))
        for k in [k for k, at in self.done.items() if now - at > DONE_KEEP]:
            self.done.pop(k, None)
        try:
            self.app.catalog.redo(paths)
        except Exception as e:  # noqa: BLE001 — a disk gone: the walk below still runs
            self.log("catalog: redo failed:", e)
        self.app.library.invalidate()

    def settle(self):
        """After the after download tick: completed downloads it decided about get `notify_at` (when the phone may
        say "Downloaded") and `afterdl_ready` (a run will say "<name> ready" instead)."""
        now = time.time()
        adl = getattr(self.app, "afterdl", None)
        for tid, at in list(self._settle.items()):
            decided = adl is None or adl.decided(tid)
            if not decided and now - at < SETTLE_MAX:
                continue
            ready = bool(adl is not None and adl.has_runs(tid))
            self.app.jobs.set_meta(tid, notify_at=now, afterdl_ready=ready)
            self._settle.pop(tid, None)

    def mine(self, device, since=0.0, until=None):
        """This device's downloads that completed in (since, until]: [{id, name, imdb, kind, at, afterdl, source}]."""
        until = time.time() if until is None else until
        out = []
        for job in self.app.jobs.all():
            at = job.get("notify_at")
            if not device or job.get("by") != device or not isinstance(at, (int, float)) or not since < at <= until:
                continue
            tt, _ = job_imdb(job)
            out.append({"id": job["id"], "name": job.get("name") or job["id"][:12], "imdb": tt,
                        "kind": self._kind(job, tt) if tt else None, "at": at, "afterdl": bool(job.get("afterdl_ready")),
                        "source": "archive" if job.get("torrent_url") else "magnet"})
        out.sort(key=lambda x: x["at"])
        return out[-20:]

    def _recognise(self, job, t):
        """A download without the app's IMDb id and without a sure recognition: recognised once by its name (and its
        files when the client has them), kept apart from `guess` (which after download and "Change" use)."""
        name = job.get("name") or t.get("name") or ""
        if not name or name.lower() == job["id"]:
            return  # a magnet without a name: the client shows the hash until the metadata arrives
        try:
            files = [(f["path"], f["size"]) for f in self.app.backend.files(job["id"])[1]] or None
        except Exception:  # noqa: BLE001
            files = None
        g = self.app.ident.guess(name, files)
        keep = {k: g.get(k) for k in ("imdb", "kind", "title", "year", "confidence", "why")}
        self.app.jobs.set_meta(job["id"], auto_guess=keep)

    # ---- entries

    def _kind(self, job, imdb):
        if job.get("kind") in ("movie", "series"):
            return job["kind"]
        for g in (job.get("guess"), job.get("auto_guess")):
            if g and g.get("imdb") == imdb and g.get("kind"):
                return g["kind"]
        return "movie"

    def _episodes(self, tid):
        """Per-episode progress of a series torrent: [{season, episode, progress}] (videos only, extras left out)."""
        now = time.time()
        hit = self.eps.get(tid)
        if hit and now - hit[0] < EPS_TTL:
            return hit[1]
        try:
            files = [f for f in self.app.backend.files(tid)[1]
                     if os.path.splitext(f["path"])[1].lower() in VIDEO_EXT and not mp_ident.is_extra(f["path"])]
        except Exception:  # noqa: BLE001 — no metadata yet, or the client not answering
            files = []
        rels = [f["path"].replace("\\", "/") for f in files]
        out = []
        for f, (se, ep) in zip(files, mp_ident.episode_nos(rels)):
            if ep is not None:
                out.append({"season": se, "episode": ep, "progress": f.get("progress", 0)})
        out.sort(key=lambda x: (x["season"] or 0, x["episode"]))
        with self.lock:  # requests run in parallel
            self.eps[tid] = (now, out)
            for k in [k for k, v in self.eps.items() if now - v[0] > 3600]:
                self.eps.pop(k, None)
        return out

    def _visible(self, t, roots, viewer):
        """A download into a library folder the asking device doesn't see is left out (a download outside the
        library folders is shown: the device sees the torrent list anyway)."""
        if viewer is None or not t or not t.get("save_path"):
            return True
        real = os.path.realpath(t["save_path"])
        for r in roots:
            rp = os.path.realpath(r["path"])
            if real == rp or real.startswith(rp + os.sep):
                return can_see(r, viewer) and not set(r["tags"]) & HIDDEN_TAGS
        return True

    def public(self, imdb=None):
        """Entries for the catalog answer: [{imdb, id, name, title, year, genres, kind, state, progress, eta, down_rate,
        size, added, source, imdb_from, server, season?, episode?, episodes?, done_at?, in_catalog?}], newest first.
        `title`/`year`/`genres` come from the IMDb index (null when it doesn't know the id)."""
        jobs = self.app.jobs.all()
        if not jobs:
            return []
        by_id = {t["id"].lower(): t for t in self._torrents()}
        viewer = current_viewer()
        try:
            roots = self.app.library.roots() if viewer is not None else []
        except Exception:  # noqa: BLE001
            roots = []
        now, out = time.time(), []
        rows = {}
        for job in jobs:
            tid = job["id"]
            t = by_id.get(tid)
            done_at = self.done.get(tid)
            if t is None and not (done_at and now - done_at < DONE_KEEP):
                continue  # removed from the client before it finished (cancelled), or finished long ago
            if t is not None and t["progress"] >= 100 and not done_at and self.seen is not None \
                    and tid not in self.seen and not job.get("done_at"):
                done_at = now  # completed since the last tick (up to ~20 s ago): "done" already, not gone (1.34.1)
            if t is not None and t["progress"] >= 100 and not (done_at and now - done_at < DONE_KEEP):
                continue  # complete before this agent started, or longer ago than DONE_KEEP
            tt, src = job_imdb(job)
            if not tt or (imdb and tt != imdb) or not self._visible(t, roots, viewer):
                continue
            kind = self._kind(job, tt)
            x = {"imdb": tt, "id": tid, "name": job.get("name") or (t or {}).get("name") or tid[:12], "kind": kind,
                 "state": state_of(t) if t else "done", "progress": t["progress"] if t else 100.0,
                 "eta": norm_eta(t.get("eta")) if t and t["progress"] < 100 else None,
                 "down_rate": t.get("down_rate", 0) if t else 0, "size": (t or {}).get("size"),
                 "added": job.get("added"), "source": "archive" if job.get("torrent_url") else "magnet",
                 "imdb_from": src, "server": self.app.cfg.get("id")}
            for k in ("season", "episode"):
                if isinstance(job.get(k), int):
                    x[k] = job[k]
            if kind == "series" and t is not None:
                eps = self._episodes(tid)
                if eps:
                    x["episodes"] = eps
            if x["state"] == "done":
                x["done_at"] = done_at
                x["in_catalog"] = self.app.catalog.has_imdb(tt)
            out.append(x)
        if out:
            try:
                idx = self.app.ident.index
                rows = idx.many([x["imdb"] for x in out]) if idx.db else {}
            except Exception:  # noqa: BLE001 — the index being rebuilt: the torrent's name stands in
                rows = {}
        for x in out:  # the title for a tile before the catalog has it
            r = rows.get(x["imdb"]) or {}
            x["title"], x["year"], x["genres"] = r.get("title"), r.get("year"), r.get("genres") or []
        out.sort(key=lambda x: -(x["added"] or 0))
        return out
