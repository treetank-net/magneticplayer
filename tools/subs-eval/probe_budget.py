"""Compare fixed and adaptive budgets on archived requests before opening the reference."""
import argparse
from pathlib import Path

from probe_score import anchors, read, report
from refine import refine, load_parts
from recover import next_probes


def replay(source, saved, base, extra):
    """Reveal each recorded response only after its time range is requested."""
    recordings = {(a, b): (a, b, words) for a, b, words in extra}
    if len(recordings) != len(extra):
        raise ValueError("duplicate recording interval")
    candidates = list(recordings)
    chosen = []
    while True:
        batch = next_probes(source, saved, base, candidates, chosen)
        if not batch:
            return chosen
        if len(chosen) + len(batch) > 12:
            raise ValueError("adaptive probe budget exceeded")
        for interval in batch:
            chosen.append(recordings.pop(tuple(interval)))


def rank_extra(saved, base_parts, extra_parts):
    """Prioritize probes covering unseen dialogue with the most long subtitle cues."""
    covered = [(a, b) for a, b, _ in base_parts]
    ranked = []
    for original_order, part in enumerate(extra_parts):
        a, b, _ = part
        if any(left <= a and b <= right for left, right in covered):
            continue
        cues = [text for start, _, text in saved if a <= start < b and "♪" not in text]
        long = sum(sum(bool(x) for x in text.split()) >= 5 for text in cues)
        # Stable tiebreaks keep ordering independent of anchor contents.
        ranked.append((-long, -len(cues), a, original_order, part))
    return [row[-1] for row in sorted(ranked)]


def evaluate(label, source, saved, parts, anchor_map):
    result, _ = refine(source, saved, parts)
    starts = [a for a, _, _ in result]
    report(label, starts, anchor_map, anchor_map)
    if any(a < 0 or a >= b for a, b, _ in result) or any(
            a[1] > b[0] for a, b in zip(result, result[1:])):
        raise ValueError(f"{label}: invalid cue times or overlapping dialogue")


def holdout_minutes(source, saved, parts, anchor_map):
    for parity in (0, 1):
        excluded = {i for i in range(len(source)) if int(source[i][0] // 60) % 2 == parity}
        result, _ = refine(source, saved, parts, exclude=excluded)
        held = {i: t for i, t in anchor_map.items() if int(source[i][0] // 60) % 2 == parity}
        report(f"minute-parity-{parity}-heldout", {i: result[i][0] for i in held}, anchor_map, held)


def film(name, original, saved_path, parts_path, extra_path, anchors_path):
    source = sorted(read(original), key=lambda cue: cue[0])
    saved = read(saved_path)
    base = load_parts(parts_path)
    extra = load_parts(extra_path)
    ordered = rank_extra(saved, base, extra)
    adaptive = replay(source, saved, base, extra)
    reference = anchors(source, anchors_path)
    print(f"## {name}\nbase_windows={len(base)} extra_available={len(extra)} anchors={len(reference)}")
    report("saved", [a for a, _, _ in saved], reference, reference)
    # Prefix scores are diagnostic only. The policy has already stopped.
    for size in range(3, len(adaptive)):
        evaluate(f"adaptive-prefix-{size}", source, saved, base + adaptive[:size], reference)
    if len(ordered) <= 12:
        full, _ = refine(source, saved, base + ordered)
        candidate, _ = refine(source, saved, base + adaptive)
        print(f"adaptive_equals_full={candidate == full}")
    trials = [(budget, ordered[:budget]) for budget in (0, 3, 6, 12)]
    for budget, chosen in [*trials, ("adaptive", adaptive)]:
        parts = base + chosen
        seconds = sum(b - a for a, b, _ in chosen)
        print(f"budget={budget} audio_s={seconds:.1f} selected_starts={[round(p[0], 1) for p in chosen]}")
        evaluate(f"refined-{budget}", source, saved, parts, reference)
        holdout_minutes(source, saved, parts, reference)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--cam-extra", type=Path, required=True)
    args = parser.parse_args()
    root = args.data
    film("cam recording", root / "cam/orig.en.srt", root / "cam60/out.srt",
         root / "cam60/parts.jsonl", args.cam_extra, root / "cam/anchors.tsv")
    source = sorted(read(root / "notld/orig.en.srt"), key=lambda cue: cue[0])
    saved = read(root / "notld25/out.srt")
    parts = load_parts(root / "notld25/parts.jsonl")
    reference = anchors(source, root / "notld/anchors.tsv")
    overlaps = sum(a[1] > b[0] for a, b in zip(source, source[1:]))
    print(f"## Night of the Living Dead\nbase_windows={len(parts)} anchors={len(reference)} original_overlaps={overlaps}")
    if overlaps:
        print("refinement=skipped; simultaneous original cues are protected by refine()")
    else:
        report("saved", [a for a, _, _ in saved], reference, reference)
        evaluate("refined", source, saved, parts, reference)
        holdout_minutes(source, saved, parts, reference)


if __name__ == "__main__":
    main()
