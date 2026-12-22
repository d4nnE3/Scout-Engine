# How we built Match Prep with PyCharm and Claude

**In short:** AI wrote the code. The hard part was knowing when it was wrong. So we built a loop whose job was to
prove us wrong, and it did, in every phase.

## The loop
1. **Write the checks first,** before any design exists.
2. **Three small designs** from three agents that cannot see each other's work.
3. **Two blind judges** compare every pair, the second in reverse order, so order and favorites cannot decide it.
4. **Build the winner,** with tests.
5. **A fresh critic** that did not write the code, cannot edit it, and has to prove each fault. Two rounds at most.

One rule mattered most: **facts are never decided by votes.** Judges only choose between designs. Numbers are checked by
separate code that reads the raw match files again.

## What each tool did
- **PyCharm:** the project's IDE. Claude Code was connected to it through PyCharm's MCP server ([`.mcp.json`](.mcp.json)).
  In Phase 4 its built-in browser showed the running app. In Phase 6 its inspections checked the app's source files, and we
  added run configurations to share ([`.run/`](.run)). Its browser gave us tiled or tiny pictures, so for the final screen
  checks we drove Chrome with a script instead.
- **Claude Code (Opus 5.6):** led the work, wrote the code and tests, and ran the judges and critics. Smaller designs were
  made by Sonnet.

## Six times the loop earned its place
1. **Our numbers were right and our advice was backwards.** When an opponent attacked, the app still told the coach how to
   attack them, in 330 of 507 suggestions. Every test passed. A critic reading it as a coach caught it.
2. **A "habit" that was not one.** "Smoke before the round starts" looked strong. Two critics separately showed
   it only meant "they picked Viper": 208/209 rounds with Viper, 4/76 without. We removed that whole kind of habit,
   and our own checker had missed it.
3. **Following a gun that had been swapped away.** We said the data could not show a gun changing hands. A critic proved it
   could, from a drop in loadout value. We had been following about 100 of 1,366 Operator holders too long.
4. **A sheet that said the wrong thing.** The print page said "no habit held up" when none could be checked yet.
5. **Our own video script was wrong about our own app.** We wrote that FlyQuest Red's smoke had "vanished completely".
   A critic opened the app, which said it had moved: from Zone 11 in 0/12 newer rounds, Zone 6 in 6/12 and Zone 9 in 4/12.
   The app was more careful than we were, and the true version is a better story.
6. **We tested the critic too.** We planted five faults in copies of the code and gave it two clean copies. It found five
   of five and raised no false alarms.

