@echo off
rem PoE2Pawn — Python-ядро + веб-UI в окне Edge (режим приложения) + хоткей
setlocal
set ROOT=%~dp0
set PORT=8788
set PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe
if not exist "%PY%" set PY=python

rem сервер уже запущен?
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:%PORT%/api/status' -TimeoutSec 2 -UseBasicParsing; exit 0 } catch { exit 1 }"
if errorlevel 1 (
  start "" /min "%PY%" -m uvicorn corepy.main:app --port %PORT% --host 127.0.0.1
  timeout /t 6 /nobreak >nul
)

rem хоткей Ctrl+Shift+D: предмет из буфера -> вердикт в оверлее
powershell -NoProfile -Command "if (-not (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*hotkey_app*' })) { exit 1 } else { exit 0 }"
if errorlevel 1 (
  start "" /min "%PY%" -m corepy.hotkey_app ctrl+shift+d
)

set EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
if not exist "%EDGE%" set EDGE=C:\Program Files\Microsoft\Edge\Application\msedge.exe
if not exist "%EDGE%" set EDGE=C:\Program Files\Google\Chrome\Application\chrome.exe

start "" "%EDGE%" --app=http://127.0.0.1:%PORT%/ --window-size=1240,860 --user-data-dir="%LOCALAPPDATA%\PoE2Pawn\ui-profile" --no-first-run
endlocal
