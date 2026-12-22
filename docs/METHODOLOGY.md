# Methodology (working draft)

**Problem.** Coaches scrub through footage by hand to find where opponents place utility
and hold with the Operator.

**What counts as a tell.** One team or player repeating one action, on one side, in one time
window. Map tells also have a zone. Team and player tells pool several maps, because a team
typically has only 2 maps of data on any one map (Game Changers NA 2026).

**Frequency.** Rounds where it happened / rounds where it *could* have happened (that agent
was played; for Operator tells, someone had an Operator). A round counts once.

**Ranking.** Low end of a 95% Wilson interval, so 5/5 does not outrank 40/45, minus the rate for
all other teams in the same situation, so ordinary play does not look like a habit. At least 5
occurrences.

**Held up.** Tells are found in earlier matches only, then counted in the newest ones.
- Held up: later rate is above the baseline and at least 70% of the earlier rate.
- Faded: anything lower.
- Not tested yet: fewer than 10 eligible later rounds.
- Thin evidence: fewer than 10 eligible earlier rounds.

The 70% and 10-round limits are our choices, fixed before looking at results. We report how many
tells held up across the whole league, whatever the number is.

**Limits.** Cast positions, not landing spots. Operator positions come from event samples, not a
continuous track. The feed does not say when a gun changes hands, so we follow a round-start holder
until they die, the round is won, or the first sign the gun is gone: their loadout value falls by 1,500
or more (Operator only), they hit someone with another primary weapon, or a full snapshot shows it
missing. An Odin costs too little more than a rifle for the first sign, so an Odin swap can be missed. We do not start again if
they get the gun back later in the round. Rounds in one match are not fully independent, so we also show the number of
matches. Rosters, patches and agent picks change. A tell shows what a team did, not why.
