# Tells: rules for coding agents

Tells helps Cloud9 VALORANT and Game Changers coaches prepare for a match. Pick an
opponent, map and side; see 3-5 habits ("tells"), the evidence, whether each habit held
up in later matches, and a suggested counter. It is a visual tool, not a chatbot.

## Hard rules
1. Never commit match data or anything that contains it (including `meta/` and
   `series.csv` copies). Data lives outside this repo at `STL_DATA_DIR`
   (default `../stl-hackathon-2026-grid-starter`). Derived files go in `derived/`, which is ignored.
2. Never use `git add -A` or `git add .`. Run `sh scripts/check_no_data.sh` before committing.
3. The judged build runs locally on the judge's own copy of the data. Never upload match data or
   files derived from it. A hosted demo needs the organizers' OK, a login and aggregates only.
4. No Riot maps, icons or art, and no team logos. Draw original map outlines.
5. Every number shown to a coach has its count beside it ("14/19 rounds").
6. Say "cast from", never "landed at". The data has no landing locations.
7. Do not invent data. Placeholder values must be visibly labelled as placeholders.

## Data facts (checked against series 2972936)
- Files are zstd JSON Lines. Stream them; one match can be about 1 GB unpacked.
  Python 3.14+ has `compression.zstd`.
- Choose matches from `val/series.csv` and `meta/*.csv`; do not open every feed.
- `round-ended-freezetime` carries a full state (`includesFullState: true`). In
  `seriesState.games[-1].teams[].players[]` it has `character.id`, `inventory.items[].id`,
  `position {x,y}`, `money` and `loadoutValue`. Teams have `side` (`attacker`/`defender`).
  Use this snapshot for weapon possession at round start (`operator`, `odin`).
- `side` in `meta/games.csv` and `meta/rosters.csv` is the side a team FINISHED on. Take side per
  round from `round-ended-freezetime`.
- Use only `participation_status == "active"` rows from `rosters.csv` for compositions.
- Round number is `segments[].sequenceNumber` where `type == "round"`.
- Seconds into the live round = event `occurredAt` minus that round's
  `round-ended-freezetime` `occurredAt`. Negative means cast during the buy phase. Keep
  these: they are often setup utility.
- `team-won-round`: the winner is `actor.id`; the reason is `actor.state.round.winType`.
- Weapon changes after round start: `player-pickedUp-item`, `player-dropped-item`.
- Precise cast position and aim: `val-ability-supplements/{seriesId}.jsonl.zst`, joined on
  `grid_event_id` == GRID event `id`. Use `interpolated` only when `quality == "ok"`.
- Game bounds for drawing: `games[].map.bounds.min/max`.
- `!` events undo earlier ones; `series-!started-game` removes an abandoned map.
- Skip games whose `session_valid` is false in `meta/games.csv`.
- VCT Americas 2025 positions are sampled at 1 Hz, so they are less precise.
- IDs are strings. Join on IDs, never on names.

## Stack
Python (stream, DuckDB in `derived/`), pytest, then React + TypeScript with canvas maps.
Python code goes in the `src/c9hack/` package (`pipeline/`, `analysis/`), tests in `tests/`,
the site in `web/`. Add packages with `uv add`, dev tools with `uv add --dev`.
Prefer few dependencies and small functions. Add tests for all counting logic.
