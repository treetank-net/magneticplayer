"""Read-only: align every subtitle file of the test film against its (cached) speech signal; prints ratio/offset/z."""
import glob, os, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import mp_subsync
d = "<FILM_A_DIR>"
ref = mp_subsync.speech(os.path.join(d, "<FILM_A>.mp4"))
for p in [os.path.join(d, "<FILM_A>.en.srt")] + sorted(glob.glob(os.path.join(d, "Subtitles", "*.srt"))):
    raw = open(p, "rb").read()
    txt = raw.decode("utf-8", "replace")
    cs = mp_subsync.cues(txt)
    ratio, off, z = None, None, None
    try:
        r = mp_subsync.align(ref, cs)
        print(f"{os.path.basename(p)[:70]:70s} cues {len(cs):5d} last {cs[-1][0] / 60:6.1f} min  ->", r)
    except Exception as e:
        print(os.path.basename(p)[:70], "error", e)
print("film length min", len(ref) / mp_subsync.SAMPLE / 60)
