#!/bin/sh
set -eu
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo 'Install FFmpeg on PATH.' >&2; exit 1; }
"${PYTHON:-python3.11}" -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
echo 'Run ./start.sh to start MixMaster.'
