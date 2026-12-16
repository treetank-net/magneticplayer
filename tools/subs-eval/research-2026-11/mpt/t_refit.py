"""Offline: fit_subs on an incomplete film → pending + queued; refit_due fits it once complete; job errors."""
import json
import os
import sys
import tempfile
import threading
import time
import types

sys.path.insert(0, sys.argv[1])
d = tempfile.mkdtemp()
os.environ["MAGNETICPLAYER_CONFIG"] = os.path.join(d, "config.json")
import magneticplayer_agent as ag  # noqa: E402
import mp_subs  # noqa: E402

video = os.path.join(d, "film.mp4")
open(video, "wb").write(b"x")
open(os.path.join(d, "film.en.srt"), "w").write("1\n00:00:01,000 --> 00:00:02,000\nhi\n")

state = {"incomplete": True}
fitted = []
App = ag.App
a = types.SimpleNamespace()
for n in ("fit_subs", "refit_later", "refit_waiting", "_refit_save", "refit_due"):
    setattr(a, n, getattr(App, n).__get__(a))
a.refit_path, a.refit_lock, a.refit_busy, a.refit = os.path.join(d, "subs-refit.json"), threading.Lock(), False, {}
a.downloading_part = lambda full: ("tid", 0) if state["incomplete"] else None
a.tasks = types.SimpleNamespace(torrent_owned=lambda p: False)
a.mpv = types.SimpleNamespace(running=lambda: False)
a.subsync = types.SimpleNamespace(fit=lambda full, path, change: fitted.append(path) or
                                  {"verdict": "good", "z": 9.0, "ratio": 1.0, "offset": 0.0, "changed": False,
                                   "name": os.path.basename(path)})

r = a.fit_subs(video, "film.en.srt")
print("incomplete:", r)
print("waiting:", a.refit_waiting(video), json.load(open(a.refit_path)))
a.refit_due()
print("still downloading, fitted:", fitted)
state["incomplete"] = False
a.refit_due()
for _ in range(50):
    if not a.refit_busy:
        break
    time.sleep(0.1)
print("complete, fitted:", [os.path.basename(p) for p in fitted], "queue:", a.refit, json.load(open(a.refit_path)))

# jobs: an unexpected error → plain words + detail; the agent's own error → as is
s = mp_subs.Subtitles.__new__(mp_subs.Subtitles)
s.jobs, s.lock = {}, threading.Lock()
j1 = s.start_job(lambda job: {}["x"], "download")
j2 = s.start_job(lambda job: (_ for _ in ()).throw(ag.ApiError("no such subtitles", 404)), "download")
time.sleep(0.5)
print("unexpected:", {k: s.jobs[j1].get(k) for k in ("error", "detail")})
print("own:", {k: s.jobs[j2].get(k) for k in ("error", "detail")})
