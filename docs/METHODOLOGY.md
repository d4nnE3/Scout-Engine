# Methodology

**Problem.** Coaches scrub through footage by hand to find where opponents place utility
and hold with the Operator. Then they have to guess whether it will happen again.

**In short.**
1. Read every Game Changers North America 2026 match: 76 of 82 were usable, with 176 maps and 25 teams.
2. In a team's older matches, find what they do clearly more often than other teams in the same situation.
3. Check each habit against the team's newest matches, and say whether it held up.
4. Show it on a map with its counts, every round behind it, and a counter with a safe and a risky plan.

Across the league 358/690 tested habits held up (52%), against 789/3284 (24%) for the same check on teams the habit was
not about. The rest of this page is the detail.

**What counts as a tell.** There are three kinds, always on one side and in one time window:
- Map: an ability cast from one zone, or an Operator holder seen in one zone.
- Player: one player using an ability, or holding an Operator or Odin at round start, on any map.
- Team: holding an Operator or Odin at round start, compared at similar team loadouts, on any map.

Player and team tells pool maps, because a team typically has only 2 maps of data on any one map.

**Where.** Zones are drawn from where all players stood, and cut where the floor narrows. They are the
same for every team. Labels use the place names shown in the game. Every spot belongs to the nearest named place, by walking.
A habit is named for the place most of its own earlier casts came from. A zone, in the Utility and Operator views, is named for the place
most utility in it was cast from, by any team. Either gets two names when a second place has at least 60% as many casts. When one place
covers several zones, words such as "map top" say which one, as seen on our map. The points come from a community site
(valorant-api.com), not from GRID. All are within 9 m of our floor except Summit's
attacker spawn, where we use the real start. Names were added after all counting was done
and change no number. Edges between places are our estimate. Zones use matches from all
dates. Redrawing the example's zones without the later match changed no habit or verdict, and moved
earlier counts by 2 rounds at most.

**When.** Before the round starts, 0 to 20 seconds, 20 to 40 seconds, or later.

**Frequency.** Rounds where it happened / rounds where it *could* have happened (that agent
was played; for Operator positions, someone had an Operator and was seen in that time window). A round
counts once. Ultimates, movement and healing abilities are left out.

**Ranking.** Low end of a 95% Wilson interval, so 5/5 does not outrank 40/45, minus the rate for
all other teams in the same situation, so ordinary play does not look like a habit. At least 5
occurrences. The comparison needs 20 rounds from at least 2 other teams. If the low end is not above the
other teams' rate, it is not a tell. A list shows each ability once.

**Held up.** Tells are found in earlier matches only. The newest match checks them, plus the one before it
until there are 10 rounds on that side. Other teams' rates also stop where the newest matches begin.
- Held up: later rate is above the other teams' rate and at least 70% of the earlier rate.
- Faded: anything lower.
- Not tested yet: fewer than 10 eligible later rounds.
- Thin evidence: fewer than 10 eligible earlier rounds.

**What a coach sees.** The top five, each ability once. A player habit is left out if that player has not
used that agent on this map in earlier matches. When a team has no earlier matches on the map (132 of 290 lists)
we cannot tell, so all are kept and the list says so. Notes under a tell warn when:
- it was seen in one match only, or held up on only 1 or 2 newer rounds
- nobody who did it earlier played in the team's newest match
- other teams do it in at least 70% of rounds, or this team does it in 15% or fewer

The notes never change what is found, its order or its verdict.

**Plan for first.** Of the listed habits that held up, the app leads with the one that was most reliable when checked:
the highest low end of the Wilson interval on the newer rounds. It passes over a habit that
- happened in under a third of the newer rounds, or in only 1 or 2 of them;
- other teams do in at least 70% of rounds;
- belongs to players who were not in the team's newest match;
- is on an agent that player did not use on this map in the matches kept for checking.

The last two are facts a coach would know, so the list shows them too. They do not change what is found, its verdict or
the league numbers.

**Where a faded habit went.** If the same ability came from another zone in at least 3 newer rounds, in the same
part of the round, we name up to two such zones with their counts,
beside the old zone's own count. For map habits we also count how many newer
rounds were within 2 m of an earlier exact spot, because a zone can hold up while the spot inside it changes.

