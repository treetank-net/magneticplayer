"""Read-only: windowed alignment of the original subtitle file against the speech signal.
Each window = the cues whose start lies in [t, t+W); offset searched within +-60 s around nothing (free), ratio 1.
Prints per window: centre (min), cues, best offset (s), z, and the second-best peak's offset/height ratio."""
import glob, os, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import numpy as np
import mp_subs, mp_subsync
d = "<FILM_A_DIR>"
orig = sorted(glob.glob(os.path.expanduser("~/.config/magneticplayer/**/<FILM_A>.en*.srt"), recursive=True))
print("originals:", orig)
src = orig[0]
ref = mp_subsync.speech(os.path.join(d, "<FILM_A>.mp4")).astype(np.float32)
S = mp_subsync.SAMPLE
print("speech share %.1f%%, film %.1f min" % (100 * ref.mean(), len(ref) / S / 60))
cs = mp_subsync.cues(mp_subs.readable_srt(src, None))
print("cues", len(cs), "subtitle speech share %.1f%%" % (100 * sum(b - a for a, b in cs) / (len(ref) / S)))
W, M = 300, 60  # window length, max offset (s)
r = 2 * ref - 1
for t in range(0, int(cs[-1][0]), 150):
    sel = [(a, b) for a, b in cs if t <= a < t + W]
    if len(sel) < 15:
        continue
    best = []
    for off in np.arange(-M, M + 0.01, 0.1):
        s = 0.0
        for a, b in sel:
            i, j = int((a + off) * S), int((b + off) * S)
            if 0 <= i < len(r):
                s += r[i:min(j, len(r))].sum()
        best.append((s, off))
    v = np.array([x[0] for x in best]); k = int(v.argmax())
    z = (v[k] - np.median(v)) / (v.std() or 1)
    far = [x for x in best if abs(x[1] - best[k][1]) > 2]
    s2 = max(far)
    print(f"{(t + W / 2) / 60:5.1f} min  cues {len(sel):3d}  offset {best[k][1]:+6.1f} s  z {z:4.1f}  "
          f"2nd peak {s2[1]:+6.1f} s at {s2[0] / v[k]:.2f} of best")
