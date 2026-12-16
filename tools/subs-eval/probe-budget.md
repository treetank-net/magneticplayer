# Extra-probe budget check

Run locally with the archived data directory and `extra.jsonl`. The selector ranks the 12 recorded cam-recording windows using only uncovered subtitle dialogue density and long cue count. Anchor timings are read only after selection. Each budget starts from the same 87 saved windows.

## Cam recording

The saved fit scores 128/186 tolerant anchors, with 36 late, 22 early, 9 over 2 s, and 322 ms median absolute error. The second pass with no extra probes scores 153/186, with 18 late, 15 early, 7 over 2 s, and 330 ms median. Three extra windows increase this to 159/186 and reduce early errors to 9 and errors over 2 s to 3. Six score 159/186, 17 late, 10 early, and 2 over 2 s. Twelve score 159/186, 17 late, 10 early, and 1 over 2 s. Median absolute error remains 330 ms. No candidate has a start reversal.

With whole-minute parity holdout in refinement, three and six windows do not change the fold scores (59/83 and 73/103 tolerant). Twelve change one held-out anchor in one fold (59/83 and 73/103). This means the apparent all-anchor improvement is concentrated in directly observed areas and does not show reliable transfer to withheld minutes.

## Night of the Living Dead

The original has 934 cues and zero adjacent time overlaps, so the existing refinement guard permits a trial. On 455 anchors, the saved fit scores 341 tolerant, 94 late, 20 early, 6 over 2 s, with 352 ms median absolute error. Refinement scores 363 tolerant, 70 late, 22 early, 4 over 2 s, with 366 ms median. Both minute-parity holdouts are weaker: 186/239 and 167/216 tolerant. Starts remain ordered and cue durations do not overlap after refinement.

## Decision

The experimental adaptive mode ranks the first three probes by long dialogue count
in film time. It then requests one window at a time, using only completed responses.
Sparse windows with evidence on both sides need a median offset change of at least
2 s or a nearby discrepancy of at least 4 s. The cap is twelve. These thresholds
were explored on this recording. The default live mode still records all candidates.

```bash
python3 recover.py film.mkv saved.srt parts.jsonl 5963.209 adaptive.jsonl --adaptive --original original.srt
python3 probe_budget.py DATA_DIR --cam-extra DATA_DIR/extra.jsonl
```

Replay uses the full archive as a response store. It selects 10 of 12 windows,
290 rather than 348 seconds of additional audio. All 1,352 resulting cues including
end times and text are identical to the twelve-window output. The same 159/186
tolerant score and one error over 2 s were reached after seven, but 19 starts still
differed by up to 2.09 s outside that comparison. Seven is not a validated stop rule.
No new GPU time was measured. The held-out minute result remains 132/186.

Keep the current safety guard and do not change the production sampling policy on these results. The cam recording shows only small in-sample gains from three chosen windows, with no whole-minute holdout gain. The second title suggests refinement is mechanically safe when the original has no overlaps, but its holdouts do not establish robust improvement. This is a two-title diagnostic using shared Whisper-derived references, not evidence of generalization.

## Separate film with a constant shift

The next test kept the above settings fixed. On another English-language film the
saved agent fit added 540 ms to all 1,160 original starts. There were no original
overlaps. The 18 initial 29 s windows each covered a dense dialogue passage in a
different eighteenth of the film. There were 146 matching phrases, none more than
2 s from the saved fit. The adaptive selector still used all 12 extra windows out
of 35 candidates. On the GTX 970, the initial requests including worker startup took
69.0 s and the extra requests on the same worker took 43.1 s. The existing fit,
separate audit, offline refinement, playback and individual transfer or GPU costs
are outside these timings.

Run `python3 audit_refinement.py DIRECTORY` with original.srt, saved.srt, base.jsonl,
extra.jsonl and audit.jsonl. Audit audio used a separate decode starting 5 s earlier
for each fitted window, plus 18 dense windows disjoint from all fitting requests.
All variants use the same reference. A separate decode still shares the model and
much of the audio. The controls only assess clear, recognisable speech.

| Variant | Strict / 181 | Tolerant / 181 | Late | Early | Median absolute | Tolerant on unseen / 54 |
|---|---:|---:|---:|---:|---:|---:|
| Saved | 121 | 148 | 31 | 2 | 200 ms | 41 |
| Saved 170 ms earlier | 161 | 169 | 9 | 3 | 290 ms | 48 |
| Refine initial windows | 164 | 171 | 7 | 3 | 310 ms | 48 |
| Add three | 164 | 171 | 7 | 3 | 320 ms | 48 |
| Add twelve | 167 | 172 | 7 | 2 | 320 ms | 48 |

Two errors exceeded 2 s in every row. At 36:40.88 a further decode placed the
phrase at 36:40.84, contradicting the audit timestamp of 36:38.42 amid repeated
dialogue. At 66:56.94 the subtitle precedes speech near 66:59 in both decodes.
Both cases remain in the scores. The latter follows a long pause. For this class
of film test a cheap timing preference and targeted checks at dialogue restarts
before spending the full extra budget. Do not infer a universal lead from this film.

## Shipped

Agent 1.43.0 (`server/mp_refine.py`) runs this second pass, with the adaptive probes, only when the first pass
listened to the whole film, and keeps it only when it is better on the heard phrases. A live run on the cam
recording scored 165 of 186 in the tolerant window (16 late, 5 early, 1 over 2 s) in 543 s with 10 probes; see
`docs/subtitle-timing.md`.
