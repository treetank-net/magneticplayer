"""Archive encoding by time, quality and space in the task manager (agent 1.39+, docs/plan-archive-tradeoff.md):
the server's profile of its encoders, the trade-off for a selection, and the encode setting chosen from it."""
import os

import mp_i18n
import mp_idle
import mp_tradeoff
from mp_i18n import T
from mp_tasks_common import MIN_SAVING, OLD_GROWTH, PROFILES, TaskError, _audio_kbps, _audio_keep


class TradeoffMixin:
    profiler = None
    profiling = False  # a profile point runs now: the running encode is stopped (_govern)

    def init_tradeoff(self, path, start=True):
        self.profiler = mp_tradeoff.Profiler(path, self._library_videos, self._profile_pause,
                                             lambda: not self.streaming(), self._encode_threads, self.log)
        if start:
            self.profiler.start()

    def _library_videos(self):
        roots = {r["id"]: r for r in self._job_roots()}
        with self.flock:
            facts = list(self.facts.values())
        return [(os.path.join(roots[f["root_id"]]["path"], f["rel"]), f.get("info") or {}) for f in facts
                if f.get("root_id") in roots and (f.get("info") or {}).get("video")]

    def _profile_pause(self, on):
        self.profiling = bool(on)

    def _encode_threads(self):
        """(processors a background encode uses, their list or None): the same limit the real encodes have."""
        cap = self._cpu_cap()
        return (len(cap), cap) if cap else (mp_idle.cpu_count(), None)

    def _need_profiler(self):
        if not self.profiler:
            raise TaskError(T("the encoder profile isn't available on this server", "profil koderów nie jest dostępny na tym serwerze"), 409)
        return self.profiler

    def encode_profile(self):
        return self._need_profiler().status()

    def encode_profile_action(self, b):
        what = (b or {}).get("action")
        if what not in ("start", "pause", "reset"):
            raise TaskError(T("action must be start, pause or reset", "action to start, pause albo reset"))
        return self._need_profiler().action(what)

    def tradeoff(self, scope=None, o=None):
        """The selection's totals and every encoder point's time and curve (GET /api/encode/tradeoff)."""
        o = dict(o or {})
        prof = self._need_profiler()
        model = prof.model()
        m = self._matcher(scope)
        roots = {r["id"]: r for r in self._job_roots()}
        with self.flock:
            facts = list(self.facts.values())
        ctx = {"torrents": self._torrents_soft(), "enc": "cpu", "check": None}
        # the codec only decides what is skipped as already efficient; "_all": no "little to gain" skip here, the
        # curve below leaves such files as they are, file by file, as the plan will
        pick = dict(o, codec="av1", quality="balanced", _all=True)
        sel, size, secs = [], 0, 0.0
        for f in facts:
            r = roots.get(f.get("root_id"))
            if not r or not m.match(r, f["rel"]):
                continue
            full = os.path.join(r["path"], f["rel"])
            c = self._pick("encode", f, full, pick, ctx)
            if not c or not c.get("item"):
                continue
            info, it = f.get("info") or {}, c["item"]
            mode = PROFILES[it["profile"]]["audio"]
            audio = sum(_audio_kbps(a, mode) for a in _audio_keep(info, mode)) * 1000 / 8 * (info.get("duration") or 0)
            grow = it.get("old_format") or it.get("compat")
            sel.append((px_seconds(info, it["to_height"]), f["size"], audio, OLD_GROWTH if grow else 1 - MIN_SAVING))
            size += f["size"]
            secs += info.get("duration") or 0
        pts = model.tradeoff_files(sel) if sel else []
        files = len(sel)
        pxs = sum(x[0] for x in sel)
        st = prof.status()
        return {"files": files, "size": size, "hours": round(secs / 3600, 1), "px_seconds": int(pxs),
                "points": pts, "default": mp_tradeoff.DEFAULT, "threads": model.threads,
                "profile": {"state": st["state"], "done_points": st["done_points"], "total_points": st["total_points"],
                            "complete": st["complete"], "stale": st["stale"]},
                "scope_label": m.label(mp_i18n.lang())}

    def encode_setting(self, s):
        """Validated `setting` of an encode plan: {"point", "q"} → (point id, quality, codec, "cpu"/"gpu")."""
        if not isinstance(s, dict):
            raise TaskError(T("setting must be an object", "setting to obiekt"))
        pid = s.get("point")
        prof = self._need_profiler()
        if pid not in mp_tradeoff.POINTS or pid not in prof.points():
            raise TaskError(T("this server has no such encoder setting", "ten serwer nie ma takiego ustawienia kodera"))
        try:
            q = int(s.get("q", s.get("crf")))
        except (TypeError, ValueError):
            raise TaskError(T("setting.q must be a number", "setting.q to liczba")) from None
        if not 0 <= q <= 63:
            raise TaskError(T("setting.q must be 0-63", "setting.q to 0-63"))
        f = mp_tradeoff.family(pid)
        return pid, q, f["codec"], "gpu" if f["hw"] else "cpu"

    def setting_cost(self, pid, q, info, to_h, audio_bytes_s=0):
        """(estimated bytes, seconds of work) of one file with a point (the model, calibrated when measured)."""
        model = self.profiler.model() if self.profiler else mp_tradeoff.Model([pid])
        pxs = px_seconds(info, to_h)
        dur = info.get("duration") or 0
        return int(pxs * model.bytes_pxs(pid, model.vmaf_for(pid, q)) + dur * audio_bytes_s), pxs * model.work_pxs(pid)


def px_seconds(info, to_h):
    """Pixels × seconds of a video after its picture is scaled to height `to_h` (width keeps the aspect)."""
    v = info.get("video") or {}
    w, h = v.get("width") or 0, v.get("height") or 0
    if not h:
        return 0.0
    to_h = to_h or h
    return (w * to_h / h) * to_h * (info.get("duration") or 0)

