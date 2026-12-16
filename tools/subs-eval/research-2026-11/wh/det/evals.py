"""usage: evals.py words.tsv orig.srt candidate.srt [reference.srt]: candidate's line times vs what full Whisper heard"""
import re, sys, numpy as np
src = open("build.py").read().split("idx = sorted(match)")[0]
exec(src.replace("sys.argv[2]", repr(sys.argv[2])).replace("sys.argv[1]", repr(sys.argv[1])))
def starts(p):
    out = []
    for l in re.split(r"\n\s*\n", open(p).read().strip()):
        g = [int(x) for x in re.search(r"(\d+):(\d+):(\d+),(\d+)", l).groups()]; out.append(g[0]*3600+g[1]*60+g[2]+g[3]/1000)
    return np.array(out)
for p in sys.argv[3:]:
    c = starts(p); r = np.array([cues[i][0] + match[i] - c[i] for i in match])
    print(f"{p:22s} vs heard ({len(r)} lines): median {np.median(np.abs(r)):.2f} s, 90% within {np.percentile(np.abs(r), 90):.2f} s, >1 s {(np.abs(r) > 1).sum()}, >2 s {(np.abs(r) > 2).sum()}")
    for key, want in {"church was": 302.0, "Don't look at it": 1150.0, "So, at this point": 1972.0, "Latest word": 2101.0, "complications": 3643.0}.items():
        i = next((i for i, q in enumerate(cues) if key in q[2].replace("\n", " ")), None)
        if i is not None and "night" in p.lower() or (i is not None and "corr" in p): print(f"    '{key}' {c[i] - want:+.1f} s vs your ear")
