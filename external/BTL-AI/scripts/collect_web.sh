#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8765}"
if [[ ! "$port" =~ ^[0-9]+$ ]] || ((port < 1024 || port > 65535)); then
  echo "Chọn cổng từ 1024 đến 65535." >&2
  exit 2
fi
echo "Mở trên máy này: http://localhost:$port"
echo "Dừng bằng Ctrl+C. Máy khác cần bản HTTPS; không dùng địa chỉ LAN HTTP để mở camera."
exec python3 -m http.server "$port" --bind 127.0.0.1 --directory "$repo_dir/web/face-collection/dist"
