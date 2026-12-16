"""Match ORIGINAL subtitle cues to Whisper words: for every cue with >= 3 words, find where its first words are spoken
(within the transcribed segments, +-60 s of the rough position) and print offset = spoken - subtitle start.
usage: match.py words.tsv original.srt"""
import re, sys
from difflib import SequenceMatcher

norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
W = [(float(a), float(b), norm(w)) for a, b, w in (l.rstrip("\n").split("\t") for l in open(sys.argv[1]))]
W = [w for w in W if w[2]]
txt = open(sys.argv[2], encoding="utf-8", errors="replace").read()
cues = []
for blk in re.split(r"\n\s*\n", txt.strip()):
    m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->", blk)
    if not m:
        continue
    t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + int(m[4]) / 1000
    body = blk.split("\n")[2:] if blk.split("\n")[0].strip().isdigit() else blk.split("\n")[1:]
    words = [norm(w) for w in " ".join(body).split() if norm(w)]
    if len(words) >= 3:
        cues.append((t, words, " ".join(body)[:50]))
lo, hi = W[0][0], W[-1][1]
spoken = [w[2] for w in W]
rough = lambda t: 0.999 * (t - 308.9) + 308.9 - 5.9  # tempo + start; cuts unknown
for t, words, show in cues:
    r = rough(t)
    if not (lo - 30 <= r <= hi + 30):
        continue
    cand = [i for i, w in enumerate(W) if abs(w[0] - r) < 60]
    best = None
    k = min(len(words), 6)
    for i in cand:
        seg = spoken[i:i + k + 2]
        s = SequenceMatcher(None, words[:k], seg).ratio()
        if spoken[i] == words[0] or spoken[i] == words[1]:
            s += 0.15
        if best is None or s > best[0]:
            best = (s, i)
    if best and best[0] >= 0.75:
        i = best[1]
        print(f"{t / 60:6.2f}  spoken {W[i][0] / 60:6.2f} min  offset {W[i][0] - t:+6.1f} s  match {best[0]:.2f}  {show}")
