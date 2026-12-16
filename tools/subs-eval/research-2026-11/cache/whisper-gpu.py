"""Whole-film Whisper on the GPU (test). usage: gpu.py film out.tsv [compute_type]"""
import subprocess, sys, time
import numpy as np
from faster_whisper import WhisperModel

t0 = time.time()
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vn", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                     capture_output=True, check=True).stdout
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
t1 = time.time()
ct = sys.argv[3] if len(sys.argv) > 3 else "float32"
m = WhisperModel("small.en", device="cuda", compute_type=ct)
t2 = time.time()
segs, _ = m.transcribe(audio, word_timestamps=True, vad_filter=False, condition_on_previous_text=False, language="en")
n = 0
with open(sys.argv[2], "w") as out:
    for s in segs:
        for w in s.words:
            out.write(f"{w.start:.2f}\t{w.end:.2f}\t{w.word.strip()}\n"); n += 1
t3 = time.time()
print(f"audio {len(audio) / 16000:.0f} s: decode {t1 - t0:.1f} s, model {t2 - t1:.1f} s, transcribe {t3 - t2:.1f} s "
      f"({len(audio) / 16000 / (t3 - t2):.1f}x realtime), {n} words, {ct}")