**Counters** are written by us in `src/c9hack/library/counters.toml`, not found in the data. They depend on the
side: when the team attacks, the reader is defending. Each has two plans. Safe waits, baits or goes elsewhere, and Risky takes the
space and the first fight. Which is which is our opinion, not a count. Beside each one we
show how often the team did this and still lost the round. That does not show why they lost.

**The map** is Riot's minimap, placed with the game's own scale numbers. As a check, 95% to 99% of the squares where players
stood fall on each picture's floor. For drawing only, each zone
is stretched to fill the floor around it. Counting uses the zones as first made. "Attackers start" and "Defenders start" are the middle of every team's
stored start position.

**Set before, changed after.** The limits above were fixed before we saw any result, and have not moved.
Two rules came later, and neither was chosen for its effect on the score:
- We dropped team habits such as "any smoke before the round". They mostly said which agent was picked: FlyQuest Red
  did it in 208/209 defense rounds with Viper and 4/76 without. With them in, the result was 436/823 (53%)
  against 1562/5002 (31%). That version was replaced before it was committed, so the code here cannot rerun it.
- We left out player habits on agents that player does not use on the map.

**Does it work?** Every team, map and side in Game Changers NA 2026 (`uv run c9hack league`):

| Kind of tell | Held up, of those tested | Same check on teams it was not about |
|---|---|---|
| Map | 237/489 (48%) | 336/1815 (19%) |
| Player | 115/186 (62%) | 420/1333 (32%) |
| Team | 6/15 (40%) | 33/136 (24%) |
| **All** | **358/690 (52%)** | **789/3284 (24%)** |
| The lists a coach sees | 320/551 (58%) | 878/3468 (25%) |

About half of all tells show up again, so treat one as a lead to check, not a promise. The last column is what
luck and shared trends would give: a tell is about twice as likely to hold for its own team.
- Of 1,307 tells found, 572 could not be tested yet and 45 had thin evidence.
- 53 of the 358 held up on only 1 or 2 newer rounds, which could be chance.
- Many tells overlap (one player's Turret can be a map tell and a player tell), and the lists count a player
  tell again for each map. So these are not independent trials.

**Would it have warned Cloud9?** Partly. We used FlyQuest Red's six Haven matches before Jul 20, 2026, then checked
the habits in the match against Cloud9.
- Defense: 4 of the 5 listed habits held up, such as Killjoy's Alarmbot from B Site before the round (42/76 rounds,
  then 8/12).
- Attack: 2 of 5 held up, one of them on only 2/10 rounds.
- The strongest habit on defense faded: Viper's Poison cloud from C Link went from 47/64 to 0/12. The same player
  still cast it before the round, but from C Site (6/12) and C Window (4/12).

**The Utility and Operator views** count every match, including the newest, because they describe and do not test.
- Filters choose rounds. A player or agent filter keeps rounds with that player or agent. "Usual five agents" is the
  five the team picked most often on that map, on either side. Other teams' counts follow the patch filter only.
- In Utility, an ability is counted out of rounds with its agent. A zone is counted out of all rounds shown.
- **Combos** in Utility are two abilities from two agents of the team, cast at most 3 seconds apart, both after the round starts. A round counts once, out of rounds with both agents.
  A pair is listed by the rules for a habit: at least 5 rounds, and the low end of the 95% interval above the other teams' rate, which needs 20 rounds from at least 2 teams.
  In Game Changers NA 2026, 518 of the 1,661 pairs that could be compared pass, on 161 of 290 team, map and side choices. 95 of them come from one match only, and say so.
  With that many pairs compared, some will stand out by chance, and they are not checked in later matches as habits are. Close in time does not mean planned. `scripts/check_views.py` recounts every pair.
- In the Operator view, a player or agent filter means the holder, and rounds are still all rounds played. Team loadout
  is the value of what the five carry when the round starts, not money. A round with two Operators counts once.
- In each part of the round, a round is placed at one real sighting: the one nearest the middle of the holder's sightings
  then. Rounds with the weapon but no sighting, and rounds where it was already gone, are left out, so each count on the map is out of the rounds we saw.

