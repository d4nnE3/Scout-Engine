# SCOUT ENGINE: rules for coding agents

SCOUT ENGINE helps Cloud9 VALORANT and Game Changers coaches prepare for a match. Pick an
opponent, map and side; see 3-5 habits ("tells"), the evidence, whether each habit held
up in later matches, and a counter to try. It is a visual tool, not a chatbot.

## Hard rules
1. Never commit match data or anything that contains it (including `meta/` and
   `series.csv` copies). Data lives outside this repo at `STL_DATA_DIR`
   (default `../stl-hackathon-2026-grid-starter`). Derived files go in `derived/`, which is ignored.
2. Never use `git add -A` or `git add .`. Run `sh scripts/check_no_data.sh` before committing.
3. The judged build runs locally on the judge's own copy of the data. Never upload match data or
   files derived from it (rule 9 has the one exception). A hosted demo needs the organizers' OK, a login and aggregates only.
4. Riot's minimaps and agent portraits are allowed: the owner says we have the rights (Dec 23, 2026). They are in
   `src/c9hack/static/riot/`, fetched by `scripts/fetch_riot_art.py`, and are not under our MIT license. No other Riot
   art, no Riot or VALORANT logo, no team logos, and no drawn scenery: the owner turned that down.
5. Every number shown to a coach has its count beside it ("14/19 rounds").
6. Say "cast from", never "landed at". The data has no landing locations.
7. Do not invent data. Placeholder values must be visibly labelled as placeholders.
8. A probability must come from counted rounds, with its count beside it. AI never makes one up.
9. AI has two buttons, both asked for by the owner: "Generate report" on Report, and "Suggest setup" on What If (Dec 27, 2026). The service is Google's Gemini. All AI calls go through `src/c9hack/ai.py`,
   only when the coach presses one. It may send counts and rates with map, agent, ability and place names: never raw events, database rows, dates, coordinates, or player
   or team names. Never store, log or send the API key to the page. The data's license forbids AI tools that train on it, and Google trains on what free keys send: the README says a key from a project with billing on is needed,
   and so does the page once a key is set. Keep `"store": false`. Without a key each button gives our own version, and the page never asks for a key: the owner runs it that way (Dec 29, 2026). Both pages say when the AI did it, and nothing when it did not: the owner took those lines out. Do not add AI notes or AI anywhere else: the owner took those out.
   Every report's sentences, ours or the AI's, name evidence by ID and never hold a number (`analysis/report.py`: `check`, then `finish`). The AI may only pick spots we counted, by ID (`analysis/suggest.py`), and only spots that won at least as often as normal are offered.
10. Every page is one centered column of boxes, one under another (`dom.js`: `box`), with no large banner of numbers on top: the owner took those out. The Dashboard is the exception: a grid of tiles, one number from each other page.
   Prep, Utility, Agents, Operator and What If put two boxes side by side: the map, with what it is read against (`.beside`; on Agents that is Plans, on Operator Holders, on What If Info). The owner asked for that, so keep it. What If has exactly two boxes, Setup and Info. Report shows only its button until it is pressed, then three boxes.
   The owner took these out on Dec 29, 2026, so do not bring them back: deep, middle and forward on Operator with their marks on the map and the seen, not seen and gone bar under it, a map that stays in view while the page scrolls, counts under each Game plan line, and rounds won or first kills under Insights.
   Headings are one or two words. Keep other text short, and do not show the same thing on two pages: only Prep has a kill map. One topic in each box. Longer explanations go in "Guide", its own closed box at the end of the page (`dom.js`: `howTo`).
   Warnings about thin data stay beside the count they are about.
11. A counter has two plans, Safe and Risky, and each says exactly what to do: who does what, in which order (`library/counters.toml`). Never only an idea, such as "plan a way around it".
    Safe waits, baits or goes elsewhere. Risky takes the space and the first fight. They are our opinion: never say one wins more, and never give one a number.

