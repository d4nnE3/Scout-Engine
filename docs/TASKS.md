# Tasks to paste into Junie or JetBrains Air

Do one at a time, review the diff, commit, and add a line to `AI_SHOWCASE.md`.

## 1. One match on a map (by Dec 23)
> Read AGENTS.md. Write `src/c9hack/pipeline/read_match.py`, which streams one series and returns a
> table of ability casts: series, game, map, round number, seconds from freeze-time end,
> team id, side, player id, agent, ability, x, y, aim, quality. Take side and agent from the
> `round-ended-freezetime` full state and position from the supplement. Then plot defender
> casts for one map inside `map.bounds` to `derived/casts.png`. Test the round-number and
> time logic with small made-up events, not real data. Use series 2972936.

**Check:** compare 5 casts with the raw feed. The points should form recognisable corridors.

## 2. All matches (by Dec 28)
> Extend the pipeline to every 2026 Game Changers NA series. Store casts, rounds and
> round-start weapons in `derived/tells.duckdb`. Make reruns skip finished series. Handle
> rolled-back games, invalid sessions and series with two sessions. Print a report of
> series loaded, skipped and why.

**Check:** maps per team and final scores match `meta/games.csv`.

## 3. Find tells (by Jan 2)
> Implement docs/METHODOLOGY.md in `src/c9hack/analysis/`. Start with placeable utility. Group cast
> positions into zones per map. Output ranked tells with frequency, baseline, hold rate and
> the list of supporting rounds. Test the interval, eligible-round and date-split logic.

**Check:** verify 3 tells by hand. If few hold up, say so in the app. That is a useful finding.

## 4. Original map outlines (by Jan 3)
> Build simple walkable-area outlines for each map from player positions in the feeds, as
> our own SVG shapes. Do not trace or import game art.

## 5. Match prep and tell detail screens (by Jan 6)
> Build the two main screens in `web/`: choose opponent, map and side, then see ranked
> tells beside the map; click one for timing, evidence, hold rate and counter. Counters are
> short rules written by us, chosen by tell type, and labelled "suggestion".

**Check:** someone who has not seen it can find and explain one tell in under a minute.

## 6. Operator profile, self-scout, login, polish (by Jan 8, then freeze)
> Add the Operator profile (possession rate, holder, position by 20-second window). Reuse
> the match prep screen for Cloud9 as self-scout. Put the hosted demo behind a login and
> confirm that no endpoint returns raw events.

## 7. Submit (Jan 9-11; deadline Jan 12, 2:00pm EST)
- [ ] Video under 3 minutes, public on YouTube, no unlicensed music
- [ ] Repo public, license visible in the About section, install steps tested on a clean clone
- [ ] Demo login in the testing instructions; keep it running until judging ends Feb 3
- [ ] Description, methodology and what each JetBrains tool did
- [ ] Bonus link to `AI_SHOWCASE.md`
