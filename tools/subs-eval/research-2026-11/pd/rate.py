"""Test film only: re-time <FILM_A>.en.srt linearly so two lines land where the owner heard them (a1 -> w1, a2 -> w2)."""
import os, shutil, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import mp_subs, mp_subsync
p = "<FILM_A_DIR>/<FILM_A>.en.srt"
a1, w1 = 4 * 60 + 61.849, 5 * 60 + 2.0       # current file: "church was this morning" at 5:01.849, heard at 5:02
a2, w2 = 3600 + 62.524, 3600 + 43.0          # "We don't know yet what complications" at 1:01:02.524, heard at 1:00:43
r = (w2 - w1) / (a2 - a1)
c = w1 - r * a1
print(f"ratio {r:.6f} (1/{1 / r:.6f}) offset {c:+.3f} s")
shutil.copy2(p, p + ".before-rate")
text = mp_subs.readable_srt(p, None)
tmp = p + ".mp-tmp"
with open(tmp, "w", encoding="utf-8", newline="\n") as f:
    f.write(mp_subsync._rewrite(text, r, c))
os.replace(tmp, p)
