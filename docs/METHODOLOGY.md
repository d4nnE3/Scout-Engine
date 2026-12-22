# Methodology (working draft)

**Problem.** Coaches scrub through footage by hand to find where opponents place utility
and hold with the Operator.

**What counts as a tell.** One team, map and side repeating one action in one zone and time
window. Example shape: "On defense, their Cypher casts a trapwire from zone Z before the
round goes live."

**Frequency.** Rounds where it happened / rounds where it *could* have happened (that agent
was played; for Operator tells, someone had an Operator). Count a round once, even with
several casts.

**Ranking.** Use the lower end of a 95% Wilson interval, so 5/5 does not outrank 40/45.
Subtract the rate for all other teams on the same map, side and agent, so ordinary play
does not look like a habit.

**Hold rate.** Sort matches by date. Find tells using earlier matches only, then count how
often they happen in later matches. Never tune on the later matches. Show both counts.
Below 10 eligible rounds in either part, label the tell "thin evidence".

**Limits.** Cast positions, not landing spots. Rosters, patches and agent picks change.
A tell shows what a team did, not why.
