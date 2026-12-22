# Tells

Find an opponent's habits, see the evidence, and know which ones hold up.
A scouting tool for VALORANT coaches, built for Cloud9 x JetBrains: Sky's The Limit 2026.

**Status:** Phase 5 of 6; the features are complete. It reads every Game Changers NA 2026 match and has five views:
- **Prep:** an opponent's habits, whether they held up in the newest match, and every round behind each count.
- **Utility:** where and when each ability is cast from, by player, agent, patch or the usual five agents.
- **Operator:** how often they have an Operator or Odin, at what team loadout, who holds it, and where early and late.
- **Us:** the same check on Cloud9, most predictable habit first.
- **Print sheet:** one page, A4 or Letter, for the room.

Across the league, 358/690 tested habits held up (52%). The same check on teams a habit was not about passed
789/3284 times (24%). Another 617 of the 1,307 habits had too few rounds to judge. [How we count](docs/METHODOLOGY.md)

**Would it have warned Cloud9 about FlyQuest Red on Haven?** Partly: 4 of 5 defense habits held up, and 2 of 5 on
attack. Their strongest one had moved to other spots. [The full answer](docs/METHODOLOGY.md)

## Setup
1. Clone the [match data](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter)
   next to this folder, not inside it.
2. Install [uv](https://docs.astral.sh/uv/), then run `uv sync` (Python 3.14 or newer).
3. Turn on the check that blocks data commits:
   `git config core.hooksPath .githooks`

## Try it
```sh
uv run c9hack demo           # start here: reads all 82 matches (about 30 seconds), then opens FlyQuest Red on Haven
uv run c9hack study          # check the data sheets, write docs/DATA_STUDY.md
uv run c9hack build          # read all 82 matches, about 30 seconds; later runs read only what changed
uv run c9hack app            # open the app in your browser; Ctrl+C stops it
uv run c9hack tells --team 52324 --map haven --side defense --check 2972883   # the example above
uv run c9hack league         # how many habits held up, across every team
uv run c9hack match 2972936  # read one match: scores, rounds, casts, team ids
uv run c9hack map 2972936 --map abyss --team 57787 --side defense   # writes a page to derived/maps/
```
`build` writes `derived/matches.duckdb` and `derived/build-report.md`, which lists every match left out
and why. `map` writes a page to open in a browser. Both contain match data, so they stay on your computer.

Checks: `uv run pytest` and `uv run python scripts/check_five_casts.py`, which re-reads the raw feed
with separate code and compares every cast. After a build, `uv run python scripts/check_build.py`
does the same for everything stored in the database, and `uv run python scripts/check_tells.py`
works out every habit and every coach's list again from the raw feeds, using the same zone shapes. It takes
about a minute. `uv run python scripts/check_views.py` recounts the Utility and Operator views for every team, map and side.

Data by GRID, licensed for the hackathon only and not included here.
Not endorsed by Riot Games. Code is under the [MIT license](LICENSE).
