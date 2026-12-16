import sys, time
sys.path.insert(0, "/tmp/mpt/code")
import mp_subsync as s
F = "<FILMS_DIR>/"
films = {"night": F + "<FILM_A_SUBPATH>.mp4", "hgf": F + "<FILM_B_SUBPATH>.mp4"}
subs = {"night": "/tmp/vt/night-corr-orig.srt", "hgf": "/tmp/vt/hgf-hi.srt", "night-fixed": "/tmp/vt/corr-gpu2.srt", "hgf-fixed": "/tmp/vt/hgf-hi-w.srt"}
mode = sys.argv[1]
if mode == "webrtc":
    s._silero = lambda: None
for f, v in films.items():
    t = time.time(); sp = s.speech(v); dt = time.time() - t
    print(f"{mode} {f}: speech {dt:.1f} s, {sp.mean() * 100:.0f}% speech")
    for k, p in subs.items():
        print(f"   subs {k:12s}", s.align(sp, s.cues(open(p, encoding='utf-8').read())))
