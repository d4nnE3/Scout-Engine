# Prompt: turn Match Prep into SCOUT ENGINE

Run this in Claude Code from the project folder, one phase at a time:
`Read docs/SCOUT_ENGINE_PROMPT.md and do Phase 1.`

---

You are extending a working app: a scouting tool for Cloud9's VALORANT and Game Changers coaches, entered in
Cloud9 x JetBrains: Sky's The Limit 2026, Category 1. It is due **January 12, 2027 at 2:00pm EST**. Judges weigh
technical implementation, design, potential impact, quality of the idea and presentation equally.

Read `AGENTS.md`, `docs/METHODOLOGY.md` and `README.md` first. Then look at the running app (`uv run c9hack app`).

The goal: a coach signs in, sees how Cloud9 is doing, opens an opponent, studies their habits, and tests a plan on a
live board before the match. What sets the app apart is that its habits are checked against later matches. Keep that
visible as the app grows.

## Decisions the owner has made

**Changed on Dec 25, 2026:** the owner took live AI out, tried AI notes written ahead of time instead, and then took those out too. Late that day
the owner asked for the AI report back, as a button on the Report page. Since Dec 27, 2026 "Suggest setup" on What If uses AI too, and those two buttons are the only AI in the app. Where this file describes an API key, an AI report, AI notes or an AI plan, it is history. `AGENTS.md` rule 9 is current.

These replace older text in `docs/BUILD_PROMPT.md`, which ruled out AI calls, accounts and win prediction. Update that
file and `AGENTS.md` in Phase 1 so the documents agree.

- The app is called **SCOUT ENGINE**, in capitals wherever the name appears. The name is final.
- AI is approved for the Coaching Report, the What If plan, and notes on the What If probabilities. It is on whenever an API key
  is present. Without a key, the app must still be fully usable.
- AI explains the probabilities. It does not make them up: every percentage comes from counted rounds.
- The app should feel lively: controls and cards bounce when hovered over or clicked.
- The AI may be sent counts and rates worked out by the app, plus map, agent, ability and place names. Never send raw
  events, database rows, coordinates, or player or team names. Use stand-ins such as "Opponent" and "Player 2", and put the
  real names back on this computer.
- Probabilities are allowed when they come from counted rounds, as set out in Phase 5.

All other rules in `AGENTS.md` stand. Four matter most here:

- Every number shown has its count beside it: "10/21 maps (48%)", not "48%".
- No team, Riot or VALORANT logos. Use a plain tile with the team's initials.
- Do not invent data. If something is missing, say so on the screen.
- Never commit match data.

The owner's reference screenshots come from another app. Use them for what goes where, as described below. Do not copy
its name, logos, artwork or wording. Keep our look: dark, with amber, blue and red.

## What the data can and cannot do (checked December 24, 2026)

| Need | Status |
|---|---|
| Cloud9 results | The database holds Cloud9 GC (team `3429`): 9 matches from July 13 to September 2, 2026 |
| Cloud9's VCT team (`79`) | 19 matches from 2025 are in the raw data but not in our database |
| More matches | The app reads 82 of the 857 VALORANT matches already on disk. Phase 3 adds more |
| 2026 matches | 309 are on disk, all Game Changers, and the app reads 82. There are no VCT matches from 2026 |
| After September 2, 2026 | Nothing on disk. The organizers' repository had nothing newer on December 24, 2026 |
| Opponents | 26 teams in the database. Cloud9 GC met 9 of them, once each |
| Economy | `round_teams.loadout` has each team's total loadout value per round. Money is only in the raw feed |
| Kill heat map | Kills are not in the database. The raw `player-killed-player` events have killer and victim positions |
| Player positions | Known only when something happens to a player, so an empty area does not mean nobody was there |
| Upcoming events | **Not in the data.** The last scheduled match is September 2, 2026 |

Use these to check your Cloud9 GC totals: 4/9 matches won, 10/21 maps won, 121/221 attack rounds won, 111/221 defense
rounds won, and Lotus 5/7 maps won. If you get something else, find out why before going on.

---

## Phase 1: names, map menu and tidier text

1. Change `APP_NAME` to `SCOUT ENGINE`. Replace "Match Prep" everywhere a person can see it, including the page title, legal
   line, README, submission text and video script. Leave the history in `AI_SHOWCASE.md` as it was written.
2. Rename "Suggestion" to "Counter" across the app. In the Us view, use "Counter an opponent could use".
3. Replace the row of map buttons with one dropdown, next to Opponent and Side. Show the match count in each choice:
   "Haven (9 matches)". It must work by keyboard and keep the choice in the address.
