# Prompt: give the coach control

Run this in Claude Code from the project folder, one phase at a time:
`Read docs/COACH_CONTROL_PROMPT.md and do Phase 1.`

---

SCOUT ENGINE shows a coach what the data says. This work lets the coach add what they know and want: how much risk to take, which
habits to believe, and what each of their players can play. The app should strengthen a coach's judgement, not replace it.

The hackathon closes on **January 12, 2027 at 2:00pm EST**, and the owner's video has to show the finished app. Add nothing new
after January 8. Phase 1 matters most, then 2, then 3. Do Phase 4 only if the others are finished.

Read `AGENTS.md`, `docs/METHODOLOGY.md` and `README.md` first, then open the app (`uv run c9hack app`).

## Where the ideas come from

The owner shared a chat with these ideas. What happens to each:

| Idea | What we do |
|---|---|
| A slider from safe to risky | Phase 1, on "Suggest setup" |
| Backup plans | Phase 1, Plan B |
| The data should meet the coach's intuition | Phase 2, the coach's own call on each habit |
| Skill of each player on each agent | Phase 3, ratings the coach types |
| Six players for five places | Phase 3, Line-up |
| Notes about their own team | Phase 3, a note for each player |
| A roster with earlier data | Phase 3, once the organizers agree |
| How agents' plans fit together | What If already counts rounds that had everything on the board. Phase 4 adds what the opponent casts together |
| New matches analyzed right away | Already there: Import reads a match's GRID file |
| Uploading videos | Not building. The app counts GRID match files and cannot read video |
| Secure data | "Private data" below |

## Rules for every phase

1. **Never mix the coach's input into a count.** The slider, a mark or a rating may choose or reorder what is shown. It never changes
   a count, a normal rate, a verdict or the league's numbers. Label it as the coach's, beside what the app says.
2. **With nothing set, every answer is the same as today.** Before you change anything, save today's answers for every team, map and
   side in Game Changers NA 2026, and compare at the end of each phase.
3. **AI stays behind its two buttons.** Names, notes, marks and ratings are never sent. They may decide which evidence or options are
   sent, and nothing more.

**Private data.** Phases 2 and 3 save what a coach types. Build this first, with its tests:
- One file, `derived/private.json`, written the way `signin.Gate.create` writes the account: readable by this computer user only,
  and written whole before it is moved into place.
- Only a signed-in account may read or change it. Today every `/api/` address also answers the demo: `server.py` refuses only when
  `who()` is `None`, and the demo is `""`. So this needs a check of its own.
- Each demo session gets its own empty copy in memory, gone when the app stops. Judges use the demo, so everything must work there.
- `Answers.kept` is shared by every session. Never put anything of the coach's in it.
- Changes come by POST, with the same Origin check as sign-in. Nothing the coach typed goes in the address, a log or an error.
- A "Delete my data" button removes all of it.
- The README says it plainly: this never leaves the computer, and it is not encrypted, so anyone who can open this computer user's
  files can read it. Do not call it "secure".

## Phase 1: Safe to Risky, and Plan B

Both go on What If, inside the Setup box, with "Suggest setup". What If keeps exactly two boxes.

### The slider
Five stops, "Safe" at one end and "Risky" at the other. The middle is today's order, and gives exactly today's picks.

- **Risk means the first fight.** Count the rounds in which that agent, seen in that place, was the killer or the victim of the first
  kill from the start of that part of the round on. It is out of the same rounds the place's wins are out of. `board.load` already finds
  that kill for each side; this needs the two agents as well. For later parts say "next fight", as Info does with kills.
- **Order places by** the low end of the interval for wins, as now, plus r times the share of first fights. r goes from -1 (Safe) to
  +1 (Risky) in steps of a half.
- The five agents stay the same, abilities keep today's order, and a place must still have won at least as often as normal.
- Each place shows both counts: "won 46/67, first fight 9/67".
- Moving the slider updates suggestions already on screen, from our own counts. Only the button asks the AI. With a key set, offer
  the AI the two places for each agent that rank highest at that stop, and all of them in the middle.
- Keep the stop in the address and in saved boards. It must work by keyboard.

**What it can and cannot promise.** Checked on December 31, 2026 with a throwaway script. Places were picked from the oldest 60% of
matches and counted in the next 20%, in the six larger leagues. The newest 20% were not read.

| | Safe end | Risky end |
|---|---|---|
| First fights, in the matches they were picked from | 15 to 16% | 21 to 22% |
| First fights, in the later matches | about 17% | 18 to 20% |
| Rounds won in the later matches, NA 2026 | 51.2% | 51.0% |

The two ends chose different places on 749/814 boards in NA 2026. But most of the difference in risk was gone in later matches, and
neither end won more. So the slider is the coach's taste, not a forecast. Say what happened in past rounds. Never say a setup is safer or
will win more.

Then test it properly. Write down the method and what counts as passing before you look, and run it once on the newest matches of every
league, the way `analysis/board_test.py` does. Put the result in `docs/METHODOLOGY.md`, whatever it is. If it does not pass, keep
the slider and say so beside it in one short line.

### Plan B
What the team switches to when the opponent does something else.

- **The same five agents,** because agents are fixed for the whole map. Each stands somewhere other than in Plan A. An agent with
  no other counted place stays where it is, and its card says "Stays".
- **Count it in the other rounds:** those where the opponent played the agents on the board, but nothing the coach placed for them
  happened. With nothing of theirs on the board, use the same rounds as Plan A.
