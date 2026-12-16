V=~/.cache/whisper-venv11; SP=$V/lib/python3.10/site-packages/nvidia
export LD_LIBRARY_PATH=$SP/cublas/lib:$SP/cudnn/lib:$SP/cuda_nvrtc/lib
D="$FILM_C_DIR"
cp "$HOME/.config/magneticplayer/subs-originals/2026-11-26/${FILM_C}.en.srt" /tmp/mpt/detour-orig.srt
cp "$D/${FILM_C}.en.srt" /tmp/mpt/detour-agent.srt
cd ~/.cache && nice -n 10 $V/bin/python whisper-gpu.py "$D/${FILM_C}.mp4" /tmp/mpt/detour-full.tsv </dev/null 2>&1 | grep -v -i warn
echo "== CPU only"; cd /tmp/mpt && /usr/bin/time -f "wall %e s, cpu %U s user" /usr/bin/python3 cpu.py "$D/${FILM_C}.mp4" /tmp/mpt/detour-orig.srt cpu /tmp/mpt/detour-cpu.srt </dev/null 2>&1 | grep -v -i warn
