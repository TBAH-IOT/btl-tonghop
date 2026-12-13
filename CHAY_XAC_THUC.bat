@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" call CAI_DAT.bat
if not exist ".venv\Scripts\python.exe" exit /b 1
if not exist "models\hand_landmarker.task" call CAI_DAT.bat
echo Che do day du: xac thuc khuon mat + chong gia mao, SPI mo phong. Nhan Ctrl+C de dung.
".venv\Scripts\python.exe" -m tonghop --face passive --open %*
pause
