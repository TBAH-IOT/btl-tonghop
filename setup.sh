#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3, 11) else 1)' || { echo "Can Python >= 3.11" >&2; exit 1; }
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip >/dev/null
if [ "$(uname -m)" = "x86_64" ]; then
  .venv/bin/python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
fi
.venv/bin/python -m pip install -r requirements.txt
[ -d external/airwrite-ai-spi/airwrite ] || git clone --depth 1 https://github.com/TBAH-IOT/airwrite-ai-spi external/airwrite-ai-spi
if [ ! -d external/BTL-AI/src ]; then
  git clone --depth 1 --filter=blob:none --sparse https://github.com/Qoquetoi666666/BTL-AI external/BTL-AI
  git -C external/BTL-AI sparse-checkout set src evaluation config models data/processed/gallery_crowd_v1 data/processed/gallery_huan_only_v1
fi
.venv/bin/python tools/download_models.py
.venv/bin/python tools/check_install.py
