"""Second pass of the Whisper re-timing for hard copies (agent 1.43+): every line by its own heard phrase.

Why: on a cam recording or a copy cut in dozens of places the stretches of mp_retime put a line where its stretch is,
but the scatter inside a stretch leaves lines seconds off. Here each line that was heard as a phrase of 3+ consecutive
words (inside one Whisper request) takes the phrase's time; a line without its own phrase follows the lines heard near
it, a large correction only when two of them agree. The starts stay in order with room to read (weighted isotonic
regression), lines that overlapped in the original (two speakers) move together and still overlap, others never do.

Gaps nobody listened to (Silero heard no speech there, but the subtitles have dialogue) are probed by the subtitles:
up to 3 windows first, then one at a time where the heard lines disagree most around a gap, at most 12.

Measured 2026-12-16 on a cam recording against 186 full-film word anchors (tools/subs-eval, refine.py and
probe-budget.md): lines within the owner's window 128 → 159, more than 2 s off 9 → 1 (with the probes). Whole minutes
withheld from the second pass gain little, so it runs only where the first pass listened to the whole film.
"""
from collections import defaultdict
from statistics import median

import mp_retime

PROBE = 29.0      # seconds of one probe into a gap
FIRST, MAX_PROBES = 3, 12
EXTRA_LEAD = 0.17  # a refined line shows this much more before its speech (measured: late lines 36 → 18 of 186)
DEFAULT = 0.15     # an unconfirmed line's shift relative to the first pass (its lead, before EXTRA_LEAD)


def _tokens(text):
    return tuple(w for w in map(mp_retime.norm, text.split()) if w)


def phrases(cues, starts, parts):
    """{line: (heard onset - its start now, words matched, leading words skipped)} for lines heard as a phrase of 3+
    words within one request, near where the line is now; repeated phrases and ambiguous places are skipped."""
    positions = defaultdict(list)
    for _, _, raw in parts:
        words = [(t, mp_retime.norm(w)) for t, w in raw if mp_retime.norm(w)]
        for k in range(len(words) - 2):
            if 0 < words[k + 2][0] - words[k][0] <= 1.6:
                positions[tuple(w for _, w in words[k:k + 3])].append((words, k))
    tokens = [_tokens(c[2]) for c in cues]
    owners = defaultdict(list)
    for i, line in enumerate(tokens):
        for j in range(len(line) - 2):
            owners[line[j:j + 3]].append((i, j))
    hits = {}
    for i, start in enumerate(starts):
        line = tokens[i]
        options = []
        for j in range(min(len(line) - 2, 4)):
            triple = line[j:j + 3]
            for words, k in positions.get(triple, ()):
                t = words[k][0]
                if abs(t - start) > 32:
                    continue
                size = 3
                while (j + size < len(line) and k + size < len(words) and line[j + size] == words[k + size][1]
                       and words[k + size][0] - t < .6 * size + .6):
                    size += 1
                # the same words inside another line said nearby
                rivals = [u for u, v in owners[triple] if u != i and abs(starts[u] - t) < 32
                          and tokens[u][v:v + size] == line[j:j + size]]
                if rivals and (size < 4 or abs(t - start) > 1.5):
                    continue
                if size < 4 and abs(t - start) > 4:
                    continue
                # the first words heard differently: estimate the onset
                onset = t - j * min(.32, (cues[i][1] - cues[i][0]) / len(line))
                options.append((size - .7 * j - .05 * abs(onset - start) - len(rivals), onset, size, j))
        if options:
            best, onset, size, skipped = max(options)
            if any(score >= best - .35 and abs(at - onset) > 1 for score, at, _, _ in options):
                continue
            hits[i] = (onset - start, size, skipped)
    return hits


