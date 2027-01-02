# Prompt: one page per agent

Run this in Claude Code from the project folder, one phase at a time:
`Read docs/AGENT_PAGE_PROMPT.md and do Phase 1.`

---

SCOUT ENGINE shows what one team does. It does not yet show how an agent is played. This work adds a page for each agent: pick an agent,
map and side, and see where teams start them, what they cast and when, and how those rounds went. Where an official broadcast shows such a
round, the coach can watch it.

The hackathon closes on **January 12, 2027 at 2:00pm EST**, and the owner's video has to show the finished app. Add nothing new
after January 8. Phase 1 is worth having on its own. Do Phase 2 only if the owner has done its two jobs by about January 6.

Read `AGENTS.md`, `docs/METHODOLOGY.md` and `README.md` first, then open the app (`uv run c9hack app`).

## What a page says

A page is up to three **plans**. A plan is one place the agent starts from, and what follows. This one is real:

> **Viper, defending Haven** in Game Changers NA 2026
> **Start:** B Site (map top), 24/185 rounds, 3/7 teams
> **Before the round:** Toxic screen 24/24, cast from B Site (map right) 23/24. Poison cloud 20/24
> **0 to 20 s:** Snake bite 7/24
> **After 40 s:** most often at C Link, 9/18
> Won 19/24

### How to count it

- **A round** is one team with this agent on this map and side. Count every team in the chosen league, ours too.
- **Start** is the zone of the one square in `seen` with `win = 'setup'`: where the agent stood as the round went live. All 35,870 agent
  rounds in NA 2026 have exactly one. 914 of them are in no zone. They stay in the total and are never a plan.
- **A page** needs 20 rounds from 2 teams. **A plan** needs 5 rounds from 2 teams. Most rounds first, then most teams, then zone number.
- **A step** is an ability cast in one part of the round. It needs 5 of the plan's rounds, from 2 teams, and a fifth of the plan's rounds
  that got that far (`rounds.ended`). At most two for each part. Name the zone it was most often cast from only if that passes the same
  three limits.
- **Later places** are for 20 to 40 s and after 40 s: the zone the agent was seen in most, out of the plan's rounds where they were
  still alive in that part. Same three limits.

In NA 2026 this gives 223 pages with 590 plans. 354 plans have two or more ability steps, 83 have none, and 5 pages have no plan. On a
typical page (the median) the plans cover 65% of the agent's rounds. Asking the database for one page took 3 to 7 ms, so nothing needs to be kept.

### What lasts, and what does not

Checked on January 1, 2027 with throwaway scripts, in all eight leagues. Picked from the oldest 60% of matches, then counted in the next
20%. The newest 20% were not read.

| | In the matches it was picked from | In the next matches |
|---|---|---|
| The three commonest starts, each | 24% of the agent's rounds (67,577/285,049) | 23% (25,900/113,620) |
| Ability steps | 49% (83,830/171,272) | 48% (35,836/75,397) |
| Later places | 35% (21,806/62,848) | 29% (8,353/28,653) |
| The start that had won most | won 57.1% (13,514/23,682) | won 50.9% (4,364/8,574), normal 50.1% |
| The start that had won least | won 40.6% (4,141/10,197) | won 48.4% (2,193/4,535), normal 49.9% |

What teams do with an agent lasts. What won mostly does not. So plans are in order of use, never of wins. Show rounds won as a plain count,
never as a reason to pick a plan.

## Phase 1: the page

**Where.** A tab, "Agents", after Utility. The top bar has 52 px free at 1280 px wide and the tab needs 67. Nine tabs fit on one row from
1268 px up, in Chrome and in WebKit, with 6 px at each side of a tab from 1600 px down, then 4 px with today's smallest text and short
League list from 1430 px down. That also mends 1366 px, where the bar takes two rows today.

**At the top.** Map, Side, and the row of agent faces that Utility has, most rounds first. One is always chosen: the page opens on the
most-played agent (Omen on Haven defense). In NA 2026 a map and side usually has 11 agents to choose from. The most in
any league is 17. Hide Opponent, because the page is about every team.

