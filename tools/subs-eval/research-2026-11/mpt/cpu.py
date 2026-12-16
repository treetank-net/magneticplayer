"""CPU-only run of mp_retime on a copy (nothing written next to the film)."""
import json, sys, time
sys.path.insert(0, "~/.local/share/magneticplayer")
import mp_retime, mp_subs
w = mp_retime.settings({"whisper": {"device": sys.argv[3]}})
text = mp_subs.readable_srt(sys.argv[2], sys.argv[1])
p = {}
new, res = mp_retime.retime(sys.argv[1], text, w, "en", {"offset": float(sys.argv[5]), "ratio": float(sys.argv[6])}, p)
open(sys.argv[4], "w").write(new)
print(json.dumps(res))
