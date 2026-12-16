"""Audit a second pass with separately decoded windows, including unseen dialogue."""
import argparse
from pathlib import Path

from probe_score import read, recorded_anchors, report
from refine import load_parts, refine


def compare(source, saved, base, extra, audit):
    def starts(cues):
        if any(a < 0 or a >= b for a, b, _ in cues):
            raise ValueError("invalid cue duration or start")
        return [a for a, _, _ in cues]

    initial = starts(saved)
    variants = {"saved": initial, "lead-only": [s - .17 for s in initial]}
    for n in sorted({0, min(3, len(extra)), len(extra)}):
        trial, hits = refine(source, saved, base + extra[:n])
        if any(a[1] > b[0] for a, b in zip(trial, trial[1:])):
            raise ValueError("overlapping result")
        print(f"extra={n} matched={len(hits)}")
        variants[f"extra-{n}"] = starts(trial)

    recordings = base + extra
    if {(a, b) for a, b, _ in recordings} & {(a, b) for a, b, _ in audit}:
        raise ValueError("audit must use separately decoded intervals")
    reference = recorded_anchors(source, audit)
    if not reference:
        raise ValueError("no eligible anchors")
    unseen = [part for part in audit if all(part[1] <= a or b <= part[0] for a, b, _ in recordings)]
    outside = {i for i, t in reference.items() if any(a <= t < b for a, b, _ in unseen)}
    for group, ids in (("all", reference.keys()), ("unseen", outside), ("redecoded", reference.keys() - outside)):
        print(f"{group} n={len(ids)}")
        for label, prediction in variants.items():
            report(label, prediction, reference, ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    p = parser.parse_args().folder
    source = sorted(read(p / "original.srt"), key=lambda c: c[0])
    compare(source, read(p / "saved.srt"), load_parts(p / "base.jsonl"),
            load_parts(p / "extra.jsonl") if (p / "extra.jsonl").exists() else [],
            load_parts(p / "audit.jsonl"))


if __name__ == "__main__":
    main()