**Two boxes side by side,** like the other map pages, then the Guide.

- **Map** shows the open plan: the agent's face where it starts, where its steps were cast from, and the later places in order. We know
  places, not routes, so do not draw a path. How this looks is the one choice for `docs/LOOP_PROMPT.md`.
- **Plans** has a card for each plan. Pressing one opens it on the map. Under the heading, one line: "Most used first. Past wins did not
  last." The agent's own normal on this map and side ("won 98/185") stands there once, not on every card.
- **Us,** in a league with Cloud9: of our rounds with this agent here, how many began there ("Us 3/24"). We have 10 or more rounds on
  58 pages in NA 2026 and 111 in VCT Americas 2025.
- **"Try in What If?"** puts the agent at the plan's start, on our side of the board.

**Dashboard.** Add one tile, "Agents": the most-played agent here and its commonest start, with the count. Four tiles then fill the last
row, and two in a league without Cloud9.

**Traps**
- `agent` in the address is already a filter on Utility and Operator, and `CLEAR` empties it when the map changes. Use a new key, such as
  `hero`, and keep it when the map, side or league changes. If that agent has too few rounds there, say how many and show the faces.
- `fillChoices` lists the maps of the chosen opponent. Here the list must hold every map in the league.
- `side` in the address is the opponent's side on What If. Here it is the agent's own. "Try in What If?" must turn it around, and
  `boardOf` only makes pieces for their side.
- A map can have two zones with one name, such as the two B Sites above. Show the app's full names and join on zone numbers.
- Do not change `match.py`, `sheets.py` or `store.py`, or every match will be read again. The tables in `tells.prepare` are enough.

**Done when:**
- Tests on a small made-up league give the plans worked out by hand, with a tie, an agent with too few rounds, a start in no zone, a round
  that ended before 20 s, and a step only one team does.
- `scripts/check_views.py` recounts every plan, step and place in one league with plain Python and agrees.
- Every other answer is the same as before, except the Dashboard's new tile.
- The page works in all eight leagues, in one without Cloud9, in a copy with imported matches, and with a made-up agent in the address.

## Phase 2: Watch

### What we found

| Videos | Found | Use |
|---|---|---|
| Official Game Changers NA broadcasts on YouTube | 27 of our 76 matches, 63 maps | Yes, as a link |
| The rest of our matches | On Twitch only, or no video. YouTube has none of ours on Corrode or Abyss | No |
| Creators' guides to an agent on a map | Most are about 5 to 6 years old. We found no recent set for every map | No |
| Riot's ability clips | `AGENTS.md` rule 4 allows only maps and portraits | No |

A broadcast is better than a guide here, because it shows a team doing what the card counted. 438 of the 590 plans have a round on YouTube
with at least two of the plan's steps, or all of them if it has fewer.

### Two jobs for the owner first

1. **Ask the organizers,** because section 3(e) of the data license limits combining the data with other data. For example: "Our app runs
   on each person's own copy of the data. May a card link to the official YouTube broadcast of that same match, at the second a round
   starts? We name teams, match and round, never a player."
2. **Time the videos.** Open each link below, find the moment the barriers drop in round 1, and write down the video's time. Claude Code
   cannot watch them, so a person has to. Ten videos cover 283/590 plans, twenty cover 377, and all 63 cover 438.

| | Map | Match, 2026 | Video | Plans covered so far |
|---|---|---|---|---|
| 1 | Pearl | May 30, Shopify Rebellion Gold v Wadadaa | https://youtu.be/vvWq42i-Fkk?t=27 | 37 |
| 2 | Fracture | June 5, SwimTrek Blue v Shopify Rebellion Gold | https://www.youtube.com/watch?v=CAVtgx4S3dE | 71 |
| 3 | Split | May 29, Puppy Thieves v :3 | https://youtu.be/w7sMRC1_R1k?t=9 | 104 |
| 4 | Haven | May 31, Ghost Gaming v SEN Otters | https://youtu.be/l86gDzQ2C1E?t=10 | 137 |
| 5 | Lotus | April 23, FlyQuest RED v SwimTrek Blue | https://youtu.be/q0_JO2qG9Yk?t=71 | 167 |
| 6 | Bind | April 15, Wadadaa v HyperSpeed Golden | https://youtu.be/zDimrvK96JY?t=80 | 196 |
| 7 | Ascent | May 30, Shopify Rebellion Gold v Wadadaa | https://youtu.be/LK-2KJkfoG0?t=120 | 224 |
| 8 | Breeze | May 30, Shopify Rebellion Gold v Wadadaa | https://youtu.be/TL2IOxOfcic?t=83 | 250 |
| 9 | Summit | August 17, Cloud9 GC v SEN Otters | https://youtu.be/pT79Ar6Eptg?t=3187 | 267 |
| 10 | Split | May 29, FlyQuest RED v Wadadaa | https://youtu.be/NlAfsyavgao?t=171 | 283 |

