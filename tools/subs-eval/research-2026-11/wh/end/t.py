import wave, numpy as np, sys
from faster_whisper import WhisperModel
m = WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=4)
with wave.open(sys.argv[1]) as wf:
    a = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32768
segs, _ = m.transcribe(a, word_timestamps=True, vad_filter=False, language="en")
for s in segs:
    print(f"{5530 + s.start:7.1f}-{5530 + s.end:7.1f} {s.text.strip()}")
