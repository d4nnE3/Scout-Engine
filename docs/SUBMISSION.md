# Text for the Devpost form

**Name:** SCOUT ENGINE
**Tagline:** Find a VALORANT opponent's habits, see the evidence, and know which ones hold up.
**Category:** 1, VALORANT / Game Changers
**Bonus:** link to `AI_SHOWCASE.md` in the repo

## Description
Before a match, coaches scrub through hours of footage to learn where a team puts its utility and who holds the Operator.
Then they have to guess whether it will happen again.

SCOUT ENGINE does the first part from the match data and helps with the second. Pick an opponent, a map and a side. It
shows up to five habits: where, when, in how many rounds, and what to try against each. Habits are found in older
matches, then checked against the team's newest ones, so the coach can see which held up and which are not tested yet.

**Features**
- **Dashboard:** the one number that matters most from each page, for the chosen match-up
- **Opponents:** every team's record, matches and kills
- **Maps a coach can read:** the minimaps, agent portraits and place names players already know
- **Prep:** habits marked on the map and on the round clock, each with its count, whether it held up, and every round behind it
- **Your call:** plan for a habit, skip it or add a note. Prep, the Dashboard and the game plan follow the coach, and the counts never change
- **Plants:** which site a team plants on when it attacks, beside other teams, on Prep
- **Kill map:** where a team gets kills and dies, on Prep
- **Utility:** where and when each ability is cast from, with placed devices first, and which two abilities a team casts together more often than other teams
- **Agents:** a page for each agent on a map and side: where teams start it, what they cast and when, and where it is seen later. Plans are in order of use, because past wins did not last when we tested them
- **Operator:** how often they have an Operator or Odin, at what team loadout, who holds it, in how many matches, and where they are with it over time. Press a holder to see which way they faced for each kill
- **What If?:** set up a round on the map and see what happened in past rounds like it. We tested when that says more than the normal rate, and the page shows its own rate only there. A button suggests a setup from spots we counted, by past wins, or with AI if you add your own key. A slider makes it safer or riskier by how often each place met the first fight, and Plan B says where the same agents go when the opponent does something else
- **Report:** one button for the evidence, what it may mean and a game plan, ready to print for the room
- **Us:** the same check on Cloud9, to see how predictable we are
- **Eight leagues and seasons:** each compared only with itself. The What If board can add last season, if the coach asks
- **Roster:** rate what each of your players can play, and see which fives can fill the line-ups teams use on a map, who plays what, and what is missing. Suggest setup then uses only what your five can play
- **Import:** add your own GRID match files to a copy of a league, and take them out again
- **Filters:** player, agent, patch, usual five agents, ability and weapon

**What we found for Cloud9**
- Before meeting Cloud9 GC, FlyQuest Red cast Killjoy's Alarmbot from B Site on Haven in 42/76 defense rounds. Other
  teams did in 12/214. Against Cloud9 GC it was 8/12.
- Would it have warned Cloud9? Partly: 4 of 5 defense habits held up on that map, and 2 of 5 on attack.
  Their most unusual habit, a Viper smoke, had moved from C Link to C Site and C Window, and the app shows it.
- Cloud9 GC has habits too. Attacking Lotus, they cast Viper's Toxic screen from A Lobby in 54/56 rounds, then in 20/20.

Across Game Changers North America 2026, 358 of the 690 habits we could test held up (52%), against 789/3284 (24%) for the same check
on teams the habit was not about.

## JetBrains tools we used, and what each did
- **PyCharm:** the project's IDE. Claude Code was connected to it through PyCharm's MCP server. Its built-in browser showed
  the running app, its inspections checked the app's source files, and its shared run configurations start the demo and tests.

## Methodology
`docs/METHODOLOGY.md`. In short: a habit is something a team does clearly more often than other teams in the same
situation. We find it in older matches, then count it in the newest ones. It held up if it still happened more than for
other teams, and at least 70% as often as before.

**Data sources:** match data © GRID eSports GmbH and Riot Games, Inc., with ability supplements and tables © 2026 Cloud9 Esports, Inc., provided for this hackathon. Place names and points from valorant-api.com, a community site.
Minimaps and agent portraits belong to Riot Games and are used with permission.

## Testing instructions
The README has the steps: two clones and one command. It takes about a minute after the download, and runs only on your
computer. Press **Open the demo** to get in: it needs no account or key.
