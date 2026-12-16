"""Test film only: move cues FIRST..LAST (1-based numbers) of <FILM_A>.en.srt by BY seconds. usage: patch.py FIRST LAST BY"""
import os, re, shutil, sys
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import mp_subsync
first, last, by = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
p = "<FILM_A_DIR>/<FILM_A>.en.srt"
text = open(p, encoding="utf-8").read()
blocks = re.split(r"\n\s*\n", text.strip())
n = 0
for i, b in enumerate(blocks):
    if mp_subsync._TIME.search(b):
        n += 1
        if first <= n <= last:
            blocks[i] = mp_subsync._rewrite(b, 1.0, by)
shutil.copy2(p, p + f".before-patch-{first}")
tmp = p + ".mp-tmp"
with open(tmp, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n\n".join(blocks) + "\n")
os.replace(tmp, p)
print("moved", last - first + 1, "cues by", by)
