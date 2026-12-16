"""Test only: the whole-file fit (ratio + offset) applied to a subtitle file, so build.py's ±60 s window finds its lines.
usage: prefit.py video in.srt out.srt"""
import sys
sys.path.insert(0, "/tmp/rh/code")
import mp_subs
mp_subs.add_venv_path()
import mp_subsync

video, src, out = sys.argv[1:4]
text = open(src, encoding="utf-8", errors="replace").read()
g = mp_subsync.align(mp_subsync.speech(video), mp_subsync.cues(text))
print(f"  fit ratio {g['ratio']} offset {g['offset']} z {g['z']} {g['verdict']}")
open(out, "w").write(mp_subsync._rewrite(text, g["ratio"], g["offset"]))
