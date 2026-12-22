# Build-and-critique loop (Claude Opus 5.6, inside JetBrains Air or PyCharm)

The method comes from [gpt-prompt-engineer](https://github.com/mshumer/gpt-prompt-engineer) by Matt
Shumer (MIT): make several candidates, compare them in blind pairs, swap the order to cancel bias,
judge harshly, keep the winner. We run it with Claude subagents instead of its notebooks, which need a
paid API key and call an old model. To improve a single prompt, the person can run `/prompt-engineer`.

**One change matters most: facts are never decided by votes.** Tests and recomputed numbers decide
what is correct. Blind comparison only decides between options that are already correct.

You lead the loop for **one phase** of `docs/BUILD_PROMPT.md`. Read that file, `AGENTS.md`,
`docs/METHODOLOGY.md` and `docs/CRITIC_PROMPT.md` first. Do not run the notebooks, ask for an API
key, or copy their code.

## Which model does what
Pass `model` when you start a subagent.

| Work | Model |
|---|---|
| Leading the loop, building, judging (Step 3) and critique (Step 5) | `opus` (Opus 5.6) |
| Making one small candidate each (Step 2) | `sonnet` (Sonnet 5.6) |
| Simple lookups and lists, such as finding files or gathering test output | `haiku` (Haiku 5.5) |

Do not use Haiku to decide whether a number, a tell or a rule is right.

## Step 1. Set the tests before the ideas
Write to `derived/loop/phase-N/tests.md`:
- **Pass/fail checks** (6-10) from the phase's "Finished when" line and the traps in Part 1b. Each
  has a known right answer or a command that proves it.
- **Coach tasks** (3) for comparing options, such as "Find the habit to punish first, and say how
  sure we are". Include one with thin data.

Do not change these after seeing candidates. If a check proves wrong, say so and get the person's OK.

## Step 2. Compare three approaches, cheaply
Pick the **one decision** in this phase that is hardest to undo (examples: how zones are formed, how
tells are ranked, the Prep screen layout). If there is no real choice, skip to Step 4.

Make 3 truly different candidates. Keep each small: a one-page plan, a short script on one match, or
a rough screen with labelled sample data. Start one subagent per candidate, each told a different
approach and unaware of the others. Drop any that fails a pass/fail check.

## Step 3. Blind comparison
Use two fresh subagents as judges. Give them only the coach tasks and the candidates, labelled A, B
and C, with no author, history or favorite. The second judge gets them in reverse order.
- Each judge compares every pair on every coach task: better one or tie, plus one sentence of
  evidence. "Better" must be clear, not slight.
- Most wins across both judges is the winner. If the judges mostly disagree, call it a tie and take
  the simpler option. Do not report Elo ratings; three candidates are too few for them to mean much.
- Take at most one good idea from a losing candidate.

Show the person the result, then continue.

## Step 4. Build the winner
Build it fully, with tests. Run it. Look at it. Run every pass/fail check.

For maps, charts and screens: make visuals look better. Part 4 of `docs/BUILD_PROMPT.md` still sets
the style and its limits.

## Step 5. Critique
Start a fresh subagent with `docs/CRITIC_PROMPT.md` and the phase number. Tell it nothing about how
you think it went. It must not edit files.

**First time only: test the critic.** In a throwaway copy under `derived/loop/critic-test/`, make 8
small versions of the code: 6 with one planted fault each, 2 with none. Plant these faults:
1. side taken from `games.csv` instead of the round
2. several casts in one round counted as several rounds
3. a later match used when finding a tell
4. invalid maps included
5. the word "bought" for an Operator held at round start
6. a percentage shown without its round count

Give each to a fresh critic without saying whether it has a fault. Record caught, missed and false
alarms. If it misses any or raises a false "Must fix" on a clean version, improve
`docs/CRITIC_PROMPT.md` in general terms (never by listing the planted faults) and test once more.
Report both scores honestly. If this phase has no code for a fault yet, test it in a later phase.

## Step 6. Fix, then prove it got better
Fix every "Must fix". For each, add a test that failed before the fix. For screens, give a fresh
judge the old and new versions unlabelled, and keep the new one only if it wins or ties. Run the
critic again. **Stop after 2 rounds** and give the person anything still open.

## Step 7. Report and stop
- Pass/fail checks: passed, failed, not run
- Which approach won and why; what the critic caught; what is still open
- What the person should look at, and how to open it
- One new row in `AI_SHOWCASE.md` with true results only, crediting the method
- Files to commit, by name. Do not commit or start the next phase without the person's OK.

## Limits
- At most 3 candidates, 2 judges and 2 fix rounds per phase. Critic testing happens once.
- If you cannot start subagents, do not judge your own work. Stop at Steps 3 and 5 and give the
  person the exact text to paste into a new session.
- Everything in `derived/loop/` stays out of git.
