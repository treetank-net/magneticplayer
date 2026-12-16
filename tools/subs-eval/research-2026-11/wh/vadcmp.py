import sys, time, numpy as np, wave, webrtcvad
from faster_whisper.vad import get_speech_timestamps, VadOptions
w = wave.open(sys.argv[1]); a = np.frombuffer(w.readframes(w.getnframes()), np.int16)
t = time.time(); ts = get_speech_timestamps(a.astype(np.float32) / 32768, VadOptions(threshold=0.5, min_silence_duration_ms=300, speech_pad_ms=0))
print(f"silero ({time.time() - t:.2f} s):", ", ".join(f"{s['start'] / 16000:.1f}-{s['end'] / 16000:.1f}" for s in ts))
v = webrtcvad.Vad(3); fr = 160; on = [v.is_speech(a[i:i + fr].tobytes(), 16000) for i in range(0, len(a) - fr, fr)]
segs, st = [], None
for i, x in enumerate(on + [False]):
    if x and st is None: st = i
    if not x and st is not None:
        if i - st >= 20: segs.append((st / 100, i / 100))
        st = None
print("webrtcvad (>=0.2 s):", ", ".join(f"{s:.1f}-{e:.1f}" for s, e in segs))
