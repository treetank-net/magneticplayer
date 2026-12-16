# Plan: archive encoding by time, quality and space

Status (2026-12-16): stage 1 (server, agent 1.39.0) and stage 2 (web page) shipped; stage 3 (the app's Encode
screen, `LibraryEncode.kt`) built, on hardware next; stage 4 (codec install, agent 1.41.0 + the next app) built,
on hardware next. Screens approved as the prototype `docs/ux-archive.html`.

## Why

The Encode task (agent 1.35+) has three fixed quality names (`transparent`/`balanced`/`saving`) per codec and one fixed
speed per encoder (SVT-AV1 `-preset 8`, x265 `fast`, NVENC `p6`/`slow`). The user can't see what an encoder would give
on their own films, nor trade time for space. Measured on our research clips (SVT-AV1 4.3, 1080p, BD-rate at equal
PSNR-Y, CPU time relative to `-preset 8`):

| SVT-AV1 preset | size vs p8 | CPU time vs p8 |
|---|---|---|
| p2 | −30 … −51% | ×17 … ×19 |
| p4 | −21 … −40% | ×3.8 |
| p6 | −14 … −31% | ×2.2 … ×2.4 |
| p8 | 0 | ×1 |
| p10 | +38% and more | ×0.4 |

NVENC HEVC on a GTX 970 sits between p9 and p10 at almost no CPU. The spread between clips is large (p6 vs p8: −21% to
−57% on four NASA clips), so curves from research clips are only a first guess: the numbers shown to the user must come
from their own server and their own films.

## Owner decisions (2026-12-16)

- The goal of archiving is the least space; the user decides how much time to give it. p8 is too weak for an archive,
  p6 is the minimum worth offering as an archive default.
- NVENC stays: the user gets the full choice of what the hardware and software allow. Size, quality (size, PSNR,
  VMAF) and time are known per codec and per control the encoder has.
- Controls are three sliders, **time**, **quality**, **space**: the user can lock one at a level, move another, and the
  third shows the resulting number (with the encoder and settings that reach it).
- The server profiles its processor and graphics card and says what can be reached.
- Installing codecs (an ffmpeg with SVT-AV1, libvmaf…) must be possible from the app.

## Design

### 1. Profiling on the server (stage 1)

- **Encoders:** every encoder the agent's ffmpeg has for HEVC, AV1 and H.264 (libsvtav1, libaom-av1, libx265, libx264,
  hevc/h264/av1_nvenc, VAAPI, Quick Sync, VideoToolbox), each with its speed control (SVT presets 2–10, x265
  `veryslow`…`fast`, NVENC `p1`–`p7`, libaom `cpu-used`) and its quality control (CRF/CQ, 4–5 values).
- **Samples:** a few 10–20 s pieces of the user's own films, picked to cover the library (dark/bright, grain, animation,
  resolution). The same samples for every encoder.
- **Measured per point:** bytes, PSNR-Y, VMAF (libvmaf when ffmpeg has it, else PSNR only), CPU seconds and wall seconds
  with the same CPU limit the real tasks use (`shrink_max_cpus`, idle-only rule), and GPU time.
- **When:** in the background under the idle-only rule, in small steps (one point at a time), so it never blocks the
  user; results are cached and kept between agent versions unless the encoder version changes.
- **Until it is done:** the research curves above stand in as an estimate, marked as such.

### 2. Model and answer

- Per encoder: curves of size and quality over its controls, from the measured points (interpolated in log size).
- The Pareto set over (time, quality, size) across all encoders; time is scaled to the selected files' total length
  and the server's real speed.
- An API call takes the selection and two of the three values (or one locked value plus the slider being moved) and
  returns the best encoder and settings, with the third value and the confidence (measured vs estimated).

### 3. Screens (stages 2 and 3: web page, then app)

- Three sliders with lock buttons; under them the chosen encoder, its settings, and the numbers (total time on this
  server, size after, quality in VMAF/PSNR).
- A filter for what the result must play on (e.g. a TV without AV1: HEVC/H.264 only), since a smaller AV1 file that a
  TV can't play needs on-the-fly transcoding.
- "Advanced": pick the encoder and controls by hand and see the same three numbers.

### 4. Installing codecs (stage 4)

