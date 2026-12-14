@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "MODE=%~1"
if /i "%MODE%"=="console" goto :console
if /i "%MODE%"=="log" goto :console

set "EXTRA="
if /i "%MODE%"=="tray" set "EXTRA=--no-browser"

where python >nul 2>nul
if not %errorlevel%==0 (
  echo [ERROR] Python not found in PATH. Please install Python 3.10+ and add it to PATH.
  pause
  exit /b 1
)

tasklist /FI "IMAGENAME eq LEGION EDGE.exe" 2>nul | find /I "LEGION EDGE.exe" >nul
if %errorlevel%==0 (
  echo [WARN] LEGION EDGE.exe is running! Exit it before reading/writing mouse hardware.
  timeout /t 3 >nul
)

where pythonw.exe >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw.exe server.py --host 127.0.0.1 --port 18750 --tray %EXTRA% --replace
) else (
  start "" python server.py --host 127.0.0.1 --port 18750 --tray %EXTRA% --replace
)
exit /b 0

:console
echo Starting Legion M5 Pro Open Control (127.0.0.1:18750)...
echo Note: Exit official LEGION EDGE.exe before reading/writing hardware.
where python >nul 2>nul
if not %errorlevel%==0 (
  echo [ERROR] Python not found in PATH. Please install Python 3.10+ and add it to PATH.
  pause
  exit /b 1
)
tasklist /FI "IMAGENAME eq LEGION EDGE.exe" 2>nul | find /I "LEGION EDGE.exe" >nul
if %errorlevel%==0 (
  echo [WARN] LEGION EDGE.exe is running! Please close it first to avoid HID conflicts.
  pause
)
python server.py --host 127.0.0.1 --port 18750 --tray --replace
if not %errorlevel%==0 pause
