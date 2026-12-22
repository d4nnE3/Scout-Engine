# Tells

Find an opponent's habits, see the evidence, and know which ones hold up.
A scouting tool for VALORANT coaches, built for Cloud9 x JetBrains: Sky's The Limit 2026.

**Status:** Phase 1 of 6. It checks the data sheets, reads one match, and draws where one team
repeatedly cast abilities from. It does not find or test habits across matches yet.

## Setup
1. Clone the [match data](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter)
   next to this folder, not inside it.
2. Install [uv](https://docs.astral.sh/uv/), then run `uv sync` (Python 3.14 or newer).
3. Turn on the check that blocks data commits:
   `git config core.hooksPath .githooks`

## Try it
```sh
uv run c9hack study          # check the data sheets, write docs/DATA_STUDY.md
uv run c9hack match 2972936  # read one match: scores, rounds, casts, team ids
uv run c9hack map 2972936 --map abyss --team 57787 --side defense   # writes a page to derived/maps/
```
Open the page in a browser. It contains match data, so it stays on your computer.

Checks: `uv run pytest` and `uv run python scripts/check_five_casts.py`, which re-reads the raw feed
with separate code and compares every cast.

Data by GRID, licensed for the hackathon only and not included here.
Not endorsed by Riot Games. Code is under the [MIT license](LICENSE).
