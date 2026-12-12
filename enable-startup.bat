@echo off
schtasks /create /tn MixMaster /tr "\"%~dp0start-windows.bat\"" /sc onlogon /f
pause