def ordered(targets, weights, spacing):
    """Weighted isotonic regression of the targets after the minimal room for the lines before."""
    blocks, floor = [], [0.0]
    for step in spacing:
        floor.append(floor[-1] + step)
    for i, (target, weight) in enumerate(zip(targets, weights)):
        blocks.append((i, i + 1, (target - floor[i]) * weight, weight))
        while len(blocks) > 1 and blocks[-2][2] / blocks[-2][3] > blocks[-1][2] / blocks[-1][3]:
            _, end, total, mass = blocks.pop()
            start, _, left, other = blocks.pop()
            blocks.append((start, end, total + left, mass + other))
    return [max(0.0, total / mass) + floor[i] for start, end, total, mass in blocks for i in range(start, end)]


def groups(cues):
    """Indices of lines that overlap in the original (two speakers): each group moves as one."""
    out, end = [], None
    for i, c in enumerate(cues):
        if out and c[0] < end:
            out[-1].append(i)
            end = max(end, c[1])
        else:
            out.append([i])
            end = c[1]
    return out


def shifts(cues, start, hits, lead_extra=EXTRA_LEAD, exclude=()):
    """New start of each group's first line. `start`: the first pass's film starts (with its lead) and `cues` the
    original (subtitle time); `hits` from phrases()."""
    gs = groups(cues)
    lead_of = [g[0] for g in gs]
    hits = {i: h for i, h in hits.items() if i in set(lead_of) and i not in exclude}
    n = len(cues)
    targets, weights = [], []
    for i in lead_of:
        s0 = start[i]
        offset = s0 - cues[i][0]
        nearby = []
        for j in range(max(0, i - 18), min(n, i + 19)):
            if j not in hits or abs(start[j] - s0) > 90:
                continue
            # only within the same stretch of the first pass
            if any(abs(start[k] - cues[k][0] - offset) > .6 for k in range(min(i, j), max(i, j) + 1)):
                continue
            delta, size, _ = hits[j]
            if abs(delta) > 4 and size < 4:
                continue
            nearby.append((abs(start[j] - s0), delta, j))
        closest = sorted(nearby)[:5]
        # a pair of lines heard close by beats a dense scene on the far side of a long pause
        local = [h for h in closest if h[0] <= 15]
        if len(local) >= 2:
            closest = local
        shift = median([d for _, d, _ in closest]) if closest else DEFAULT
        # a large correction needs two agreeing lines, one of them heard as 5+ words
        if abs(shift) > 4:
            agreeing = [j for _, d, j in closest if abs(d - shift) <= 1.5]
            if len(agreeing) < 2 or not any(hits[j][1] >= 5 for j in agreeing):
                shift = DEFAULT
        weight = 1
        if i in hits:
            delta, size, skipped = hits[i]
            if abs(delta - shift) < 1.4 or (size >= 4 and not skipped and abs(delta) < 2):
                shift = delta
                weight = 4 if not skipped else 2
        if weight == 1:
            support = [j for _, d, j in closest if abs(d - shift) <= 1.0]
            bracketed = support and min(support) < i < max(support)
            radius = 15 if len(support) >= 3 else 10
            if not bracketed and (len(support) < 2 or min(abs(start[j] - s0) for j in support) > radius):
                shift = DEFAULT
        if weight == 1 and abs(shift - DEFAULT) < 1.2:
            # small differences are often one speaker's habit: keep most of the first pass for an unheard line
            shift = DEFAULT + .25 * (shift - DEFAULT)
        targets.append(s0 + shift - DEFAULT - lead_extra)
        weights.append(weight)
    spacing = []
    for a, b in zip(gs, gs[1:]):
        span = min(max(cues[k][1] for k in a), cues[b[0]][0]) - cues[a[0]][0]
        spacing.append(max(.35, min(1.0, span * .65)) + .05)
    return gs, ordered(targets, weights, spacing)


def refine(cues, out, parts, exclude=()):
    """New [[start, end, text]] for the first pass's `out` (same lines as `cues`, in the same order) and the number
    of lines heard as phrases. Lines in a group keep their distances; ends are kept as long as they were, but a line
    never runs into the next one unless the original overlapped."""
    start = [c[0] for c in out]
    hits = phrases(cues, start, parts)
    gs, new = shifts(cues, start, hits, exclude=exclude)
    res = [list(c) for c in out]
    for g, s in zip(gs, new):
        d = s - start[g[0]]
        for k in g:
            res[k][0] = out[k][0] + d
            res[k][1] = out[k][1] + d
    for i in range(len(res) - 1):
        if cues[i][1] <= cues[i + 1][0] and res[i][1] > res[i + 1][0] - .05:
            res[i][1] = max(res[i][0] + .3, res[i + 1][0] - .05)
    return res, hits


