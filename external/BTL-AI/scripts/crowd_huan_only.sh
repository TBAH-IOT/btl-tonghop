#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
exec bash "$project_root/scripts/crowd_candidate.sh" \
  --config "$project_root/config/crowd_huan_only.yaml" "$@"