![Habit 5 in the app: the smoke's old zone, and the two zones it moved to](docs/images/moved.png)

**What we would tell another team:** correct numbers can still sit inside false sentences. Ask a fresh reader to judge the
words, not just the math.

## The log
Written as we went, failures included.

| Date | Tool | What we asked | What came back | What we changed or rejected | Commit / screenshot |
|---|---|---|---|---|---|
| 2026-12-21 | Claude Code (outside JetBrains) | Starter docs and data guardrail | This kit; no app code | | `9106fcd` |
| 2026-12-21 | Claude Code (Opus 5.6) | Phase 1: check the data sheets, read one match, draw one map, using our build-and-critique loop (blind comparison idea from [gpt-prompt-engineer](https://github.com/mshumer/gpt-prompt-engineer) by Matt Shumer, MIT) | All 23 sheet findings matched. Every cast in one match agreed with a separate raw read. Two blind judges compared three map designs: rounds per square won 9 comparisons, one map per ability 5, dots 0, with 4 ties | We tested the critic first: it caught 5 of 5 planted faults, with no false alarms on 2 clean copies. On the real build it found three faults: stray positions shrank the FlyQuest Red map, voided rounds inflated totals, and our fix for the first cut off part of Summit. All three are fixed, with tests. One of our own checks was also wrong and was corrected | `5398211` |
| 2026-12-22 | Claude Code (Opus 5.6) | Phase 2: read every Game Changers NA 2026 match into one database, with the same loop. No design contest this time: the plan had already settled the storage | 76 of 82 matches used (GRID marked 6 invalid), and scores equal the sheet on all 176 maps. A separate raw read agrees with every stored round, team, player, cast and weapon position | A fresh critic proved us wrong: we said a gun changing hands could only be seen in snapshots, but a player's loadout value drops when it goes. We had followed about 100 of 1,366 Operator holders after they swapped it away. It also showed that our checker passed a corrupted database. While fixing the tracking we counted every death as a swap; the rebuilt checker caught that. A second critic found 22 bomb plants we had missed, 903 Chamber teleports placed where he never stood, and cancelled rounds the report did not mention. All are fixed, with tests | `77a38ea` |
| 2026-12-22 | PyCharm, with Claude Code (Opus 5.6) | Phase 3: find each team's habits and test them on its newest matches. Limits were fixed before we saw any result | Three zone designs, judged blind on 12 pairs: "respect the walls" won 5, lost 0 and tied 7. 358/690 tested habits held up (52%), against 789/3284 (24%) for the same check on other teams. For Cloud9 against FlyQuest Red on Haven, 4 of 5 defense habits held up and 2 of 5 on attack | We planted a leak of later matches in a copy; a fresh critic found the exact line. Two critics separately proved that our "any smoke before the round" habits mostly said "they play Viper" (208/209 rounds with Viper, 4/76 without), so we removed that kind of habit. Our checker had missed it because it recounted only the example. It now works out every habit in the league again from the raw feeds, and agrees on all 1,307. A last critic found a wrong date label, a missing "player has left" warning, and two ways later matches could leak in without a test noticing. All are fixed, with tests | `f4c2772` |
| 2026-12-22 | PyCharm, with Claude Code (Opus 5.6) | Phase 4: the app itself. Map outlines drawn from where players stood, the list of habits, one habit in detail, and every round behind each count | Three layouts, judged blind twice in opposite orders. Both judges ranked them the same: "team briefing" won 8, lost 0 and tied 8. All 290 team, map and side choices open without an error, and every count on screen adds up from its own rounds | The numbers were right but the words around them were not. A fresh critic showed that when an opponent attacks, our advice still told the coach how to attack them (330 of 507 suggestions). It also found that "plan for first" could name an agent the player had not used on that map. A second critic found that we told coaches to clear a wall that cannot be destroyed, and gave a false reason on maps with no earlier match. An AI reader new to the app explained one habit correctly from two pictures, but could not tell why one count was out of 64 and another out of 76, so each count now says what it counts. All are fixed, with tests. The suggestions are our own writing and still need a VALORANT expert to read them | `13430a3` |
| 2026-12-22 | PyCharm, with Claude Code (Opus 5.6) | Phase 5: the Utility, Operator, Us and Print sheet views, filters, and one command that prepares everything and opens the app | Three layouts for the Operator view, judged blind twice in opposite orders. "Three maps side by side" came first both times: 4 wins, 1 loss, 7 ties. A separate recount agrees on 870 views, and a critic's own recount of 1,680 filtered views found none wrong | The judges found that even the winner had a backwards color legend and marks that disagreed with the counts beside them. Each round is now one real sighting, so they agree. Our own screen check found that the page could hang on "Loading matches…": the server dropped connections when the page asked for many files at once. Then two critics found no wrong counts but eight misleading statements we had to fix, such as a print sheet saying "no habit held up" when none could be checked, and "every match we have" beside filtered rounds. All are fixed; the last fixes were checked by us, not by a third critic | `4b6a877` |
| 2026-12-22 | PyCharm, with Claude Code (Opus 5.6) | Phase 6: README, methodology summary, submission text, video script, and a test from a clean copy | From a clean copy, one command had the app ready in 29 seconds and all 247 tests passed. PyCharm's inspections of the app's source found one unused import and one variable that was hard to follow; the rest were type hints and SQL notices we left alone. No design contest: the plan had already set the video outline | A fresh critic checked every number and found them right, but five faults around them: the "vanished" smoke, "in the same zone" where we only know "cast from", "every habit is checked" when 572 of 1,307 could not be tested yet, a click path that ended the video on the wrong map, and no row here. All are fixed | `8a2efe3` |