def window_score(res, hits, start):
    """Share of lines heard as phrases that show 0-1 s before the phrase (the owner's window, 0.1 s late allowed)."""
    if not hits:
        return 0.0
    ok = 0
    for i, (delta, _, _) in hits.items():
        e = (start[i] + delta) - res[i][0]  # + = the line shows early
        ok += bool(-0.1 <= e <= 1.0)
    return float(ok / len(hits))


def gaps(cues_film, heard, duration):
    """Candidate windows into gaps nobody listened to that hold subtitle dialogue (lines of 4+ words), one or two per
    gap. `cues_film`: [[start, end, text]] in film time."""
    out, end = [], 0.0
    spans = []
    for a, b in sorted(heard):
        if a > end:
            spans.append((end, a))
        end = max(end, b)
    if end < duration:
        spans.append((end, duration))
    for left, right in spans:
        if right - left < 6:
            continue
        targets = [a for a, _, line in cues_film if left <= a < right and "♪" not in line and len(_tokens(line)) >= 4]
        if not targets:
            continue
        starts = [max(left, min(x - 9, right - PROBE)) for x in targets]
        start = max(starts, key=lambda a: sum(a + 4 <= x < a + 25 for x in targets))
        out.append((start, min(start + PROBE, right)))
        if right - left <= 120:
            continue
        targets = [x for x in targets if abs(x - start - 14) > 45]
        if targets:
            other = max(targets, key=lambda x: sum(abs(x - y) < 11 for y in targets))
            second = max(left, min(other - 14, right - PROBE))
            out.append((second, min(second + PROBE, right)))
    return out


def next_probes(cues, out, parts, candidates, done):
    """The next windows to hear: FIRST by subtitle density at the start, then one at a time where the lines heard
    around a gap disagree most; nothing after MAX_PROBES."""
    if done >= MAX_PROBES or not candidates:
        return []
    covered = [(a, b) for a, b, _ in parts]
    remaining = []
    for order, (a, b) in enumerate(candidates):
        if any(left <= a and b <= right for left, right in covered):
            continue
        inside = [(i, c[2]) for i, c in enumerate(out) if a <= c[0] < b and "♪" not in c[2]]
        if not inside:
            continue
        long_count = sum(len(text.split()) >= 5 for _, text in inside)
        remaining.append((a, b, order, inside, long_count))
    if not remaining:
        return []
    if not done:
        ranked = sorted(remaining, key=lambda x: (-x[4], -len(x[3]), x[0], x[2]))
        return [(a, b) for a, b, _, _, _ in ranked[:min(FIRST, MAX_PROBES)]]
    start = [c[0] for c in out]
    observed = phrases(cues, start, parts)
    ranked = []
    for a, b, order, inside, long_count in remaining:
        nearby = [(i, h[0]) for i, h in observed.items() if min(abs(start[i] - a), abs(start[i] - b)) <= 150]
        left = [d for i, d in nearby if start[i] < a]
        right = [d for i, d in nearby if start[i] >= b]
        edge_change = abs(median(left) - median(right)) if left and right else 0.0
        large_shift = max((abs(d) for _, d in nearby), default=0.0)
        if long_count < 2 and edge_change < 2 and large_shift < 4:
            if (left and right) or len(inside) < 2:
                continue
        if not long_count and not nearby:
            continue
        risk = long_count * 2 + len(inside) + min(edge_change, 20.0) * 1.5 + min(large_shift, 20.0) * .25
        ranked.append((-risk, -long_count, -len(inside), a, order, (a, b)))
    return [min(ranked)[-1]] if ranked else []
