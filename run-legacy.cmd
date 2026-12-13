@echo off
rem PoE2Pawn — старое окно на PowerShell (оставлено как эталон для сверки)
setlocal
start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0Pawn2.ps1"
endlocal