**Agents** shows how every team in the league plays one agent on one map and side, ours too. It describes, so it counts every match.
- A page needs 20 rounds from 2 teams. A plan is a place the agent stood as the round went live, in at least 5 rounds by 2 teams. The page shows the three used most. A start in no zone stays in the total and is never a plan.
- A step is an ability cast in one part of the round: in at least 5 of the plan's rounds, by 2 teams, and in a fifth of the plan's rounds that got that far. At most two for each part.
- Where a step was cast from, and where the agent was seen later, are named only if they pass the same three limits. Later places are out of rounds in which the agent was still alive.
- In Game Changers NA 2026 that is 223 pages with 590 plans. 83 plans have no step, and 5 pages have no plan. `scripts/check_views.py` recounts them all with plain loops.
- **What lasts:** on January 1, 2027 we picked plans from the oldest 60% of matches and counted them in the next 20%, each league on its own. The newest 20% were not read. The table adds up the eight leagues, for this test only.
  It was a one-time script that is not in the repository.

  | | In the matches it was picked from | In the next matches |
  |---|---|---|
  | The three commonest starts, each | 24% of the agent's rounds (67,577/285,049) | 23% (25,900/113,620) |
  | Ability steps | 49% (83,830/171,272) | 48% (35,836/75,397) |
  | Later places | 35% (21,806/62,848) | 29% (8,353/28,653) |
  | The start that had won most | won 57.1% (13,514/23,682) | won 50.9% (4,364/8,574), normal 50.1% |
  | The start that had won least | won 40.6% (4,141/10,197) | won 48.4% (2,193/4,535), normal 49.9% |

- What teams do with an agent lasts. What won mostly does not. So plans are in order of use, and rounds won are only a count beside them.

**The Dashboard** shows one number from each other page, for the chosen opponent, map and side. The Agents tile is about every team in the league. Each comes from that page's own count, so the two always agree.

**Plants, on Prep,** are this team's rounds on attack on that map, in every match we could use. A plant counts for the nearest of the map's sites, and only if it came
before the round was won. Each site is counted out of plants whose place we know. When GRID gave no position, the page says how many.

**The Opponents pages** count every match we could use. A team's own page names the events and dates it covers.
- A match is won by the team that won more of its maps. With level maps it counts as neither won nor lost.
- The two Cloud9 teams are never added together. A team that changed its name stays one team, and its old name is shown.
- Matches GRID marked invalid are listed under "Not counted", never in a total.

**The economy chart** in the Operator view shows one match. A team's loadout is divided by five, because the feed gives a team
total and every round we use has five players a side. It is the value of what they carry when the round goes live, not money.
Buy levels are our own cut-offs per player: full 3,900, half 2,600, eco 1,500, and below that a save. The first round of
each half is a pistol round. That is usually 1 and 13, but on 7 maps from 2025 GRID skipped the number of a replayed round, so the
second half starts later. We find it by the first switch of sides. Rounds marked with the weapon are the same rounds the table counts.

**Kills, deaths and the heat map** count GRID's kill events, without the ones it took back.
- A kill is drawn where the killer stood, and a death where the victim stood, both from the kill event itself.
- Kills after a round was won count, as on the game's own scoreboard. Self kills and team kills never do. A match page says how
  many were left out. GRID adds a death to its own totals for a few of them, so its deaths can be 1 or 2 higher than ours.
- The first kill is the earliest kill of an opponent in the round. A self or team kill before it does not take its place.
- K/D is kills divided by deaths. With no deaths it says so, because there is no ratio.
- GRID names no weapon for some kills. We say "not named" and do not guess.
- Shading counts what happened within 4.5 m. Full strength needs at least 5, so two or three kills never look like a hot spot.
- Only Prep has this map. It uses every match on that map and side.

**The utility heat map** counts, for each spot, the rounds with a cast within 4.5 m. Several casts in one round count once.

