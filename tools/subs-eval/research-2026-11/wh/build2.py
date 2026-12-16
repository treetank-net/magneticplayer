"""Test film only. Re-time ORIGINAL subtitles from Whisper words.
1. every cue with >= 3 words: find its first words among Whisper words (window -60..+10 s of the original time),
   keep matches with ratio >= 0.85 -> (cue index, offset);
2. piecewise-constant offset: Viterbi over matched cues on a 0.1 s grid, cost |offset - d| (capped) + LAM per change;
3. every cue gets the offset of its stretch; a change between two matched cues goes into the largest original gap
   between them; overlaps are trimmed (previous cue ends 0.05 s before the next starts).
usage: build.py words.tsv orig.srt out.srt"""
import re, sys
from difflib import SequenceMatcher
import numpy as np

norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
W = [(float(a), norm(w)) for a, b, w in (l.rstrip("\n").split("\t") for l in open(sys.argv[1]))]
W = [w for w in W if w[1]]
WT = np.array([w[0] for w in W]); spoken = [w[1] for w in W]

def ts(x):
    x = max(0.0, x); ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

cues = []  # [a, b, text]
for blk in re.split(r"\n\s*\n", open(sys.argv[2], encoding="utf-8", errors="replace").read().strip()):
    m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", blk)
    if not m:
        continue
    g = [int(x) for x in m.groups()]
    a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000; b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
    lines = blk.split("\n"); i = next(k for k, l in enumerate(lines) if "-->" in l)
    cues.append([a, b, "\n".join(l for l in lines[i + 1:] if l.strip())])
cues.sort(key=lambda c: c[0])

match = {}
for ci, (a, b, text) in enumerate(cues):
    if ci and cues[ci - 1][0] == a:  # second speaker of a split dual cue: starts talking later, not a timing sample
        continue
    words = [norm(w) for w in text.split() if norm(w)]
    if len(words) < 3:
        continue
    k = min(len(words), 6)
    lo, hi = np.searchsorted(WT, a - 60), np.searchsorted(WT, a + 10)
    best = None
    for i in range(lo, hi):
        s = SequenceMatcher(None, words[:k], spoken[i:i + k + 2]).ratio()
        if spoken[i] == words[0]:
            s += 0.1
        if best is None or s > best[0]:
            best = (s, i)
    if best and best[0] >= 0.85:
        match[ci] = WT[best[1]] - a

idx = sorted(match); TEMPO = float(__import__('os').environ.get('TEMPO', '0')); off = np.array([match[i] - TEMPO * cues[i][0] for i in idx])
G = np.round(np.arange(-45, 5.01, 0.1), 1); LAM = 6.0; CAP = 3.0
cost = np.minimum(np.abs(off[:, None] - G[None, :]), CAP)
n, k = cost.shape
best = cost[0].copy(); back = np.zeros((n, k), np.int32)
for i in range(1, n):
    j = int(np.argmin(best)); jump = best[j] + LAM
    take = jump < best
    back[i] = np.where(take, j, np.arange(k)); best = np.where(take, jump, best) + cost[i]
s = int(np.argmin(best)); path = [s]
for i in range(n - 1, 0, -1):
    s = int(back[i][s]); path.append(s)
d = G[np.array(path[::-1])]
# refine each stretch to the median of its matches
seg = np.r_[0, np.cumsum(np.diff(d) != 0)]
for sid in np.unique(seg):
    m_ = seg == sid; d[m_] = np.round(np.median(off[m_]), 2)

ANCH = {"church was": 302.0, "Don't look at it": 1150.0, "So, at this point": 1972.0, "Latest word": 2101.0,
        "complications": 3643.0}
AIDX = {i: v for k, v in ANCH.items() for i in [next((i for i, c in enumerate(cues) if k in c[2].replace("\n", " ")), None)] if i is not None}
# assign every cue
assign = np.empty(len(cues))
for p in range(len(idx)):
    assign[idx[p]] = d[p]
print(f"cues {len(cues)}, matched {len(idx)}")
print(f"  start: offset {d[0]:+.2f} s")
for p in range(1, len(idx)):
    i0, i1 = idx[p - 1], idx[p]
    if d[p] == d[p - 1]:
        assign[i0:i1] = d[p]
        continue
    # cut in the largest original gap between cue i0 .. i1
    def anchor_err(j):  # the owner's anchors (+-1 s) decide where the cut goes when they fall in between
        e = 0.0
        for ai, want in AIDX.items():
            if i0 <= ai < i1:
                o = (d[p - 1] if ai <= j else d[p]) + TEMPO * cues[ai][0]
                e += max(0.0, abs(cues[ai][0] + o - want) - 1.0)
        return e
    gaps = [(-anchor_err(j), cues[j + 1][0] - cues[j][1], j) for j in range(i0, i1)]
    _, _, jg = max(gaps)
    assign[i0:jg + 1] = d[p - 1]; assign[jg + 1:i1] = d[p]
    n_ = int((seg == seg[p]).sum())
    print(f"  change at {(cues[jg + 1][0] + d[p]) / 60:6.2f} min (video): {d[p - 1]:+.2f} -> {d[p]:+.2f} "
          f"({d[p] - d[p - 1]:+.2f} s), next stretch has {n_} matched cues")
assign[:idx[0]] = d[0]; assign[idx[-1]:] = d[-1]
assign = assign + TEMPO * np.array([c[0] for c in cues])
resid = np.array([match[i] - assign[i] for i in idx])
print(f"  residual |matched - used|: median {np.median(np.abs(resid)):.2f} s, >1 s: {(np.abs(resid) > 1).sum()}")
out = [[c[0] + o, c[1] + o, c[2]] for c, o in zip(cues, assign)]
trim = 0
for i in range(len(out) - 1):
    # only overlaps the shift created: cues that overlapped in the original (two speakers at once) stay as they were
    if cues[i][1] <= cues[i + 1][0] and out[i][1] > out[i + 1][0] - 0.05:
        out[i][1] = max(out[i][0] + 0.3, out[i + 1][0] - 0.05); trim += 1
ov = sum(1 for i in range(len(out) - 1) if out[i][1] > out[i + 1][0])
print(f"  trimmed {trim}, overlaps left {ov}")
ANCH = {"church was": 302.0, "Don't look at it": 1150.0, "So, at this point": 1972.0, "Latest word": 2101.0,
        "complications": 3643.0}
for key, want in ANCH.items():
    c = next((c for c in out if key in c[2].replace("\n", " ")), None)
    if c is None:
        continue
    print(f"  check '{key}': {c[0]:7.1f} s vs heard {want:.0f} ({c[0] - want:+.1f})")
if len(sys.argv) > 3:
    with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
        for i, c in enumerate(out):
            f.write(f"{i + 1}\n{ts(c[0])} --> {ts(c[1])}\n{c[2]}\n\n")
    print("written", sys.argv[3])
