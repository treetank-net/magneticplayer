import re, sys, numpy as np
exec(open("build.py").read().split("idx = sorted(match)")[0].replace("sys.argv[2]", "'hgf-hi.srt'").replace("sys.argv[1]", "'hgf.tsv'"))
first = {i for i in match if i == 0 or cues[i - 1][0] != cues[i][0]}
out = []
for l in re.split(r"\n\s*\n", open("hgf-hi-w.srt").read().strip()):
    m = re.search(r"(\d+):(\d+):(\d+),(\d+)", l); g = [int(x) for x in m.groups()]; out.append(g[0]*3600+g[1]*60+g[2]+g[3]/1000)
for name, S in (("first speaker", first), ("second speaker", set(match) - first)):
    r = np.array([cues[i][0] + match[i] - out[i] for i in S])
    print(name, len(r), "median |err|", round(float(np.median(np.abs(r))), 2), ">1 s", int((np.abs(r) > 1).sum()), "mean", round(float(r.mean()), 2))
