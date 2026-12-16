# usage: mktruth.sh video dir   (for every en*.srt without -truth: prefit + build from dir/full.tsv)
P=~/.local/share/magneticplayer/venv/bin/python
cd "$2"; for e in en*.srt; do case $e in *-truth.srt|*-fit.srt) continue;; esac; b=${e%.srt}
  echo "== $b"; nice $P /tmp/rh/prefit.py "$1" $e $b-fit.srt 2>&1 | grep fit
  python3 /tmp/rh/build.py full.tsv $b-fit.srt $b-truth.srt 2>&1 | grep -E "^cues|written"
done
