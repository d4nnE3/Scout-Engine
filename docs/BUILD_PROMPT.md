# Build prompt (Claude Opus 5.6, run inside JetBrains Air or PyCharm)

This file says **what** to build. `docs/LOOP_PROMPT.md` says **how**: compare options, build,
critique with fresh context (`docs/CRITIC_PROMPT.md`), fix. Read `AGENTS.md` and `docs/METHODOLOGY.md` first; their rules apply.
Ignore the `tells/` folder if it exists: it is an old duplicate.

Work through the phases at the end **one at a time**. After each phase: run the tests, open the
result and look at it, run the critic, report what works and what does not, then stop.

---

## 0. What we are building

**SCOUT ENGINE** (called Match Prep until Dec 24, 2026; the name is kept in one `APP_NAME` constant) is a desktop web app for
Cloud9's VALORANT and Game Changers coaches. The part that finds habits is the **tell engine**.

A coach picks an opponent, a map and a side, and within one minute can say: what this team keeps
doing, where, when, how sure we are, and what to try against it.

**The one thing that makes it different:** each habit found in older matches is tested against
that team's later matches. The app says whether it held up.

**Not in scope:** chatbots, accounts for the public, live match tracking, League of Legends.

**Changed on Dec 24, 2026:** the owner added AI (coaching report, What If plan, notes on probabilities), probabilities from
counted rounds, and a sign-in for this computer. `docs/SCOUT_ENGINE_PROMPT.md` sets out how, and wins where the two differ.
**Changed again on Dec 25, 2026:** the owner took live AI out. AI notes written ahead of time took its place for a few hours, and then the owner took those out too.
Late that day the AI report came back, as a button on the Report page. Since Dec 27, 2026 "Suggest setup" on What If uses AI too, and those two buttons are the only AI in the app.

### Hackathon requirements (Category 1 and bonus)

| Requirement | How we meet it |
|---|---|
| Built with a JetBrains tool | Work happens in JetBrains Air or PyCharm; `.idea` / `.air` committed as evidence |
| Utility placement, placeables first | Utility view: sentinel placeables, then recon, smokes, stall, flashes |
| Operator (and Odin) profile | Operator view: possession, holder, position on the map by time window, shifts between players |
| Filters | Opponent, map, player, agent, composition, patch, side, weapon, ability |
| Clear visuals with hard numbers | Heatmap plus "14/19 rounds" beside every claim |
| Evidence and sample size | Rounds, maps and matches on every tell, plus a round-by-round evidence grid |
| One useful data-backed insight for Cloud9 | The demo case in Part 1 |
| Next level: anti-strats | Counters, with rounds where the habit was beaten |
| Next level: self-scouting | The same engine pointed at Cloud9 |
| Working build | One command on a clean machine |
| Public repo, open-source license | MIT `LICENSE` at the root; no match data in git |
| Written explanation | `README.md`, `docs/METHODOLOGY.md`, JetBrains tool explanation |
| Video, 3 minutes at most | Script in Phase 6 |
| **Bonus:** AI workflow story | `AI_SHOWCASE.md`, written as we go from real events only |

Judges weigh five things equally: technical implementation (including how thoroughly we use
JetBrains tools), design, potential impact, quality of the idea, presentation.

---

## 1. Study the data sheets, then let them shape the tell engine

Do this before any feature code.

**1a. Reproduce the study.** Write `src/c9hack/pipeline/study.py`, run it on `val/series.csv` and
the VALORANT rows of all six `meta/*.csv` sheets, and write the findings to `docs/DATA_STUDY.md`
(aggregate counts only, no copied rows). Check these findings from Dec 21, 2026. If yours differ,
say so and find out why.

| Sheet | Use it for | What we found |
|---|---|---|
| `val/series.csv` | Choosing which feeds to open, match dates, events | 857 matches; only `2855902` has no ability supplement |
| `meta/games.csv` | Maps, patches, scores, validity | 2,081 maps; 98 are marked invalid; 3 have no winner |
| `meta/rosters.csv` | Who played which agent; compositions | Exactly 5 `active` players per team per map; the 68 `inactive` rows are substitutes |
| `meta/teams.csv` | Following a team by ID | Two teams share the name "Shopify Rebellion Gold" |
| `meta/players.csv` | Player names and team history | 820 players; some change team or name |
| `meta/characters.csv` | Agent list for filters | 29 agents |
| `meta/tournaments.csv` | Event and stage filters | 63 VALORANT stages |

