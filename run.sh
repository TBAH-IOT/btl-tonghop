#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[ -x .venv/bin/python ] || ./setup.sh
exec .venv/bin/python -m tonghop "$@"
