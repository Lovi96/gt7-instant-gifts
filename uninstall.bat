@echo off
setlocal
cd /d "%~dp0"
echo GT7 Instant Gifts - uninstaller
echo Close Gran Turismo 7 and RyGTLauncher first.
echo.
set "RYGT=%~1"
if "%RYGT%"=="" set /p "RYGT=Drag your RyGT folder (the one with Gran Turismo 7.exe) here and press Enter: "
set "RYGT=%RYGT:"=%"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% instant_gifts.py uninstall "%RYGT%"
echo.
pause