## Data facts (checked against series 2972936)
- Files are zstd JSON Lines. Stream them; one match can be about 1 GB unpacked.
  Python 3.14+ has `compression.zstd`.
- Each league and season has its own database (`pipeline/leagues.py`): the default in `derived/`, the others in `derived/leagues/`.
  Never add numbers across them. Changing `match.py`, `sheets.py` or `store.py` makes every one be read again.
- Choose matches from `val/series.csv` and `meta/*.csv`; do not open every feed.
- `round-ended-freezetime` carries a full state (`includesFullState: true`). In
  `seriesState.games[-1].teams[].players[]` it has `character.id`, `inventory.items[].id`,
  `position {x,y}`, `money` and `loadoutValue`. Teams have `side` (`attacker`/`defender`).
  Use this snapshot for weapon possession at round start (`operator`, `odin`).
- `side` in `meta/games.csv` and `meta/rosters.csv` is the side a team FINISHED on. Take side per
  round from `round-ended-freezetime`.
- Use only `participation_status == "active"` rows from `rosters.csv` for compositions.
- Round number is `segments[].sequenceNumber` where `type == "round"`.
- The second half does not always start at round 13. GRID can skip the number of a round that was replayed (7 maps in 2025). Find the
  half by the first switch of sides (`kills.pistols`).
- Seconds into the live round = event `occurredAt` minus that round's
  `round-ended-freezetime` `occurredAt`. Negative means cast during the buy phase. Keep
  these: they are often setup utility.
- `team-won-round`: the winner is `actor.id`; the reason is `actor.state.round.winType`.
- Kills are `player-killed-player`: killer is `actor`, victim is `target`, both with `state.game.position`. The weapon is the key in
  `actor.stateDelta.round.weaponKills`, empty for about 1 in 22 kills. GRID also counts a death for some self kills; we do not.