- One line says when to switch, such as "Switch if Viper's Toxic screen does not come from B Site."
- "Plan A" and "Plan B" are two buttons in the same row, and the map and cards show one plan at a time. "Place all" places the one shown.
- It follows the slider. It always comes from our own counts, so one press never costs two AI requests.

Checked with 276 of Prep's habits in NA 2026, each placed on a board: all five agents had another counted place for 138, at least
four for 183, and none for 6.

**Done when:** the middle stop gives today's picks on every board, and `scripts/check_board.py` recounts first fights and Plan B from the
raw feeds for its 200 boards and agrees.

## Phase 2: the coach's call

On Prep, an opened habit gets two buttons, "Plan for it" and "Skip it", and one line for a note. Opponents only, not Us.

- The card shows the coach's mark beside the app's verdict. "Held up" still says "Held up".
- "Plan for it" puts the habit under "Plan first", even when the app would not. Any doubt the app has stays on the card.
- "Skip it" moves the habit to a last group, "Skipped", and the app's next choice leads.
- The Dashboard and the Report follow. The Game plan starts with planned habits and leaves out skipped ones. Evidence keeps them all.
  A note prints under its Game plan line as "Your note".
- Save a mark under the league, team, side, map and the habit itself (`tells.Habit`), not its number in the list. Zones are drawn and
  numbered again when matches are added (`zones.load_zones`), so save a point inside the zone and find the zone from that.
- A mark whose habit is no longer listed is kept, and shows again if the habit returns.

**Done when:** tests show that the demo cannot see the account's marks, that two demo sessions cannot see each other's, and that a mark
survives a new numbering of zones. `scripts/check_report.py` finds no note or mark in what the AI would be sent.

## Phase 3: Roster

"Roster" is a button beside Import, not a tab. At 1280 px wide the top bar has about 129 px free.

**Players.** Up to eight. Each has a name, a rating from 1 to 5 on the agents they play, and one line for a note.
- 5 is their best agent, 3 means "would play it in a match", and blank means no.
- Draw a rating as five small marks. Never write "4/5": everywhere else in this app that is a count.
- The app never fills in, averages or predicts a rating.
- "Load example" adds six made-up players, marked "Example" on the screen, so a judge can try the page.

**Line-up.** For one map, every five the roster allows. Six players give six.
- For each five: the most-played line-up of agents on that map it can fill with everyone rated 3 or more, who plays what, and how many
  of the line-ups played there it can fill. On Haven teams used 24 different line-ups in 72 team maps, the top five of them in 36.
- When it cannot fill the most-played one, name what is missing: "Nobody here is rated 3 or more on Viper."
- Order them by the lowest rating in the line-up, then by the total, and say so. Show the first six, and how many there are.
- Never call a five the best, and never show a win chance for one. Both Cloud9 teams have exactly five players in our data, who
  played every map (21 and 45), so no count compares them with a sixth.
- The coach can choose one as "Our five". Suggest setup then uses only agents those five can play, one each, and every card names the
  player. With none chosen, What If works as it does today.

**Earlier matches.** Build this part only when the owner says the organizers have agreed. Section 3(e) of the data license says not to
"combine the Data with other data in order to identify, profile or contact any individual". A coach's rating beside that player's counts
may be exactly that. Until then, nothing on this page links to a player in the data.
- The coach finds a player by name in the chosen league and links them. Beside each agent, show the maps, rounds and rounds won with it,
  whichever team they played for.
- Each season has its own line and is never added to another. Four of Cloud9 GC's five have 31 to 46 maps with earlier teams.
- With no rounds on an agent, say "No rounds in our matches", not 0%.

**Done when:** a test with six made-up players gives the line-ups worked out by hand, and the page works with an empty roster, with five
and eight players, and when nobody can play a needed agent.

## Phase 4: Combos

On Utility, one box named "Combos": two abilities from two agents of that team, cast within 3 seconds of each other after the round starts.

- Count the rounds with both, out of rounds where both agents were played, beside the same count for other teams.
- List a pair only by the rules for a habit: at least 5 rounds, and the low end of the 95% interval above the other teams' rate, which
  needs 20 rounds from at least 2 teams. Without that, Omen's smokes would seem to go with everything, because he casts them so often.
- Say "cast within 3 s of each other". Do not say it was planned, or that it works.
- Pressing a pair shows both casts on the map.

In NA 2026, 168 of 290 team, map and side choices have at least one pair in 5 rounds and 2 matches, before other teams are compared.

**Done when:** a separate script recounts every pair shown for one league and agrees.

## Not building

- **Video.** Nothing here reads footage. The match files hold clock times, so opening the coach's own recording at a round could come later.
- AI anywhere new, or a chatbot.
- A skill score worked out from match data, a ranking of players, or a win chance for a line-up.
- Hosting, sharing or syncing.
- Encryption, unless the owner asks. It needs a new package, and a forgotten password would lose the roster for good.

## How to work

- Do one phase, then stop and report what works, what does not, and what you left out.
- Follow `docs/LOOP_PROMPT.md` for one choice only: the layout of the Roster page.
- Add tests for all counting. Run the full test suite and the check scripts at the end of each phase.
- Look at every changed screen at 1440 and 1280 px wide, in Chrome and in WebKit (Safari's engine), in the demo and signed in.
- Update `AGENTS.md` with the new rules and pages, then `README.md`, `docs/METHODOLOGY.md` and `docs/SUBMISSION.md`. Add a row to
  `AI_SHOWCASE.md` with true results only. Leave `docs/VIDEO_SCRIPT.md` alone, and tell the owner if a line in it is no longer true.
- If something here conflicts with the data or with `AGENTS.md`, say so and show the evidence.
- Commit or push only when the owner asks.
