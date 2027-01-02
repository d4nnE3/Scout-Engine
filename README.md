# SCOUT ENGINE

**Find an opponent's habits, see the evidence, and know which ones hold up.**
A VALORANT and Game Changers scouting tool for coaches, built for Cloud9 x JetBrains: Sky's The Limit 2026
(Category 1).

![FlyQuest Red's habits when defending Haven, marked on the map with the agent, and listed with their counts](docs/images/prep.png)

Coaches scrub through hours of footage to learn where a team puts its utility and who holds the Operator.
SCOUT ENGINE reads the match data instead. Pick an opponent, a map and a side, and it shows up to five things they
keep doing: where, when, in how many rounds, and what to try against it. Then set up a round on the **What If?** board and
see what happened in past rounds like it.

**What makes it different:** habits are found in older matches, then checked against the team's newest ones. The app
says which held up, and marks the ones it could not test yet. Across Game Changers North America 2026, 358 of the 690
we could test held up (52%), against 789/3284 (24%) for the same check on teams the habit was not about. (The app shows
320/551: the same check on just the lists a coach sees.)

## What it found
- **FlyQuest Red, before they met Cloud9.** On Haven defense they cast Killjoy's Alarmbot from B Site before the
  round in 42/76 rounds. Other teams did in 12/214. Against Cloud9 GC they did it again in 8/12.
- **Would it have warned Cloud9?** Partly. On that map 4 of 5 defense habits held up, but only 2 of 5 on attack.
  Their most unusual one, a Viper smoke, had moved: 47/64 rounds from C Link, then 0/12. The app shows where it went:
  C Site in 6/12 and C Window in 4/12.
- **Cloud9 GC, seen the way an opponent sees them.** Attacking Lotus, they cast Viper's Toxic screen from A Lobby in 54/56
  rounds with Viper, then in 20/20 in their two newest matches there.

![Cloud9 GC attacking Lotus, as an opponent would see them](docs/images/us.png)

- **Can a setup predict the round?** Mostly not, and the app says so. We tested the What If board on matches it had not seen. An ability cast before the round
  starts helps predict what they cast next, but not who wins. Buy levels do help with who wins.
- **Does Safe to Risky mean anything?** A little. In six of eight leagues, Risky places met the first fight more often in matches we had held back, by 1 to 3 points. Neither end won more, so it is a coach's choice and not a forecast.

![The What If board: FlyQuest Red's Viper screen from B Site, and what they cast next in 70 past rounds like it](docs/images/whatif.png)

## Run it
1. Install Git and [uv](https://docs.astral.sh/uv/), then open a new terminal.
2. Clone this repository, and move into it.
3. Get the match data next to it. It is licensed, so it is not in this repo. It is about a 1 GB download and takes about 2 GB
   on disk.
   ```sh
   git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ../stl-hackathon-2026-grid-starter
   git -C ../stl-hackathon-2026-grid-starter sparse-checkout set val val-ability-supplements meta
   ```
4. Start it:
   ```sh
   uv run c9hack demo
   ```

If the data is somewhere else, set `STL_DATA_DIR` to its folder. The last command installs what it needs
(uv fetches Python 3.14 if you do not have it), reads all 82 matches in about a minute on our laptop, and opens the app.
**Press Open the demo: no account needed.** Next time, `uv run c9hack app` opens it straight away. Ctrl+C stops it.

**Its own window.** With Chrome or Edge on the computer, the app opens in a window without tabs or an address bar. Without them, or with `--browser`, it opens in your normal browser.
On a Mac you can also double-click `SCOUT ENGINE.command` instead of typing a command. It opens a Terminal window too: closing that one stops the app.

That covers Game Changers North America 2026. To add the other seven leagues and seasons, about 8 minutes, stop the app and run
`uv run c9hack build --all`, or one of them with `--league`. Then pick one under **League**. Each has its own database, so
their numbers are never mixed, unless you tick **Add Game Changers NA 2025** on the What If board. `uv run c9hack update` asks before it fetches newer data from the organizers.

**Your own matches.** Press **Import**, at the top right, and choose or drop GRID match files (`.jsonl.zst`, `.jsonl`, `.gz` or `.zip`). They go into a copy of the chosen league,
listed as "… + yours", so the league itself never changes. Removing a match takes back everything it did. A file from another league, or one already counted, is refused with the reason.

Everything runs on your computer, and nothing is uploaded unless you press an AI button, on Report or What If?.

**Signing in.** A coach can make one account on the first run. It keeps a scrypt hash of the password in `derived/account.json`, never the password, and a session ends
when the app stops. Forgot the password? Delete that file and reload the page. **Signing in does not make the app safe to host.** The demo button lets anyone in,
the account does not protect the files on disk, and there is no encryption between browser and app. It answers this computer only. Keep it that way.

**Your own calls, notes and roster.** On Prep, open an opponent's habit to plan for it, skip it or add a note. Under **Roster**, at the top right, rate what each of your players can play. An account keeps all of this in `derived/private.json`. They never leave this computer, and an AI button never sends them.
The file is not encrypted, so anyone who can open this computer user's files can read it. In the demo they are kept only until you sign out or the app stops. **Delete my data**, under Import, removes them all.
Deleting `account.json` does not remove them: the next account made on this computer would see them.

**AI is optional.** There are two buttons: **Generate report** on Report, and **Suggest setup** on What If?. Both ask Google's Gemini 3.8 Flash. Set your own key before starting the app:
`export GEMINI_API_KEY=...`, made in [Google AI Studio](https://aistudio.google.com/apikey). **Use a key from a project with billing on.** The match data's license forbids AI tools that train on it,
and Google may train on what its free keys send. The app cannot tell the two apart. It also asks Google not to log each request.
Only when you press a button, the app sends counts and rates with map, agent, ability and place names. It never sends team or player names, dates, positions or match files, and the page shows the exact text.
Each press is billed to your key, and can take two requests. Without a key both buttons still work: our own rules write the report, and past win counts pick the setup. Both pages say so when the AI did it.

In PyCharm, open the folder and run the shared **Demo**, **Tests** or **Recount every view** configuration.

## What is in it
| View | What it answers |
|---|---|
| **Dashboard** | What matters most in this match-up? One number from each other page. Click it to open that page. |
| **Opponents** | Who are they? Every team, its record and matches, then one match round by round, with kills, deaths and K/D. |
| **Prep** | What do they keep doing, did it hold up, and what exactly could we do about it? The habit to plan for comes first. Open any habit to see every round behind it, and to make your own call: plan for it, skip it or add a note. On attack it also counts which site they plant on. A second map shows where they get kills and die. |
| **Us** | How predictable are we? The same check on Cloud9. |
| **Utility** | Where and when is each ability cast from? Placed devices first, then recon, smokes, stalls and flashes. **Combos** lists two abilities from two agents that this team casts within 3 seconds of each other clearly more often than other teams. Press one to see both on the map. |
| **Agents** | How do teams play this agent here? Pick a map, a side and an agent for up to three plans: where they start, what they cast and when, and where they are seen later, from every team in the league. Press a part of the round to see it on the map. **Try in What If?** puts the agent there on our side of the board. |
| **Operator** | How often do they have an Operator or Odin, at what team loadout, who holds it, and where are they with it as the round goes on? Press a holder to put their portrait on the map, with a cone toward each player they killed with it. One match at a time, it also shows what both teams carried each round. |
| **What If?** | What tends to happen in rounds like this one? Drag agents and abilities onto the map for either team, or set a buy level, and see past rounds like it: who won, plants, and what they cast next. **Suggest setup** answers what is on the board: it puts see-through agents and abilities on the map for our side, from the past rounds most like it, each with its count. It only offers spots that won at least as often as normal. A slider from **Safe** to **Risky** picks places that met the first fight less or more often, and **Plan B** moves the same agents for when the opponent does something else. Where our test found a board does not help predict something, it shows only the count, with the normal rate beside it, and says so. |
| **Report** | Press the button for three boxes: the evidence, what it may mean, and a game plan, each point with the counts it rests on. The game plan starts with the habits you plan for, and leaves out the ones you skip. It prints on one page, or two when there is a lot to say. |

**Roster**, beside Import, answers: who can play what? Add up to eight players and mark, from one to five, how well each plays an agent. For a map it lists every five they make, with the most played line-up each can fill, who plays what, and what is missing.
Choose one as "Our five", and **Suggest setup** uses only agents those five can play there, and names them. **Load example** adds six made-up players to try it with.
The counts are how often teams played a line-up. They do not say how your players would do, and nothing here is linked to a player in the match data.

Every page reads from the top down, one box for each question. On Prep, Utility, Agents and Operator the map has its data beside it.

Filter by player, agent, patch, the team's usual five agents, ability and weapon. The address holds every choice, so a
view can be bookmarked.

![FlyQuest Red's Operator on Haven defense: who held it, where edith stood with it in the first 20 seconds, and which way they faced for each kill](docs/images/operator.png)

## How far to trust it
- Every number has its count beside it, and thin data says so.
- About half of all habits show up again. Treat each as a lead to check, not a promise.
- We know where a player stood when casting, not where the ability ended up. So we say "cast from".
- The match data does not name places. We match our zones to the names shown in the game, using a
  [list of points](src/c9hack/library/places.toml) from a community site. Edges between places are our estimate. A coach can
  change any name in [`zone_names.toml`](src/c9hack/library/zone_names.toml).
- Habits sit on the part of the round clock they belong to, not at an exact second.
- Counters are our own writing, in [`counters.toml`](src/c9hack/library/counters.toml), each with a Safe and a Risky plan. They do not come from the data, and we have not tested which one wins more.

[How we count, and what we got wrong on the way](docs/METHODOLOGY.md) | [What the data sheets hold](docs/DATA_STUDY.md)

## How we built it
| Tool | What it did |
|---|---|
| **PyCharm** (JetBrains) | The project's IDE. Claude Code was connected to it through PyCharm's MCP server ([`.mcp.json`](.mcp.json)). Its built-in browser showed the app while we built the first screens, its inspections checked the finished code, and its run configurations are shared in [`.run/`](.run). |
| **Claude Code** (Opus 5.6) | Wrote and tested the code, with separate Claude agents as blind judges and critics. |

[The story of that build-and-critique loop](AI_SHOWCASE.md), including what it got wrong.

The app is Python's own web server, DuckDB, and plain JavaScript with SVG maps. It needs one package: DuckDB.
Minimaps and agent portraits are Riot's.

## Check our work
```sh
uv run pytest                              # 798 tests; 15 are skipped without the match data
uv run python scripts/check_five_casts.py  # rereads one raw feed with separate code
uv run python scripts/check_build.py       # compares the whole database with the raw feeds
uv run python scripts/check_tells.py       # works out every habit again, about a minute
uv run python scripts/check_views.py       # recounts Utility, its combos, Operator and the kill map for every team, map and side, and every page of Agents
uv run python scripts/check_kills.py       # recounts every kill, and compares K/D with GRID's own totals
uv run python scripts/check_report.py      # recounts the report's and Dashboard's totals, checks its sentences, and looks for names, notes and marks in what the AI would be sent
uv run python scripts/check_board.py       # recounts 200 What If boards from the raw feeds, about a minute and a half
uv run python scripts/check_roster.py      # recounts Roster's line-ups, and checks that setups use only what a five can play
uv run python scripts/check_import.py      # compares what Import reads in every VALORANT file with the organizers' sheets, about a minute
uv run python scripts/check_buys.py        # scores buy levels again; needs all eight leagues (build --all)
uv run python scripts/check_record.py      # compares results and economy charts with the sheets and raw feeds
```
`check_build.py`, `check_kills.py`, `check_views.py`, `check_report.py`, `check_roster.py` and `check_board.py` also take a league, such as `gc-na-2025`.
Other commands: `uv run c9hack study`, `build`, `league`, `tells`, `match` and `map`. Add `--help` to see what each needs.
Building this further? Run `git config core.hooksPath .githooks` first: it blocks match data from being committed.

## License
**The [MIT license](LICENSE) covers our own code and writing only.** It does not cover, and we cannot pass on any rights in:
- **The match data.** © GRID eSports GmbH and Riot Games, Inc. Ability supplements and tables © 2026 Cloud9 Esports, Inc. It is not in this repository. The app
  reads your own copy from the starter repo and works out every number when it runs, so no totals or fitted values ship with it.
- **Results made from the data:** the screenshots, and the counts and test scores in our documents and code comments. They are provided for hackathon
  demonstration only, under Section 4(b) of the data license.
- **Riot's pictures and other people's work.** [`NOTICE.md`](NOTICE.md) has the full list.

SCOUT ENGINE isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially
involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or
registered trademarks of Riot Games, Inc. The minimaps and agent portraits in `src/c9hack/static/riot/` belong to Riot Games
and are used with permission.

