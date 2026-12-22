#!/bin/sh
# Fails if match data is staged or already tracked by git.
bad=$( { git ls-files; git diff --cached --name-only --diff-filter=ACMR; } | sort -u |
  grep -Ei '\.(zst|jsonl|parquet|sqlite|duckdb)$|stl-hackathon-2026-grid-starter|^derived/|(^|/)(series|games|rosters|players|teams|tournaments|characters)\.csv$')
if [ -n "$bad" ]; then
  echo "BLOCKED: licensed match data must not be committed:"; echo "$bad"; exit 1
fi
echo "OK: no match data tracked"