- The agent downloads a static ffmpeg build for itself (as in `docs/install-and-maintenance.md`, "AV1 with SVT-AV1":
  a release branch, checksum verified, a drop-in PATH for the agent's service only), checks its encoders and the card's
  driver, then re-profiles. No root, nothing changed for other programs.

Built (agent 1.41.0, `mp_codecs.py`, `GET/POST /api/encode/codecs`, `features.encode_codecs`):

- **Where from:** BtbN FFmpeg-Builds on GitHub, static GPL build of a release branch (`ffmpeg-nX.Y…-linux64-gpl-X.Y
  .tar.xz`; `linuxarm64` on arm64, untried), taken from the newest dated `autobuild-*` release (not the moving
  `latest`, so a resumed download is the same file). Verified: SHA-256 against the release's `checksums.sha256`, and
  against the asset digest GitHub's API lists, when it lists one (both must agree). Both come from the same release,
  so this proves an intact download, not who built it: there is no signature to check. Checked on 2026-12-16: the
  n8.1 and n9.1 linux64 builds have `libsvtav1` and the `libvmaf` filter (and NVENC, VAAPI, libaom, x265).
- **Where to:** `~/.local/opt/ffmpeg-svt/<build>/{bin/ffmpeg,bin/ffprobe,LICENSE.txt}` (ffplay and docs left out,
  ~200 MB), `bin` a symlink to the build, `magneticplayer.json` the mark of an install made by the agent: the same
  folder as the manual steps. The agent puts that `bin` first on its own PATH (now and at every start while the mark
  is there); the encoder detection runs again and the profile sees a changed ffmpeg and measures again. A hand install
  in that folder (no mark) is left alone and offered no button.
- **Checks before switching:** the new `ffmpeg -encoders` / `-filters` must list libsvtav1 and libvmaf; when the card
  encodes H.264 with the current ffmpeg, it must also with the new one, else the next older release branch is tried
  (a newer ffmpeg can need a newer NVIDIA driver). Download in a background thread at nice 19, resumed from the
  `.part` after a cancel or a break; free space 8× the download is required.
- **Screens:** the measurements sub-page (web page and app) shows what is missing, "Install", the steps with a
  progress bar, Cancel/Resume, the error with its details, and "Remove" (back to the system ffmpeg).
- **Not yet:** Windows and macOS (the status says "Linux only for now"); updating an installed build (Remove, then
  Install).

## Owner answers (2026-12-16, later)

- **Quality measure:** one measure (or one averaged), cheap to compute; it is relative, for choosing the encoder
  settings worth picking, and the settings already measured on this hardware are remembered.
- **Profiling:** after the server is installed or its configuration changes, without loading the processor; much of the
  data can be inferred from what the SVT-AV1 research already collected, so only a few points need measuring on the
  server itself.
- **The research encoder (GPU hybrid):** probably later, not while it isn't ready.

## Screens approved (2026-12-16, prototype `docs/ux-archive.html`)

The owner approved the prototype after two rounds ("looks ok"). What it settles:

- **It is the existing Encode screen**, not a new one: the same sections in this order: *Which files* → *Picture size*
  → *Sound* (new) → *How much to give* (new, replaces *Codec*, *Quality* and *Encoder*) → *When* → summary → *Preview*.
  The sliders come after the files and the picture size because their numbers depend on them. The web page gets the
  same screen (it has none today).
- **How much to give:** three sliders (work time, quality, space after) with locks; under them the encoder, codec and
  settings that reach the result, the three numbers, "measured here" or "estimate from research", and a small
  time × size plot of every encoder point. The default lands on SVT-AV1 preset 6 (the archive minimum).
- **No "must play on" filter.** A TV without AV1 still plays the result through on-the-fly transcoding or a version
  prepared in the background (agent 1.38.1, checked on a Chromecast with a GTX 970 server). The codec follows from the
  sliders; who wants a given codec picks it by hand.
- **Two sub-pages**, reached from rows with a chevron under the sliders: *Encoder by hand* (every point at the current
  quality, smallest first; a row or the speed/CRF knobs, then "Use this"; back on Encode the sliders are greyed and
  show the result, "Back to the sliders" restores them) and *Encoding on <server>* (hardware, measurement progress,
  encoders and where their numbers come from, codec install). The latter is also in the server's Settings.
- **When:** the time slider is hours of work; the hours window turns them into days on the calendar.
- **Sound:** "Fix damaged sound" (today the separate Fix sound task) and "Even loudness" (today only in Re-encode)
  join the same ffmpeg run.
- **Picture size** offers what the selected files have: the top choice is "unchanged" (in practice a 4K ceiling, 8K
  is rare), then every standard height below the tallest file in the selection: 1080, 720, 480, 360, 240, 144. A
  selection of 360p files gets 240p and 144p; nothing below 144p (owner: below ~125p it is GIF quality).

## Owner answers (2026-12-16, 10:48)

- **Measuring on a server that is encoding:** the goal is no noise from the processor. The agent may be restarted
  (the detached ffmpeg goes on by itself). A measurement point pauses the running encode (SIGSTOP, as "busy" does)
  and resumes it right after, so neither disturbs the other's timing; points are short.
- **Underclocked processors:** jmpc encodes on a processor capped at a lower clock for quiet, and other owners may
  want the same. The profile records the processor's clock cap (`scaling_max_freq`); when it changes, times are
  rescaled by the clock ratio at once (marked as estimates) and the speed points are measured again. A switch that
  caps the clock only while compressing needs root (cpufreq) and is a later stage (below).

## Stage 1 design (server, agent 1.39)

### Model (`mp_tradeoff.py`)

- **Points:** one per encoder × speed control: SVT-AV1 presets 2-10, NVENC HEVC/H.264/AV1 `p4`/`p7`, x265
  `slow`/`medium`/`fast`, x264 `slow`/`medium`; only encoders the agent's ffmpeg has (and AV1 NVENC only where
  detection found it). libaom is left out when SVT-AV1 is there.