The links come from the match pages on vlr.gg. YouTube confirms the title of each, and that all ten are on the official "VALORANT Champions
Tour Americas" channel. Nobody has watched them yet.

### How it works

- **One time for each map is enough.** The match files hold the clock time of every round, so a round's place in the video is round 1's
  place plus the time between them. Each map needs its own, because breaks between maps are cut out of the longer videos.
- **Read the clock times, do not guess them.** From one round's end to the next going live is usually 37 s, but it was over 60 s in
  140/1,208 gaps and once 466 s. Reading them for all 27 matches took 2 s and made a 22 KB file. Do it in `build`, and save it in `derived/`.
- **`src/c9hack/library/videos.toml`** holds the date, both teams, the map, the YouTube ID, round 1's time in the video, and `checked`.
  Only public facts and what the owner read off the video: no GRID IDs, nothing from the data.
- **Find the match by date (New York time) and both team names.** This is the one place that joins on names, because the list cannot hold our
  IDs. It must fit exactly one match, as 27/27 did. Otherwise leave the video out and say so. Use IDs from there on.
- **`scripts/check_videos.py`** prints a link to the last round of each map. The owner opens it and sets `checked = true` if the barriers
  drop at that time. This catches a broadcast with a cut in it. Only checked videos reach the page.
- **On a plan:** "Watch", then the match, date, round and "won" or "lost". Take the round with most of the plan's steps, then the newest match, then
  the lowest round number. Never choose by who won. Start 30 s before the round goes live: 15,547 of 16,636 casts before a round come after that.
- **A link that opens YouTube, not a player in the page.** A player does load in our page in both browser engines, but it would bring
  broadcast pictures and team logos into the app, against rule 4, and into the owner's entry video. With a link, the
  app gives YouTube the video and the time, and nothing else. It needs the internet, and the rest of the page does not.
- The Guide says that a broadcast follows one player at a time, so the agent may only be on the minimap.

**Done when:** the owner has opened the first, a middle and the last round of every checked video and each was right. Tests show that a video
that fits no match, or two, is left out, and that an unchecked one shows nothing. Without any videos the page is the same as after
Phase 1. The link opens from the app's own window.

## Not building

- Downloading, clipping or saving any video or picture from one.
- A best agent, a best plan, or a win chance for either.
- Our own tips for each ability. The counted steps already say what to do, and a tip would be opinion.
- Players' names, AI, or one team's use of an agent, which Utility's filter already shows.

## How to work

- Do one phase, then stop and report what works, what does not, and what you left out.
- Before you change anything, save today's answers for every team, map and side in Game Changers NA 2026, and compare at the end.
- Add tests for all counting. Run the full test suite and the check scripts at the end of each phase.
- Look at the page, the Dashboard and the top bar at 1440, 1366 and 1280 px wide, in Chrome and in WebKit (Safari's engine).
- Update `AGENTS.md` with the new page and its rules, then `README.md`, `docs/METHODOLOGY.md` and `docs/SUBMISSION.md`. Add a row to
  `AI_SHOWCASE.md` with true results only. Leave `docs/VIDEO_SCRIPT.md` alone. The entry video may show the Watch button but not press it,
  because the rules allow no game footage.
- If something here conflicts with the data or with `AGENTS.md`, say so and show the evidence.
- Commit or push only when the owner asks.
