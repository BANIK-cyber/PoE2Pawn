@echo off
rem PoE2Pawn — запуск. Второй запуск не открывает новое окно, а поднимает уже открытое.
setlocal
set ROOT=%~dp0
set PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe
if not exist "%PY%" set PY=python

if exist "%ROOT%dist\PoE2Pawn\PoE2Pawn.exe" (
  start "" "%ROOT%dist\PoE2Pawn\PoE2Pawn.exe"
  goto end
)

start "" "%PY%" -m corepy.launcher

:end
endlocal
