"""Test only: mp_subflow's baseline + translation steps with a stand-in app, files in a temporary folder.
usage: flowtest.py video en.srt pl.srt workdir"""
import json, os, shutil, sys, time
sys.path.insert(0, "/tmp/rh/code")
import mp_subs
mp_subs.add_venv_path()
import mp_subflow, mp_subsync

video, en, pl, wd = sys.argv[1:5]
os.makedirs(wd, exist_ok=True)


class Tasks:
    @staticmethod
    def torrent_owned(p):
        return False


class App:
    cfg = {"subflow": {"whisper": "never"}}
    tasks = Tasks()
    subsync = mp_subsync.Store(wd, log=print)

    def save_cfg(self):
        print("  (config saved)", json.dumps(self.cfg.get("subflow")))

    def downloading_part(self, full):
        return None


app = App()
flow = mp_subflow.SubFlow(app, wd, print)
print("film language:", flow.film_language(video), "| audio track:", mp_subsync.audio_track(video))
e, p = os.path.join(wd, "film.en.srt"), os.path.join(wd, "film.pl.srt")
shutil.copy(en, e); shutil.copy(pl, p)
t = time.time()
print("baseline:", flow._prepare_baseline(video, e, "en", in_place=True), f"{time.time() - t:.1f} s")
b = flow.baseline(video)
print("  kept:", {k: (v if not isinstance(v, (list, dict)) else f"<{len(v)}>") for k, v in b.items()})
t = time.time()
r = flow.translate_file(video, p, in_place=True)
print("translation:", {k: v for k, v in r.items() if k not in ("cuts",)}, f"{time.time() - t:.1f} s")
print("store:", {k: v.get("by") for k, v in app.subsync.rec.items()})
flow.chosen("pl"); flow.chosen("pl")
print("target:", flow.target())
print("settings:", mp_subflow.set_settings(app, "subflow", {"snap": 0.3, "whisper": "always"})["subflow"]["snap"])
try:
    mp_subflow.set_settings(app, "subflow", {"whisper": "sometimes"})
except ValueError as x:
    print("refused:", x)
print("originals kept:", os.listdir(os.path.join(wd, "subs-originals", time.strftime("%Y-%m-%d"))))