- **Research prior** per point: size relative to SVT-AV1 p8 at equal VMAF and processor time relative to p8 (the
  SVT-AV1 4.3 research: mean of 4 NASA clips, 600 frames 1080p, presets × CRF 26/31/36/42, 2 cores; NVENC HEVC on a
  GTX 970 from the same research; x265/x264 rough). Quality vs CRF: VMAF falls ~1 point per ~1.6 CRF around VMAF 90,
  size doubles per ~4 VMAF points.
- **Server calibration:** measured points replace the prior for their encoder: a size scale (bytes at a given VMAF
  vs the prior), the VMAF-vs-CRF line, and a speed scale (processor seconds per pixel·second, or wall seconds for
  the card). Unmeasured points of a measured encoder use its scales; other encoders keep the prior scaled by the
  SVT-AV1 anchor.
- **Selection:** the curves are scaled to the selected files (pixel·seconds after the picture-size cap, their own
  bitrate as the upper bound), so the client gets totals and solves the sliders locally, without a request per move.

### Measuring (profile)

- **Samples:** 4 pieces of 10 s from different library files of at least 720p (spread over folders and sizes), the
  same for every point. Reference = the source piece decoded and scaled like the encode.
- **Points measured:** SVT-AV1 p8 at two CRFs and p6 at one (the speed ratio on this processor), NVENC HEVC at two
  CQs, x265 medium at one when present: ~7 points × 4 samples. Each records bytes, VMAF (libvmaf with frame
  subsampling; PSNR-Y when ffmpeg has no libvmaf), processor seconds (`wait4` rusage) and wall seconds.
- **Load:** the encode's own limits (nice 19, ionice idle, `shrink_max_cpus` threads); the running encode is paused
  for the length of a point. Runs after the agent starts when there is no profile or the hardware key (processor
  model, clock cap, card, ffmpeg and encoder versions) changed; kept in `profile.json` next to the config.

### API

- `GET /api/encode/profile` → `{state: idle|running|paused|done, done_points, total_points, current, hardware:
  {cpu, threads, max_cpus, clock_cap_mhz, gpu, ffmpeg, encoders: [...]}, encoders: [{id, label, hw, status:
  measured|research|queued|skipped, note}], vmaf: bool, updated}`.
- `POST /api/encode/profile` `{"action": "start"|"pause"|"reset"}`.
- `GET /api/encode/tradeoff?scope=&height=` → `{files, hours, size, px_seconds, points: [{id, codec, encoder, hw,
  speed, label, measured, work_s (hours of work for the selection), curve: [{vmaf, crf, bytes}]}], default: {point,
  vmaf}, window_note}`. The client interpolates in log size between curve entries.
- `POST /api/library/plan` `encode` takes `setting: {"point": "<id>", "crf": N}` instead of `codec`/`quality`/
  `encoder` (the old fields stay for older apps), plus `audio_fix: bool`, `loudness: bool`, and `height` from the
  offered list. `GET /api/library/jobs` `encode.options.heights` lists the offered heights for the scope.
- **ETA fix:** the learned speed is kept per encoder *and* speed control (`cpu_av1_p6`); until a preset has its own
  number the p8 speed is divided by the research time ratio (today p6 shows ~2.2× too short).

### Later stages

- Stage 2: the web page's Encode screen (as the prototype). Stage 3: the app. Stage 4: codec install (built, above).
- Proposed, not decided: "cap the processor clock while compressing" (needs a root helper from `install-root.sh`).
