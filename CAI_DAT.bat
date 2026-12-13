@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
echo === BTL tong hop: cai dat ===
set "PY="
py -3.11 -c "import sys" >nul 2>nul && set "PY=py -3.11"
if not defined PY py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
if not defined PY py -3.13 -c "import sys" >nul 2>nul && set "PY=py -3.13"
if not defined PY python -c "import sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul && set "PY=python"
if not defined PY (
  echo [LOI] Can Python 3.11, 3.12 hoac 3.13. Cai Python tu python.org roi chay lai.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo [1/4] Tao moi truong Python rieng trong .venv
  %PY% -m venv .venv || goto fail
)
echo [2/4] Cai thu vien, lan dau mat vai phut
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
set "NEEDGIT="
if not exist "external\airwrite-ai-spi\airwrite" set "NEEDGIT=1"
if not exist "external\BTL-AI\src" set "NEEDGIT=1"
if defined NEEDGIT (
  where git >nul 2>nul || goto nogit
)
if not exist "external\airwrite-ai-spi\airwrite" (
  echo [3/4] Tai repo viet chu va SPI
  git clone --depth 1 https://github.com/TBAH-IOT/airwrite-ai-spi "external\airwrite-ai-spi" || goto fail
)
if not exist "external\BTL-AI\src" (
  echo [3/4] Tai repo khuon mat, chi phan code, model va gallery
  git clone --depth 1 --filter=blob:none --sparse https://github.com/Qoquetoi666666/BTL-AI "external\BTL-AI" || goto fail
  git -C "external\BTL-AI" sparse-checkout set src evaluation config models data/processed/gallery_crowd_v1 data/processed/gallery_huan_only_v1 || goto fail
)
echo [4/4] Tai model ban tay va tu the cua MediaPipe
".venv\Scripts\python.exe" tools\download_models.py || goto fail
".venv\Scripts\python.exe" tools\check_install.py || goto fail
echo === Cai dat xong ===
exit /b 0
:nogit
echo [LOI] Thieu thu muc external va chua co Git. Dung ban zip day du hoac cai Git for Windows.
pause
exit /b 1
:fail
echo [LOI] Cai dat chua xong. Doc dong bao loi phia tren roi chay lai.
pause
exit /b 1