4. Tidy the long text. The worst case is the Operator view, where two paragraphs of notes and the legal text run together
   under the maps.
   - Give each block a short heading, then bullets of one idea each, with the key words in bold.
   - Put explanations of how to read a chart in a "How to read this" section that opens on click.
   - Keep warnings that change what a coach should conclude in view, such as thin data or "an empty zone is not a safe one".
   - Set the legal line apart, small, at the bottom of the page.

5. Add the bounce, as shared styles that every later screen reuses.
   - **Hover:** buttons, tabs, cards, dropdowns and agent portraits lift about 3 px and grow about 3%, with a slight overshoot, in about
     200 ms. `cubic-bezier(.34, 1.56, .64, 1)` is a good start.
   - **Click:** they shrink to about 96%, then spring back. Keyboard focus and presses get the same response.
   - Map markers may pop. Map zones, table rows and chart points only light up, because moving them would misstate the data.
   - Animate `transform` only, so nothing around the item shifts and text stays sharp. Large cards should grow less than small buttons.
   - For people who ask their computer for reduced motion, turn off the movement itself as well as the transition.

**Done when:** a search finds no leftover "Match Prep" or "Suggestion" on any screen, and no block of text on screen runs past
three lines at 1440 px wide, apart from the legal line.

## Phase 2: Dashboard and Opponents

**Dashboard** becomes the first page after signing in.
- Four tiles: matches played, matches won, matches lost, and win rate with its count.
- Maps: each map with maps played and won, most played first.
- Sides: attack and defense round wins, as bars with counts.
- Toughest opponents: who Cloud9 lost to, with the map score. With one match against each, show the result and not "0%".
- Upcoming events: read from a new hand-edited file, `src/c9hack/library/events.toml` (date, event, opponent, and a link to
  where the date was found). Ship it empty, with a commented example. While it is empty, the panel says "No events added yet"
  and how to add one. An event against a team we have data on links to that team's Prep page.

Say which team and dates the page covers. Do not mix the two Cloud9 teams in one total.

**Opponents** is a new tab with three levels:
1. **All teams:** a grid of cards with initials, record against Cloud9, record across all matches we hold, and matches played.
   Put the teams Cloud9 has met first, and add a search box.
2. **One team:** summary tiles, then match history with the newest first: event, date, result and the score of each map. Add
   buttons to open Prep, Utility and Operator for that team.
3. **One match:** pick a map, then see rounds won and lost, a player table (kills, deaths, K/D), and tabs for Heat map
   and Rounds. Kills and the heat map arrive in Phase 3. Do not show a tab before it works. A "See economy" link opens the Operator
   view with that match and map chosen.

**Economy timeline** goes in the existing **Operator** view, not in the match page. It shows when a team can afford the Operator and when
they bring it anyway. Place it below the summary strip and above the three position maps.
- It shows one match at a time on the chosen map. The rows of the "By match, newest first" table choose the match, starting with the newest,
  and the choice is kept in the address.
- Draw average loadout per player for each round, one line per team. Work it out as team loadout divided by five, and say so. Keep the
  existing note that loadout is the gear they carry, not money in the bank.
- Mark each round the opponent started with an Operator (or Odin, following the weapon filter), with the holder's agent portrait. Name the
  player on hover and on keyboard focus. The marks must agree with that match's count in the table.
- Show the whole map, with the chosen side's rounds highlighted and the others dimmed. Mark the side switch.
- Join the rounds with straight lines, because a curve suggests values that do not exist.
- Show who won each round under the chart. Hovering or focusing a round gives exact values.
- Draw buy levels at 3,900 (full), 2,600 (half) and 1,500 (eco), labelled as our cut-offs, with below 1,500 as a save.
- If nobody held the weapon, still show the chart and say so.
- It must also work when the view is about Cloud9.

**Done when:** the totals above match, every number on one match page and one economy timeline has been checked against
`meta/games.csv` or the raw feed, and the new pages work from a bookmarked address.

## Phase 3: kills, the heat map and more matches

1. Read kills into a new table: round, seconds, killer, victim, both positions, weapon, and whether it was the first kill of the
   round. Follow the existing rules for events that GRID takes back. Leave out team kills and self kills, and count them.
2. Add the player table to the match page.
3. Build the heat map on Riot's minimap: shading for density, with a dot for each event. Offer Kills, Deaths, First kills and All,
   plus a choice of rounds. Kills are drawn where the killer stood and deaths where the victim stood. Say which one is showing.
4. Under the map, show kills, deaths, first kills and K/D for the current choice.
5. Offer the same map on the team page, across all their matches on one map and side.

