"""Transcribe segN.wav files (N = start second in the film) with word timestamps; writes words.tsv: film_time word."""
import glob, os, sys
from faster_whisper import WhisperModel
d = os.path.dirname(os.path.abspath(__file__))
m = WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=4)
with open(os.path.join(d, "words.tsv"), "w") as out:
    for f in sorted(glob.glob(os.path.join(d, "seg*.wav"))):
        base = int(os.path.basename(f)[3:-4])
        import wave, numpy as np
        with wave.open(f) as wf:
            audio = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32768
        segs, _ = m.transcribe(audio, word_timestamps=True, vad_filter=False, condition_on_previous_text=False, language="en")
        for s in segs:
            for w in s.words:
                out.write(f"{base + w.start:.2f}\t{base + w.end:.2f}\t{w.word.strip()}\n")
            print(f"{(base + s.start) / 60:6.2f} min  {s.text.strip()[:90]}", flush=True)