**The coaching report** is written from a numbered list of evidence: each habit in older matches, in the newest ones and for other
teams, then rounds won, first kills, Operators at round start, and where the team most often loses its first player.
- Every sentence points to evidence by its ID and may not hold a number. The app puts the counts in afterwards, so a number on the
  page can only be one we counted.
- We say a team may be above or below others only when the others' rate is outside the 95% Wilson interval of the team's own rate, with
  at least 10 rounds each. Rounds in one match are alike, so this is a reason to look, not proof.
- We advise an early fight at a place only when it has at least 5, and a quarter, of the team's first deaths, and the team is not
  already better than most at opening fights.
- "Plan for" uses Prep's own rule: the habit held up, happened in at least a third of the newest rounds, and we have no reason to doubt it. If the player has since changed agent or stopped
  playing, if most teams do it too, or if it rests on one or two newer rounds, the report gives that reason and says to look for it first.
- When a faded habit now comes from another place, the report says where, with the count. It does not call the habit gone.
- We say to expect an Operator only if the team also held one more than others did in its newest matches, when those have 10 rounds. If not, the report gives that count and
  says to look for it first.
- "Usual plan here" is only said of a habit counted on this map, when the newest rounds are clearly above other teams. An Operator habit
  counted on every map is only something to watch for if the team holds one less than most on this map and side.
- Tests hold these sentences to the same rules: no evidence that is not there, no number of its own in digits or in words ("twice", "every round"), and no claim the data
  cannot show ("landed", "bought", "caused").
- The AI version, written by Gemini when the coach presses the button, gets the same evidence list and must pass the same check. If it fails, it gets one more try, then the page shows ours and says why. Digits, sources and IDs are
  checked fully. Words are checked against a list, so an unusual phrase could slip through, and no check can judge whether the AI's reading is wise. That is why it is labelled as AI's.

**The What If board** finds past rounds that look like a situation the coach sets up, and says what happened in them.
- A piece is a condition on a round: an agent seen in a zone, an ability cast from a zone, an Operator at round start, or a buy level.
  "Seen" means the zone a player stood in when the round went live, or, later on, every zone they were in at any event while alive. A player
  must be alive to be seen, so later parts of the round lean toward whoever is still up.
- A round can match a part only if it was still being played when that part began.
- We want 20 rounds. We try this opponent, then the whole league. With too few, we drop one condition at a time and try both again, in this order: where an agent was
  seen, buy level, Operator, where an ability was cast from, that it was cast, that the agent was played. Within a kind, the piece placed last goes
  first. The page crosses out what was too rare, in the list of placed pieces.
- Each result shows its count, and a white mark for the normal rate. Point at it for the exact normal rate and, for a tested rate, its 95% range. The normal rate is every team's rounds on that map and side that got that far. A site is counted out of
  plants, and a next cast out of rounds with that agent. With fewer than 10 rounds there is no rate, only the count.
- A plant counts for the nearest of the map's sites, and only if it came before the round was won. Plants are counted over the whole round, so after 40 s the
  spike is often down already. The page says so.
- Small samples are pulled toward the normal rate: (count + m x normal) / (rounds + m). Older matches chose m for each result.
- "Our side" is whoever played this opponent in those rounds, mostly not Cloud9.

**Suggested setups** are spots we counted, never spots the AI made up.
- For each agent our side played, we list the zones it was seen in and its ability casts, in the closest rounds, with how many of those rounds that side won. A spot needs at least 10 rounds,
  and it is left out if that side won there less often than in all its rounds on this map that got that far.
- The closest rounds: every round on that map and side gets a point for this opponent, and one for each different thing a placed piece asks for (the agent is played, the ability is cast, it is in
  that place, the buy level, the Operator). We take the rounds with the most points, and add the next most alike until the usual five all have a counted spot. So every piece counts, even when no round has them all.
- The AI picks from that list by ID and says what each agent does. It never sees a team or player name, and may not write a number. A program checks the IDs, one place for each agent, five agents at most, and the wording.
- Without the AI, we take the five agents played together most, each where that side did best, by the low end of the 95% Wilson interval.
  Then each agent gets one ability, picked the same way, if it was cast in 10 rounds in which that agent also stood in its spot. When the closest rounds have too few, less similar ones are used, and the card says so.
