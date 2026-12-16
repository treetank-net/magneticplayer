exec(open("build.py").read().split("idx = sorted(match)")[0])
for ci, c in enumerate(cues):
    if c[0] > 5300: print(f"{c[0]:7.1f} {match.get(ci, float('nan')):+6.1f} {c[2][:45]!r}")
