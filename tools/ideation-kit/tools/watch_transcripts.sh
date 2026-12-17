#!/usr/bin/env bash
# Refresh outputs/transcripts/ and outputs/STATUS.md every 2 minutes.
# Read-only on the run; safe to start or stop at any time.
cd "$(dirname "$0")/.."
PY=python3; command -v python3.12 >/dev/null && PY=python3.12
while true; do
  $PY tools/transcripts.py >/dev/null 2>&1
  $PY tools/status.py --write >/dev/null 2>&1
  sleep "${EVERY:-120}"
done