- A spot with more wins is not proven to be why they won. We have not tested whether a suggested setup wins more.

**Safe to Risky** is a slider for the coach's taste. It changes which counted spots are taken first, and nothing else.
- Risk means the first fight: of the rounds in which an agent was seen in a place, how many had that agent get, or be, the first kill from that part of the round on. Each spot shows that count beside its wins.
- Spots are ordered by the low end of the 95% interval for wins, plus r times the share of first fights. r is -1 at Safe, +1 at Risky and 0 in the middle, which is the order without a slider. A spot must still
  have won at least as often as normal, and the five agents and the order of abilities do not change.
- **Its test,** written down on January 1, 2027 before any score was seen. In each league, the oldest 80% of matches pick a setup for every opponent, map, side and part of the round, on an empty board. Where Safe and
  Risky differ, the newest 20% count how often those agents, seen in those places, were in the first fight from there on. It holds up in a league when Risky has the higher share and the whole 95% range of
  the difference is above zero, drawing whole matches again 1,000 times. Where it does not, the page says so beside the slider.
- **The result:** it held up in six of the eight leagues, and not in Brazil, in Japan, or in NA 2026 with last season added. First fights and rounds won in the newest matches:

  | League (newest matches) | First fight: Safe | Middle | Risky | Risky minus Safe (95% range) | Won: Safe | Won: Risky | Held up |
  |---|---|---|---|---|---|---|---|
  | Game Changers NA 2026 (17) | 17.2% | 18.1% | 19.0% | +0.6 to +3.0 points | 52.3% | 52.8% | Yes |
  | Game Changers NA 2026, with 2025 added (17) | 16.8% | 16.1% | 17.7% | -0.7 to +2.3 points | 50.5% | 52.4% | No |
  | Game Changers BR 2026 (10) | 17.9% | 18.0% | 18.9% | -0.2 to +2.5 points | 53.3% | 52.0% | No |
  | Game Changers EMEA 2026 (12) | 17.0% | 18.0% | 20.0% | +1.9 to +4.4 points | 54.2% | 54.2% | Yes |
  | Game Changers JPN 2026 (3) | 19.2% | 18.2% | 16.6% | -5.0 to +0.5 points | 51.5% | 50.5% | No |
  | Game Changers KR 2026 (3) | 16.4% | 16.7% | 19.4% | +2.0 to +5.0 points | 54.0% | 54.2% | Yes |
  | Game Changers LATAM 2026 (16) | 15.2% | 16.4% | 17.0% | +0.6 to +3.0 points | 54.2% | 53.0% | Yes |
  | Game Changers NA 2025 (24) | 16.1% | 17.9% | 19.2% | +2.1 to +4.1 points | 53.3% | 53.2% | Yes |
  | VCT Americas 2025 (22) | 17.7% | 17.6% | 18.5% | +0.2 to +1.3 points | 52.1% | 52.9% | Yes |

- The effect is small, 1 to 3 points where it held up, when the setups differed by about 7 in the matches they were picked from. Korea and Japan have only 3 newest matches each, too few to lean on either way.
- Neither end won more in any steady way. So the slider says what a place was like before. It does not make a setup safer.
- Two agents rarely share a place, so one agent can land somewhere riskier at Safe because a teammate took the calmer spot. The setup as a whole is what moves: on 5,300 boards from the older matches, Safe had the higher
  share of first fights 9 times.

**Plan B** is where the same agents go when the opponent does something else. Agents are fixed for a whole map, so nobody is swapped.
- Each agent stands somewhere other than in Plan A. One with no other counted place stays, and its card says so.
- It is counted in the other rounds: the opponent played the agents on the board, but nothing the coach placed for them happened. With nothing of theirs on the board, it uses the same rounds as Plan A.
- It follows the same rules as Plan A (10 rounds, won at least as often as normal, the slider) and always comes from our counts, never from the AI.
- It is often partial. In Game Changers NA 2026, for 281 habits put on a board, all five agents could move for 141, at least four for 187, and none for 6. A habit a team nearly always shows leaves few other rounds to count.

