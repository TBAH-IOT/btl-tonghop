#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd -- "$project_root"
if [[ ! -x .venv/bin/python ]]; then
  echo "Chưa có .venv. Xem README.md." >&2
  exit 2
fi
exec .venv/bin/python -m evaluation.pad_audit_cli "$@"
