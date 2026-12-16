"""Test film only: piecewise re-timing. Offsets per stretch come from the windowed alignment (and the owner's
5:02 anchor for the start); for each transition the cut is placed before the cue that maximises speech agreement
(offset A before it, B from it on). Rewrites <FILM_A>.en.srt from the kept original; current file -> .before-steps."""
import os, re, shutil, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import numpy as np
import mp_subs, mp_subsync
d = "<FILM_A_DIR>"
p = os.path.join(d, "<FILM_A>.en.srt")
src = os.path.expanduser("~/.config/magneticplayer/subs-originals/2026-11-25/<FILM_A>.en.srt")
S = mp_subsync.SAMPLE
r = 2 * mp_subsync.speech(os.path.join(d, "<FILM_A>.mp4")).astype(np.float32) - 1
text = mp_subs.readable_srt(src, None)
cs = mp_subsync.cues(text)


def fit(a, b, off):
    i, j = int((a + off) * S), int((b + off) * S)
    return float(r[max(i, 0):min(max(j, 0), len(r))].sum()) if 0 <= i < len(r) else 0.0


def refine(lo_min, hi_min, off):  # best single offset (0.1 s) near `off` for cues in [lo, hi) minutes
    sel = [(a, b) for a, b in cs if lo_min * 60 <= a < hi_min * 60]
    cand = np.arange(off - 1.5, off + 1.51, 0.1)
    return float(cand[int(np.argmax([sum(fit(a, b, o) for a, b in sel) for o in cand]))])


# stretches (minutes, rough offset): start from the owner's anchor, the rest from the windowed alignment
st = [(0, 17, -6.9), (24, 38, -20.0), (41, 59, -26.0), (61, 76, -34.0), (79, 96, -39.0)]
offs = [refine(lo, hi, o) for lo, hi, o in st]
print("refined offsets", offs)
cuts = []  # index of the first cue of each later stretch
for k in range(1, len(st)):
    lo, hi = st[k - 1][1] * 60 - 120, st[k][0] * 60 + 120
    if k == 3:
        lo = 61.3 * 60  # the owner heard 'complications' (orig 61.2 min) at -26.5 s: the cut is after it
    idx = [i for i, (a, b) in enumerate(cs) if lo <= a < hi]
    best = max(idx, key=lambda c: sum(fit(a, b, offs[k - 1]) for a, b in cs[idx[0]:c])
               + sum(fit(a, b, offs[k]) for a, b in cs[c:idx[-1] + 1]))
    cuts.append(best)
    print(f"cut before cue {best + 1} at {cs[best][0] / 60:.2f} min (orig), {offs[k - 1]:+.1f} -> {offs[k]:+.1f} s")
bounds = [0] + cuts + [len(cs)]
out, n = [], 0
blocks = re.split(r"\n\s*\n", text.strip())
for blk in blocks:
    m = mp_subsync._TIME.search(blk)
    if not m:
        out.append(blk); continue
    seg = max(k for k in range(len(bounds) - 1) if bounds[k] <= n)
    out.append(mp_subsync._rewrite(blk, 1.0, offs[seg]))
    n += 1
assert n == len(cs), (n, len(cs))
os.path.exists(p + ".before-steps") or shutil.copy2(p, p + ".before-steps")
tmp = p + ".mp-tmp"
with open(tmp, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n\n".join(out) + "\n")
os.replace(tmp, p)
for key in ("church was", "complications"):
    i = next(k for k, b in enumerate(blocks) if key in b)
    print(key, "->", out[i].splitlines()[1])
