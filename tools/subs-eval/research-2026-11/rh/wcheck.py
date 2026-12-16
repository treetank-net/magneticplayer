"""Test only: compare subtitle line starts directly with Whisper word times (no truth file in between).
Every line with >= 3 words is looked for among the words within +-WIN s of its start (default 4); matches with
ratio >= 0.85 count. Error = line start + shift - first word time.
usage: wcheck.py words.tsv file.srt [shift] [win]"""
import re, sys
from difflib import SequenceMatcher
import numpy as np

norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
W = [(float(a), norm(w)) for a, b, w in (l.rstrip("\n").split("\t") for l in open(sys.argv[1]))]
W = [w for w in W if w[1]]
WT = np.array([w[0] for w in W]); spoken = [w[1] for w in W]
shift = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
win = float(sys.argv[4]) if len(sys.argv) > 4 else 4.0
cues = []
for blk in re.split(r"\n\s*\n", open(sys.argv[2], encoding="utf-8", errors="replace").read().strip()):
    m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->", blk)
    if not m:
        continue
    g = [int(x) for x in m.groups()]
    lines = blk.split("\n"); i = next(k for k, l in enumerate(lines) if "-->" in l)
    cues.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, " ".join(lines[i + 1:])))
cues.sort()
err, tim = [], []
for ci, (a, text) in enumerate(cues):
    if ci and cues[ci - 1][0] == a:
        continue
    text = re.sub(r"\[[^]]*\]|\([^)]*\)|<[^>]*>|^\s*-|♪", " ", text)
    words = [norm(w) for w in text.split() if norm(w)]
    if len(words) < 3:
        continue
    k = min(len(words), 6)
    lo, hi = np.searchsorted(WT, a + shift - win), np.searchsorted(WT, a + shift + win)
    best = None
    for i in range(lo, hi):
        s = SequenceMatcher(None, words[:k], spoken[i:i + k + 2]).ratio() + (0.1 if spoken[i] == words[0] else 0)
        if best is None or s > best[0]:
            best = (s, i)
    if best and best[0] >= 0.85:
        err.append(a + shift - WT[best[1]]); tim.append(a)
        if '-w' in sys.argv and abs(err[-1]) > 1: print(f'  {a:8.2f} err {err[-1]:+.2f}  {text[:60]!r}')
err = np.array(err); tim = np.array(tim)
n = sum(1 for c in cues if len(c[1].split()) >= 3)
print(f"matched {len(err)}/{n} | median |err| {np.median(np.abs(err)):.2f}, signed {np.median(err):+.2f}, "
      f"90% {np.percentile(np.abs(err), 90):.2f}, >1 s {(np.abs(err) > 1).mean() * 100:.1f}%, late >0.5 {(err > 0.5).mean() * 100:.1f}%")
if "-v" in sys.argv:
    for m0 in range(0, int(tim.max()) + 600, 600):
        e = err[(tim >= m0) & (tim < m0 + 600)]
        if len(e):
            print(f"  {m0 // 60:3d} min: {len(e):3d} lines, median {np.median(e):+.2f}, >1 s {(np.abs(e) > 1).mean() * 100:.0f}%")
