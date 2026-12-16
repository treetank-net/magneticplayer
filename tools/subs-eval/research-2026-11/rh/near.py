"""Test only: share of a subtitle file's speech lines whose start (+ shift) is within 0.4 s / 1 s of a truth line start.
usage: near.py file.srt shift truth.srt [truth2.srt ...]"""
import sys
sys.path.insert(0, "/tmp/rh/code")
import numpy as np
import mp_retime, mp_rhythm

rd = lambda p: mp_retime.parse(open(p, encoding="utf-8", errors="replace").read())
c = rd(sys.argv[1]); shift = float(sys.argv[2])
T = np.sort(np.concatenate([[x[0] for x in rd(p)] for p in sys.argv[3:]]))
x = np.array([a[0] for a, w in zip(c, mp_rhythm.weights(c, 0.3)) if w >= 1]) + shift
k = np.clip(np.searchsorted(T, x), 1, len(T) - 1)
d = np.minimum(np.abs(T[k] - x), np.abs(T[k - 1] - x))
print(f"{len(c)} lines: {(d <= 0.4).mean() * 100:.0f}% within 0.4 s, {(d <= 1).mean() * 100:.0f}% within 1 s of a truth line start")
