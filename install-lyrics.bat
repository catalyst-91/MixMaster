@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install faster-whisper huggingface-hub
if errorlevel 1 goto end
.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; from paths import DATA; snapshot_download('Systran/faster-whisper-base',local_dir=DATA/'models'/'whisper')"
:end
pause