Shapes as well as colors must tell kills and deaths apart.

**More matches.** Read these from the data already on disk, in this order. Check each group before adding the next:
1. **The rest of 2026:** 227 matches, 501 valid maps, from Game Changers Brazil, EMEA, Japan, Korea and Latin America. Add a region choice
   beside Opponent, with North America as the default.
2. **Game Changers NA 2025:** 107 matches, 268 valid maps. Seven teams in our 2026 database also played in it, including FlyQuest Red.
3. **VCT Americas 2025:** 106 matches, 265 valid maps, 19 of the matches with Cloud9's VCT team. Then add a team switch to the Dashboard.
   Positions here are recorded once a second, so say that they are less precise.
4. **Other 2025 Game Changers events**, only if Phase 5 needs more rounds to compare against.

Rosters, agents and patches change between seasons, so:
- Keep North America 2026 as the default for Prep, for Cloud9 GC's totals, and for the "other teams" each habit is compared with. Those numbers must not change when matches are added.
- Add a season filter, and show which seasons a number covers. Never mix seasons or leagues without saying so.
- Let `uv run c9hack demo` read only what the default screens need, so judges do not wait. Read the rest with a separate command, and
  let screens that need it say how to get it.

**Keeping up to date.** The data stops on September 2, 2026, so matches since then come in three ways:
1. **New files from the organizers:** add `uv run c9hack update`. It asks before downloading, gets the latest version of the organizers' data,
   reads only what is new, and says what it added and the date of the newest match.
2. **GRID Open Access, if the owner has a key** (`GRID_API_KEY`): first write a small script that reports what the key can see for
   Game Changers and VCT after September 2, 2026: past matches, upcoming matches, and whether round, kill, loadout and position details are
   included. Show the owner the result and stop. Build an import only for what it really returns, after the owner has checked the terms.
3. **Scores entered by hand:** `src/c9hack/library/results.toml` holds date, event, opponent, map scores and a source link. Show these on the
   Dashboard under "Since the match data ends", marked "Score only". Never add them to GRID totals, habits or probabilities.
   Do not copy pages from VLR or Liquipedia automatically. The owner confirms each result.

Show "Match data up to September 2, 2026" on the Dashboard, worked out from the data and not typed in.

**Done when:** a separate script that shares no code with the pipeline recounts kills for at least five matches and agrees, the
existing Prep numbers are unchanged, and the judge's build still finishes in about a minute.

## Phase 4: Coaching Report (replaces the Print sheet)

Remove the Print sheet tab. Add **Report**, for one opponent, map and side, with three clearly separated sections:

- **Evidence:** what happened. Each bullet is a bold label, one sentence, and its counts highlighted.
- **Insight:** what it could mean, worded as a reading of the evidence and not as fact.
- **Recommendation:** what to practise or try. Each item names the evidence it rests on.

At most five bullets a section, one or two sentences each. Put habits that held up first, and label those that did not.

Build it in this order:
1. **Without AI:** the app writes the report from its own counts, the habits and `counters.toml`. This is what a judge without a
   key sees, so it must be good by itself.
2. **With AI:** the app sends a numbered list of evidence. The model picks what matters and writes the three sections. It refers to
   evidence by ID, such as `{e3}`, and never types a number. The app fills in the counts.

Before showing an AI report, check it. Reject it if it uses an unknown ID, contains a digit it was not given, or leaves a
recommendation without evidence. Retry once, then show the version without AI and say so. Label every AI report "Written by AI from
the counts shown", and let a coach see exactly what was sent.

Read the `claude-api` skill before writing this code. Use `claude-opus-5-6` with structured output. Read the key from the
`ANTHROPIC_API_KEY` environment variable only: never store it, log it or send it to the browser. Handle a missing key, no
internet, a slow answer and a refusal with a plain message.

**Done when:** tests cover each rejection using a fake model, and the report works with no key and no internet.

## Phase 5: What If?

This is the centrepiece. A coach sets up a situation on the map, sees what tended to happen in rounds like it, and gets a plan.
"Live" means the results update as the coach moves things. It does not mean following a match in progress.

**The board**
- Choose the opponent, map, our side, and part of the round: before it starts, first 20 s, 20 to 40 s, or after 40 s.
- Drag up to five agents a side onto the map, using Riot's portraits. Drag abilities from each placed agent's own kit.
  Optionally give a player an Operator and set each team's buy level.
- Move, remove, undo, clear and save. Everything must also work without dragging: select a piece, then select a place.
- Start from a real habit: "Try this in What If?" on a Prep habit opens the board with it already placed.
- An ability marks where it is cast **from**. The data does not say where it lands, so do not draw a landing spot or an area of effect.

