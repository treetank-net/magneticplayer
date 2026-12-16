exec(open("build.py").read().split("idx = sorted(match)")[0])
for ci in sorted(match):
    if 900 < cues[ci][0] < 1400: print(f"{cues[ci][0]:7.1f} {match[ci]:+6.1f} {cues[ci][2][:40]!r}")
