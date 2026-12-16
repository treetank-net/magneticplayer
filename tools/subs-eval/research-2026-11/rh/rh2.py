"""Test only: mp_rhythm.retime against a Whisper-timed truth (same lines, same order).
usage: rh2.py video orig.srt truth.srt [out.srt]"""
import json, sys, time
sys.path.insert(0, "/tmp/rh/code")
import numpy as np
import mp_subs
mp_subs.add_venv_path()
import mp_rhythm, mp_retime

video, orig, truth = sys.argv[1:4]
cfg = json.loads(sys.argv[5]) if len(sys.argv) > 5 else {}
t0 = time.time()
text, s = mp_rhythm.retime(video, open(orig, encoding="utf-8", errors="replace").read(), cfg)
secs = time.time() - t0
if len(sys.argv) > 4 and sys.argv[4] != "-":
    open(sys.argv[4], "w").write(text)
out = mp_retime.parse(text)
tru = mp_retime.parse(open(truth, encoding="utf-8", errors="replace").read())
cues = mp_retime.parse(open(orig, encoding="utf-8", errors="replace").read())
shift = mp_retime.settings(cfg)["lead"] + mp_rhythm.settings(cfg)["onset_lag"]
assert len(out) == len(tru) == len(cues), (len(out), len(tru), len(cues))
wt = np.array(mp_rhythm.weights(cues, 0.3))
err = np.array([o[0] + shift - t[0] for o, t in zip(out, tru)])[wt >= 1]
print(f"{s['verdict']:6} disagree {s['disagree']:.3f} sharp {s['sharp']:.3f} | tempo {s['tempo']:+.3f}% cuts {len(s['cuts'])} "
      f"{secs:.1f} s | median |err| {np.median(np.abs(err)):.2f} s, signed {np.median(err):+.2f}, 90% {np.percentile(np.abs(err), 90):.2f}, "
      f">1 s {(np.abs(err) > 1).mean() * 100:.1f}%, >2 s {(np.abs(err) > 2).mean() * 100:.1f}%, late >0.5 s {(err > 0.5).mean() * 100:.1f}%")