**The probabilities**

Count these for the situation on the board: we win the round, the spike is planted, where it is planted, who gets the first kill,
and what the opponent casts next and from where.

1. Find past rounds that match the board. Use this opponent first, then the whole league.
2. When too few match, loosen the match in a fixed order that you write down. Always show what was matched and what was
   dropped: "Matched: Haven, defense, Killjoy Alarmbot from B Site. Ignored: Sova's position."
3. Pull small samples toward the normal rate for that map and side. Choose how strongly using older matches only.
4. Show each result as a rate, its count, the number of matches it came from, a likely range, and the normal rate:
   "Spike planted: about 61% (likely 47-73%). 28/44 similar rounds in 9 matches. Normal here: 55%."
5. With fewer than 10 matching rounds, show the count and "Too few rounds to say" in place of a rate.

A piece placed on the board matches rounds where that agent was **seen** there. Say "seen", because players are only recorded when
something happens. Describe results as what happened in similar rounds. Never say a setup causes a win.

6. Offer wider comparisons, such as 2025 matches, as a choice the coach makes. Keep them only if they improve the test below.

**Test it before trusting it.** Build the estimates from older matches and score them on the newest ones, using the Brier score
against the normal rate for that map and side. Fix the method before looking at the result. Put the outcome in
`docs/METHODOLOGY.md` and a one-line summary on the page. For any event where the board does no better than the normal rate, show the
normal rate and say that the setup did not help predict it. That is an acceptable result. Hiding it is not.

**The AI agent**
- Give the model a small set of read-only tools that return counts from our own code: similar rounds, opponent habits, counters,
  and buy levels. It cannot run SQL or read files. Limit the number of tool calls and the time it can take.
- It returns: the plan to run, why, what the opponent is likely to do next, what could go wrong, and one alternative. Offer two
  modes: "Our plan" and "Counter their setup".
- Use the evidence IDs, checks, labels and privacy rules from Phase 4. If the evidence is thin, it must say so rather than sound sure.
- **AI notes on the probabilities:** beside the results, two or three short notes on which numbers stand out from the normal rate, what
  may explain them, and which are too thin to rely on. The same checks apply, so a note can never show a percentage we did not count.
- The coach presses one button to get the notes and the plan together. Do not call the model on every move. The probabilities update
  without it, and notes written for an earlier board are marked out of date.
- Without a key, show the probabilities, matching habits and the counters from `counters.toml`.

**Done when:** probabilities update within 300 ms of a move on this laptop, a separate script recounts at least 20 varied boards and
agrees, the test results are written up, and the page is useful with AI turned off.

## Phase 6: sign-in

- A sign-in page with the app name, a username and a password, and a Sign out button in the header.
- The first run asks the person to create an account. Hash passwords with `hashlib.scrypt` and a salt, in a git-ignored file.
- Use a random session cookie (`HttpOnly`, `SameSite=Strict`) that ends when the app stops. Every `/api/` address needs it. Slow down
  repeated wrong passwords.
- Add an **Open the demo** button, so a judge gets in with one click and no account.
- Keep the server reachable from this computer only. Say in the README that sign-in does not make the app safe to host.

**Done when:** tests show that every `/api/` address refuses a request with no session, and a judge reaches the dashboard in one click.

## Phase 7: finish

- Tabs, in order: Dashboard, Opponents, Prep, Us, Utility, Operator, What If?, Report. They must fit at 1280 px wide.
- Update the README, methodology, showcase, submission text, video script and screenshots. Remove claims that are no longer true,
  such as "DuckDB is the only package it needs". Say plainly what is sent when AI is on.
- Follow the README on a clean copy of the project.

---

## How to work

- Do one phase, then stop and report what works, what does not, and what you left out. If time runs short, finish and polish
  what exists before starting something new. Phases 1 to 5 matter most.
- Keep the current stack: Python's own web server, DuckDB, and plain JavaScript with SVG. No build step. The only new package you
  should need is `anthropic`.
- Add tests for all counting. Run the full test suite and the existing check scripts at the end of each phase.
- Open every changed screen in a browser at 1440 and 1280 px wide and look at it before calling it done. Try a team with one match, a
  map with no data and a long team name.
- Do not weaken or remove a check to make it pass. If a request here conflicts with the data, say so and show the evidence.
- Follow `docs/LOOP_PROMPT.md` for comparing designs on the Dashboard and What If board. Skip it for small changes.
- Commit or push only when the owner asks.
