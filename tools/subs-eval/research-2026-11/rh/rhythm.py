"""Test only: re-time subtitles from Silero speech alone (rhythm of the lines vs where people talk), same model as
mp_retime (one tempo + offset per stretch), scored against the Whisper-timed truth.
usage: rhythm.py video orig.srt truth.srt center_offset [W]"""
import sys, time, os
sys.path.insert(0, "~/.local/share/magneticplayer")
import numpy as np
import mp_subsync as ms, mp_retime as mr

video, orig, truth, center = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
W = float(sys.argv[5]) if len(sys.argv) > 5 else 120.0
S = ms.SAMPLE
t0 = time.time()
sp = ms.speech(video).astype(np.float32) * 2 - 1
cues = mr.parse(open(orig, encoding="utf-8", errors="replace").read())
tru = mr.parse(open(truth, encoding="utf-8", errors="replace").read())
assert len(cues) == len(tru)
toff = np.array([t[0] - c[0] for c, t in zip(cues, tru)])
pad = 200 * S
r = np.concatenate([-np.ones(pad, np.float32), sp, -np.ones(pad, np.float32)])
L = int(45 * S)

def piece(w0, w1, c):
    sel = [(a, b) for a, b, _ in cues if w0 <= a < w1]
    if len(sel) < 6:
        return None
    sig = -np.ones(int((w1 - w0) * S), np.float32)
    for a, b in sel:
        sig[int((a - w0) * S):max(0, min(len(sig), int((b - w0) * S)))] = 1
    s0 = int((w0 + c) * S) - L + pad
    seg = r[s0:s0 + len(sig) + 2 * L]
    if s0 < 0 or len(seg) < len(sig) + 2 * L:
        return None
    size = 1 << int(np.ceil(np.log2(len(seg) + len(sig))))
    conv = np.fft.irfft(np.fft.rfft(seg, size) * np.conj(np.fft.rfft(sig, size)), size)[:2 * L + 1]
    k = int(np.argmax(conv))
    z = float((conv[k] - np.median(conv)) / (conv.std() or 1))
    if k < S or k > 2 * L - S:   # peak at the edge of the search: no real peak
        return None
    return c + (k - L) / S, z

pts = []
STEP = float(os.environ.get('STEP', W / 2))
for w0 in np.arange(0, cues[-1][0], STEP):
    p = piece(w0, w0 + W, center)
    if p and p[1] >= 3.0:
        pts.append(((w0 + W / 2), p[0], p[1]))
a = np.array([p[0] for p in pts]); o = np.array([p[1] for p in pts]); zz = np.array([p[2] for p in pts])
best = None
for s in np.arange(-0.003, 0.00301, 0.0001):
    y = o - s * a
    G = np.arange(np.floor(y.min()) - 1, np.ceil(y.max()) + 1, 0.05)
    cost = np.minimum(np.abs(y[:, None] - G[None, :]), 3.0)
    acc = cost[0].copy(); back = np.zeros(cost.shape, np.int32)
    for i in range(1, len(y)):
        j = int(np.argmin(acc)); jump = acc[j] + 2.5; take = jump < acc
        back[i] = np.where(take, j, np.arange(len(G))); acc = np.where(take, jump, acc) + cost[i]
    if best is None or acc.min() < best[0]:
        st = int(np.argmin(acc)); path = [st]
        for i in range(len(y) - 1, 0, -1):
            st = int(back[i][st]); path.append(st)
        best = (acc.min(), s, G[np.array(path[::-1])], y)
