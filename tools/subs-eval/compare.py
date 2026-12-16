"""How far a subtitle file's line starts are from the truth (truth.py), the owner's way: what matters is the start of
the speech; up to ~0.5 s early is good, late or far early is wrong (docs/subtitle-timing.md).

usage: compare.py TRUTH.srt CANDIDATE.srt [CANDIDATE2.srt ...] [--lead 0.15]
Lines are paired by their text (the first words), so a candidate may have dropped or merged lines. Per candidate:
the median |start - truth|, the 90th percentile, how many lines are more than 1 s / 2 s off, how many are late by more
than 0.3 s (shown after the speech starts), and lines on screen at once that weren't in the truth. Then the owner's
window: the share shown 0-1 s before the speech (fine), late by more than 0.1 s, early by more than 1 s."""
import argparse
import re

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("truth"); ap.add_argument("cands", nargs="+")
ap.add_argument("--lead", type=float, default=0.15, help="the agent shows lines this early on purpose")
ap.add_argument("--anchors", action="store_true", help="TRUTH is truth.py's --anchors TSV: each line measured "
                "against its own heard onset, not its stretch")
a = ap.parse_args()


def read_srt(p):
    out = []
    for blk in re.split(r"\n\s*\n", open(p, encoding="utf-8", errors="replace").read().replace("\r", "").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", blk)
        if m:
            g = [int(x) for x in m.groups()]
            text = " ".join(l for l in blk.split("\n")[1:] if "-->" not in l)
            out.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                        re.sub(r"[^\w ]", "", text.lower()).strip()))
    return out


def overlaps(c):
    return sum(1 for i in range(len(c) - 1) if c[i][1] > c[i + 1][0] + 0.01)


if a.anchors:
    truth = []
    for l in open(a.truth, encoding="utf-8"):
        st, on, text = l.rstrip("\n").split("\t", 2)
        truth.append((float(on), float(on), re.sub(r"[^\w ]", "", text.lower()).strip()))
else:
    truth = read_srt(a.truth)
by_text = {}
for t in truth:
    by_text.setdefault(t[2], []).append(t[0])
print(f"truth: {len(truth)} lines, {overlaps(truth)} overlapping")
for p in a.cands:
    c = read_srt(p)
    d = []
    for st, _, text in c:
        ts_ = by_text.get(text)
        if ts_:
            d.append(min(ts_, key=lambda x: abs(x - st)) - a.lead - st)  # + = the line comes early
    d = np.array(d)
    if not len(d):
        print(f"{p}: no line matches the truth's text")
        continue
    e = np.abs(d)
    print(f"{p}: {len(d)}/{len(c)} lines paired; median {np.median(e):.2f} s, 90 % within {np.percentile(e, 90):.2f} s, "
          f">1 s {(e > 1).sum()} ({(e > 1).mean() * 100:.0f} %), >2 s {(e > 2).sum()}, late >0.3 s {(d < -0.3).sum()}, "
          f"overlaps {overlaps(c)}")
    x = d + a.lead  # how early the line comes before the speech, without the lead
    # the owner's window (2026-12-16): 0.1-1 s early is fine, late is not; the truth's word times are ~0.1 s exact, so
    # "late" means more than 0.1 s after the speech starts
    print(f"    owner's window: {((x >= -0.1) & (x <= 1.0)).mean() * 100:.0f} % fine (up to 1 s early), "
          f"late >0.1 s {(x < -0.1).sum()} ({(x < -0.1).mean() * 100:.0f} %), early >1 s {(x > 1.0).sum()} ({(x > 1.0).mean() * 100:.0f} %)")
