"""Test only: webrtcvad (what mp_subsync uses) vs Silero VAD as the speech signal for the subtitle fit.
usage: vadtest.py video silero.onnx orig.srt truth.srt [threads]
truth.srt = the same lines re-timed from full-film Whisper; the truth offset of a line = truth start - orig start."""
import re, subprocess, sys, time
import numpy as np

SAMPLE = 100
video, onnx, orig, truth = sys.argv[1:5]
threads = int(sys.argv[5]) if len(sys.argv) > 5 else 1

def starts(p):
    out = []
    for g in re.findall(r"(\d+):(\d\d):(\d\d)[,.](\d+)\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d+)", open(p, encoding="utf-8", errors="replace").read()):
        g = [int(x) for x in g]
        out.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000))
    return out
co, ct = starts(orig), starts(truth)
assert len(co) == len(ct), (len(co), len(ct))
co_sorted = sorted(range(len(co)), key=lambda i: co[i][0])
cues = [co[i] for i in co_sorted]; toff = np.array([ct[i][0] - co[i][0] for i in co_sorted])

t = time.time()
pcm = subprocess.run(["nice", "-n", "15", "ffmpeg", "-nostdin", "-v", "error", "-i", video, "-map", "0:a:0", "-vn", "-af", "aresample=async=1:first_pts=0",
                      "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
t_dec = time.time() - t
dur = len(pcm) / 32000

import webrtcvad
t = time.time(); v = webrtcvad.Vad(3); fr = 320
web = np.array([1 if v.is_speech(pcm[i:i + fr], 16000) else 0 for i in range(0, len(pcm) - fr + 1, fr)], np.uint8)
t_web = time.time() - t

import onnxruntime
o = onnxruntime.SessionOptions(); o.inter_op_num_threads = 1; o.intra_op_num_threads = threads; o.log_severity_level = 4
sess = onnxruntime.InferenceSession(onnx, providers=["CPUExecutionProvider"], sess_options=o)
t = time.time()
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
audio = np.pad(audio, (0, (-len(audio)) % 512))
b = audio.reshape(-1, 512); ctx = np.roll(b[:, -64:].copy(), 1, 0); ctx[0] = 0
b = np.concatenate([ctx, b], 1)
h = np.zeros((1, 1, 128), np.float32); c = np.zeros((1, 1, 128), np.float32); probs = []
for i in range(0, len(b), 10000):
    out, h, c = sess.run(None, {"input": b[i:i + 10000], "h": h, "c": c}); probs.append(out)
p = np.concatenate(probs).reshape(-1)
t_sil = time.time() - t
# 32 ms windows -> 10 ms frames; hysteresis 0.5 on / 0.35 off (Silero's own defaults)
on = np.zeros(len(p), np.uint8); st = 0
for i, x in enumerate(p):
    st = 1 if x >= 0.5 else (0 if x < 0.35 else st); on[i] = st
sil = on[np.minimum((np.arange(int(dur * SAMPLE)) * 0.01 / 0.032).astype(int), len(on) - 1)]

print(f"film {dur / 60:.1f} min: decode {t_dec:.1f} s; webrtcvad {t_web:.1f} s ({web.mean() * 100:.0f}% speech); "
      f"silero {t_sil:.1f} s with {threads} thread(s) ({sil.mean() * 100:.0f}% speech)")

def corr(ref, sig, mx):
    n = len(ref); size = 1 << int(np.ceil(np.log2(2 * n)))
    conv = np.fft.irfft(np.fft.rfft(2.0 * ref - 1, size) * np.conj(np.fft.rfft(sig, size)), size)
    lags = np.r_[conv[:mx + 1], conv[-mx:]]; lagv = np.r_[np.arange(mx + 1), np.arange(-mx, 0)]
    k = int(np.argmax(lags)); return lagv[k] / SAMPLE, float((lags[k] - np.median(lags)) / (lags.std() or 1))

for name, ref in (("webrtcvad", web), ("silero", sil)):
    n = len(ref)
    s = -np.ones(n, np.float32)
    for a, e in cues:
        if 0 <= int(a * SAMPLE) < n: s[int(a * SAMPLE):int(e * SAMPLE)] = 1
    off, z = corr(ref, s, 300 * SAMPLE)
    res = []   # 10-minute windows of subtitle time: one offset each, against the truth there
    for w0 in range(0, int(cues[-1][1]), 600):
        idx = [i for i, (a, e) in enumerate(cues) if w0 <= a < w0 + 600]
        if len(idx) < 15:
            continue
        s = np.zeros(n, np.float32); s[w0 * SAMPLE:min(n, (w0 + 600) * SAMPLE)] = -1
        for i in idx:
            a, e = cues[i]; s[int(a * SAMPLE):min(n, int(e * SAMPLE))] = 1
        o, zz = corr(ref, s, 90 * SAMPLE)
        tr = float(np.median(toff[idx])); spread = float(np.percentile(toff[idx], 90) - np.percentile(toff[idx], 10))
        res.append((w0 / 60, o - tr, zz, spread))
    errs = np.array([r[1] for r in res]); zs = np.array([r[2] for r in res])
    print(f"  {name:9s} whole film: offset {off:+.2f} s, z {z:.1f} | {len(res)} ten-minute windows: "
          f"|err| <= 0.5 s in {(np.abs(errs) <= 0.5).sum()}, <= 1 s in {(np.abs(errs) <= 1).sum()}, median |err| "
          f"{np.median(np.abs(errs)):.2f} s, median z {np.median(zs):.1f}")
    print("            " + " ".join(f"{m:.0f}m:{e:+.1f}/z{q:.0f}" for m, e, q, sp in res))