**Does the board predict anything?** Mostly not, and the page says so. We fixed the method first. Then the oldest 80% of Game Changers NA 2026 matches
made the estimates and the newest 17 matches scored them, once, against the normal rate. Lower Brier scores are better:

| Result | Part of the round | Board | Normal rate | Difference (95% range) |
|---|---|---|---|---|
| What they cast next | Before it starts | 0.5499 | 0.5633 | -0.0134 (-0.0230 to -0.0041) |
| Who wins | 20 to 40 s | 0.2474 | 0.2480 | -0.0006 (-0.0011 to -0.0002) |

- For everything else (who wins in the other parts, plants, site, next kill, later casts) the board did no better. There the page shows the count in similar
  rounds, with a mark for the normal rate, and says that counts are not a prediction. From a 20 to 40 s board, it was slightly worse at predicting the next casts.
- The second row passes our rule but is too small to matter. With 19 results tested, one that small could also be luck.
- **What the test did not try.** Its boards were small: one ability of theirs, alone or with one of their agents, or one or two of their pieces with one of our agents, all in a
  place. It never tried our abilities, only our pieces, one of their agents alone, more pieces, any kind of Operator, a piece with no place, buy levels mixed with agents or abilities, or an empty
  board. Those get the same treatment: a count, never a rate of the board's own.
- **Buy levels on their own do predict something.** They had a test of their own, with a method fixed before any score was seen: boards with their buy level, ours, or both.
  In four of the seven leagues other than NA 2026, they beat the normal rate for who wins (up to 40 s) and for who gets the first kill:

  | League (newest matches) | Who wins, from the buy: board | Normal rate | Difference (95% range) |
  |---|---|---|---|
  | Game Changers NA 2025 (24) | 0.2321 | 0.2509 | -0.0188 (-0.0233 to -0.0145) |
  | VCT Americas 2025 (22) | 0.2412 | 0.2514 | -0.0102 (-0.0153 to -0.0048) |
  | Game Changers LATAM 2026 (16) | 0.2398 | 0.2508 | -0.0110 (-0.0139 to -0.0081) |
  | Game Changers EMEA 2026 (12) | 0.2429 | 0.2490 | -0.0061 (-0.0120 to -0.0007) |
  | Game Changers Brazil 2026 (10) | 0.2481 | 0.2524 | -0.0043 (-0.0149 to 0.0027), not passed |
  | Game Changers Japan 2026 (3) | 0.2585 | 0.2602 | -0.0017 (-0.0036 to 0.0000), not passed |
  | Game Changers Korea 2026 (3) | 0.2614 | 0.2658 | -0.0044 (-0.0173 to 0.0057), not passed |

- A reviewer had already looked at buy levels on NA 2026's newest matches, so those could not decide. There the page shows a result only if at least 4 of the 7 other
  leagues passed it and none was worse. That is who wins up to 40 s and the first kill, each with exactly 4, the least that counts. Plants, the site, the next kill from 20 s on and who wins after 40 s did
  not get there. NA 2026's own score, seen before and deciding nothing, was 0.2386 against 0.2491 (-0.0141 to -0.0070) for who wins. Each other league shows what passed in that league. Nothing is added across leagues: each one was scored on its own matches.
- This is no surprise: the team with better guns wins more. It helps a coach judge a round. It does not find a habit.
- The strength for next casts was chosen on each strength's own five casts, which is a weakness. The final score is fair: board and normal rate are scored on the same casts.
- Zones are drawn from all matches, the newest 17 included. No result is in them, but they are not blind to where players stood.
- As a check on the test itself, we planted a real effect in made-up rounds and it was found in all four parts. Coin flips were never "found".
- A coach may add 2025 matches. They only ever join the whole league, never this opponent. With them on, the board beats the normal rate for one result: the site,
  after 40 s (0.5362 against 0.5793). It no longer does for next casts. We first wrote that 2025 improved those too. That was wrong: each version had been scored on
  its own five casts, and on the same casts 2025 makes them slightly worse.
- Every other league has its own test, and the page shows what helped there. Japan and Korea were tested on only 3 matches each, so
  luck could explain what helped there. A board beat the normal rate for nothing in Korea.
