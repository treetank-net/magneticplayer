"""Record extra speech probes for predicted dialogue missed by the first pass."""
import argparse
import json
from pathlib import Path
from statistics import median
import time

from probe_score import key, read, timing
from refine import phrases


def windows(cues, parts, duration):
    gaps = []
    end = 0.
    for a, b, _ in sorted(parts, key=lambda p: p[0]):
        if a > end:
            gaps.append((end, a))
        end = max(end, b)
    if end < duration:
        gaps.append((end, duration))
    for left, right in gaps:
        if right - left < 6:
            continue
        targets = [a for a, _, line in cues if left <= a < right and "♪" not in line
                   and sum(bool(timing.norm(x)) for x in line.split()) >= 4]
        # One dense probe per gap, two for gaps longer than two minutes.
        if targets:
            starts = [max(left, min(x - 9, right - 29)) for x in targets]
            start = max(starts, key=lambda a: sum(a + 4 <= x < a + 25 for x in targets))
            yield start, min(start + 29, right)
            if right - left <= 120:
                continue
            targets = [x for x in targets if abs(x - start - 14) > 45]
            if targets:
                other = max(targets, key=lambda x: sum(abs(x - y) < 11 for y in targets))
                second = max(left, min(other - 14, right - 29))
                yield second, min(second + 29, right)


def next_probes(source, saved, base, candidates, extra):
    """Return the next adaptive batch. Call again after each returned probe is recorded.

    The first call selects up to three candidates using subtitle density in saved-film time.
    Later calls select one at a time from uncertainty in completed recordings. No reference
    timings or unrecorded candidate words are consulted. At most twelve extra recordings are
    requested in total.
    """
    if len(extra) >= 12 or not candidates:
        return []
    completed = list(base) + list(extra)
    covered = [(a, b) for a, b, _ in completed]
    remaining = []
    for order, (a, b) in enumerate(candidates):
        if any(left <= a and b <= right for left, right in covered):
            continue
        cues = [(i, text) for i, (start, _, text) in enumerate(saved)
                if a <= start < b and "♪" not in text]
        long_count = sum(len(text.split()) >= 5 for _, text in cues)
        if not cues:
            continue
        remaining.append((a, b, order, cues, long_count))
    if not remaining:
        return []

    # Initial budget follows probe_budget.py: most long subtitle cues in an unrecorded window.
    if not extra:
        ranked = sorted(remaining, key=lambda x: (-x[4], -len(x[3]), x[0], x[2]))
        return [(a, b) for a, b, _, _, _ in ranked[:min(3, len(ranked), 12)]]

    observed = phrases(source, saved, completed)
    ranked = []
    for a, b, order, cues, long_count in remaining:
        nearby = [(i, delta) for i, (delta, _, _) in observed.items()
                  if min(abs(saved[i][0] - a), abs(saved[i][0] - b)) <= 150]
        left = [delta for i, delta in nearby if saved[i][0] < a]
        right = [delta for i, delta in nearby if saved[i][0] >= b]
        edge_change = abs(median(left) - median(right)) if left and right else 0.
        large_shift = max((abs(delta) for _, delta in nearby), default=0.)
        # Sparse windows offer little corroboration. Keep them for a possible
        # large jump, or a gap with no evidence on one side and multiple cues.
        if long_count < 2 and edge_change < 2 and large_shift < 4:
            if (left and right) or len(cues) < 2:
                continue
        if not long_count and not nearby:
            continue
        # A window with unseen dialogue is riskier when observed offsets disagree across it
        # or a nearby cue is itself far from the saved fit. Prefer substantial dialogue gaps.
        risk = long_count * 2 + len(cues) + min(edge_change, 20.) * 1.5 + min(large_shift, 20.) * .25
        ranked.append((-risk, -long_count, -len(cues), a, order, (a, b)))
    if not ranked:
        return []
    return [min(ranked)[-1]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("saved", type=Path)
    parser.add_argument("parts", type=Path)
    parser.add_argument("duration", type=float)
    parser.add_argument("extra", type=Path)
    parser.add_argument("--language", default="en")
    parser.add_argument("--adaptive", action="store_true", help="choose up to three initial probes, then one per result")
    parser.add_argument("--original", type=Path, help="original cue file, required for adaptive replay")
    args = parser.parse_args()
    parts = [json.loads(line) for line in args.parts.read_text(encoding="utf-8").splitlines()]
    saved = read(args.saved)
    probes = list(windows(saved, parts, args.duration))
    candidates = probes
    if args.adaptive:
        if args.original is None:
            parser.error("--adaptive requires --original for cue identity validation")
        source = sorted(read(args.original), key=lambda cue: cue[0])
        if [key(c[2]) for c in source] != [key(c[2]) for c in saved]:
            parser.error("--original and saved must contain the same cues in time order")
        probes = next_probes(source, saved, parts, candidates, [])
    print(len(probes), "initial probes,", sum(b - a for a, b in probes), "seconds", flush=True)
    if not probes:
        return
    config = json.loads((Path.home() / ".config/magneticplayer/config.json").read_text(encoding="utf-8"))
    before = time.monotonic()
    with args.extra.open("x", encoding="utf-8") as file:
        worker = timing.Worker(timing.settings(config), args.video, args.language)
        try:
            extra = []
            while probes:
                for a, b in probes:
                    words = worker.words(a, b)
                    item = [a, b, words]
                    print(json.dumps(item), file=file, flush=True)
                    extra.append(item)
                    print(round(a, 2), round(b, 2), len(words), flush=True)
                if not args.adaptive:
                    break
                probes = next_probes(source, saved, parts, candidates, extra)
        finally:
            worker.close()
    print(len(extra), "probes,", sum(b - a for a, b, _ in extra), "audio seconds,",
          round(time.monotonic() - before, 2), "seconds elapsed")


if __name__ == "__main__":
    main()
