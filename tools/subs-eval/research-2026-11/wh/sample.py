"""Test only. Re-time subtitles listening to a few pieces of the film instead of all of it.
Model: film_time = sub_time + s*sub_time + b_k (one tempo s for the film, an offset b_k per stretch between cuts).
1. pieces of PIECE seconds where the subtitles are dense, spread over the film (INIT of them);
2. fit s and the stretches (Viterbi over matched lines, every slope on a grid);
3. two neighbouring pieces in different stretches = a cut between them: listen in the middle, repeat until the
   unheard gap is < FINE s, then listen to the gap itself, so the cut falls between two heard lines;
4. a cut goes into the largest gap between the last line of one stretch and the first of the next.
usage: sample.py film.mp4 orig.srt out.srt [device] [model]"""
import json, re, subprocess, sys, time
from difflib import SequenceMatcher
import numpy as np

import os
PIECE, INIT, FINE = 60.0, int(os.environ.get('INIT', '10')), 120.0
DEV = sys.argv[4] if len(sys.argv) > 4 else "cuda"
MODEL = sys.argv[5] if len(sys.argv) > 5 else "small.en"
T0 = time.time()
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())

cues = []
for blk in re.split(r"\n\s*\n", open(sys.argv[2], encoding="utf-8", errors="replace").read().strip()):
    m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", blk)
    if not m:
        continue
    g = [int(x) for x in m.groups()]
    lines = blk.split("\n"); i = next(k for k, l in enumerate(lines) if "-->" in l)
    cues.append([g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                 "\n".join(l for l in lines[i + 1:] if l.strip())])
cues.sort(key=lambda c: c[0])
CW = [[norm(w) for w in c[2].split() if norm(w)] for c in cues]
usable = [i for i in range(len(cues)) if len(CW[i]) >= 3 and not (i and cues[i - 1][0] == cues[i][0])]
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", sys.argv[1]],
                           capture_output=True, text=True).stdout)

from faster_whisper import WhisperModel
model = WhisperModel(MODEL, device=DEV, compute_type="float32" if DEV == "cuda" else "int8")
T_MODEL = time.time() - T0
heard = []      # (start, end) film-time intervals listened to
words = []      # (time, word)
t_listen = 0.0

def listen(a, b):
    global t_listen
    a, b = max(0.0, a), min(dur, b)
    for h0, h1 in heard:      # skip what we already have
        if h0 <= a < h1: a = h1
        if h0 < b <= h1: b = h0
    if b - a < 5:
        return
    t = time.time()
    pcm = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{a:.2f}", "-i", sys.argv[1], "-t", f"{b - a:.2f}", "-vn",
                          "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    segs, _ = model.transcribe(audio, word_timestamps=True, vad_filter=False, condition_on_previous_text=False,
                               language="en")
    for s in segs:
        for w in s.words:
            if norm(w.word):
                words.append((a + w.start, norm(w.word)))
    words.sort(); heard.append((a, b)); heard.sort()
    t_listen += time.time() - t
    print(f"  listened {a / 60:6.2f}-{b / 60:6.2f} min ({time.time() - t:4.1f} s)", flush=True)

def matches():
    WT = np.array([w[0] for w in words]); sp = [w[1] for w in words]; out = {}
    for ci in usable:
        a = cues[ci][0]; ws = CW[ci]; k = min(len(ws), 6)
        lo, hi = np.searchsorted(WT, a - 60), np.searchsorted(WT, a + 10)
        best = None
        for i in range(lo, hi):
            s = SequenceMatcher(None, ws[:k], sp[i:i + k + 2]).ratio() + (0.1 if sp[i] == ws[0] else 0)
            if best is None or s > best[0]: best = (s, i)
        if best and best[0] >= 0.85:
            out[ci] = WT[best[1]] - a
    return out

def fit(m):
    idx = sorted(m); a = np.array([cues[i][0] for i in idx]); o = np.array([m[i] for i in idx])
    best = None
    for s in np.arange(-0.003, 0.00301, 0.0001):
        y = o - s * a
        G = np.arange(np.floor(y.min()) - 1, np.ceil(y.max()) + 1, 0.05)
        cost = np.minimum(np.abs(y[:, None] - G[None, :]), 3.0)
        acc = cost[0].copy(); back = np.zeros(cost.shape, np.int32)
        for i in range(1, len(y)):
            j = int(np.argmin(acc)); jump = acc[j] + 6.0; take = jump < acc
            back[i] = np.where(take, j, np.arange(len(G))); acc = np.where(take, jump, acc) + cost[i]
        if best is None or acc.min() < best[0]:
            st = int(np.argmin(acc)); path = [st]
            for i in range(len(y) - 1, 0, -1):
                st = int(back[i][st]); path.append(st)
            best = (acc.min(), s, G[np.array(path[::-1])], idx, y)
    _, s, d, idx, y = best
    seg = np.r_[0, np.cumsum(np.diff(d) != 0)]
    b = np.array([np.median(y[seg == k]) for k in range(seg.max() + 1)])
    return s, seg, b, idx

