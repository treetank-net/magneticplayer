F="$FILMS_DIR"
while pgrep -f "[w]hisper-gpu.py" >/dev/null; do sleep 20; done
for n in "$FILM_E|carnival" "$FILM_F|shop" "$FILM_PLAN9|plan9"; do
  IFS="|" read d k <<< "$n"; mkdir -p /tmp/rh/$k
  bash /tmp/rh/truth.sh "$F/$d/$d.mp4" /tmp/rh/$k/full.tsv > /tmp/rh/$k/truth.log 2>&1
done
