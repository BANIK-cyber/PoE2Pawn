@echo off
rem PoE2Pawn — запуск собранного .exe (если есть) или из исходников
setlocal
set ROOT=%~dp0
set PORT=8788
set PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe
if not exist "%PY%" set PY=python

rem уже работает?
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:%PORT%/api/status' -TimeoutSec 2 -UseBasicParsing | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 goto open

if exist "%ROOT%dist\PoE2Pawn\PoE2Pawn.exe" (
  start "" /min "%ROOT%dist\PoE2Pawn\PoE2Pawn.exe"
  timeout /t 12 /nobreak >nul
  goto open
)

start "" /min "%PY%" -m uvicorn corepy.main:app --port %PORT% --host 127.0.0.1
timeout /t 6 /nobreak >nul
powershell -NoProfile -Command "if (-not (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*hotkey_app*' })) { exit 1 } else { exit 0 }"
if errorlevel 1 start "" /min "%PY%" -m corepy.hotkey_app ctrl+shift+d

:open
set EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
if not exist "%EDGE%" set EDGE=C:\Program Files\Microsoft\Edge\Application\msedge.exe
if not exist "%EDGE%" set EDGE=C:\Program Files\Google\Chrome\Application\chrome.exe
start "" "%EDGE%" --app=http://127.0.0.1:%PORT%/ --window-size=1240,860 --user-data-dir="%LOCALAPPDATA%\PoE2Pawn\ui-profile" --no-first-run
endlocal
