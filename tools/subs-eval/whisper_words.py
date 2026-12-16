"""Every word of a film with its time, by Whisper over the whole sound track: the "truth" a subtitle timing is measured
against (docs/subtitle-timing.md). From the research script of 2026-11-25 (whisper-gpu.py), unchanged in what matters:
the whole track decoded with `aresample=async=1:first_pts=0` (else ~15 s are lost over a film), no `vad_filter` (it put
words 5-6 s early where speech is sparse), no conditioning on previous text.

usage: whisper_words.py FILM OUT.tsv [--device cuda|cpu] [--model small.en] [--language en] [--compute float32]
OUT.tsv: start<TAB>end<TAB>word per line. A GTX 970 needs faster-whisper 0.10.1 + ctranslate2 3.24 (the agent's
whisper-venv, see install-and-maintenance.md); ~8 min for a 90-min film there, ~6x real time on a laptop CPU (int8)."""
import argparse
import subprocess
import time

import numpy as np
from faster_whisper import WhisperModel

ap = argparse.ArgumentParser()
ap.add_argument("film"); ap.add_argument("out")
ap.add_argument("--device", default="cuda"); ap.add_argument("--model", default=None)
ap.add_argument("--language", default="en"); ap.add_argument("--compute", default=None)
ap.add_argument("--track", default="0:a:0", help="ffmpeg -map of the sound track (the original language)")
a = ap.parse_args()
model = a.model or ("small.en" if a.language == "en" else "small")
compute = a.compute or ("float32" if a.device == "cuda" else "int8")

t0 = time.time()
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", a.film, "-map", a.track, "-vn", "-af", "aresample=async=1:first_pts=0",
                      "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
t1 = time.time()
m = WhisperModel(model, device=a.device, compute_type=compute)
segs, _ = m.transcribe(audio, word_timestamps=True, vad_filter=False, condition_on_previous_text=False, language=a.language)
n = 0
with open(a.out, "w", encoding="utf-8") as out:
    for s in segs:
        for w in s.words:
            out.write(f"{w.start:.2f}\t{w.end:.2f}\t{w.word.strip()}\n"); n += 1
t2 = time.time()
print(f"audio {len(audio) / 16000 / 60:.1f} min: decode {t1 - t0:.0f} s, transcribe {t2 - t1:.0f} s "
      f"({len(audio) / 16000 / (t2 - t1):.1f}x real time), {n} words, {model} {a.device} {compute}")
