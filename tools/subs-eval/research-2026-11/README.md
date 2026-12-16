# Recovered subtitle-timing research scripts (2026-11-25/26)

Rebuilt from the Claude Code transcript `efa21391-8af2-4a2b-8fc0-d64717d1ef56.jsonl` and its subagent
`agent-a01f85af3be648713.jsonl`. Every file was rebuilt the same way: take the last full write (a Write tool call or a
`cat > file <<EOF` heredoc), then replay each later change in order. The original python patch heredocs, `sed -i` lines,
Edits and `cat >>` appends were re-run on sandbox copies.

Checks against output printed in the transcript:
- `build.py` lines 1-60 (printed at 11:06 UTC): identical.
- `rh2.py` lines 12-60 (printed at 11:06 UTC): identical.
- `gpu.py` head: identical.
- `detour.sh`, `mktruth.sh`, `queue.sh`, `truth.sh`: identical.
- The `det/` sed results: consistent with the greps the session ran (the `evals.py` sed matched 0 lines then too).

All `.py` files compile. All times are UTC. `#n` is the entry number in my extraction. `toolu_…` is the tool-call id,
shortened to its last 6 characters.

## What was changed from the originals

Only two kinds of change were made:
- **Film titles in paths became placeholders.**
  - In Python: `<FILMS_DIR>` (the films folder on jmpc's USB disk), `<FILM_A_DIR>`, `<FILM_A>` (base file name),
    `<FILM_A_SUBPATH>`, `<FILM_B_SUBPATH>` and `<FILM_A_TORRENT>`.
  - In shell: `$FILMS_DIR`, `$FILM_A_DIR`/`$FILM_A`, `$FILM_B_DIR`/`$FILM_B`, `$FILM_C_DIR`/`$FILM_C`, `$FILM_E`,
    `$FILM_F` and `$FILM_PLAN9`.
  - Fill these in before running.
- **Token-like strings:** none were in the scripts. `verify.py` and `ossearch.py` read
  `~/.config/magneticplayer/cli-token` themselves and never print it. The torrent hash that `verify.py` was run with is
  shown as `<HASH>` below.

The short working-file names were kept as they were (`night-*`, `hgf*`, `detour-*`, `carnival/`, `shop/`, `plan9/`,
`charade/`).

Film labels:
- A = noisy 1968 horror ("Night")
- B = 1940 comedy ("hgf")
- C = 1945 noir ("detour")
- D = 1963 thriller ("charade")
- E = 1962 horror ("carnival")
- F = 1960 comedy-horror ("shop")
- G = 1957 sci-fi
- H = 1948 Italian
- I = 1951 short
- plan9 = 1959 sci-fi

`t_align.py` was also run once on another feature film that is not public domain (film J).

## Status

**Every script listed in the brief was found and is complete.** Nothing is partial. Two things are missing around the
scripts, not inside them:

1. **The scratchpad copies of the `server/` modules.**
   - `rh2.py`, `pl.py`, `near.py`, `prefit.py`, `flowtest.py` and `osfit.py` import `mp_rhythm`, `mp_subflow`,
     `mp_retime`, `mp_subsync` and `mp_subs` from `/tmp/rh/code`. That folder was an rsync of the repo's `server/`
     made at 10:49-11:06 UTC on 11-26, while `mp_rhythm.py` was still being patched.
   - The nearest commit is `f4c35e5` (Agent 1.21.0, 11:04 UTC). Today's `server/` has changed APIs since then
     (`retime`, `translate`, `weights`, `settings`).
   - `synctest.py` uses `/tmp/mpt/code`, a copy of `server/` from 08:34 UTC with `mp_subsync` patches. The nearest
     commit is `c948819`.
   - The pd/, `cpu.py` and `subget.py` scripts import the live agent from `~/.local/share/magneticplayer`.
2. **Data files.**
   - The local scratchpad data is gone: `words*.tsv`, `seg*.wav`, `gpu*.tsv`, `hgf.tsv` and the `.srt` files in `wh/`.
   - The jmpc copies listed below may still exist, but `/tmp` on jmpc survives only until a reboot.

`cache/whisper-gpu.py` and `cache/whisper-sample.py` are the final versions that were copied to `jmpc:~/.cache/`, and
those files may still be there to compare. On jmpc, most `/tmp/mp-*.py` files were renamed to `/tmp/mp-*.py.old1`
(or `.old2`) after their run, so they may also still be there.

## Layout

| folder | original location |
|---|---|
| `wh/` | session scratchpad `wh/` (run locally or copied to jmpc) |
| `wh/det/` | scratchpad `wh/det/`: the film C variant |
| `wh/end/` | scratchpad `wh/end/` |
| `pd/` | session scratchpad `pd/` |
| `tmp/mp-*.py` | jmpc `/tmp/mp-*.py`, byte-identical to `pd/*.py` (`mp-win2.py` = `pd/win2.py`) |
| `rh/` | jmpc `/tmp/rh/`. Its `.py` files are byte-identical to the `wh/` ones (`build`, `rhythm`, `prefit`, `pl`, `near`, `rh2`, `subget`, `wcheck`, `flowtest`, `osfit`, `ossearch`). The `.sh` files exist only here. |
| `vt/vadtest.py` | jmpc `/tmp/vt/vadtest.py`. Differs from `wh/vadtest.py` by the aresample sed (#73 `9xunGy`). |
| `mpt/` | jmpc `/tmp/mpt/`: `cpu.py` and `synctest.py` (= `wh/`), plus the subagent's `t_align.py`, `verify.py` and `t_refit.py` (`t_refit.py` was in the scratchpad only) |
| `cache/` | jmpc `~/.cache/`: `whisper-gpu.py` (= `wh/gpu.py`), `whisper-gpu.py.v1` (before the aresample sed), `whisper-sample.py` (= `wh/sample.py`) |

## Environments (jmpc unless said otherwise)

- **Agent venv:** `P=~/.local/share/magneticplayer/venv/bin/python`. Used by pd/*, `rhythm.py`, `rh2.py`, `pl.py`,
  `near.py`, `prefit.py`, `flowtest.py`, `osfit.py` and `subget.py`.
- **GPU Whisper:** `~/.cache/whisper-venv11` (faster-whisper, CUDA, `small.en`), set up as `truth.sh` does:
  ```
  V=~/.cache/whisper-venv11; SP=$V/lib/python3.10/site-packages/nvidia
  export LD_LIBRARY_PATH=$SP/cublas/lib:$SP/cudnn/lib:$SP/cuda_nvrtc/lib
  cd ~/.cache && nice -n 10 $V/bin/python whisper-gpu.py VIDEO OUT.tsv </dev/null 2>&1 | grep -v -i warn
  ```
  The first venv (`~/.cache/whisper-venv`) lacked libs. venv11 also needed
  `pip install "av==12.3.0" "numpy<2" "huggingface_hub<1"`.
- **VAD tests:** `~/.cache/vad-venv` (numpy, onnxruntime, webrtcvad-wheels), plus `silero_vad_v6.onnx` copied from
  faster_whisper `assets/` to `/tmp/vt/`.
- **Laptop:** `~/.cache/whisper-venv/bin/python` (faster-whisper on CPU, int8). Ran `run.py`, `match.py`, `build.py`,
  `evals.py`, `vadcmp.py`, `end/t.py`, `dbg*.py`, `resid.py` and `slope.py` in the scratchpad `wh/`.

## Data files

| file | what it is |
|---|---|
| `jmpc:~/.cache/whisper-night.tsv` | A, full-film Whisper words (`film_time<TAB>word` per line, plus end time in the later format), before the aresample fix |
| `jmpc:~/.cache/whisper-night2.tsv` = `wh/gpu2.tsv` | A, after the aresample fix (`gpu.tsv` was the first one) |
| `jmpc:~/.cache/whisper-hgf.tsv` = `wh/hgf.tsv` | B, full-film words |
| `jmpc:/tmp/mpt/detour-full.tsv` (+ `wh/det/`) | C, full-film words |
| `jmpc:/tmp/rh/{charade,carnival,shop,plan9}/full.tsv` | D, E, F, plan9, full-film words (`truth.sh`/`queue.sh`) |
| `night-corr-orig.srt` | A, the owner-corrected original (`<FILM_A>.en.srt.corrected-before-whisper` next to the film); copy in `jmpc:/tmp/vt/` |
| `corr-gpu2.srt` | A **truth**: `build.py gpu2.tsv corr.srt corr-gpu2.srt` (`corr.srt` = the corrected original); copy in `jmpc:/tmp/vt/` |
| `hgf-hi.srt` | B original HI subtitles (`$FILM_B.en.srt` at the time); `hgf-nonhi.srt` = an OpenSubtitles NonHI file from `Subtitles/` |
| `hgf-hi-w.srt` | B **truth**: `build.py hgf.tsv hgf-hi.srt hgf-hi-w.srt`; copy in `jmpc:/tmp/vt/` |
| `jmpc:/tmp/mpt/detour-orig.srt` | C original (`subs-originals/2026-11-26/$FILM_C.en.srt`) |
| `jmpc:/tmp/rh/detour-truth.srt` = `wh/det/detour-fullbuild.srt` | C **truth**: `det/build.py detour-full.tsv detour-orig.srt detour-fullbuild.srt` |
| `jmpc:/tmp/rh/<k>/en*.srt, pl*.srt` | D/E/F/plan9 subtitles from `subget.py`; `en*-fit.srt` (`prefit.py`) and `en*-truth.srt` (`build.py`) from `mktruth.sh` |
| `jmpc:~/.config/magneticplayer/subs-originals/2026-11-25/<FILM_A>.en.srt` | A's untouched original: the input of pd/dp*, steps and win |
| `wh/seg{0,1020,1380,1860,2520,3480,3960}.wav`, `wh/dl.wav`, `wh/end/seg5530.wav` | A pieces (16 kHz mono): `ffmpeg -ss S -t L -i A.mp4 -vn -ac 1 -ar 16000 -f wav -`. First 1020/360, 1860/660, 3480/480, then 0/1020, 1380/480, 2520/960, 3960/2200; `dl.wav` = 1125/50, `end` = 5530/50 |
| `/tmp/rh/osd/*.txt` | plan9 Polish subtitle text from the OpenSubtitles dump (`osfit.py` input) |

## Scripts

Each entry gives where the script came from, what it does, and how it was run. Unless an entry says otherwise, it is
complete.

### Whisper "truth" and re-timing from Whisper words (`wh/`)

**`run.py`**
- Origin: Write #37 `ifioSA` (11-25 21:59), then patch #42 `gzd54h` (22:00: wave read into numpy), then sed #198 `qidALv` (22:47:
  `vad_filter=False, condition_on_previous_text=False`).
- Purpose: transcribes `segN.wav` (N = start second) with faster-whisper on the CPU and writes `words.tsv` (film time,
  word).
- Run: `cd wh && nice -n 19 ~/.cache/whisper-venv/bin/python -I run.py > log.txt`. The outputs were renamed to
  `words1.tsv` and `words2-vad.tsv` between runs.

**`match.py`**
- Origin: Write #39 `UxxK5L` (21:59).
- Purpose: for every cue with at least 3 words, finds its first words among the Whisper words (±60 s) and prints
  offset = spoken − subtitle start.
- Run: `python3 -I match.py words.tsv orig.srt`.

**`build.py`**
- Origin, in order:
  - Write #45 `tYRLLW` (22:31);
  - patch #189 `HbSKBR` (22:31: ANCH/AIDX anchors, cut chosen by anchor error);
  - patch #202 `v8YEEP` (11-26 00:01: tolerant AIDX, skips missing anchors);
  - Edit #60 `9hhPDm` (07:40: trims only the overlaps the shift created);
  - patch #206 `ZZbMiJ` (07:40: skips the second speaker of a dual cue).
- The same file was copied to `jmpc:/tmp/rh/build.py` (#109).
- Purpose: re-times the ORIGINAL subtitles from Whisper words. Matches (ratio ≥ 0.85, window −60..+10 s), then a
  Viterbi piecewise-constant offset (0.1 s grid, LAM per change), cut placed in the gap, overlap trim.
- Prints:
  - `cues N, matched M`;
  - `start: offset`;
  - `change at X min (video): a -> b`;
  - `residual |matched - used|: median, >1 s` count;
  - `trimmed, overlaps left`;
  - `check '<anchor>' … vs heard` (the owner's ear times for A: "church was" 302 s, "Don't look at it" 1150 s,
    "So, at this point" 1972 s, "Latest word" 2101 s, "complications" 3643 s).
- Run:
  - `build.py hgf.tsv hgf-hi.srt hgf-hi-w.srt`;
  - `build.py gpu2.tsv corr.srt corr-gpu2.srt`;
  - on jmpc, `python3 /tmp/rh/build.py full.tsv enX-fit.srt enX-truth.srt`.

**`build2.py`**
- Origin: patch #210 `fd9jzC` (07:51): a copy of `build.py` with a `TEMPO` environment variable (offsets taken after
  removing a linear tempo).
- Run: `TEMPO=-0.0011 build2.py hgf.tsv hgf-hi.srt /dev/null`.

**`dbg.py`, `dbg2.py`, `resid.py`, `slope.py`**
- Origin: heredocs #188 `W62dNC`, #194 `5gVXVK`, #205 `NCmpTF` (07:40) and #209 `DzixVZ` (07:50).
- All four exec `build.py` up to `idx = sorted(match)`, then:
  - `dbg.py` and `dbg2.py` print matched offsets in a time range;
  - `resid.py` lists B's residuals (file names are inside it);
  - `slope.py` fits one common slope with a free offset per stretch (greedy cuts, median absolute residual).
- Run: `slope.py hgf.tsv hgf-hi.srt`.

**`end/t.py`**
- Origin: heredoc #197 `xEvoe5` (22:47).
- Purpose: CPU `small.en` int8 on one wav (the last 50 s of A).
- Run: `end/t.py end/seg5530.wav`.

**`gpu.py` = `cache/whisper-gpu.py`**
- Origin: Write #46 `fEWZ6r` (22:59), then sed #53 `r58A9W` (23:14: adds
  `-af aresample=async=1:first_pts=0`, which fixes A's audio gaps).
- `whisper-gpu.py.v1` is the version before the sed.
- Purpose: whole-film Whisper `small.en` on CUDA; writes `start<TAB>end<TAB>word`.
- Usage: `gpu.py film out.tsv [compute_type]`.
- Run: see Environments. It produced `whisper-night.tsv`, `whisper-night2.tsv`, `whisper-hgf.tsv`,
  `/tmp/mpt/detour-full.tsv` and `/tmp/rh/*/full.tsv`.

**`sample.py` = `cache/whisper-sample.py`**
- Origin: Write #61 `JwNYGi` (07:54), patch #64 `1hYxWu` (07:55: piece from the middle third, `-nostdin`), patch #66 `QEfzFv` (07:58:
  pieces where lines are dense and not yet heard; `INIT` environment variable, default 10).
- Purpose: re-times by listening to only a few 60 s pieces. One tempo per film plus an offset per stretch, Viterbi
  over slopes, extra 120 s pieces around cuts.
- Usage: `sample.py film.mp4 orig.srt out.srt [device] [model]`.
- Run via `runs.sh` (heredoc #63 `HJc8Sk`, plus the #64 `1hYxWu` sed adding `</dev/null`): `ssh jmpc bash -s < runs.sh`. That runs B
  (`$FILM_B.en.srt.before-whisper` → `/tmp/s-hgf.srt`) and A (`$FILM_A.en.srt.corrected-before-whisper` →
  `/tmp/s-night.srt`) on cuda.

**`evals.py`**
- Origin: heredoc #65 `ZtauEn` (07:57).
- Purpose: execs `build.py`'s matching, then for each candidate `.srt` compares line starts with what full Whisper
  heard. Lines must be in the same order as the original.
- Metric: `median |err|`, `90% within`, `>1 s` and `>2 s` counts, where err = matched start (cue + match offset) −
  candidate start. For A it also prints the anchors as `'<line>' ±x s vs your ear`.
- Run (local):
  - `evals.py hgf.tsv hgf-hi.srt hgf-hi.srt hgf-hi-w.srt s-hgf.srt`
  - `evals.py gpu2.tsv night-corr-orig.srt night-corr-orig.srt corr-gpu2.srt s-night.srt`
  - later `… corr-gpu2.srt agent-night.srt`, `evals.py hgf.tsv hgf-hi.srt agent-hgf.srt`, and in `det/` with C's
    files.
- Results from the run at 07:57:

  | file | median | 90% within | >1 s |
  |---|---|---|---|
  | B truth | 0.14 s | 0.50 s | 26/1006 |
  | `s-hgf` | 0.29 s | 0.90 s | 72 |
  | A truth | 0.29 s | 0.88 s | 31/418 |
  | `s-night` | 0.67 s | 7.08 s | 176 |

**`det/build.py`, `det/evals.py`**
- Origin: copied at #85 `WyaNfb` (09:16), then the seds of #85 `WyaNfb` and #86 `AmN7bW`: `CENTER = -76.0` after `import numpy as np`, search
  window `a + CENTER ± 45`, grid −95..−55.
- The `evals.py` sed (`a - 121`/`a - 31`) matched nothing, as the session's grep also showed 0. So `det/evals.py` is
  the same as `evals.py`.
- Run in `wh/det`:
  - `build.py detour-full.tsv detour-orig.srt detour-fullbuild.srt`
  - `evals.py detour-full.tsv detour-orig.srt detour-orig.srt detour-agent.srt detour-cpu.srt detour-fullbuild.srt`

**`vadcmp.py`**
- Origin: heredoc #68 `x9GXfV` (08:15).
- Purpose: Silero (faster_whisper VAD) vs webrtcvad on one wav: time and speech segments.
- Run: `~/.cache/whisper-venv/bin/python vadcmp.py dl.wav`.

**`vadtest.py`** (`wh/`), **`vt/vadtest.py`** (jmpc copy with the #73 `9xunGy` aresample sed)
- Origin: Write #69 `mDtrYo` (08:28).
- Purpose: webrtcvad (as `mp_subsync` uses it) vs Silero ONNX as the speech signal for the fit. Whole-film offset
  and z, then one offset per 10-minute window against the truth offset.
- Prints:
  - `decode/webrtcvad/silero s (% speech)`;
  - `whole film: offset, z | N ten-minute windows: |err| <= 0.5 s in k, <= 1 s in k, median |err|, median z`;
  - per window `Xm:err/zN`.
- Usage: `vadtest.py video silero_vad_v6.onnx orig.srt truth.srt [threads]`.
- Run: `cd /tmp/vt; ~/.cache/vad-venv/bin/python vadtest.py "$FILM_A_DIR/$FILM_A.mp4" silero_vad_v6.onnx
  night-corr-orig.srt corr-gpu2.srt 1`. Also with B's `hgf-hi.srt hgf-hi-w.srt`, and with threads 1 and 4.

**`synctest.py`** (= `mpt/synctest.py`)
- Origin: heredoc #75 `ZxVCFx` (08:34).
- Purpose: calls `mp_subsync` from `/tmp/mpt/code` with the silero or webrtc signal on A and B, original and fixed
  files (`/tmp/vt/*.srt`).
- Run: `cd /tmp/mpt; XDG_CACHE_HOME=/tmp/mpt/cache /tmp/vt/v2/bin/python synctest.py silero|webrtc`.

**`cpu.py`** (= `mpt/cpu.py`), **`detour.sh`**
- Origin: heredocs #84 `YGqRAf` (09:07), then sed #87 `Ka3DzV` (offset and ratio from argv 5 and 6).
- Purpose: one `mp_retime` run on a copy; prints the JSON summary (verdict, tempo, cuts, matched, error, heard, secs).
- Usage: `cpu.py video orig.srt cuda|cpu out.srt offset ratio`.
- Run in `/tmp/mpt` with `/usr/bin/python3`:

  | film | orig.srt | offset | ratio |
  |---|---|---|---|
  | A | `/tmp/vt/night-corr-orig.srt` | −6.99 | 0.999 |
  | B | `/tmp/vt/hgf-hi.srt` | −18.03 | 0.999 |
  | C | `/tmp/mpt/detour-orig.srt` | −74.78 | 1.0 |

  Outputs went to `/tmp/mpt/agent-<k>.srt`, then were scored with `evals.py`.
- `detour.sh` (`ssh jmpc bash -s < detour.sh`) copies C's original and the agent's file, runs `whisper-gpu.py` on C,
  then the CPU-only `cpu.py` (`/tmp/mpt/detour-cpu.srt`).
- Note: `detour.sh` calls `cpu.py` with 4 arguments, from before the #87 `Ka3DzV` sed. With the final `cpu.py` it needs
  `-74.78 1.0` added.

### Rhythm (Silero only, no Whisper) and translations (`wh/` = `rh/`)

**`rhythm.py`**
- Origin, in order:
  - Write #89 `v4hTZs` (09:46);
  - sed #92 `dZxqTZ`;
  - append #93 `vXZKCJ` (`RUNS`: bad runs, stretches);
  - patch #94 `KZFTf2` (`STEP`, `WIDE`, `NEG`);
  - append #95 `CBJWeV` (`LINE`: line-level DP with jump J s);
  - append #96 `wPFSJY` ("on speech" share);
  - patch #97 `3vazGZ` (`ONSET=1|2`);
  - append #98 `2VGdGn` (signed / late / early, onsets within 0.4 s);
  - patch #101 `vDaKdG` (`DESC=1|2`: sound descriptions);
  - append #102 `d9kJz4` (methods disagree, sharpness).
- Copied to `jmpc:/tmp/rh/rhythm.py` with `ssh cat >`.
- Purpose: pieces of W s are cross-correlated with Silero speech (FFT), then the `mp_retime` model (one tempo plus
  offset per stretch) is applied, then per-line DP. Everything is scored against the truth `.srt` (same lines).
- Usage: `rhythm.py video orig.srt truth.srt center_offset [W]`, with the environment variables `RUNS`, `STEP`,
  `WIDE`, `NEG`, `LINE=J`, `ONSET`, `DESC`.
- Run: `cd "$FILMS_DIR"; DESC=1 ONSET=2 LINE=6 nice -n 19 $P /tmp/rh/rhythm.py VIDEO ORIG TRUTH CENTER 120`, with
  these triplets:

  | film | orig | truth | center |
  |---|---|---|---|
  | A | `/tmp/vt/night-corr-orig.srt` | `/tmp/vt/corr-gpu2.srt` | −7 |
  | B | `/tmp/vt/hgf-hi.srt` | `/tmp/vt/hgf-hi-w.srt` | −18 |
  | C | `/tmp/mpt/detour-orig.srt` | `/tmp/rh/detour-truth.srt` | −76 |

- Metrics: err = re-timed line start − truth start (the offset error per line). Printed:
  - `median |err|`, `90% within`, `>1 s %`, `>2 s %`;
  - for each LINE: `N changes`;
  - `on speech`: the share of line time on Silero speech, for pieces, lines and truth;
  - `signed median`, `late >0.5 s %`, `early >1 s %`, and the share of starts within 0.4 s of a speech onset;
  - `methods disagree >0.5 s / >1 s %` (pieces vs lines), and sharpness (the correlation peak).
- The last result (DESC=1 ONSET=2 LINE=6):

  | film | median | 90% | >1 s |
  |---|---|---|---|
  | A | 0.45 s | 1.51 s | 18% |
  | B | 0.14 s | 0.35 s | 0% |
  | C | 0.23 s | 0.34 s | 2% |

**`rh2.py`**
- Origin: Write #105 `Hg4QYX` (10:49).
- Purpose: the same evaluation for the agent's `mp_rhythm.retime` (from `/tmp/rh/code`).
- Usage: `rh2.py video orig.srt truth.srt [out.srt|-] [cfg json]`.
- Metric: err = out start + `lead` + `onset_lag` − truth start, over lines with weight ≥ 1 only (sound descriptions
  dropped). Prints:
  - `verdict`, `disagree`, `sharp`;
  - `tempo %`, `cuts`, `secs`;
  - `median |err|`, `signed`, `90%`, `>1 s %`, `>2 s %`, `late >0.5 s %`.
- Run: the A/B/C triplets above. Also D, E and F: `rh2.py "$V" <k>/enX.srt <k>/enX-truth.srt [<k>/enX-rh.srt]`.
- Results:

  | film | verdict | median | >1 s |
  |---|---|---|---|
  | A | unsure | 0.49 s | 22.9% |
  | B | good | 0.14 s | 1.9% |
  | C | good | 0.21 s | 1.7% |

**`pl.py`**
- Origin: Write #108 `UkB4QU` (10:49), then sed #118 `nnsQVi` (10:56: prints lift/chance), then patches #119 `aA4wxu` and #120 `nFYveX` (the
  `lift` and `lifts` per hypothesis, the chance print, the rhythm and truth baselines).
- Purpose: scores a translation fitted to the film's own-language baseline (`mp_rhythm.translate`; copy, release and
  lines hypotheses).
- Usage: `pl.py video en_orig.srt en_truth.srt pl.srt [out.srt]`.
- Metric: the share of the translation's speech lines (weight ≥ 1) whose start lies within 0.4 s and within 1 s of
  a truth line start. Printed for:
  - `raw`;
  - `global fit` (`mp_subsync.align`);
  - `rhythm baseline` (+ lead; with `lift`, `chance`, hypothesis and scores);
  - `truth baseline`.
- Run: `pl.py "$V" ORIG TRUTH /tmp/rh/<k>/plN.srt` for A, B, C (`k` = night, hgf, detour), and for D with
  `en2.srt en2-truth.srt`.

**`near.py`**
- Origin: Write #129 `T9Awxr` (11:01).
- Purpose: the same within-0.4 s / 1 s share for any `.srt` (+ shift) against one or more truth files.
- Run: `near.py "$FILM_D_DIR/$FILM_D.{en,pl}.srt" 0.15 en1-hi-truth.srt en2-truth.srt` in `/tmp/rh/charade`.

**`prefit.py`**
- Origin: Write #123 `NQYKpu` (10:59).
- Purpose: applies the whole-file `mp_subsync` fit (ratio + offset) so that `build.py`'s ±60 s window finds the
  lines.
- Usage: `prefit.py video in.srt out.srt`.

**`wcheck.py`**
- Origin: Write #139 `4nT8ND` (11:06), then patch #143 `yVPG5A` (`-w` lists the lines off by more than 1 s).
- Purpose: compares line starts directly with Whisper words, with no truth file. Each line with at least 3 words is
  searched within ±WIN s; matches with ratio ≥ 0.85 count. Error = start + shift − first word time.
- Prints: `matched n/N | median |err|, signed, 90%, >1 s %, late >0.5`. With `-v`, the same per 10 minutes.
- Usage: `wcheck.py full.tsv file.srt [shift] [win] [-v|-w]`.
- Run: `python3 wcheck.py shop/full.tsv shop/en1-rh.srt 0.3 25 -v`, plus the `-fit` and `-truth` files, and
  `carnival/en3-rh.srt`.

**`subget.py`**
- Origin: Write #103 `rH9yP8` (10:46).
- Purpose: searches subtitles with the agent's `mp_subs` (and subliminal, without the OpenSubtitles login) and saves
  the raw files to an output folder.
- Usage: `subget.py video outdir en,pl 3`.
- Run: for E, F and plan9 (`en,pl`) and for A, B, C (`pl`) into `/tmp/rh/<k>`.

**`flowtest.py`**
- Origin: Write #126 `K7CrKh` (10:59).
- Purpose: runs `mp_subflow`'s baseline and translation steps with a stand-in app in a temporary work folder.
- Usage: `flowtest.py video en.srt pl.srt workdir`.
- Run: D (`charade/en1-hi.srt charade/pl2.srt /tmp/rh/ft1`) and C (`detour/pl3.srt`, `pl1.srt`).

**`osfit.py`**
- Origin: Write #155 `mEZCzE` (13:07).
- Purpose: fits a subtitle from the OpenSubtitles dump to the film's stored baseline (`~/.config/magneticplayer/
  subflow.json`), with no writes.
- Usage: `osfit.py video subtitle_file`.
- Run: plan9 with `/tmp/rh/osd/p9.pl.txt`.

**`ossearch.py`**
- Origin: Write #157 `3Aa7es` (14:01).
- Purpose: an agent API subtitle search for a torrent's video; checks that the `osarchive` provider is among the
  results.
- Run: `timeout 280 python3 /tmp/rh/ossearch.py "plan 9"`.

### jmpc shell helpers (`rh/`)

**`truth.sh`**
- Origin: heredoc #104 `xq2Cj8` (10:46).
- Usage: `truth.sh video out.tsv`. It runs `whisper-gpu.py` in venv11.
- Run first for D: `nohup bash /tmp/rh/truth.sh "$FILM_D_DIR/$FILM_D.mp4" /tmp/rh/charade/full.tsv`.

**`queue.sh`**
- Origin: heredoc #112 `4sfDTW` (10:50).
- Waits for the GPU to be free, then runs `truth.sh` for E, F and plan9 into `/tmp/rh/{carnival,shop,plan9}/
  full.tsv`.

**`mktruth.sh`**
- Origin: heredoc #124 `CgHv7D` (10:59).
- Usage: `mktruth.sh video dir`. For each `en*.srt` in the folder it runs `prefit.py` (→ `-fit.srt`), then `build.py`
  on `dir/full.tsv` (→ `-truth.srt`).
- Run for D, E and F.

### Earlier, manual-anchor approach on film A (`pd/` = jmpc `/tmp/mp-*.py`)

All of these use the agent venv and the live agent modules. They read A's cached speech signal and
`subs-originals/2026-11-25/<FILM_A>.en.srt`. The writing ones write `<FILM_A>.en.srt` next to the film and keep
backups.

| script | origin | purpose | run |
|---|---|---|---|
| `add.py` | Write #11 `xUXqmW` (11-25 21:11) | adds A's archive.org .torrent to Deluge through `mp_torrents`; downloads only the .mp4 | `mp-add.py` |
| `al.py` | Write #14 `2fhcAb` (21:21) | read-only: aligns every subtitle file of A, prints ratio/offset/z | `mp-al.py` |
| `rate.py` | Write #16 `8gCxi5` (21:31) | linear 2-anchor re-time (owner's ear: a1→w1, a2→w2) | `mp-rate.py` |
| `win.py` | Write #18 `vothi2` (21:36) | read-only windowed alignment (W 300 s, step 150 s): offset, z, second peak | `mp-win.py` |
| `win2.py` | sed of `win.py` at #23 `h4sceU` (W 120, M 12, t 1200..2700 step 60, centre −20, ≥8 cues) | zoomed windows | `mp-win2.py` |
| `steps.py` | Write #20 `rQaLyR`, patch #22 `VHj3Vx` (21:37) | piecewise offsets per stretch, cut before the cue with the best speech agreement | `mp-steps.py` |
| `patch.py` | Write #24 `hxAGBW` (21:41) | moves cues FIRST..LAST by BY s | `mp-patch.py 228 241 4` |
| `dp.py` | Write #26 `qShWJs`, patches #28 `jMtCPJ`, #29 `L5n263`, #31 `AnKcgV` (21:52) | tempo r + C0 at the "church" anchor + per-cue Viterbi residual (grid ±25 s, LAM per change); scan or write | `mp-dp.py` (scan r, LAM), `mp-dp.py write 0.999 4000` |
| `dp2.py` | Write #33 `Dsf9wS`, patch #35 `tNsJzm` (21:54) | conservative: sentence split, r 0.999, C0 −5.9 s, LAM 2000, start anchored at z0 | `mp-dp2.py` |

Prints: `anchor` checks against the owner's ear times, the seconds of speech evidence, `overlaps`, `written`.

### Subagent offline tests (`mpt/`, 11-25 17:41-18:03, subagent `a01f85af`)

**`t_align.py`**
- Checks that `mp_subsync.align()` returns plain Python types (the `numpy.bool_` → JSON bug).
- Run: `python /tmp/mpt/t_align.py /tmp/mpt "<film J dir>"`, with the agent venv and with `/usr/bin/python3`.

**`verify.py`**
- Lists, searches and downloads subtitles for one torrent file through the API, as an async job.
- Run: `python3 /tmp/mpt/verify.py <HASH> 0 en [0|list]`.

**`t_refit.py`**
- Tests `fit_subs` on an incomplete film (pending + queued), then `refit_due` and job errors.
- It was in the scratchpad only; no run on jmpc was found.

## Not recovered (deliberately: not subtitle timing)

- `dupes.py`, `tordupes.py`, `copy-films.sh`, `move-research*.sh`, `pieces.py`, `filltest.py` and `osdump.py`;
- `deluge-remove.py` (= `/tmp/mp-delrm.py`, deleted with `rm -f` on jmpc right after its run).

All of them are in the same transcript if needed.
