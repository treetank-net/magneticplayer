"""Measure unchanged cues by identity and trial local word timing on recorded probes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
import mp_retime as timing  # noqa: E402


def read(path):
    # Sorting by the new start time would hide reversals and mix up cue identities.
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip())
    return [cue for block in blocks for cue in timing.parse(block)]


def key(text):
    return " ".join(text.split())


def anchors(source, path):
    index = defaultdict(list)
    for i, (start, _, text) in enumerate(source):
        index[round(start, 3), key(text)].append(i)
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        start, onset, text = line.split("\t", 2)
        i, = index[float(start), key(text)]
        if i in result:
            raise ValueError("duplicate reference cue")
        result[i] = float(onset)
    return result


def recorded_anchors(source, parts):
    """Unambiguous prefixes in a separate recording. Use no candidate timing to select them."""
    lines = [tuple(w for w in map(timing.norm, text.split()) if w) for _, _, text in source]
    owners = defaultdict(set)
    for i, line in enumerate(lines):
        for size in range(4, 7):
            for j in range(len(line) - size + 1):
                owners[line[j:j + size]].add(i)
    occurrences = defaultdict(list)
    for _, _, raw in parts:
        words = [(t, timing.norm(w)) for t, w in raw if timing.norm(w)]
        for i, (start, _) in enumerate(words[:-3]):
            if not .02 <= words[i + 1][0] - start <= .75:
                continue
            for size in range(4, min(6, len(words) - i) + 1):
                if words[i + size - 1][0] - start <= size * .55:
                    occurrences[tuple(w for _, w in words[i:i + size])].append(start)
    result = {}
    for i, line in enumerate(lines):
        phrase = line[:6]
        if len(phrase) < 4 or len(owners[phrase]) != 1 or len(occurrences[phrase]) != 1:
            continue
        start = occurrences[phrase][0]
        if abs(source[i][0] - start) < 80:
            result[i] = start
    return result


def refine(cues, parts, old_lead, lead):
    """Use a unique nearby phrase only within a single probe. Never read the reference."""
    phrases = defaultdict(list)
    for _, _, words in parts:
        words = [(t, timing.norm(w)) for t, w in words if timing.norm(w)]
        for i, (t, _) in enumerate(words):
            for size in range(3, min(6, len(words) - i) + 1):
                if words[i + size - 1][0] - t < size * 0.65:
                    phrases[tuple(w for _, w in words[i:i + size])].append(t)
    starts = [a + old_lead - lead for a, _, _ in cues]
    matched = set()
    for i, (a, _, text) in enumerate(cues):
        if (i and cues[i - 1][0] == a) or (i + 1 < len(cues) and cues[i + 1][0] == a):
            continue
        tokens = tuple(w for w in map(timing.norm, text.split()) if w)[:6]
        for size in range(len(tokens), 2, -1):
            near = [t for t in phrases.get(tokens[:size], ()) if abs(t - a - old_lead) < 3]
            if len(near) != 1 or abs(near[0] - a - old_lead) >= 1.5:
                continue
            proposed = near[0] - lead
            if (not i or proposed >= starts[i - 1] + .35) and (
                    i + 1 == len(cues) or proposed <= starts[i + 1] - .35):
                starts[i] = proposed
                matched.add(i)
            break
    return starts, matched


def report(label, starts, reference, subset):
    errors = [round(starts[i] - reference[i], 6) for i in subset]
    if not errors:
        return
    n = len(errors)
    print(label, json.dumps(dict(
        n=n, strict=sum(-1 <= e <= 0 for e in errors),
        tolerant=sum(-1 <= e <= .1 for e in errors),
        late=sum(e > .1 for e in errors), early=sum(e < -1 for e in errors),
        over2=sum(abs(e) > 2 for e in errors),
        median_abs=round(statistics.median(map(abs, errors)), 3))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("anchors", type=Path, help="reference TSV or a separate live recording (.jsonl)")
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--parts", type=Path)
    parser.add_argument("--old-lead", type=float, default=.15)
    parser.add_argument("--lead", type=float, default=.35)
    args = parser.parse_args()
    source = sorted(read(args.original), key=lambda c: c[0])
    candidate = read(args.candidate)
    if [key(c[2]) for c in source] != [key(c[2]) for c in candidate]:
        parser.error("expected same cues in original time order, without additions or deletions")
    starts = [a for a, _, _ in candidate]
    shifted = [a + args.old_lead - args.lead for a in starts]
    if args.parts:
        parts = [json.loads(line) for line in args.parts.read_text().splitlines()]
        refined, changed = refine(candidate, parts, args.old_lead, args.lead)
    if args.anchors.suffix == ".jsonl":
        if args.parts and args.anchors.samefile(args.parts):
            parser.error("use a separate recording as the reference")
        reference = recorded_anchors(source, [json.loads(line) for line in args.anchors.read_text().splitlines()])
    else:
        reference = anchors(source, args.anchors)
    if not reference:
        parser.error("no usable anchors")
    report("saved", starts, reference, reference)
    report("lead", shifted, reference, reference)
    if args.parts:
        report("local", refined, reference, reference)
        outside = [i for i, t in reference.items() if not any(a <= t < b for a, b, _ in parts)]
        report("outside-saved", starts, reference, outside)
        report("outside-local", refined, reference, outside)
        for label, subset in [("adjusted", reference.keys() & changed), ("remaining", reference.keys() - changed)]:
            report(label + "-saved", starts, reference, subset)
            report(label + "-local", refined, reference, subset)


if __name__ == "__main__":
    main()
