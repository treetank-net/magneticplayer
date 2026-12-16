V=~/.cache/whisper-venv11; SP=$V/lib/python3.10/site-packages/nvidia
export LD_LIBRARY_PATH=$SP/cublas/lib:$SP/cudnn/lib:$SP/cuda_nvrtc/lib
H="$FILM_B_DIR"
N="$FILM_A_DIR"
cd ~/.cache
echo "== B, HI"; nice -n 10 $V/bin/python whisper-sample.py </dev/null "$H/${FILM_B}.mp4" "$H/${FILM_B}.en.srt.before-whisper" /tmp/s-hgf.srt cuda 2>&1 | grep -v -i warn
echo "== Night, CORRECTED"; nice -n 10 $V/bin/python whisper-sample.py </dev/null "$N/${FILM_A}.mp4" "$N/${FILM_A}.en.srt.corrected-before-whisper" /tmp/s-night.srt cuda 2>&1 | grep -v -i warn
