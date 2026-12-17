#!/usr/bin/env bash
# Approve a gate:  ./go.sh G1   (then ./run.sh to continue)
# Optional feedback on the brief, kept in EXPLAIN_LOG.md:
#   ./go.sh G2 "brief too long; lost at the rubric table"
set -eu
cd "$(dirname "$0")"
g="${1:?usage: ./go.sh G1|G2|G3 [\"feedback on the brief\"]}"
mkdir -p outputs/gates
date -u +%FT%TZ > "outputs/gates/$g.go"
[ -f "outputs/gates/$g.waiting" ] && mv "outputs/gates/$g.waiting" "outputs/gates/$g.waiting.passed"
if [ "${2:-}" != "" ]; then
  printf -- "- %s | %s brief | %s\n" "$(date +%F)" "$g" "$2" >> EXPLAIN_LOG.md
fi
echo "Gate $g approved. Run ./run.sh to continue."
