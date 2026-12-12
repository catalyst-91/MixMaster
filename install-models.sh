#!/bin/sh
set -eu
cd "$(dirname "$0")"
.venv/bin/python -m pip install faster-whisper huggingface-hub demucs
.venv/bin/python -c 'from huggingface_hub import snapshot_download; from paths import DATA; snapshot_download("Systran/faster-whisper-base",local_dir=DATA/"models"/"whisper")'
