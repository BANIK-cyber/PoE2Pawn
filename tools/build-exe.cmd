@echo off
rem Сборка PoE2Pawn.exe (PyInstaller, onedir)
setlocal
set ROOT=%~dp0..
set PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe
if not exist "%PY%" set PY=python

cd /d "%ROOT%"

rem пользовательские данные и профиль окна не должны теряться при пересборке
if exist "dist\PoE2Pawn\userdata" (
  if exist "userdata-tmp" rmdir /s /q "userdata-tmp"
  move "dist\PoE2Pawn\userdata" "userdata-tmp" >nul
)
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"

"%PY%" -m PyInstaller --noconfirm --onedir ^
  --name PoE2Pawn ^
  --icon "assets\poe2pawn.ico" ^
  --paths tools ^
  --add-data "ui-web;ui-web" ^
  --add-data "assets;assets" ^
  --add-data "data\bases.json;data" ^
  --add-data "data\gems.json;data" ^
  --add-data "data\trade-stats.json;data" ^
  --add-data "config.json;." ^
  --hidden-import pob_calc ^
  --hidden-import uvicorn.logging ^
  --hidden-import uvicorn.loops.auto ^
  --hidden-import uvicorn.loops.asyncio ^
  --hidden-import uvicorn.protocols.http.auto ^
  --hidden-import uvicorn.protocols.http.h11_impl ^
  --hidden-import uvicorn.protocols.websockets.auto ^
  --hidden-import uvicorn.lifespan.on ^
  --collect-submodules corepy ^
  --collect-submodules fastapi ^
  --collect-submodules starlette ^
  corepy\launcher.py

if errorlevel 1 (
  echo СБОРКА НЕ УДАЛАСЬ
  exit /b 1
)

if exist "userdata-tmp" (
  if not exist "dist\PoE2Pawn\userdata" move "userdata-tmp" "dist\PoE2Pawn\userdata" >nul
  if exist "userdata-tmp" rmdir /s /q "userdata-tmp"
)

echo.
echo готово: %ROOT%\dist\PoE2Pawn\PoE2Pawn.exe
endlocal