- Rounds in one match are alike, so the ranges come from redrawing whole matches.
- These rounds looked alike. That never shows that a setup won or lost them.

**Leagues and seasons** each have their own database, zones and "other teams". Nothing is added across them, unless a coach adds 2025 on the What If board: a Brazilian team
is compared with Brazilian teams only. Everything starts on Game Changers NA 2026, and its numbers are the same with or
without the others. VCT Americas 2025 positions were recorded once a second, so its places are less precise.

**Cones on Operator.** The feed does not say where a player looks. At a kill we know where both players stood, so each cone is the line from the holder to
the player they killed, with that weapon, while they still had it from round start. To test the idea we took kills with an ability cast by the same player within a quarter of a second,
where the organizers' extra file has the real aim: for 91 Operator kills the line was a median of 2 degrees off, and within 20 degrees in 88. About half of rounds that start with an Operator have such a kill.
The others have no cone, so the cones show where they got kills, not every angle they held.

**Limits.** Cast positions, not landing spots. Operator positions come from event samples, not a
continuous track. The feed does not say when a gun changes hands, so we follow a round-start holder
until they die, the round is won, or the first sign the gun is gone: their loadout value falls by 1,500
or more (Operator only), they hit someone with another primary weapon, or a full snapshot shows it
missing. An Odin costs too little more than a rifle for the first sign, so an Odin swap can be missed. We do not start again if
they get the gun back later in the round. Rounds in one match are not fully independent, so we also show the number of
matches. Rosters, patches and agent picks change. Some rounds end
before 40 seconds but still count as chances for a later habit. A tell shows what a team did, not why.

## The coach's call
A coach can plan for an opponent's habit, skip it, or add a note. That changes what leads on Prep and the Dashboard, and the Report's game plan. It never changes a count, a verdict or a habit's number.
- A habit the coach plans for leads even when it faded or is not tested yet. Its card and the game plan still show that, with any doubt we have about it.
- The report's evidence and insights keep the skipped habits. If a planned habit's counts were not in the evidence, they are added there.
- Zones are drawn and numbered again when matches are added. So a mark keeps a point inside its zone, and the habit is found from that point. If the new zones are cut differently, a mark can stop showing. It is kept, and shows again if the habit returns.
- An AI report is asked for before the marks are looked at, so what is sent is the same with them and without. Our own code then reorders the game plan.
- `scripts/check_report.py` plans for and skips each habit in turn, for every opponent, map and side.

## Roster
The coach rates what each player can play, from 1 to 5. The app never fills in, averages or predicts a rating, and links no player here to one in the match data.
- **Line-ups:** the five agents each team used on a map, counted once for each team and game, every team in the league. On Haven in Game Changers NA 2026 that is 24 line-ups in 72 team maps.
- **What a five can fill:** a line-up needs a different player for each agent, each rated 3 or more on it. Of the ways to do that, the page shows the one with the highest lowest rating, then the highest total.
- Each five shows the most played line-up it can fill, and how many of the line-ups it can fill. When it cannot fill the most played one, the page names the fewest agents that explain it.
- Fives are in order of the lowest rating in that line-up, then the total. That is an order, not a verdict: both Cloud9 teams have exactly five players in our data, so no count can compare them with a sixth.
- **Our five:** Suggest setup then offers only agents the chosen five can play together, one each. Places, counts and rules stay the same. An AI setup is offered places only for the agents our own counts picked, so nothing about the players is sent.
- `scripts/check_roster.py` recounts this with plain loops, for made-up players.

## Imported matches
A coach's own GRID files are counted by the same code as the organizers' matches, in a copy of one league. The organizers' sheets are not there to help,
so teams, scores, maps, patch and dates are read from the file itself. For all 857 VALORANT matches we have, 2,081 maps, that gives what the sheets say.
Three matches imported from their files gave the same rows as a normal build. Three things differ in the copy:
- Imported matches have no ability supplement, so their casts use GRID's own positions, which are less exact.
- The board test and the zones are the league's own. Only a map that is new to the league gets new zones.
- A match counts only if one of its teams already played in that league, because every habit is compared with the other teams there.
