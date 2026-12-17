#!/usr/bin/env bash
# Auto-resume switch for run.sh.  ./auto.sh on | off   (no argument: show it)
# Default is OFF: after a usage limit the run waits for you to start ./run.sh.
set -eu
cd "$(dirname "$0")"
mkdir -p outputs
case "${1:-}" in
  on)  date -u +%FT%TZ > outputs/AUTO_RESUME; echo "Auto-resume ON: after a limit, run.sh retries every ${WAIT_MIN:-30} min." ;;
  off) rm -f outputs/AUTO_RESUME; echo "Auto-resume OFF: after a limit, run.sh stops and waits for you." ;;
  "")  [ -f outputs/AUTO_RESUME ] && echo "Auto-resume is ON" || echo "Auto-resume is OFF (default)" ;;
  *)   echo "usage: ./auto.sh on|off"; exit 1 ;;
esac
