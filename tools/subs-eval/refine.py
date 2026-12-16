"""Experimental second pass for heavily cut films. Write a new SRT only, never the active file."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from probe_score import anchors, key, read, report, timing


def phrases(source, saved, parts):
    """Match contiguous phrases within one recording. Skip repeated subtitle/word matches."""
    positions = defaultdict(list)
    for _, _, raw in parts:
        words = [(t, timing.norm(w)) for t, w in raw if timing.norm(w)]
        for k in range(len(words) - 2):
            if 0 < words[k + 2][0] - words[k][0] <= 1.6:
                positions[tuple(w for _, w in words[k:k + 3])].append((words, k))

    tokens = [tuple(w for w in map(timing.norm, text.split()) if w) for _, _, text in source]
    owners = defaultdict(list)
    for i, line in enumerate(tokens):
        for j in range(len(line) - 2):
            owners[line[j:j + 3]].append((i, j))

    hits = {}
    for i, (start, _, _) in enumerate(saved):
        line = tokens[i]
        options = []
        for j in range(min(len(line) - 2, 4)):
            triple = line[j:j + 3]
            for words, k in positions.get(triple, ()):
                t = words[k][0]
                if abs(t - start) > 32:
                    continue
                size = 3
                while (j + size < len(line) and k + size < len(words)
                       and line[j + size] == words[k + size][1]
                       and words[k + size][0] - t < .6 * size + .6):
                    size += 1
                # A line may also occur inside a longer line spoken seconds later.
                rivals = [u for u, v in owners[triple] if u != i and abs(saved[u][0] - t) < 32
                          and tokens[u][v:v + size] == line[j:j + size]]
                if rivals and (size < 4 or abs(t - start) > 1.5):
                    continue
                if size < 4 and abs(t - start) > 4:
                    continue
                # Estimate an onset when the first few words were transcribed differently.
                onset = t - j * min(.32, (source[i][1] - source[i][0]) / len(line))
                options.append((size - .7 * j - .05 * abs(onset - start) - len(rivals), onset, size, j))
        if options:
            best, onset, size, skipped = max(options)
            if any(score >= best - .35 and abs(at - onset) > 1 for score, at, _, _ in options):
                continue
            hits[i] = (onset - start, size, skipped)
    return hits


def ordered(targets, weights, spacing):
    """Weighted isotonic regression after subtracting the minimum space for previous cues."""
    blocks = []
    floor = [0.]
    for step in spacing:
        floor.append(floor[-1] + step)
    for i, (target, weight) in enumerate(zip(targets, weights)):
        blocks.append((i, i + 1, (target - floor[i]) * weight, weight))
        while len(blocks) > 1 and blocks[-2][2] / blocks[-2][3] > blocks[-1][2] / blocks[-1][3]:
            _, end, total, mass = blocks.pop()
            start, _, left, other = blocks.pop()
            blocks.append((start, end, total + left, mass + other))
    return [max(0., total / mass) + floor[i] for start, end, total, mass in blocks for i in range(start, end)]


def refine(source, saved, parts, lead=.32, exclude=()):
    if not source or [key(c[2]) for c in source] != [key(c[2]) for c in saved]:
        raise ValueError("expected the same cues in original time order")
    if any(a[1] > b[0] for a, b in zip(source, source[1:])):
        raise ValueError("original simultaneous speakers require a separate layout")
    hits = phrases(source, saved, parts)
    for i in exclude:
        hits.pop(i, None)
    targets, weights = [], []
    for i, (start, _, _) in enumerate(saved):
        offset = start - source[i][0]
        nearby = []
        for j in range(max(0, i - 18), min(len(saved), i + 19)):
            if j not in hits or abs(saved[j][0] - start) > 90:
                continue
            if any(abs(saved[k][0] - source[k][0] - offset) > .6
                   for k in range(min(i, j), max(i, j) + 1)):
                continue
            delta, size, skipped = hits[j]
            if abs(delta) > 4 and size < 4:
                continue
            nearby.append((abs(saved[j][0] - start), delta, j))
        closest = sorted(nearby)[:5]
        # A pair of local observations should not be outvoted by a dense scene
        # on the far side of a long pause.
        local = [hit for hit in closest if hit[0] <= 15]
        if len(local) >= 2:
            closest = local
        neighbours = [delta for _, delta, _ in closest]
        shift = median(neighbours) if neighbours else .15
        # A large correction needs corroboration before moving adjacent dialogue.
        if abs(shift) > 4:
            agreeing = [j for _, d, j in closest if abs(d - shift) <= 1.5]
            if len(agreeing) < 2 or not any(hits[j][1] >= 5 for j in agreeing):
                shift = .15
        weight = 1
        if i in hits:
            delta, size, skipped = hits[i]
            if abs(delta - shift) < 1.4 or (size >= 4 and not skipped and abs(delta) < 2):
                shift = delta
                weight = 4 if not skipped else 2
        if weight == 1:
            support = [j for _, delta, j in closest if abs(delta - shift) <= 1.]
            bracketed = support and min(support) < i < max(support)
            radius = 15 if len(support) >= 3 else 10
            if not bracketed and (len(support) < 2 or min(abs(saved[j][0] - start) for j in support) > radius):
                shift = .15
        if weight == 1 and abs(shift - .15) < 1.2:
            # Small differences often belong to one speaker. Keep most of the
            # original estimate for a line without its own matching phrase.
            shift = .15 + .25 * (shift - .15)
        targets.append(start + shift - lead)
        weights.append(weight)

    spacing = [max(.35, min(1., (b - a) * .65)) + .05 for a, b, _ in source[:-1]]
    starts = ordered(targets, weights, spacing)
    result = []
    for i, (a, b, text) in enumerate(source):
        end = starts[i] + b - a
        if i + 1 < len(starts):
            end = min(end, starts[i + 1] - .05)
        if end <= starts[i]:
            raise ValueError("invalid duration")
        result.append((starts[i], end, text))
    return result, hits


def load_parts(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if path.suffix == ".tsv":
        words = [(float(a), word) for a, _, word in (line.split("\t", 2) for line in lines)]
        return [(0., words[-1][0], words)]
    return [json.loads(line) for line in lines]


def validate(source, saved, parts, result, reference):
    """Keep the saved fit fixed. Only the second pass loses access to the held-out evidence."""
    starts = [a for a, _, _ in saved]
    report("saved", starts, reference, reference)
    report("lead-only", [a - .17 for a in starts], reference, reference)
    report("refined", [a for a, _, _ in result], reference, reference)
    for label, group in (("alternating", lambda n, i: n % 2),
                         ("minute", lambda n, i: int(source[i][0] // 60) % 2)):
        predicted = {}
        for fold in (0, 1):
            held = {i for n, i in enumerate(sorted(reference)) if group(n, i) == fold}
            excluded = held if label == "alternating" else {
                i for i in range(len(source)) if group(0, i) == fold}
            trial, _ = refine(source, saved, parts, exclude=excluded)
            predicted.update({i: trial[i][0] for i in held})
        report(label, predicted, reference, reference)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "saved", "parts", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--anchors", type=Path, help="evaluate the second pass, including two holdout checks")
    parser.add_argument("--extra", type=Path, help="additional probes from recover.py")
    parser.add_argument("--duration", type=float, help="omit only trailing song cues starting beyond the film")
    args = parser.parse_args()
    source = sorted(read(args.original), key=lambda c: c[0])
    saved = read(args.saved)
    parts = load_parts(args.parts)
    if args.extra:
        parts.extend(load_parts(args.extra))
    result, hits = refine(source, saved, parts)
    if not hits:
        parser.error("no shared phrases")
    if args.anchors:
        validate(source, saved, parts, result, anchors(source, args.anchors))
    if args.duration is not None:
        count = len(result)
        while result and result[-1][0] >= args.duration and "♪" in result[-1][2]:
            result.pop()
        if not result or result[-1][1] > args.duration:
            parser.error("non-song dialogue or a partial cue extends beyond the film")
        print(f"{count - len(result)} trailing song cues past the film omitted")
    ts = timing.mp_subs._ts
    with args.output.open("x", encoding="utf-8") as f:
        for i, (a, b, text) in enumerate(result, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{text}\n\n")
    print(f"{len(result)} cues, {len(hits)} phrase candidates")


if __name__ == "__main__":
    main()
