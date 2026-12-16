# Subtitle timing: the method, the owner's rules, how it is checked

How the agent's subtitle timing came about, what "good" means, how a result is verified and what is still open. The
code is described in `architecture.md` ("Fitting to the film", "Re-timing by Whisper", "Timing by the rhythm of
speech", "Translations fitted to a baseline", "Automatic subtitles after a download"); this file keeps the reasoning
and the procedure, so that a film can be restored again without the old sessions. The measuring tools are in
`tools/subs-eval/` (see the end).

## The owner's rules

1. **The start of the speech is what matters**, not how long a line stays: a line up to half a second early is good,
   at the moment of speech it is ideal, only lines much too early or even slightly late are wrong. How long a line
   stays is the subtitles' own quality and needn't be changed (lines may stay longer as long as they don't overlap).
2. **The model is "ax+b, as at school"**: two points that agree give tempo and offset, a third confirms them. Where
   the subtitles start to drift away, keep the same tempo and add a control point before and after the break to get
   the next stretch's offset ("cx+d"). Whisper is pointed at both sides of every break.
3. **Baseline first**: after a download, the subtitles in the film's own language are timed as well as possible,
   then every other language follows them. Polish speech or a computer without a GPU: the rhythm of speech (Silero)
   is the source.
4. **Sources**: the file's own subtitles and the free services without limits first; OpenSubtitles (best files, few
   downloads a day) only as a backup in the automatic flow. archive.org counts as an open source and is built in.
5. **Who decides**: the one who plays decides which subtitles come most, then the one who downloaded.
6. **Everything is configurable**, if not in the app then by the agent's MCP tools (`/api/config/subtitles`).
7. **Lines that are audio description** (`[door slams]`, `(laughs)`, `♪`) count less, never zero: they can be
   mislabelled both ways.
8. **Test on fresh material**, not only on the film the method was tuned on.
9. **Restoration is the agent's job, reached from the app**: running Whisper by hand through the API is not the
   procedure (owner, 2026-12-16).

## How a film was restored by hand (the night of 2026-11-25), and what each step taught

The hardest case was a noisy 1968 mono horror (a DVD-sourced copy with many splices). In order:

1. **The one-shift fit** (speech detection then, webrtcvad) gave z 4.3 at -23 s, under the 4.5 threshold: left
   alone, correctly. Candidates of other films (a remake, a commentary track) showed z 1.1-3.3 and the wrong length.
2. **The owner's ear points** (a stopgap before neural networks were tried, not a feature): a line's text and the player's clock at about 5 min and 1 h (later more), ±1 s.
   Two points gave a rate of 0.99415 plus an offset. A residual of 1 s at 36 min said: not drift, splices.
3. **Piecewise offsets from speech detection** (windowed alignment, then a Viterbi over lines with a cost per
   offset change, a cut only in a gap long enough that lines don't overlap, rates incl. 24/23.976; long lines split
   into sentences timed by text length). It failed: webrtcvad takes music, radio and screams for speech, and the
   "extra sure" pieces weren't.
4. **Whisper** (faster-whisper `small.en`, word timestamps): the first words of each line matched to the words heard
   (difflib ratio), a piecewise-constant offset by Viterbi, a cut in the largest gap between matched lines.
   Pitfalls, each now handled in the code:
   - `vad_filter=True` put words 5-6 s early where speech is sparse (the film's end);
   - decoding the whole track lost ~15 s over the film: `-af aresample=async=1:first_pts=0`;
   - a GTX 970 (Maxwell) needs CTranslate2 3.24 + CUDA 11 (faster-whisper 0.10.1), see install-and-maintenance.md;
   - DVD subtitles split two speakers into two cues with the same start: only the first is a timing sample (else
     everything comes out ~0.4 s late), and their overlap must stay (trimming cut the first speaker to 0.3 s);
   - a lone line heard exactly can be right while its neighbours move: it keeps its own time (a spectrogram showed
     speech, music and silence clearly apart there; both re-timings had broken that line).
5. **Whisper by pieces** (the owner's ax+b): 1-minute pieces where the subtitles are dense, one tempo + an offset per
   stretch, bisection between pieces in different stretches until each cut is located, the cut in the largest gap.
   A 92-min comedy: 13 min heard in 82 s; the horror: 26 of 95 min in 155 s. This became `mp_retime`.
6. **Silero instead of webrtcvad**: on the same pieces Silero marked only real speech (0.13 s of CPU per 50 s;
   18/20 ten-minute pieces within 1 s against 15/20). This became the fit's detector and `mp_rhythm`.
7. **Rhythm only** (`mp_rhythm`): per-line Viterbi on speech onsets (silence → speech), Silero's onset lag, the lead.
   Good on clean sound, "unsure" on the horror, where Silero itself prefers a wrong fit: there only Whisper helps.
8. **Translations to the baseline** (`mp_rhythm.translate`): three hypotheses (written for this copy, for the
   baseline's original release, for another copy), the simplest that fits wins; "lift" over chance tells this film's
   translations (0.15-0.72) from another film's (0.07-0.08).

## How a result is checked

1. **The owner's ear** at named lines (minute + text, ~1 s precision). The player loads the file when the film opens:
   reopen it after a change.
2. **Full-film Whisper as the truth**: every word with its time; for each line the onset of its first words.
   Metrics: the median |line start - speech onset|, the share of lines more than 1 s and 2 s off, the number of lines
   on screen at once (overlaps not in the original).
3. **The fit's z** (how far above chance the one-shift fit is) and the verdict.
4. **Fresh material**: a method is accepted only after films it wasn't tuned on.

Measured (jmpc, GTX 970, 2026-11-26): full-film Whisper on the comedy 0.14 s median, 26 of 1006 lines over 1 s;
Whisper by pieces 0.29 s (comedy), 0.40 s (horror), 0.23-0.29 s on a noir cut 6 times with subtitles 75 s off (98 s
on the GPU, 310 s on the CPU); rhythm only 0.14 s (comedy), 0.23 s (noir), 0.35-0.49 s with 16-23 % over 1 s on the
horror ("unsure"); Polish lines within 0.4 s of the Whisper-timed English ones 69-95 % (one shift: 42-88 %).

**Agent 1.40.0 (2026-12-16)**, measured with `tools/subs-eval/pipeline.py` (the agent's own flow: rhythm, then Whisper
by pieces) on the 1968 horror and a cam recording, against **anchors** (`truth.py --anchors`: lines whose first 4+
words are heard exactly and nowhere similar nearby; 455 and 186 lines). The owner's window (2026-12-16): a line shown
0-1 s before its speech is fine, a late one (more than 0.1 s, the truth's precision) is not.

| | agent 1.39.2 | agent 1.40.0 (3 runs on the horror) |
|---|---|---|
| horror: median / over 1 s / over 2 s | 0.34 s / 7 % / 5 | 0.27-0.28 s / 7 % / 3 |
| horror: in the owner's window / late | 59 % / 32 % | 78-81 % / 11-16 % |
| cam recording: median / over 1 s | 2.92 s / 69 % | 0.27 s / 11 % |
| cam recording: in the owner's window / late | 17 % / 30 % | 70 % / 19 % |
| time (GTX 970, an encode running) | horror 3.4 min, cam 3.5 min | horror 4.3-5.7 min, cam 8 min (74 min heard) |

What changed, and why:
- **The cost of a cut is chosen per film**: the stretches are fitted on every other heard line for each cost
  (`LAMS`), and the one that best predicts the lines left out wins (a late miss counts twice). A clean copy needs a
  few stretches, a cam recording dozens; one fixed cost was wrong for one of them.
- **A stretch needs 3 lines** when it jumps more than 4 s from both neighbours (a lone wrong match made ±20-40 s
  stretches), but **only in the result**: while choosing what to hear next every step counts. Merging too early hid a
  real cut and left 2 minutes of the horror unheard in half of the runs (~15 lines 3-5 s late).
- **A stretch's offset is the 35th percentile** of its lines (when unsure, a little early).
- **Listen to the whole film** when the stretches predict fewer than 85 % of the held-out lines within 1 s (a cam
  recording).
- **A cut back** (the film lacks a piece) goes where the subtitles have a gap at least that long, else the lines after
  it cover the ones before (16 overlaps → 4-6 on the cam recording).
- **The guard stays**: fewer than 80 % of the heard lines agreeing → the file is left as it was.

Tried and dropped: hearing a gap again as one piece when its lines stayed unmatched (it wasn't the cause, and the cam
recording went over 15 minutes). The run-to-run differences come from Whisper (the same pieces give the same words
within one process, temperature 0 everywhere; why another process differs slightly was not found), not from sampling.

## Agent 1.43.0: the second pass on hard copies (2026-12-16)

When the first pass had to listen to the whole film (the stretches don't predict: a cam recording, dozens of cuts),
`mp_refine` moves every line by its own heard phrase. Developed offline in `tools/subs-eval/` (`refine.py`,
`recover.py`, `probe_budget.py`, `probe-budget.md`; the agent's module has no dependency on them):

- a line heard as 3+ consecutive words inside one Whisper request, near where the first pass put it, takes the
  phrase's time; words repeated by another line nearby, or two equally good places more than 1 s apart, don't count;
- a line without its own phrase follows the closest heard lines of the same stretch (a pair within 15 s beats a
  dense scene behind a pause); a correction over 4 s needs two agreeing lines, one heard as 5+ words;
- the starts stay in order with room to read (weighted isotonic regression); lines that overlapped in the original
  (two speakers) move together and still overlap; others never run into the next one;
- gaps the first pass skipped because Silero heard no speech, but the subtitles have lines of 4+ words: 29 s probes,
  3 first by subtitle density, then one at a time where the heard lines disagree most around a gap, at most 12;
- a refined line shows 0.17 s earlier than the first pass (late lines are the owner's worst case);
- the result is kept only when more heard phrases fall in the owner's window than before, it has no more
  reversals and no line moved over 45 s; otherwise the first pass stands (`refined.kept` false).

Clean copies (the stretches predict) don't run it: on the 1968 horror it gains in sample (341 → 363 of 455 anchors)
but withheld minutes don't confirm it. Config `"whisper": {"refine": "always"|"never"}` overrides.

The agent's port gives the same starts as `refine.py` to the millisecond on the archived requests. Same 186 anchors
of the cam recording (from `probe-budget.md`): owner's window 128 → 153 without probes, 159 with 12 probes; over 2 s
off 9 → 1; with whole minutes withheld the gain is small (132), so most of it is where lines were heard.

Live on jmpc with agent 1.43.0 code (`pipeline.py`, real Whisper, 2026-12-16): the cam recording 161 and 165 of 186
in the owner's window (agent 1.40: 126), 16-20 late, 5 early, 1 over 2 s, no reversals or overlaps; 543 s with 10
probes (1.40: ~440 s). The 1968 horror doesn't run it: 349 of 455, as its earlier runs (348-356).

## Cases and what the agent does now

| case | what happens |
|---|---|
| clean sound, same cut | one shift, then the rhythm; "good" |
| another cut (scenes shorter, another intro) | the rhythm finds the stretches; Whisper when it isn't sure |
| noisy sound (old mono, screams, music) | the rhythm says "unsure": Whisper |
| a cam recording or very noisy sound, the right file | the fit says "bad"; agent 1.39.2+: Whisper decides when the file was found for this film (`whisper_bad`). A cam recording (2026-12-16): z 3.8-3.9; agent 1.40: the whole film heard, ~94 cuts, 0.27 s median against anchors |
| another film's subtitles | "bad"; Whisper (when allowed) recognises too few lines or they don't agree: left alone |
| subtitles in another language | fitted to the baseline, never to the sound |
| Polish speech | Whisper's multilingual model should work but was never measured (no Polish-speaking film with Polish subtitles on the disks); the rhythm is the fallback |

## Still open

- **Ear points in the app: rejected** (owner, 2026-12-16). Tapping "this line is said now" was how the hardest film
  was restored before Whisper was tried; with Whisper and Silero it is not wanted as a feature.
- **Restoration from the app**: "Fit to speech" in the subtitle sheet runs the agent's flow (`/api/subs/auto` with
  `force`: baseline, rhythm or Whisper, translations), with progress and the result. Prototype, not built.
- **A cut in a stretch without dialogue** is placed by speech onsets; a scene change (`scdet`) or silence
  (`silencedetect`) would place it better. Not decided.
- **Why no "democratic" check across languages** (the owner's idea of 2026-11-21: the timestamps of several files
  vote): OpenSubtitles allows 5 downloads a day per address, so several files per film are not available; the
  search's own signals (hash match, downloads, trusted uploader, frame rate) are used instead, and the baseline
  check (`lift`) does the cross-language part.
- **Polish speech with Whisper**: to be measured when such material exists.
- **Time** (owner, 2026-12-16: 4-8 minutes is too long for a user): a stretch needs ~3 points, yet 60 s pieces give
  13-19 matched lines where the dialogue is dense and 0-1 in music. Next: 15-20 s probes where the subtitles are dense
  and Silero hears speech, several probes packed into one 30 s Whisper window, only a probe on each side of a cut; and
  the first version shown at once while the better one is computed.
- **Line by line** (late lines are 11-19 %, mostly scatter inside a stretch, not a bias: shifting everything earlier
  helps only up to ~0.2 s): a heard line could take its own time, the others snap to Silero's nearest speech onset.
  Measured only on lines Whisper didn't hear (on heard ones it would grade Whisper by Whisper).
