@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>&1
if errorlevel 1 (
 echo Install FFmpeg and add it to PATH.
 exit /b 1
)
if not exist .venv\Scripts\python.exe py -3.11 -m venv .venv
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
echo Run start-windows.bat to start MixMaster.