_, s, d, y = best
seg = np.r_[0, np.cumsum(np.diff(d) != 0)]
bb = np.array([np.median(y[seg == k]) for k in range(seg.max() + 1)])
# cut between two pieces: try every line boundary in between, keep the one whose lines land on speech best
spm = (sp > 0)
off = np.empty(len(cues)); ca = np.array([c[0] for c in cues])
bounds = [0.0]
for p in range(1, len(pts)):
    if seg[p] != seg[p - 1]:
        lo, hi = a[p - 1], a[p]
        if os.environ.get("WIDE"):
            lo, hi = max(lo - W / 2, bounds[-1]), hi + W / 2
        o0, o1 = bb[seg[p - 1]], bb[seg[p]]
        idx = [i for i in range(len(cues)) if lo <= cues[i][0] < hi]
        def score(j):
            t = 0
            for i in idx:
                oo = (o0 if i <= j else o1) + s * cues[i][0]
                x0, x1 = int((cues[i][0] + oo) * S), int((cues[i][1] + oo) * S)
                if 0 <= x0 < x1 <= len(spm): t += spm[x0:x1].sum() - (os.environ.get("NEG") is not None) * (~spm[x0:x1]).sum()
            return t
        j = max(idx[:-1] or idx, key=score) if idx else None
        bounds.append(cues[j + 1][0] if j is not None and j + 1 < len(cues) else (lo + hi) / 2)
k = 0
for i, c in enumerate(cues):
    while k + 1 < len(bounds) and c[0] >= bounds[k + 1]:
        k += 1
    off[i] = bb[k] + s * c[0]
err = off - toff
print(f"{len(pts)} pieces (W {W:.0f} s), tempo {s * 100:+.3f}%, {len(bb)} stretches, {time.time() - t0:.1f} s; "
      f"lines: median |err| {np.median(np.abs(err)):.2f} s, 90% within {np.percentile(np.abs(err), 90):.2f} s, "
      f">1 s {(np.abs(err) > 1).mean() * 100:.0f}%, >2 s {(np.abs(err) > 2).mean() * 100:.0f}%")
import os
if os.environ.get("RUNS"):
    bad = np.abs(err) > 1
    i = 0
    while i < len(cues):
        if bad[i]:
            j = i
            while j + 1 < len(cues) and bad[j + 1]: j += 1
            print(f"  bad run {cues[i][0] / 60:.1f}-{cues[j][0] / 60:.1f} min, {j - i + 1} lines, err median {np.median(err[i:j + 1]):+.1f} s")
            i = j + 1
        else:
            i += 1
    print("  stretches:", [f"{x:+.2f}" for x in bb], "cuts at min:", [f"{x / 60:.1f}" for x in bounds[1:]])
if os.environ.get("LINE"):
    # line-level pass over the whole film: every line may take any offset near the stretches found above,
    # the offset changes only between lines, and a change costs JUMP lines' worth of evidence
    JUMP = float(os.environ.get("LINE"))
    cs = np.r_[0, np.cumsum(spm)]
    G = np.unique(np.concatenate([np.arange(b - 3, b + 3.01, 0.1) for b in bb]).round(2))
    st = np.array([c[0] for c in cues]); en = np.array([max(c[1], c[0] + 0.3) for c in cues])
    keep = np.r_[True, np.diff(st) > 0.05]          # second speaker with the same time: not a sample
    import re
    def spoken(t):
        t = re.sub(r"\[[^\]]*\]|\([^)]*\)|<[^>]*>|\{[^}]*\}", " ", t)
        t = re.sub(r"(?m)^\s*[-–]?\s*[A-Z][A-Z .']{1,20}:", " ", t)     # SPEAKER:
        t = re.sub(r"♪[^♪]*♪?|#", " ", t)
        return bool(re.search(r"\w", t))
    desc = np.array([not spoken(c[2]) for c in cues])
    # a line that starts with a sound description: the words come later than the cue
    lead_desc = np.array([bool(re.match(r"\s*[-–]?\s*[\[(♪]", c[2])) for c in cues]) & ~desc
    print(f"  description-only lines {desc.sum()}, lines starting with a description {lead_desc.sum()} of {len(cues)}")
    if os.environ.get("DESC"):
        keep &= ~desc
        if os.environ.get("DESC") == "2":
            keep &= ~lead_desc
    C = np.zeros((len(cues), len(G)), np.float32)
    for gi, g in enumerate(G):
        x0 = np.clip(((st * (1 + s) + g) * S).astype(int), 0, len(spm)); x1 = np.clip(((en * (1 + s) + g) * S).astype(int), 0, len(spm))
        n = np.maximum(x1 - x0, 1)
        C[:, gi] = 1 - (cs[x1] - cs[x0]) / n
    MODE = os.environ.get("ONSET")
    if MODE:
        # where speech starts (silence -> speech), in seconds
        ons = (np.flatnonzero(np.diff(spm.astype(np.int8)) == 1) + 1) / S
        for gi, g in enumerate(G):
            t = st * (1 + s) + g
            k = np.clip(np.searchsorted(ons, t), 1, len(ons) - 1)
            d = np.minimum(np.abs(ons[k] - t), np.abs(ons[k - 1] - t))
            c = np.minimum(d, 1.5) / 1.5
            if MODE == "2":   # start inside ongoing speech: maybe a second line of one breath, half cost at most
                inside = spm[np.clip((t * S).astype(int), 0, len(spm) - 1)]
                c = np.where(inside, np.minimum(c, 0.5), c)
            C[:, gi] = c
    C[~keep] = 0
    acc = C[0].copy(); back = np.zeros(C.shape, np.int32); ar = np.arange(len(G))
    for i in range(1, len(cues)):
        j = int(np.argmin(acc)); take = acc[j] + JUMP < acc
        back[i] = np.where(take, j, ar); acc = np.where(take, acc[j] + JUMP, acc) + C[i]
    k = int(np.argmin(acc)); path = [k]
    for i in range(len(cues) - 1, 0, -1):
        k = int(back[i][k]); path.append(k)
    g = G[np.array(path[::-1])]
    off2 = g + s * st
    err2 = off2 - toff
    print(f"  LINE {JUMP}: {int((np.diff(g) != 0).sum())} changes; median |err| {np.median(np.abs(err2)):.2f} s, "
          f"90% within {np.percentile(np.abs(err2), 90):.2f} s, >1 s {(np.abs(err2) > 1).mean() * 100:.0f}%, >2 s {(np.abs(err2) > 2).mean() * 100:.0f}%")
