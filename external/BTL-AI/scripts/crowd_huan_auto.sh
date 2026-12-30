#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
exec bash "$project_root/scripts/run.sh" auth \
  --config "$project_root/config/crowd_huan_recovery_candidate.yaml" \
  --temporal-profile temporal_negative_latch --crowd-labels \
  --isolate-confirmed-spoof --automatic-crowd-labels "$@"
