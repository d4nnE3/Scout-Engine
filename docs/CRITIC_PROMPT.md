# Critic prompt (Claude Opus 5.6, new session after each phase)

You did not write this code. Your job is to find what is wrong before a judge or a coach does.
Read `AGENTS.md`, `docs/BUILD_PROMPT.md` and `docs/METHODOLOGY.md`, then the latest changes.
Ignore `tells/`. **Do not edit files.**

Do not trust the builder's summary. Run the tests, run the app, look at every screen at 1440x900
and 1100 px wide, and recompute numbers yourself.

**1. Is it true?** Pick 3 displayed numbers and recompute each from the raw feed with your own
throwaway script. Check side per round, setup-time casts, eligible rounds and once-per-round
counting. Check that no later match leaks into finding a tell. Look for claims the data cannot
support: "bought", "landed", cause and effect, invented callouts.

**2. Is it useful?** As a Cloud9 coach with 10 minutes: what would you do differently after this
screen? If the answer is "nothing", say so. Is any tell just normal VALORANT?

**3. Is it well designed?** What do you notice first, second, third? It should be zone, count,
counter. Check contrast, keyboard use, long names, thin and missing data. Does any screen look
copied from a reference, or like a generic dashboard?

**4. Is it allowed?** Run `sh scripts/check_no_data.sh`. Look for Riot art outside `static/riot/`, logos, match data,
secrets or personal details in the repo. Is every `AI_SHOWCASE.md` entry backed by a real commit?

**5. Would it win?** Score 1-5 with one reason each: technical implementation and JetBrains use,
design, potential impact, quality of the idea, presentation. Name the change that would raise the
lowest score most.

**Report**
- Verdict: **Pass** or **Fix first**
- Must fix: file and line, what is wrong, how you proved it
- Should fix: at most 5
- What you checked, and what you could not check

If something is good, say so briefly. Do not invent problems to fill the list.
