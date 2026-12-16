"""Test only: a translation fitted to a baseline, scored against Whisper-timed lines of the film's language.
usage: pl.py video en_orig.srt en_truth.srt pl.srt [out.srt]
Score: share of the translation's speech lines whose start is within 0.4 s (and 1 s) of a truth line start."""
import json, sys, time
sys.path.insert(0, "/tmp/rh/code")
import numpy as np
import mp_subs
mp_subs.add_venv_path()
import mp_rhythm, mp_retime, mp_subsync

video, en, truth, pl = sys.argv[1:5]
rd = lambda p: open(p, encoding="utf-8", errors="replace").read()
cfg = {}
lead = mp_retime.settings(cfg)["lead"]
T = np.sort(np.array([c[0] for c, w in zip(mp_retime.parse(rd(truth)), mp_rhythm.weights(mp_retime.parse(rd(truth)), 0.3)) if w >= 1]))
plc = mp_retime.parse(rd(pl))
wt = np.array(mp_rhythm.weights(plc, 0.3)) >= 1


def score(starts, shift=0.0):
    x = np.array(starts)[wt] + shift
    k = np.clip(np.searchsorted(T, x), 1, len(T) - 1)
    d = np.minimum(np.abs(T[k] - x), np.abs(T[k - 1] - x))
    return f"{(d <= 0.4).mean() * 100:4.0f}% ≤0.4 s, {(d <= 1).mean() * 100:4.0f}% ≤1 s"


print("  raw            ", score([c[0] for c in plc]))
sp = mp_subsync.speech(video)
g = mp_subsync.align(sp, [(c[0], c[1]) for c in plc])
print(f"  global fit     ", score([c[0] * g["ratio"] + g["offset"] for c in plc]), f"({g['verdict']}, z {g['z']})")
t0 = time.time()
_, base = mp_rhythm.retime(video, rd(en), cfg)
t1 = time.time()
text, s = mp_rhythm.translate(rd(pl), base, cfg)
t2 = time.time()
out = mp_retime.parse(text)
print(f"  rhythm baseline", score([c[0] for c in out], lead), f"(lift {s['lift']:.3f} {s['lifts']} chance {s['chance']:.3f} {s['hypothesis']}, scores {s['scores']}, base {base['verdict']}, {t1 - t0:.1f}+{t2 - t1:.1f} s)")
# with a perfect baseline (the truth itself, no original map)
text2, s2 = mp_rhythm.translate(rd(pl), {"onsets": list(T), "map": None}, cfg)
print(f"  truth baseline ", score([c[0] for c in mp_retime.parse(text2)], lead), f"(lift {s2['lift']:.3f} {s2['hypothesis']}, scores {s2['scores']})")
if len(sys.argv) > 5:
    open(sys.argv[5], "w").write(text)
