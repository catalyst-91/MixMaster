@echo off
cd /d "%~dp0"
set /p MIXMASTER_TOKEN=Enter a strong LAN password: 
if not defined MIXMASTER_TOKEN exit /b 1
.venv\Scripts\python.exe -m uvicorn app:app --host 0.0.0.0 --port 8765
pause
