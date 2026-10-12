#!/usr/bin/env bash
# Runs every suite. No dependencies beyond python3 and node.
set -uo pipefail
cd "$(dirname "$0")/.."

status=0

echo "== Python =="
python3 -m unittest discover -s tests/python -t tests/python "$@" || status=1

echo
echo "== JavaScript =="
node tests/js/run.js || status=1

echo
if [ "$status" -eq 0 ]; then echo "Toate suitele trec."; else echo "Au esuat suite."; fi
exit "$status"
