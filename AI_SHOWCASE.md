# How we built Tells with JetBrains tools

Only record what really happened. Failures and fixes make the best story.

| Date | Tool | What we asked | What came back | What we changed or rejected | Commit / screenshot |
|---|---|---|---|---|---|
| 2026-12-21 | Claude Code (outside JetBrains) | Starter docs and data guardrail | This kit; no app code | | |
| 2026-12-21 | Claude Code (Opus 5.6) | Phase 1: check the data sheets, read one match, draw one map, using our build-and-critique loop (blind comparison idea from [gpt-prompt-engineer](https://github.com/mshumer/gpt-prompt-engineer) by Matt Shumer, MIT) | All 23 sheet findings matched. Every cast in one match agreed with a separate raw read. Two blind judges compared three map designs: rounds per square won 9 comparisons, one map per ability 5, dots 0, with 4 ties | We tested the critic first: it caught 5 of 5 planted faults, with no false alarms on 2 clean copies. On the real build it found three faults: stray positions shrank the FlyQuest Red map, voided rounds inflated totals, and our fix for the first cut off part of Summit. All three are fixed, with tests. One of our own checks was also wrong and was corrected | Phase 1 commit |
