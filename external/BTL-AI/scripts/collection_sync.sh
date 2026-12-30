#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_dir"
mkdir -p outputs/collection_cloud
exec flock -n outputs/collection_cloud/sync.lock .venv/bin/python -m tools.collection_cloud pull --watch "${1:-15}"
