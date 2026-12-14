#!/usr/bin/env bash
# One-step start on macOS/Linux: makes .venv on first run, then serves on 127.0.0.1:8765.
# Usage: ./run.sh [--data FOLDER ...]   (default folder: ~/Projects/explorer_data)
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  PY=$(command -v python3.12 || command -v python3)
  "$PY" -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-8}
( sleep 2; command -v open >/dev/null && open http://127.0.0.1:8765 ) &
exec .venv/bin/python -m explorer.server "$@"
