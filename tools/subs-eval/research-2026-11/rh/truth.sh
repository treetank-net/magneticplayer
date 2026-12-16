# usage: truth.sh video out.tsv   (full-film Whisper words on the GPU, test only)
V=~/.cache/whisper-venv11; SP=$V/lib/python3.10/site-packages/nvidia
export LD_LIBRARY_PATH=$SP/cublas/lib:$SP/cudnn/lib:$SP/cuda_nvrtc/lib
cd ~/.cache && nice -n 10 $V/bin/python whisper-gpu.py "$1" "$2" </dev/null 2>&1 | grep -v -i warn
