"""The reference timing of a film's subtitles from what full-film Whisper heard (whisper_words.py): the original lines
moved, stretch by stretch, to where their first words are said. Used as the "truth" to measure the agent's timing
against (compare.py), never shipped to players. From the research script build.py of 2026-11-25/26:

1. every line with 3+ words: its first words looked for among the heard words within [center - window, center + window]
   of the original time; a match needs a SequenceMatcher ratio >= 0.85 → (line, offset). The second speaker of a split
   two-speaker line (same start) is not a timing sample;
2. a piecewise-constant offset: Viterbi over the matched lines on a 0.1 s grid, cost |offset - d| capped at 3 s, 6 per
   change of stretch; each stretch refined to the median of its matches;
3. every line gets its stretch's offset; a change between two matched lines goes into the largest original gap between
   them; overlaps the shift created are trimmed, overlaps of the original (two speakers at once) stay.

usage: truth.py WORDS.tsv ORIG.srt OUT.srt [--center -13] [--window 60]"""
import argparse
import re
from difflib import SequenceMatcher

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("words"); ap.add_argument("orig"); ap.add_argument("out")
ap.add_argument("--center", type=float, default=-20.0, help="the expected offset (s), e.g. the agent's fit")
ap.add_argument("--window", type=float, default=60.0)
ap.add_argument("--anchors", help="also write the lines heard clearly and unambiguously (TSV: original start, onset, "
                "text) to measure against single lines instead of stretches (compare.py --anchors)")
a = ap.parse_args()

norm = lambda w: re.sub(r"[^\w']", "", w.lower())
W = [(float(x), norm(w)) for x, _, w in (l.rstrip("\n").split("\t") for l in open(a.words, encoding="utf-8"))]
W = [w for w in W if w[1]]
WT = np.array([w[0] for w in W]); spoken = [w[1] for w in W]


def ts(x):
    ms = int(round(max(0.0, x) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def read_srt(p):
    cues = []
    for blk in re.split(r"\n\s*\n", open(p, encoding="utf-8", errors="replace").read().replace("\r", "").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", blk)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        lines = blk.split("\n"); i = next(k for k, l in enumerate(lines) if "-->" in l)
        cues.append([g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                     "\n".join(l for l in lines[i + 1:] if l.strip())])
    return sorted(cues, key=lambda c: c[0])


cues = read_srt(a.orig)
match = {}
anchors = []
for ci, (st, _, text) in enumerate(cues):
    if ci and cues[ci - 1][0] == st:
        continue
    words = [norm(w) for w in re.sub(r"<[^>]+>|\[[^\]]*\]|\([^)]*\)", " ", text).split() if norm(w)]
    if len(words) < 3:
        continue
    k = min(len(words), 6)
    lo, hi = np.searchsorted(WT, st + a.center - a.window), np.searchsorted(WT, st + a.center + a.window)
    best, second = None, 0.0
    for i in range(lo, hi):
        s = SequenceMatcher(None, words[:k], spoken[i:i + k + 2]).ratio() + (0.1 if spoken[i] == words[0] else 0)
        if best is None or s > best[0]:
            if best is not None and abs(WT[i] - WT[best[1]]) > 2:
                second = max(second, best[0])
            best = (s, i)
        elif abs(WT[i] - WT[best[1]]) > 2:
            second = max(second, s)
    if best and best[0] >= 0.85:
        match[ci] = WT[best[1]] - st
        # an anchor: 4+ words, said exactly, and nothing like it elsewhere in the window
        if spoken[best[1]:best[1] + k] == words[:k] and k >= 4 and second < 0.8:
            anchors.append((st, float(WT[best[1]]), text.replace("\n", " ").replace("\t", " ")))

idx = sorted(match); off = np.array([match[i] for i in idx])
if len(idx) < 15:
    raise SystemExit(f"only {len(idx)} lines matched: another film, another language or a wrong --center")
G = np.round(np.arange(a.center - a.window, a.center + a.window + 0.01, 0.1), 1); LAM, CAP = 6.0, 3.0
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
seg = np.r_[0, np.cumsum(np.diff(d) != 0)]
for sid in np.unique(seg):
    m_ = seg == sid; d[m_] = np.round(np.median(off[m_]), 2)

assign = np.empty(len(cues))
for p in range(len(idx)):
    assign[idx[p]] = d[p]
print(f"lines {len(cues)}, matched {len(idx)}, start offset {d[0]:+.2f} s")
for p in range(1, len(idx)):
    i0, i1 = idx[p - 1], idx[p]
    if d[p] == d[p - 1]:
        assign[i0:i1] = d[p]
        continue
    _, jg = max((cues[j + 1][0] - cues[j][1], j) for j in range(i0, i1))
    assign[i0:jg + 1] = d[p - 1]; assign[jg + 1:i1] = d[p]
    print(f"  cut at {(cues[jg + 1][0] + d[p]) / 60:6.2f} min: {d[p - 1]:+.2f} -> {d[p]:+.2f} s")
assign[:idx[0]] = d[0]; assign[idx[-1]:] = d[-1]
resid = np.array([match[i] - assign[i] for i in idx])
print(f"  matched lines vs their stretch: median {np.median(np.abs(resid)):.2f} s, >1 s: {(np.abs(resid) > 1).sum()}")
out = [[c[0] + o, c[1] + o, c[2]] for c, o in zip(cues, assign)]
for i in range(len(out) - 1):
    if cues[i][1] <= cues[i + 1][0] and out[i][1] > out[i + 1][0] - 0.05:
        out[i][1] = max(out[i][0] + 0.3, out[i + 1][0] - 0.05)
with open(a.out, "w", encoding="utf-8", newline="\n") as f:
    for i, c in enumerate(out):
        f.write(f"{i + 1}\n{ts(c[0])} --> {ts(c[1])}\n{c[2]}\n\n")
print("written", a.out)
if a.anchors:
    with open(a.anchors, "w", encoding="utf-8") as f:
        for st, on, text in anchors:
            f.write(f"{st:.3f}\t{on:.3f}\t{text}\n")
    print("anchors:", len(anchors), "lines heard exactly and unambiguously, written", a.anchors)
