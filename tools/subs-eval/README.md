# Measuring subtitle timing

The tools behind every number in `docs/subtitle-timing.md`. They are for development and checks, not part of the
agent (`server/` is what ships). Run them where the film is (the server), with the agent's Whisper venv.

## The procedure

1. **The truth**: every word of the film with its time, by Whisper over the whole sound track (8 min on a GTX 970 for
   a 90-min film):

   ```bash
   V=~/.local/share/magneticplayer/whisper-venv; SP=$V/lib/python3.10/site-packages/nvidia
   LD_LIBRARY_PATH=$SP/cublas/lib:$SP/cudnn/lib:$SP/cuda_nvrtc/lib nice -n 10 \
     $V/bin/python whisper_words.py FILM.mkv words.tsv          # --language pl --model small for Polish speech
   ```

2. **The reference timing**: the original subtitles moved stretch by stretch to the words heard (the same method as the
   agent's Whisper re-timing, but on every word of the film):

   ```bash
   python3 truth.py words.tsv original.srt truth.srt --center -13     # the agent's fit offset as the centre
   ```

   Fewer than 15 matched lines: another film, another language, or a wrong `--center`.

3. **Compare** any number of candidates (the original, the agent's result, a re-timing by hand):

   ```bash
   python3 compare.py truth.srt original.srt agent.srt
   ```

   Read it the owner's way: the median and the share of lines more than 1 s off; "late" lines matter more than early
   ones (a line up to half a second early is fine).

4. **Listen** at a few lines (minute + text) before calling a film done: the truth is Whisper too.

The originals of every file the agent changed are in `~/.config/magneticplayer/subs-originals/<date>/`.

## `research-2026-11/`

The scripts of the night the method was developed (2026-11-25/26), rebuilt word for word from the session transcripts
(two of them still existed on the server and matched byte for byte). Their own `README.md` lists each script's origin,
how it was run and what data it read. They import the agent's modules as they were then (agent 1.21.0, commit
`f4c35e5`), so most won't run against today's code unchanged; `whisper_words.py`, `truth.py` and `compare.py` above are
their maintained successors. Paths to films are placeholders.