if os.environ.get("LINE"):
    def onspeech(o):
        x0 = np.clip(((st + o) * S).astype(int), 0, len(spm)); x1 = np.clip(((en + o) * S).astype(int), 0, len(spm))
        return float(((cs[x1] - cs[x0]) / np.maximum(x1 - x0, 1))[keep].mean())
    print(f"  on speech: pieces {onspeech(off):.3f}, lines {onspeech(off2):.3f}, truth {onspeech(toff):.3f}")
if os.environ.get("ONSET"):
    def ocost(o):
        t = st + o; k = np.clip(np.searchsorted(ons, t), 1, len(ons) - 1)
        d = np.minimum(np.abs(ons[k] - t), np.abs(ons[k - 1] - t))
        return float(np.mean((d < 0.4)[keep]))
    print(f"  signed median {np.median(err2):+.2f} s; late >0.5 s {(err2 > 0.5).mean() * 100:.0f}%, early >1 s {(err2 < -1).mean() * 100:.0f}%; "
          f"starts within 0.4 s of a speech onset: result {ocost(off2):.2f}, truth {ocost(toff):.2f}")
if os.environ.get("LINE"):
    dis = np.abs(off - off2)[keep]
    # sharpness: for each stretch of the line path, how much worse the onset cost gets 0.3-0.6 s away
    ch = np.r_[0, np.cumsum(np.diff(g) != 0)]
    sharp = []
    for k in range(ch.max() + 1):
        sel = np.flatnonzero((ch == k) & keep)
        if len(sel) < 10: continue
        gi = int(np.argmin(np.abs(G - g[sel[0]])))
        base = C[sel, gi].mean()
        near = [C[sel, j].mean() for j in range(len(G)) if 0.3 <= abs(G[j] - G[gi]) <= 0.6]
        sharp.append((len(sel), min(near) - base if near else 0))
    wsharp = sum(n * x for n, x in sharp) / max(1, sum(n for n, _ in sharp))
    print(f"  methods disagree >0.5 s on {(dis > 0.5).mean() * 100:.0f}% of lines, >1 s {(dis > 1).mean() * 100:.0f}%; sharpness {wsharp:.3f} (min {min(x for _, x in sharp):.3f})")
