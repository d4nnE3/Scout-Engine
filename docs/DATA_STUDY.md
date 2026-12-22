# Data study

Written by `uv run c9hack study` from the VALORANT rows of `val/series.csv` and `meta/*.csv`.
Totals only; no rows are copied from the sheets.

**23 of 23 findings match** Part 1 of the build prompt.

## All VALORANT sheets

| Finding | Expected | Found | |
|---|---|---|---|
| Matches | 857 | 857 | match |
| Matches with no ability supplement | 2855902 | 2855902 | match |
| Maps | 2081 | 2081 | match |
| Maps marked invalid | 98 | 98 | match |
| Maps with no winner | 3 | 3 | match |
| Active players per team per map | always 5 | always 5 | match |
| Substitute (inactive) rows | 68 | 68 | match |
| Names shared by two teams | Shopify Rebellion Gold | Shopify Rebellion Gold | match |
| Players | 820 | 820 | match |
| Agents | 29 | 29 | match |
| Tournament stages | 63 | 63 | match |
| Last VCT Americas match | 2025-08 | 2025-08 | match |

## Game Changers NA 2026, valid maps

| Finding | Expected | Found | |
|---|---|---|---|
| Maps | 176 | 176 | match |
| Matches | 76 | 76 | match |
| Teams | 25 | 25 | match |
| Team-and-map pairs | 145 | 145 | match |
| Median maps of data per pair | 2 | 2 | match |
| Pairs with 3 or more maps | 50 | 50 | match |
| Pairs with 5 or more maps | 17 | 17 | match |
| Most common five agents, median share (pairs with 3+ maps) | 67% | 67% | match |
| Teams that used more than five players | 12 | 12 | match |
| FlyQuest Red maps on Haven | 7 | 7 | match |
| Cloud9 GC maps on Lotus | 7 | 7 | match |

## What this means for the tell engine

- `side` in `games.csv` and `rosters.csv` is where a team finished. Side comes from the feed, per round.
- The median team-and-map pair has only 2 maps, so team and player tells must carry thin maps.
- Compositions use `active` players only. Maps marked invalid are dropped before any count.

## Found while reading the feeds

- **Rolled-back events.** An undo such as `player-!used-ability` has the same `correlationId` as the event
  it cancels. 7 of the 82 Game Changers NA 2026 matches (valid or not) contain some.
- **Rounds nobody won.** Some older matches hold rounds that went live and were voided. They are named and
  left out, so scores match `games.csv`.
- **Stray positions.** Some feeds place a few players 3.6 or more map widths outside the bounds. These are
  ignored when drawing. The bounds are not exact either: real play on Summit goes 0.2 widths past them.
- **Poor position data.** When a cast has no movement sample within half a second, GRID's own position is used.
- **Long setup times.** Setup casts are timed back from the round going live, so timeouts stretch them.
