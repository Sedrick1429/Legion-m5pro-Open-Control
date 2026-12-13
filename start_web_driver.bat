@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting Legion M5 Pro Open Control (127.0.0.1:18750)...
echo Note: Exit official LEGION EDGE.exe before reading/writing hardware.
tasklist /FI "IMAGENAME eq LEGION EDGE.exe" 2>nul | find /I "LEGION EDGE.exe" >nul
if %errorlevel%==0 (
  echo [WARN] LEGION EDGE.exe is running! Please close it first to avoid HID conflicts.
  pause
)
python server.py --host 127.0.0.1 --port 18750 --tray --replace
if %errorlevel% neq 0 (
  pause
)