**1b. Traps to handle, each with a test.**
- `side` in `games.csv` and `rosters.csv` is the side a team **finished** on, not the side it
  started on. Never use it for round analysis. Take side per round from `round-ended-freezetime`.
- Filter `participation_status == "active"` before building compositions.
- Drop rows where `session_valid` is not `True`.
- Agent IDs include `kay/o`. Do not put raw IDs in file names or URLs.
- There is no purchase event in the feed we checked. Say "had an Operator at round start", never
  "bought".

**1c. What the study means for the tell engine.** In Game Changers NA 2026 (valid maps: 176 maps,
76 matches, 25 teams), a team has a **median of only 2 maps of data on any given map**. Of 145
team-and-map pairs, 50 have 3 or more maps and 17 have 5 or more. So:

1. **Three kinds of tell.** *Map tells* (a place on one map), *team tells* (true across maps, such
   as Operator possession or how often utility goes down before the round starts) and *player
   tells* (one player's habits across maps). When map data is thin, lead with team and player
   tells. The page must never look empty or pretend to know more than it does.
2. **A coverage check comes first.** Before showing tells, show how much data exists: "7 maps,
   83 defense rounds, latest Jul 20".
3. **Composition matters.** On maps a team played 3+ times, its most common five agents appear in a
   median of 67% of games. Offer "same five agents" as a filter and mark tells that rely on an
   agent the team does not always pick.
4. **Rosters move.** 12 of 25 teams used more than five players. Label a tell "player has left" if
   its player is missing from the team's latest match.
5. **Patches change habits.** Show the patch range on each tell and flag tells seen only on old ones.
6. **Newest data is Game Changers.** VCT Americas data ends in August 2025 and has 1 Hz positions.
   Build for Game Changers NA first. Show an "older, less precise" note on VCT data.

**1d. Demo case: FlyQuest Red on Haven.** They have 7 valid Haven maps in 2026. The latest is
Jul 20, against Cloud9 GC, and Cloud9 lost. Find tells using only the 6 earlier maps, then check
them against the Jul 20 map. The question for the video: *would this have warned Cloud9?* Report
the true answer, even if it is "only partly". Self-scout case: Cloud9 GC on Lotus (7 maps).

---

## 2. Layout

Design for a 1440x900 laptop and a projector. It must still work at 1100 px wide. The map is the
hero, never a widget among widgets.

**Shell, on every screen**
```
+--------------------------------------------------------------------------+
| SCOUT ENGINE  Prep | Utility | Operator | Us | Print sheet               |
| [Opponent v] [Map v] [ATTACK|DEFENSE]  [More filters]   7 maps, 83 rounds |
+--------------------------------------------------------------------------+
```
Selections live in the URL, so a coach can share or reload a view. Changing tabs keeps them.

**Prep (home)**
```
+--------------------------------------------+-----------------------------+
|                                            | 1  Trapwire at A entrance   |
|                                            |    14/19 rounds             |
|              MAP                           |    Held up 6/8 later        |
|      heat + numbered zones                 |    Try: ...                 |
|                                            |-----------------------------|
|                                            | 2  Operator holds Mid       |
|                                            |-----------------------------|
|                                            | 3  ...                      |
+--------------------------------------------+-----------------------------+
| ROUND  setup |0:00 ----- 0:20 ----- 0:40 ------------------------- 1:40  |
+--------------------------------------------------------------------------+
```
(Numbers above are examples of format, not data.) Show at most 5 tells. The first is larger.

(Changed on Dec 25, at the owner's request: every page is now one centered column, one box under another. Prep and Utility keep the map and its list side by side.)

**Tell detail** opens over the right side and keeps the map visible. In order: the claim in one
sentence; found-in and later counts; this team compared with all teams; the counter; the
**evidence grid**: one small map per round with the cast dot, round number, opponent and who won.

**Utility:** full map, filters on the left, zone list on the right.
**Operator:** map with holding zones; possession by loadout level; position by time window; a row
per match showing who held it, so shifts between players are visible.
**Us:** same as Prep for Cloud9, titled "How predictable are we?", most predictable first.
**Print sheet:** one white A4/Letter page with a small map, 3 tells, 3 counters and the counts.

---

## 3. Mechanics

**Pipeline.** Stream feeds, never load a whole file. Rebuild only what changed. Store rounds,
players per round, casts and Operator samples in `derived/`.

**Round time.** Zero is `round-ended-freezetime`. Earlier casts are "setup". Show elapsed seconds.

**Zones.** Cluster cast positions per map using all teams, so zones are the same for everyone. Keep
the shapes and coordinates in `src/c9hack/zones/`, with callout names a person can edit.
Name them from the list of in-game places in `library/places.toml` (changed on Dec 22: numbers were too hard to read).

**Map outlines.** Build our own simplified walkable shapes from player positions across many
matches. If one looks wrong, simplify it by hand. These are now used for counting zones
and the print sheet; the screen shows Riot's minimap (changed on Dec 23, when the owner said we have the rights).

**A tell** = subject (team or player) + action + zone if it has one + time window + side.
- *Eligible rounds:* rounds where it could have happened (agent played, or Operator held).
- *Count:* rounds where it happened, once per round however many casts.
- *Unusual:* compare with the rate for all other teams in the same situation. Normal play is not a
  tell.
- *Rank:* low end of the 95% Wilson interval minus that baseline. Need at least 5 occurrences.
- *Held up:* find tells in earlier matches only, then count them in the newest matches.
  "Held up" = later rate is above baseline and at least 70% of the earlier rate. Otherwise "Faded".
  Under 10 eligible later rounds = "Not tested yet". Under 10 earlier = "Thin evidence".
- *Overall honesty check:* publish how many of all tells found in the league held up, on the
  Coverage panel and in the methodology, whatever the number is.

**Utility groups, in this order:** placeables (such as Cypher Trapwire, Killjoy Alarmbot and Turret,
Vyse, Chamber, Deadlock), recon, smokes, stall, flashes. Keep the ability-to-group table in one
reviewed file. We know where a player stood and aimed, so say "cast from", never "landed".

**Operator and Odin**
- *Possession* at round start, from the inventory snapshot, split by team loadout: under 5k, 5-10k,
  10-20k, over 20k. These bands are our choice; say so.
- *Position over time:* there is no continuous track, but player positions appear in many event
  states (damage, ability, kill, clock). In the match we tested, all 18 Operator rounds had many
  samples. Use 0-20s, 20-40s and 40s+. A round counts in a window only if there is a sample there.
  Show "no sample" instead of filling gaps. Stop when the holder dies or drops the weapon.
- *Forward or deep* (built, then taken out by the owner on Dec 29, 2026): progress from the defender start area to the attacker start area, compared with
  all Operator samples on that map and side. Top third = forward, bottom third = deep. Explain this
  on hover.
- *Shifts:* who held it, on which agent, match by match.

**Counters.** A short library of rules written by us in an editable file, chosen by type of tell and
always labelled "Counter". Below it, show real rounds where the habit happened and the opponent
still lost, with the count. Do not claim one caused the other.

**States to build:** loading, no data for this choice (suggest the nearest useful one), thin
evidence, not tested yet, data folder missing (say exactly how to fix it).

**Controls.** Hover or focus a tell to light up its zone, and the reverse. Everything works by
keyboard. A zone, a row and a timeline mark for the same tell always share the same number.

**Running it.** `uv run c9hack demo` prepares all Game Changers NA 2026 and opens the app at the demo case
(changed in Phase 5: a habit is judged against every other team, so the demo matches alone would give other numbers);
`uv run c9hack build` only prepares them. Time both and put the real times in the
README. Use Python's standard-library server and plain JavaScript modules in `src/c9hack/static/`, with
no build step, so judges need only `uv` and the data. (Changed in Phase 4 from FastAPI and React.)

**Data license.** The judged build runs locally against the judge's own copy of the data. Do not
upload match data or files derived from it to any host. A hosted demo is optional, needs the
organizers' written OK, a login, and aggregated results only.

---

## 4. Style

**Changed on Dec 23:** the owner chose a new look from three references. The table and rules below are the first version;
where they differ, this list wins.
- Riot's minimap with big site letters, blue heat, and each habit as its agent's portrait in a ring with the habit number
- Amber is the habit to plan for first, blue held up, gray not tested or faded. The word is always written beside it
- An amber card with the count first and the suggestion in a solid strip; a round clock line under the map
- Map buttons in the top bar, agent portraits as filter buttons, red for the chosen button and small accents
- No aim cones (we do not store aim) and no VALORANT logo
- `ground #0e1116  panel #17191c  text #e5e7eb  data #38bdf8  first #fbbf24  accent #ef4444`

The reference screenshots are existing VALORANT stat trackers. **Borrow the principles below. Do
not reproduce any screen, logo, illustration, rank badge, agent portrait, map photo or wording.**

| Seen in the references | What we take | What we do instead of copying |
|---|---|---|
| Near-black panels with tight gaps, heavy condensed titles | Quiet dark surfaces, loud headings | The map gets two thirds of the screen; no wall of equal cards |
| Clipped corners and thin technical lines | One tactical detail | Clip one corner of the **selected** tell only |
| Small bars inside table rows | Number and bar read together | Bars show rounds out of eligible rounds |
| Us-versus-them comparison strip | Direct comparison | This team against all teams, and earlier against later |
| Row of map tabs, grid of clips | Fast switching, visual proof | Evidence grid of small round maps |
| Dense stat pages | Information a pro can scan | Five tells at most, detail on demand |

**Color.** Each color has one meaning. Never rely on color alone; pair it with a word or shape.
```
ground #0f1317   panel #171e25   raised #212c36   line #33414d
text   #eef2f4   muted #9aa8b3
opponent #e5535a (as text: #ff8a8e)     Cloud9 #56b0e6
held up  #4fc38a                        thin or not tested #dba83f
```
Heatmaps use one color from dark to bright: red for the opponent, blue for us.

**Type.** Barlow Condensed for headings and large counts, Barlow for everything else. Both are open
fonts; host them with the app. Tabular figures for numbers. Body text 15 px or larger, labels 13 px
or larger, the main count about 44 px. Use capitals for short headings only.

**Shape and motion.** 8 px gaps, 6 px corners, no shadows, glow, glass or gradients on panels.
Motion only explains: zones and tells highlight together in about 150 ms. Respect reduced motion.

**Words.** Write like a coach: "Trapwire at A entrance, 14 of 19 rounds". Not "utility deployment
frequency 73.7%". No placeholder marketing text.

---

## 5. Phases

| Phase | Build | Finished when |
|---|---|---|
| 1. By Dec 23 | Data study; one match read; one map plotted | Study matches or explains Part 1; 5 casts checked against the raw feed |
| 2. By Dec 28 | Full pipeline for GC NA 2026 | Scores match `games.csv`; report lists every skipped match and why |
| 3. By Jan 2 | Tell engine | Demo case answered; 3 tells checked by hand; league-wide held-up rate reported |
| 4. By Jan 6 | Shell, map outlines, Prep, tell detail | A newcomer explains one tell in under a minute |
| 5. By Jan 8 | Utility, Operator, Us, print sheet, all states | Every requirement in Part 0 can be shown on screen. **Feature freeze** |
| 6. By Jan 11 | README, methodology, showcase, video script | Clean clone works; submit a day early |

If late, cut in this order: print sheet, Odin, loadout split. Never cut evidence or held-up checks.

**Video script (aim for 2:40).** 0:00 the coach's problem. 0:20 FlyQuest Red on Haven. 0:50 one tell
and its evidence. 1:20 did it show up against Cloud9? 1:45 Operator view. 2:05 how predictable are
we? 2:20 how JetBrains tools and Opus built it.

**Bonus story, every phase.** Add rows to `AI_SHOWCASE.md`: the request, what came back, what the
critic caught, what we changed, and the commit. Suggest a screenshot for the person to take. Never
invent an entry, a quote or a time saving. The builder-and-critic loop is the story.

**Commits.** Small commits when the person approves. Stage files by name.