def piece_at(sub_t, off):
    """a PIECE-long window around sub_t where the subtitles have the most lines, in film time"""
    best = None
    for c in np.arange(sub_t - 120, sub_t + 120, 10):
        n = sum(1 for i in usable if c <= cues[i][0] < c + PIECE)
        if best is None or n > best[0]: best = (n, c)
    return best[1] + off, best[1] + off + PIECE

# 1. first piece: offset unknown (the match window covers -60..+10 s)
targets = np.linspace(0.08, 0.92, INIT) * cues[-1][0]
a, b = piece_at(targets[0], 0.0); listen(a, b)
m = matches(); off0 = float(np.median(list(m.values()))) if m else 0.0
for t in targets[1:]:
    a, b = piece_at(t, off0); listen(a, b)
# 2.-3. fit, then narrow every cut
for rnd in range(20):
    m = matches(); s, seg, bb, idx = fit(m)
    todo = []
    for p in range(1, len(idx)):
        if seg[p] == seg[p - 1]:
            continue
        fa = cues[idx[p - 1]][0] + m[idx[p - 1]]; fb = cues[idx[p]][0] + m[idx[p]]   # film times of the two lines
        if fb - fa > FINE:   # listen to the densest piece in the middle third of the unheard stretch
            lo, hi = cues[idx[p - 1]][0], cues[idx[p]][0]; o = (m[idx[p - 1]] + m[idx[p]]) / 2
            def unheard(c):
                return not any(h0 < c + o + PIECE and c + o < h1 for h0, h1 in heard)
            def dense(c):
                return sum(1 for i in usable if c <= cues[i][0] < c + PIECE)
            mid = [c for c in np.arange(lo + (hi - lo) / 3 - PIECE / 2, hi - (hi - lo) / 3 - PIECE / 2 + 1, 5) if unheard(c)]
            mid = [c for c in mid if dense(c)] or [c for c in np.arange(lo, hi - PIECE + 1, 5) if unheard(c) and dense(c)]
            if not mid:
                continue
            c0 = max(mid, key=dense)
            todo.append((c0 + o, c0 + o + PIECE))
        else:
            todo.append((fa, fb))
    todo = [t for t in todo if not any(h0 <= t[0] and t[1] <= h1 for h0, h1 in heard)]
    todo = [t for t in todo if sum(max(0, min(t[1], h1) - max(t[0], h0)) for h0, h1 in heard) < (t[1] - t[0]) - 5]
    if not todo:
        break
    for a, b in todo:
        listen(a, b)
# 4. assign
s, seg, bb, idx = fit(m)
assign = np.empty(len(cues)); cuts = []
for p in range(len(idx)):
    assign[idx[p]] = bb[seg[p]]
for p in range(1, len(idx)):
    i0, i1 = idx[p - 1], idx[p]
    if seg[p] == seg[p - 1]:
        assign[i0:i1] = bb[seg[p]]; continue
    jg = max(range(i0, i1), key=lambda j: cues[j + 1][0] - cues[j][1])
    assign[i0:jg + 1] = bb[seg[p - 1]]; assign[jg + 1:i1] = bb[seg[p]]
    cuts.append((cues[jg + 1][0], bb[seg[p]] - bb[seg[p - 1]], (cues[i1][0] - cues[i0][0])))
assign[:idx[0]] = bb[seg[0]]; assign[idx[-1]:] = bb[seg[-1]]
assign = assign + s * np.array([c[0] for c in cues])
out = [[c[0] + o, c[1] + o, c[2]] for c, o in zip(cues, assign)]
for i in range(len(out) - 1):
    if cues[i][1] <= cues[i + 1][0] and out[i][1] > out[i + 1][0] - 0.05:
        out[i][1] = max(out[i][0] + 0.3, out[i + 1][0] - 0.05)
ts = lambda x: (lambda ms: f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}")(int(round(max(0, x) * 1000)))
with open(sys.argv[3], "w", encoding="utf-8") as f:
    for i, c in enumerate(out):
        f.write(f"{i + 1}\n{ts(c[0])} --> {ts(c[1])}\n{c[2]}\n\n")
total = time.time() - T0
print(f"film {dur / 60:.1f} min, heard {sum(h1 - h0 for h0, h1 in heard) / 60:.1f} min in {len(heard)} pieces, "
      f"{len(m)} matched lines; tempo {s * 100:+.3f}%, start offset {bb[0]:+.2f} s")
for t, dlt, unsure in cuts:
    print(f"  cut at {t / 60:6.2f} min (subtitle time): {dlt:+.2f} s, between lines {unsure:.0f} s apart")
print(f"time: model {T_MODEL:.1f} s, listening {t_listen:.1f} s, total {total:.1f} s ({DEV}, {MODEL})")
