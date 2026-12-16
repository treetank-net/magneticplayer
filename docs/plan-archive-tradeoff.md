# Plan: archive encoding by time, quality and space

Status: designed, not started (2026-12-16). Owner decisions of 2026-12-16 below; stage 1 is next.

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

## Owner answers (2026-12-16, later)

- **Quality measure:** one measure (or one averaged), cheap to compute; it is relative, for choosing the encoder
  settings worth picking, and the settings already measured on this hardware are remembered.
- **Profiling:** after the server is installed or its configuration changes, without loading the processor; much of the
  data can be inferred from what the SVT-AV1 research already collected, so only a few points need measuring on the
  server itself.
- **The research encoder (GPU hybrid):** probably later, not while it isn't ready.
