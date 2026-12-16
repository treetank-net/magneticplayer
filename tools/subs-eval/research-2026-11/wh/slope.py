import numpy as np, sys
exec(open("build.py").read().split("idx = sorted(match)")[0].replace("sys.argv[2]", "'%s'" % sys.argv[2]).replace("sys.argv[1]", "'%s'" % sys.argv[1]))
idx = sorted(match); t = np.array([cues[i][0] for i in idx]); o = np.array([match[i] for i in idx])
# one common slope, a free offset per stretch; try cut sets of growing size, greedily (robust: median abs residual)
def fit(cuts, a):
    seg = np.searchsorted(cuts, t); r = np.empty_like(o)
    for s in np.unique(seg):
        m = seg == s; r[m] = o[m] - a * t[m] - np.median(o[m] - a * t[m])
    return r
def best_a(cuts):
    A = np.arange(-0.004, 0.0041, 0.00005)
    e = [np.median(np.abs(fit(cuts, a))) for a in A]; k = int(np.argmin(e)); return A[k], e[k]
cuts = []
for step in range(8):
    a, e = best_a(cuts); r = fit(cuts, a)
    print(f"{len(cuts)} cuts {[round(c/60,1) for c in cuts]}: tempo {a*100:+.3f}% ({a*t[-1]:+.1f} s over the film), median err {e:.2f} s, >1 s {(np.abs(r)>1).sum()}")
    # next cut: the split point that lowers the error most
    cand = t[::10]; best = None
    for c in cand:
        if any(abs(c - x) < 60 for x in cuts): continue
        cc = sorted(cuts + [c]); ee = np.median(np.abs(fit(cc, a)))
        if best is None or ee < best[0]: best = (ee, c)
    cuts = sorted(cuts + [best[1]])