- Nothing says which way a player looks, except at a cast (the supplement's `view`). The cones on Operator are the line from the holder to the player they killed: a median of 2 degrees from the real aim
  in the 91 Operator kills with a cast within 0.25 s. Never draw a cone without a kill behind it.
- When GRID does not know the planter it sends `team-completed-plantBomb`, with no position.
- `player-pickedUp-item` and `player-dropped-item` only ever cover the spike (all 76 usable GC NA 2026
  matches). No event says a gun changed hands. Signs that it did: a living Operator holder's
  `loadoutValue` falls by 1,500 or more in one step (right at all 640 plants checked); a hit with
  another primary weapon (`damageDealtSources`); a full snapshot at a plant or round end without it.
- Precise cast position and aim: `val-ability-supplements/{seriesId}.jsonl.zst`, joined on
  `grid_event_id` == GRID event `id`. Use `interpolated` only when `quality == "ok"`, and
  `frame_before` instead when the two frames are more than 15 m/s apart (mostly Chamber's Rendezvous,
  which fires mid-teleport). Treat Rendezvous as movement, not as something he placed.
- Supplement rows with `in_grid: false` are the game resetting abilities between rounds, with players at their
  own spawn. They are not missing setup casts. Leave them out.
- The feed does not name places or bomb sites. Names come from `library/places.toml`, matched to zones in `analysis/places.py`.
- Game bounds for drawing: `games[].map.bounds.min/max`.
- A coach's imported matches (`pipeline/imports.py`, `import.js`) go in a copy of one league, `derived/imports/`, with `.mine` at the end of its ID. Never write them into the league's own database.
  Import is a button beside League, not a tab. Teams, scores and maps come from the feed itself (`facts`); `scripts/check_import.py` compares that with the organizers' sheets.
- `!` events undo earlier ones; `series-!started-game` removes an abandoned map.
- Skip games whose `session_valid` is false in `meta/games.csv`.
- VCT Americas 2025 positions are sampled at 1 Hz, so they are less precise.
- `seen` holds the squares each living player was in, by part of the round, up to and including the event that won it. `rounds.ended` is when that was.
- Every `/api/` address needs a session (`signin.py`). Sign-in is on `/session`, `/sign-in`, `/sign-up`, `/demo` and `/sign-out`, which must never answer with match data.
- What a coach types (`private.py`: the account's in `derived/private.json`, a demo's in memory) never goes in `Answers.kept`, an address, a log, an error or an AI message. Changes are a POST with a body. Never call it secure: it is not encrypted.
- A coach's mark (`analysis/marks.py`) is laid on last. It may change what leads and the game plan, never a count, a verdict or a habit's number. It keeps a point in its zone, not the zone's number. Opponents only, not Us.
- Roster (`analysis/roster.py`, a button beside Import, not a tab): only the coach rates a player. Never fill in, average or predict a rating, write one as "4/5" (that is a count here), call a five the best, or show a win chance for one.
  Do not link a player in it to one in the data until the owner says the organizers agree (data license, section 3(e)). Made-up players always say "example".
- Combos (`analysis/combos.py`) is the third list beside the map on Utility. Say "cast within 3 s of each other", never that it was planned or works. List a pair only by the rules for a habit.
- Agents (`analysis/agents.py`) is about every team in the league, ours too: no opponent and no player's name. Plans are in order of use, never of wins, because past wins did not last. Draw places, never a route.
  In the address its agent is `hero`, which stays when the map, side or league changes (`agent` is a filter on Utility and Operator). `side` is the agent's own, so "Try in What If?" turns it around.
- What If shows a board's own rate only where `board-test.json` (made by `build`) says it beat the normal rate. Everywhere else the count in similar rounds is the large number. The normal rate is the white mark on the bar under it, written out with its count when you point at the line (the owner's choice, Dec 29, 2026). Blue bars are counts, amber ones tested rates, and the key says which. Do not loosen that rule or tune on the newest matches.
- The slider on What If (`suggest.order`) is the coach's taste, by share of first fights. Its middle must give exactly the picks there were without it. Never say a setup is safer or wins more. `risk_test.py` was scored once on the newest matches
  (Jan 1, 2027): do not tune the slider on them. Plan B keeps Plan A's agents, comes from our counts only, and is counted in rounds where nothing placed for the opponent happened. Moving the slider never asks the AI.
- Buy levels in NA 2026 are the one exception: its newest matches had been seen, so `BUYS_BY_VOTE` holds what the seven other leagues decided. `scripts/check_buys.py` works it out again.
- IDs are strings. Join on IDs, never on names.

## Slow commands
Make slow commands finish sooner. Still run every test and check you normally would, just as often,
including the slow ones. Split slow commands, such as test suites, into parts that don't depend on
each other and run them at the same time in one tool call. When you write a script to check or
measure something, make it finish in about a minute, unless you need a longer run to get a reliable
answer. Don't save time in a way that could overload the computer, damage the user's project, or
make the results less reliable. Before deleting something you didn't create, look at what it
contains, and ask first if it holds anything the user didn't mention. Still ask for authorization
when you normally would, and keep working if the user asked you to.

## Stack
Python (stream, DuckDB in `derived/`) and pytest. The app is `src/c9hack/server.py` (standard library only, reachable
from this computer only), shown in its own Chrome or Edge window by `window.py`, and plain JavaScript modules with SVG maps in `src/c9hack/static/`. There is no build step.
Check screens in Safari as well as Chrome: it ignores CSS filters inside an SVG (use the ones in `index.html`) and will not shrink a grid column of `1fr` below its picture.
Python code goes in the `src/c9hack/` package (`pipeline/`, `analysis/`), tests in `tests/`. Files a person
may edit are in `src/c9hack/library/` (counters, zone names and the example roster). Add packages with `uv add`, dev tools with `uv add --dev`.
Prefer few dependencies and small functions. Add tests for all counting logic.
