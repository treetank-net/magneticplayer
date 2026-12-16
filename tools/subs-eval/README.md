# Measuring subtitle timing

The tools behind every number in `docs/subtitle-timing.md`. They are for development and checks, not part of the
agent (`server/` is what ships). Run them where the film is (the server), with the agent's Whisper venv.

## The procedure

1. **The truth**: every word of the film with its time, by Whisper over the whole sound track (8 min on a GTX 970 for
   a 90-min film):

   ```bash
   V=~/.local/share/magneticplayer/whisper-venv; SP=$V/lib/python3.10/site-packages/nvidia
   LD_LIBRARY_PATH=$SP/cublas/lib:$SP/cudnn/lib:$SP/cuda_nvrtc/lib nice -n 10 \
     $V/bin/python whisper_words.py FILM.mkv words.tsv          # --language pl --model small for Polish speech
   ```

2. **The reference timing**: the original subtitles moved stretch by stretch to the words heard (the same method as the
   agent's Whisper re-timing, but on every word of the film):

   ```bash
   python3 truth.py words.tsv original.srt truth.srt --center -13     # the agent's fit offset as the centre
   ```

   Fewer than 15 matched lines: another film, another language, or a wrong `--center`.

3. **Compare** any number of candidates (the original, the agent's result, a re-timing by hand):

   ```bash
   python3 compare.py truth.srt original.srt agent.srt
   ```

   Read it the owner's way: the median and the share of lines more than 1 s off; "late" lines matter more than early
   ones (a line up to half a second early is fine).

4. **Listen** at a few lines (minute + text) before calling a film done: the truth is Whisper too.

The originals of every file the agent changed are in `~/.config/magneticplayer/subs-originals/<date>/`.

## Short probes and local word timing (2026-12-16)

Use an empty private output directory. The recording contains dialogue. Keep it outside Git.

```bash
python3 pipeline.py server film.mp4 orig.en.srt run --set PIECE=25 --record-parts
python3 probe_score.py orig.en.srt anchors.tsv run/whisper.srt --parts run/parts.jsonl
```

The second command requires unchanged cue text and file order. It pairs anchors by original
start and text, then uses cue index even if output times go backwards. Without `--parts` it
compares the saved file with a different lead. With recordings it also tries local timing
from three to six consecutive words, unique nearby within the recorded material. It scores
starts only and writes no SRT. The reference is loaded after all predictions.

### Results on the 1968 horror

One GTX 970 run with the installed 1.40.0 re-timer, the saved rhythm offset (-16.18 s),
original English SRT and 25 s target probes took 229.7 s including worker startup and
re-fitting. Actual requests vary in length near cuts. There were 75 requests, 31.1 minutes
of requested audio, 278 matches and 20 cuts. Replaying those exact requests locally with
the cached Silero mask reproduced the output byte for byte. Rhythm was not rerun. Time
to first playback, disk, host/device transfers and GPU compute were not measured separately.

All rows use the same 455 full-film word anchors. Strict means 0–1 s early, tolerant also
allows 100 ms late. Late counts starts more than 100 ms after the reference. Early counts
starts more than 1 s before it. Median is absolute distance to speech without lead correction.

| Start prediction | Strict | Tolerant | Late | Early | Median |
|---|---:|---:|---:|---:|---:|
| 25 s probes, default 150 ms lead | 318 | 341 | 94 | 20 | 352 ms |
| Same fit, 350 ms lead | 339 | 355 | 61 | 39 | 483 ms |
| 350 ms lead and local words | 350 | 363 | 64 | 28 | 380 ms |

The three archived 60 s runs scored 77.6–80.9% tolerant in 257–343 s.
The experimental 79.8% lies inside that range. Loads were not controlled. Six errors
over 2 s and two reversals remain in the short run. Do not ship this setting on this evidence.

In a diagnostic replay stopped after ten probes, alternating-line validation was 100%
within 1 s but only 47.3% of all anchors met the tolerant window. The metrics have
different thresholds and populations. At completion, 236 anchors started outside all
requested intervals. Only 152 of those met the window initially and 168 with the longer
lead. Prioritise probes in unverified dialogue regions and test by withholding whole
regions. A direct match and the reference share the same speech model.

### Rechecking apparent outliers

Separate short Whisper requests gave the following starts in film seconds. These are
diagnostic samples selected after scoring. Keep the original scores above unchanged.

| Copy | Full-film reference | Short recheck | Saved subtitle | Interpretation |
|---|---:|---:|---:|---|
| Horror | 1712.80 | 1719.58 | 1720.58 | Reference first word lasted 6.66 s. Verify onset. |
| Horror | 1975.46 | 1975.44 | 1979.43 | Both passes support a real late cue. |
| Horror | 3356.10 | 3358.22 | 3358.46 | Reference first word lasted 2.64 s. Verify onset. |
| Cam | 954.70 | 954.74 | 935.88 | Both passes support an early cue by about 19 s. |
| Cam | 1087.36 | 1087.94 | 1096.04 | Both passes support a late cue by about 8 s. |

Horror values use the first archived 60 s run. Cam values use the archived agent output
(126/186 tolerant, 37 late, 23 early). Near 3730 and 3736 s the cam dialogue repeats a
similar phrase. Flag repeated wording and implausible word durations before trusting an
anchor. Recheck suspect intervals against audio before using them to tune the model.

## Second pass on the noisy cam recording (2026-12-16)

The experimental scripts write new files only. Use a private directory. The active
agent does not run them. The original, saved and predicted files must have the same
cue identities. The experiment declines originals with overlapping speakers.

```bash
python3 pipeline.py server film.mkv original.srt run --record-parts
python3 recover.py film.mkv run/whisper.srt run/parts.jsonl 5963.209 extra.jsonl
python3 refine.py original.srt run/whisper.srt run/parts.jsonl trial.srt --extra extra.jsonl --anchors anchors.tsv
python3 refine.py original.srt saved.srt words.tsv full.srt
python3 probe_score.py original.srt separate-recording.jsonl full.srt
python3 -m unittest discover -s tools/subs-eval
```

Replace the duration with the actual container duration in seconds. For a playback
copy only, pass `--duration` to refine.py to omit trailing song cues entirely beyond
the end. Keep the untrimmed candidate for scoring.

The live experiment reused the archived rhythm offset and called the installed
Whisper re-timer directly on the original. It recorded 87 requests (74.4 min, 488.1 s
elapsed on GTX 970). The full fallback still skips low speech activity. Six of seven
remaining large errors after local correction fell outside all the recorded windows.
Recovering one or two 29 s windows per missed gap based on subtitle density added 12
requests (348 s of audio, 37.9 s elapsed). Anchor coverage rose from 174 to 183 of
186. These elapsed times include worker startup. Rhythm, offline refinement, playback,
GPU compute and transfer times were not measured separately.

The second pass finds contiguous word sequences, discounts ambiguous repeats, and
requires support before propagating large corrections within a stretch. A nearby
pair takes priority over a distant scene. Weighted isotonic regression keeps starts
ordered with space for reading, then durations are capped at the next start minus 50 ms.

| Same 186 full-film anchors | Strict | Tolerant | Late | Early | Over 2 s | Median absolute error |
|---|---:|---:|---:|---:|---:|---:|
| Fresh agent fit | 118 | 128 | 36 | 22 | 9 | 322 ms |
| Change only the lead from 150 to 320 ms | 128 | 133 | 28 | 25 | 9 | 430 ms |
| Local correction with recorded words | 147 | 153 | 18 | 15 | 7 | 330 ms |
| Local correction with extra probes | 153 | 159 | 17 | 10 | 1 | 330 ms |
| Withhold alternating anchor matches | 133 | 140 | 29 | 17 | 2 | 394 ms |
| Withhold alternating minutes of matches | 128 | 132 | 29 | 25 | 8 | 446 ms |

Both holdouts remove evidence from refinement only. The first pass is fixed. With
whole minutes absent the gain is small. The remaining large disagreement near 62 min
involves a phrase repeated about 5 s later inside a longer line. Keep it in the counts.

For the reverse check, use the archived agent SRT and full-film words for refinement.
Score both SRTs using the combined 87 + 12 live requests as a separate reference.
The scorer accepts globally unique, exact prefixes of 4–6 words with plausible timing.
On these 233 selected lines the archived result scored 175 strict, 186 tolerant,
31 late, 16 early and 6 over 2 s. The refined result scored 215 strict, 221 tolerant,
7 late, 5 early and 0 over 2 s. Median absolute error rose from 290 to 320 ms.
This subset favours clear speech. Both references use the same model and this film
was used for tuning. Do not extrapolate these rates to the whole film or other titles.
Both playback variants kept all 1,307 in-range cues in order without overlaps.
The other 45 cues were lyrics starting past the end of this copy.

## `research-2026-11/`

The scripts of the night the method was developed (2026-11-25/26), rebuilt word for word from the session transcripts
(two of them still existed on the server and matched byte for byte). Their own `README.md` lists each script's origin,
how it was run and what data it read. They import the agent's modules as they were then (agent 1.21.0, commit
`f4c35e5`), so most won't run against today's code unchanged; `whisper_words.py`, `truth.py` and `compare.py` above are
their maintained successors. Paths to films are placeholders.
