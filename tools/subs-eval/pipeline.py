"""Runs the agent's own subtitle timing (one-shift fit → rhythm → Whisper by pieces) on a film and a subtitle file,
the way mp_subflow._prepare_baseline does, without touching the library or the agent: results go to an output folder.

    python3 pipeline.py <code dir> <video> <subs.srt> <out dir> [--language en] [--whisper auto|always|never]
                        [--no-guard]

<code dir>: a copy of the repo's server/ (so a changed algorithm can be tried before it is deployed). The agent's
config.json is read for the Whisper and rhythm settings (read only). Writes rhythm.srt / whisper.srt and summary.json.
--no-guard: keep Whisper's result even when too few heard lines agree (to measure it with compare.py).
"""
import argparse
import json
import os
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("code")
ap.add_argument("video")
ap.add_argument("subs")
ap.add_argument("out")
ap.add_argument("--language", default="en")
ap.add_argument("--whisper", default="auto", choices=["auto", "always", "never"])
ap.add_argument("--no-guard", action="store_true")
ap.add_argument("--record-parts", action="store_true",
                help="save live Whisper requests and words in a new parts.jsonl for offline experiments")
ap.add_argument("--hide", help="with --words: an anchors TSV (truth.py --anchors); every other anchor line's words are "
                "removed from what Whisper 'hears', and those anchors are written to <out>/hidden.tsv, so the timing "
                "is measured on lines it could not match (compare.py --anchors <out>/hidden.tsv)")
ap.add_argument("--set", action="append", default=[], help="mp_retime constant, e.g. --set LISTEN_ALL=0.9")
ap.add_argument("--words", help="answer Whisper from this full-film words TSV (whisper_words.py) instead of running it: "
                "the fit can be tried in seconds; the final check runs real Whisper")
a = ap.parse_args()
sys.path.insert(0, os.path.abspath(a.code))
import mp_retime  # noqa: E402
import mp_rhythm  # noqa: E402
import mp_subs  # noqa: E402

cfg = json.load(open(os.path.expanduser("~/.config/magneticplayer/config.json")))
for kv in a.set:
    k, v = kv.split("=", 1)
    setattr(mp_retime, k, type(getattr(mp_retime, k))(v))
if a.no_guard:
    mp_retime.MIN_AGREE = 0.0
if a.words:
    WORDS = [(float(x), w) for x, _, w in (l.rstrip("\n").split("\t", 2) for l in open(a.words, encoding="utf-8"))]

    class Replay:
        device = "replay"

        def __init__(self, *_):
            pass

        def words(self, a_, b_):
            return [(t, w) for t, w in WORDS if a_ <= t < b_]

        def close(self):
            pass
    mp_retime.Worker = Replay
    if a.hide:
        os.makedirs(a.out, exist_ok=True)
        anc = [l for l in open(a.hide, encoding="utf-8")][1::2]
        gone = []
        with open(os.path.join(a.out, "hidden.tsv"), "w", encoding="utf-8") as f:
            for l in anc:
                f.write(l)
                on, n = float(l.split("\t")[1]), len(l.split("\t")[2].split())
                gone.append((on - 0.05, on + 0.4 * n + 0.5))
        WORDS = [(t, w) for t, w in WORDS if not any(g0 <= t < g1 for g0, g1 in gone)]
os.makedirs(a.out, exist_ok=True)
if a.record_parts:
    if a.words:
        ap.error("--record-parts requires live Whisper")
    recording = os.path.join(a.out, "parts.jsonl")
    with open(recording, "x", encoding="utf-8"):
        pass

    class RecordingWorker(mp_retime.Worker):
        def words(self, start, end):
            words = super().words(start, end)
            with open(recording, "a", encoding="utf-8") as f:
                print(json.dumps([start, end, words]), file=f)
            return words

    mp_retime.Worker = RecordingWorker
text = mp_subs.readable_srt(a.subs, a.video)
summary = {}


def keep(name, srt, res):
    open(os.path.join(a.out, name + ".srt"), "w", encoding="utf-8").write(srt)
    res = {k: v for k, v in res.items() if k not in ("map", "onsets")}
    summary[name] = res
    print(name, json.dumps(res)[:600], flush=True)


t0 = time.time()
guess = None
try:
    new, res = mp_rhythm.retime(a.video, text, cfg)
    keep("rhythm", new, dict(res, secs=round(time.time() - t0, 1)))
    guess = {"offset": res["offset"]}
except mp_rhythm.RhythmError as e:
    summary["rhythm"] = {"error": str(e), "guess": {k: e.guess.get(k) for k in ("offset", "ratio", "verdict", "z")} if e.guess else None}
    print("rhythm:", e, flush=True)
    if e.guess:
        guess = {"offset": float(e.guess.get("offset") or 0.0)}
run = a.whisper == "always" or (a.whisper == "auto" and summary.get("rhythm", {}).get("verdict") != "good")
if run and guess is not None:
    t1 = time.time()
    prog = {}
    try:
        new, res = mp_retime.retime(a.video, text, mp_retime.settings(cfg), a.language, guess, prog)
        keep("whisper", new, res)
    except mp_retime.RetimeError as e:
        summary["whisper"] = {"error": str(e), "secs": round(time.time() - t1, 1), "heard": prog.get("heard")}
        print("whisper:", e, flush=True)
json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
if run and guess is not None:
    json.dump(prog, open(os.path.join(a.out, "progress.json"), "w"))
