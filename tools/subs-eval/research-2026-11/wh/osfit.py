"""Test only: fit a subtitle file from the OpenSubtitles dump to a film's stored baseline (subflow.json), no writes.
usage: osfit.py video subtitle_file"""
import json, os, sys
sys.path.insert(0, "/tmp/rh/code")
import mp_subs
mp_subs.add_venv_path()
import mp_rhythm

video, path = sys.argv[1:3]
st = json.load(open(os.path.expanduser("~/.config/magneticplayer/subflow.json")))
base = st["base"][os.path.realpath(video)]
text = mp_subs.readable_srt(path, video)
print("converted:", text[:120].replace("\n", " | "))
_, s = mp_rhythm.translate(text, base, {})
print({k: v for k, v in s.items() if k not in ("cuts",)})
