"""Test film only. From the ORIGINAL subtitles: video time = r * (t - T0) + T0 + C0 + d_i, where r is the tempo,
C0 = -5.9 s at T0 (the 'church' line), and d_i a per-cue residual (grid -25..+25 s, 0.1 s) chosen by Viterbi:
score = speech agreement of the cue at that time, minus LAM for every change of d (a cut/insert). A change may
only happen in a gap long enough that cues don't overlap. usage: dp.py [write r LAM]  (no args: scan r and LAM)."""
import os, re, shutil, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import numpy as np
import mp_subs, mp_subsync
d = "<FILM_A_DIR>"
out_p = os.path.join(d, "<FILM_A>.en.srt")
src = os.path.expanduser("~/.config/magneticplayer/subs-originals/2026-11-25/<FILM_A>.en.srt")
S = mp_subsync.SAMPLE
sig = 2 * mp_subsync.speech(os.path.join(d, "<FILM_A>.mp4")).astype(np.float32) - 1
P = np.r_[0, np.cumsum(sig)]
N = len(sig)
text = mp_subs.readable_srt(src, None)
cs = np.array(mp_subsync.cues(text))
T0, C0 = 308.9, -5.9
G = np.round(np.arange(-25, 25.01, 0.1), 1)
ANCH = {"church was": 302.0, "complications": 3643.0, "Latest word": 2101.0, "Don't look at it": 1150.0,
        "So, at this point there is": 1972.0}  # owner, +-1 s


def run(r, lam):
    base_a = r * (cs[:, 0] - T0) + T0 + C0
    base_b = r * (cs[:, 1] - T0) + T0 + C0
    n, k = len(cs), len(G)
    sc = np.empty((n, k), np.float32)
    for i in range(n):
        ia = np.clip(((base_a[i] + G) * S).astype(int), 0, N)
        ib = np.clip(((base_b[i] + G) * S).astype(int), 0, N)
        sc[i] = P[ib] - P[ia]
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if mp_subsync._TIME.search(b)]
    for key, want in ANCH.items():  # the owner's anchors: within +-1 s or out
        i = next(j for j, b in enumerate(blocks) if key in b)
        sc[i] -= np.where(np.abs(base_a[i] + G - want) > 1.0, 1e7, 0).astype(np.float32)
    best = sc[0].copy(); back = np.zeros((n, k), np.int32)
    for i in range(1, n):
        gap = base_a[i] - base_b[i - 1]  # d_i - d_{i-1} >= -gap
        # jump: from any j with G[j] <= G[s] + gap ; prefix max over j
        pm = np.maximum.accumulate(best); pa = np.zeros(k, np.int32)
        idx = np.arange(k); arg = np.zeros(k, np.int32); m = -1e18; am = 0
        for j in range(k):
            if best[j] > m: m, am = best[j], j
            arg[j] = am
        lim = np.searchsorted(G, G + gap + 1e-6, side="right") - 1
        ok = lim >= 0
        jump = np.where(ok, pm[np.clip(lim, 0, k - 1)] - lam, -1e18)
        jarg = arg[np.clip(lim, 0, k - 1)]
        stay = best
        take = jump > stay
        back[i] = np.where(take, jarg, idx)
        best = np.where(take, jump, stay) + sc[i]
    s = int(np.argmax(best)); total = float(best[s])
    path = [s]
    for i in range(n - 1, 0, -1):
        s = int(back[i][s]); path.append(s)
    path = path[::-1]
    dv = G[path]
    global SC
    SC = sc
    return total, dv, base_a, base_b


def report(r, lam, dv, base_a):
    cuts = [(i, dv[i - 1], dv[i]) for i in range(1, len(dv)) if dv[i] != dv[i - 1]]
    print(f"  r {r:.4f} lam {lam}: {len(cuts)} changes, d at start {dv[0]:+.1f}")
    for i, x, y in cuts:
        nxt = next((j for j in range(i + 1, len(dv)) if dv[j] != dv[i]), len(dv))
        gx, gy = int(np.argmin(np.abs(G - x))), int(np.argmin(np.abs(G - y)))
        gain = float(sum(SC[j][gy] - SC[j][gx] for j in range(i, nxt))) / S
        print(f"    before cue {i + 1:4d} at {(base_a[i] + y) / 60:6.2f} min (video): {x:+.1f} -> {y:+.1f} ({y - x:+.1f} s)"
              f"  evidence {gain:+.1f} s of speech over {nxt - i} cues")
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if mp_subsync._TIME.search(b)]
    for key, want in ANCH.items():
        i = next(k for k, b in enumerate(blocks) if key in b)
        t = base_a[i] + dv[i]
        print(f"    anchor '{key}': {t:8.1f} s vs heard {want:.0f} s ({t - want:+.1f})")


if len(sys.argv) > 1 and sys.argv[1] == "write":
    r, lam = float(sys.argv[2]), float(sys.argv[3])
    tot, dv, ba, bb = run(r, lam)
    report(r, lam, dv, ba)
    blocks = re.split(r"\n\s*\n", text.strip()); out = []; n = 0
    for b in blocks:
        if mp_subsync._TIME.search(b):
            off = r * (0 - T0) + T0 + C0 + dv[n]  # t*r + off
            out.append(mp_subsync._rewrite(b, r, off)); n += 1
        else:
            out.append(b)
    shutil.copy2(out_p, out_p + ".before-dp")
    tmp = out_p + ".mp-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(out) + "\n")
    os.replace(tmp, out_p)
    print("written")
else:
    for r in (0.999, 1.0):
        for lam in (4000,):
            tot, dv, ba, bb = run(r, lam)
            nc = int((np.diff(dv) != 0).sum())
            print(f"r {r} lam {lam}: score {tot:.0f} changes {nc}")
            if nc <= 12:
                report(r, lam, dv, ba)
