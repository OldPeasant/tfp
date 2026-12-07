#!/bin/sh
# Project check, run by .taskcheck (tasks.py done) and by CI.
# Skeleton version: the repo has no app yet, so it only checks the setup files and the board.
# The scaffold task replaces this with lint + tests (keep it < 2 min).
set -eu
cd "$(dirname "$0")/.."
for f in SPEC.md AGENTS.md docs/testbed-spec.md docs/testbed-environments.md tasks.py; do
  [ -f "$f" ] || { echo "check: missing $f"; exit 1; }
done
python3 tasks.py check
echo "check: skeleton ok (no app yet)"
