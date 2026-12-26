#!/bin/sh
# Double-click this file on a Mac to open SCOUT ENGINE.
cd "$(dirname "$0")" || exit 1
PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

stay() { printf '\nPress Return to close this. '; read -r _; exit 1; }

if ! command -v uv >/dev/null; then
  echo "SCOUT ENGINE needs uv. Install it from https://docs.astral.sh/uv/ and open this file again."
  stay
fi
echo "Keep this window open while you use SCOUT ENGINE. Closing it stops the app."
# The first time, the matches have to be read. After that it opens straight away.
if [ -f derived/matches.duckdb ]; then uv run c9hack app; else uv run c9hack demo; fi || stay
