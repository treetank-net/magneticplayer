"""Test film only. Conservative re-timing from the ORIGINAL subtitles:
1. split cues into sentences (time shared by text length), so a cut can fall between sentences;
2. video time = r * (t - T0) + T0 + C0 + d, r = 0.999, C0 = -5.9 s at T0;
3. Viterbi picks piecewise-constant d (grid +-25 s) with a high penalty per change; a change is kept only if its
   own evidence (extra seconds of speech agreement over its stretch) >= MIN_GAIN and the stretch has >= MIN_CUES;
   otherwise the stretch is merged into the previous one. The owner's anchors are only checked, not enforced.
usage: dp2.py [write]"""
import os, re, shutil, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import numpy as np
import mp_subs, mp_subsync
d = "<FILM_A_DIR>"
out_p = os.path.join(d, "<FILM_A>.en.srt")
src = os.path.expanduser("~/.config/magneticplayer/subs-originals/2026-11-25/<FILM_A>.en.srt")
S = mp_subsync.SAMPLE
sig = 2 * mp_subsync.speech(os.path.join(d, "<FILM_A>.mp4")).astype(np.float32) - 1
P = np.r_[0, np.cumsum(sig)]; N = len(sig)
R, T0, C0, LAM, MIN_GAIN, MIN_CUES = 0.999, 308.9, -5.9, 2000, 40.0, 40
G = np.round(np.arange(-25, 25.01, 0.1), 1)
ANCH = {"church was": 302.0, "Don't look at it": 1150.0, "So, at this point there is": 1972.0,
        "Latest word": 2101.0, "complications": 3643.0}


def sec(h, m, s, f):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(f) / 1000


# 1. sentences
units = []  # (a, b, text)
for blk in re.split(r"\n\s*\n", mp_subs.readable_srt(src, None).strip()):
    m = mp_subsync._TIME.search(blk)
    if not m:
        continue
    g = m.groups(); a, b = sec(*g[:4]), sec(*g[4:])
    body = " ".join(l.strip() for l in blk.split("\n")[blk.split("\n").index(m.group(0)) + 1:] if l.strip()) \
        if m.group(0) in blk.split("\n") else " ".join(blk.split("\n")[2:])
    parts = [p for p in re.split(r"(?<=[.?!])\s+(?=[A-Z\"'-])|\s+(?=- )", body) if p.strip()]
    if len(parts) < 2 or b - a < 2.0:
        units.append((a, b, body)); continue
    w = np.array([max(len(p), 4) for p in parts], float); edges = a + (b - a) * np.r_[0, np.cumsum(w) / w.sum()]
    for k, p in enumerate(parts):
        units.append((edges[k], edges[k + 1] - (0.05 if k < len(parts) - 1 else 0), p))
A = np.array([u[0] for u in units]); B = np.array([u[1] for u in units])
ba, bb = R * (A - T0) + T0 + C0, R * (B - T0) + T0 + C0
n, k = len(units), len(G)
sc = np.empty((n, k), np.float32)
for i in range(n):
    sc[i] = P[np.clip(((bb[i] + G) * S).astype(int), 0, N)] - P[np.clip(((ba[i] + G) * S).astype(int), 0, N)]
z0 = int(np.argmin(np.abs(G)))
sc[0] -= np.where(np.arange(k) != z0, 1e7, 0).astype(np.float32)  # start at the owner's 5:02 anchor


def viterbi(lam):
    best = sc[0].copy(); back = np.zeros((n, k), np.int32); idx = np.arange(k)
    for i in range(1, n):
        gap = ba[i] - bb[i - 1]
        pm = np.maximum.accumulate(best)
        arg = np.zeros(k, np.int32); m, am = -1e18, 0
        for j in range(k):
            if best[j] > m: m, am = best[j], j
            arg[j] = am
        lim = np.clip(np.searchsorted(G, G + gap + 1e-6, side="right") - 1, 0, k - 1)
        jump = pm[lim] - lam; take = jump > best
        back[i] = np.where(take, arg[lim], idx); best = np.where(take, jump, best) + sc[i]
    s = z0 if False else int(np.argmax(best)); path = [s]
    for i in range(n - 1, 0, -1):
        s = int(back[i][s]); path.append(s)
    return np.array(path[::-1])


path = viterbi(LAM)
# 3. keep only well-supported changes (re-check after each merge)
while True:
    ch = [i for i in range(1, n) if path[i] != path[i - 1]]
    weak = None
    for c in ch:
        nxt = next((j for j in range(c + 1, n) if path[j] != path[c]), n)
        gain = float(sc[c:nxt, path[c]].sum() - sc[c:nxt, path[c - 1]].sum()) / S
        if gain < MIN_GAIN or nxt - c < MIN_CUES:
            if weak is None or gain < weak[1]:
                weak = (c, gain, nxt)
    if weak is None:
        break
    c, _, nxt = weak
    path[c:nxt] = path[c - 1]
# start: keep d=0 (owner's anchor) unless speech strongly disagrees over the first stretch
dv = G[path]
print(f"units {n} (from sentences), start d {dv[0]:+.1f}")
for c in [i for i in range(1, n) if path[i] != path[i - 1]]:
    nxt = next((j for j in range(c + 1, n) if path[j] != path[c]), n)
    gain = float(sc[c:nxt, path[c]].sum() - sc[c:nxt, path[c - 1]].sum()) / S
    print(f"  change at {(ba[c] + dv[c]) / 60:6.2f} min: {dv[c - 1]:+.1f} -> {dv[c]:+.1f} ({dv[c] - dv[c - 1]:+.1f} s), "
          f"evidence {gain:+.1f} s of speech over {nxt - c} sentences")
for key, want in ANCH.items():
    i = next(j for j, u in enumerate(units) if key in u[2])
    print(f"  check '{key}': {ba[i] + dv[i]:7.1f} s vs heard {want:.0f} ({ba[i] + dv[i] - want:+.1f})")
ov = sum(1 for i in range(1, n) if ba[i] + dv[i] < bb[i - 1] + dv[i - 1] - 0.01)
print("overlaps", ov)
if len(sys.argv) > 1 and sys.argv[1] == "write":
    shutil.copy2(out_p, out_p + ".before-dp2")
    with open(out_p + ".mp-tmp", "w", encoding="utf-8", newline="\n") as f:
        for i, u in enumerate(units):
            f.write(f"{i + 1}\n{mp_subs._ts(max(0, ba[i] + dv[i]))} --> {mp_subs._ts(max(0, bb[i] + dv[i]))}\n{u[2]}\n\n")
    os.replace(out_p + ".mp-tmp", out_p)
    print("written")
