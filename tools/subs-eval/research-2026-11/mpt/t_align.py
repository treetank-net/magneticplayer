"""Offline check on the server: align() returns plain Python types; json works. Read-only on the library."""
import glob
import json
import os
import sys

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
import mp_subsync  # noqa: E402
from mp_core import json_default  # noqa: E402

folder = sys.argv[2]
video = glob.glob(os.path.join(folder, "*.mp4"))[0]
ref = mp_subsync.speech(video)
for sub in sorted(glob.glob(os.path.join(folder, "*.srt"))):
    text = open(sub, encoding="utf-8", errors="replace").read()
    r = mp_subsync.align(ref, mp_subsync.cues(text))
    print(os.path.basename(sub)[-12:], r, {k: type(v).__name__ for k, v in r.items()})
    json.dumps(r)

# the old expression with a numpy offset gives np.bool_
old = 3.0 <= 4.0 < 6.0 and abs(np.float64(0.0)) <= 1.5
print("old weak type:", type(old).__name__)
try:
    json.dumps({"weak": old})
except TypeError as e:
    print("plain json.dumps:", e)
print("with json_default:", json.dumps({"weak": old, "o": np.float64(0.5), "n": np.int64(3)}, default=json_default))

# a forced weak case: a signal whose cues line up at offset 0 but with a modest peak
rng = np.random.default_rng(1)
n = 100 * 3600
sig = (rng.random(n) < 0.5).astype(np.uint8)
cs = []
t = 10.0
while t < 3500:
    cs.append((t, t + 2.0))
    t += 7.0
for a, b in cs[::3]:
    sig[int(a * 100):int(b * 100)] = 1
r = mp_subsync.align(sig, cs)
print("synthetic:", r, {k: type(v).__name__ for k, v in r.items()})
print(json.dumps(r))
