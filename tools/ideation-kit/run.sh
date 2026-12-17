#!/usr/bin/env bash
# Runner: starts or resumes the ideation run headless and stops at each gate
# until you approve it with ./go.sh.
#
# If it stops on a usage limit (or any stop that is not a gate):
#   auto-resume OFF (default): it stops and waits for you to run ./run.sh again.
#   auto-resume ON:            it waits WAIT_MIN minutes (default 30) and resumes.
# Toggle any time, even while it is running (checked at every stop):
#   ./auto.sh on     ./auto.sh off     ./auto.sh      (shows the setting)
#
#   ./run.sh                 # run / resume (quality variant)
#   VARIANT=economy ./run.sh # economy variant
#   WAIT_MIN=30 MAX_TRIES=14 ./run.sh   # auto-resume spacing and cap (30 min x 14 = 7 h)
#
# On a Mac, run it under caffeinate so the laptop does not sleep:
#   caffeinate -i ./run.sh
set -u
cd "$(dirname "$0")"
VARIANT="${VARIANT:-quality}"
WAIT_MIN="${WAIT_MIN:-30}"
MAX_TRIES="${MAX_TRIES:-14}"
DESCATTER="${DESCATTER:-../descatter}"
TOKENIZATION="${TOKENIZATION:-../spectral-tokenization}"
mkdir -p outputs/logs outputs/gates
# Refuse to start a second copy (a double start wastes allowance and races on files).
LOCK=outputs/run.lock
if [ -f "$LOCK" ] && kill -0 "$(cat "$LOCK" 2>/dev/null)" 2>/dev/null; then
  echo "Another run is already active (PID $(cat "$LOCK")). Not starting a second one."; exit 3
fi
echo $$ > "$LOCK"
# Pin the Fable version the agents get when the orchestrator asks for "fable"
# (older Claude Code builds map "fable" to 5.1).
export ANTHROPIC_DEFAULT_FABLE_MODEL="${ANTHROPIC_DEFAULT_FABLE_MODEL:-claude-fable-5-2}"
# Headless Claude Code stops background agents 10 min after the orchestrator's last turn;
# round-1 agents need 20-45 min, so wait up to 2 h.
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS="${CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS:-7200000}"

notify() {  # desktop notification on a Mac; plain echo elsewhere
  echo "[$(date '+%F %T')] $1"
  command -v osascript >/dev/null && osascript -e "display notification \"$1\" with title \"Ideation run\"" >/dev/null 2>&1 || true
}

ADD_DIRS=()
[ -d "$DESCATTER" ] && ADD_DIRS+=(--add-dir "$DESCATTER")
[ -d "$TOKENIZATION" ] && ADD_DIRS+=(--add-dir "$TOKENIZATION")

PROMPT="$(cat LAUNCH_PROMPT.md)
HEADLESS = yes
VARIANT = $VARIANT"

# Live index and readable chats for every agent (outputs/STATUS.md, outputs/transcripts/)
tools/watch_transcripts.sh & WATCH=$!
trap 'rm -f outputs/run.lock; kill $WATCH 2>/dev/null; PY=python3; command -v python3.12 >/dev/null && PY=python3.12; $PY tools/transcripts.py >/dev/null 2>&1; $PY tools/status.py --write >/dev/null 2>&1' EXIT

try=0
while [ "$try" -lt "$MAX_TRIES" ]; do
  try=$((try+1))
  log="outputs/logs/run_$(date -u +%Y%m%dT%H%M%SZ).log"
  notify "Starting attempt $try (log: $log)"
  claude -p "$PROMPT" \
    --model opus --effort high \
    --permission-mode acceptEdits \
    --allowedTools "Read" "Write" "Edit" "Glob" "Grep" "WebSearch" "WebFetch" "Agent" "Bash(python3 tools/status.py:*)" \
    "${ADD_DIRS[@]}" > "$log" 2>&1
  code=$?

  if [ -f outputs/RUN_COMPLETE ]; then
    notify "Run complete: outputs/final/synthesis.md"; exit 0
  fi
  # A gate is open if it has a .waiting file and no .go file.
  open_gate=""
  for w in outputs/gates/*.waiting; do
    [ -e "$w" ] || continue
    g=$(basename "$w" .waiting)
    [ -f "outputs/gates/$g.go" ] || { open_gate="$g"; break; }
  done
  if [ -n "$open_gate" ]; then
    notify "Paused at gate $open_gate. Read outputs/gates/${open_gate}_brief.md, then ./go.sh $open_gate and ./run.sh"
    exit 0
  fi
  # No gate, not complete: usage limit, network or crash.
  if [ ! -f outputs/AUTO_RESUME ]; then
    echo "---- last lines of $log ----"; tail -n 15 "$log"
    notify "Stopped without a gate (exit $code). Cause is in the last lines of $log (usage limit, error or timeout). Run ./run.sh to resume, or ./auto.sh on first"
    exit 2
  fi
  notify "Stopped without a gate (exit $code; see $log). Auto-resume is on: retrying in $WAIT_MIN min"
  sleep $((WAIT_MIN*60))
  [ -f outputs/AUTO_RESUME ] || { notify "Auto-resume was turned off while waiting. Run ./run.sh to resume"; exit 2; }
done
notify "Gave up after $MAX_TRIES attempts. Check the last log in outputs/logs/"
exit 1
