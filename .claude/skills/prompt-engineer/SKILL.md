---
name: prompt-engineer
description: Improve or write a prompt by testing several versions with Claude subagents and blind judges.
argument-hint: "[prompt file or task] [haiku|sonnet|opus] [candidates] [cases]"
disable-model-invocation: true
---
# Prompt engineer

Find out which version of a prompt works best by running them, not by guessing. The method is from
[gpt-prompt-engineer](https://github.com/mshumer/gpt-prompt-engineer) by Matt Shumer (MIT). This
version uses Claude Code subagents instead of API calls, so it needs no API key.

Request: $ARGUMENTS

Defaults: the prompt will be used by **opus**, with 2 new candidates and 4 test cases. If the request
gives a prompt file, that prompt also competes, as `current`. Stay at or below 4 new candidates and
8 cases unless the person asks for more.

| Job | Subagent | Model |
|---|---|---|
| Write candidate prompts | `pe-writer` | Opus 5.6 |
| Write test cases | `pe-cases` | Sonnet 5.6 |
| Run each prompt | `pe-runner` | the model that will really use the prompt |
| Mark true or false checks | `pe-checker` | Haiku 5.5 |
| Compare answers blind | `pe-judge` | Opus 5.6 |

This suits prompts that turn an input into a written answer. The runners only read and write files,
so a prompt that has to run code, tests or an app (such as `docs/BUILD_PROMPT.md`) cannot be tested
fairly here. If you are given one, say so and offer to test a part of it that can be.

## Steps
Run the script from the project root as `python3 ${CLAUDE_SKILL_DIR}/pe.py <step> <run-name>`. Start
subagents that do not depend on each other together.

1. **Set up.** Run `init`. Write `task.md` in the new folder: what the prompt is for, who reads the
   result, what a good result is, each variable and its meaning, and the current prompt if there is
   one. If an existing prompt has no variables, pick the part that changes between uses and make it
   one. Save the current prompt, with its `{{NAME}}` slots, as `candidates/current.md`.
2. **Write separately.** Start `pe-writer` and `pe-cases` together, so neither sees the other's work.
   Read `cases.json` and correct any check that is wrong or a matter of taste before anything runs.
3. **Say the cost.** Tell the person how many subagents steps 4-6 will use: candidates x cases
   runners, one checker per candidate, and 2 judges per case. If that is over 40, wait for their OK.
4. **Run.** `inputs` prints each input and output path. Start one `pe-runner` for each line. For a
   Haiku or Sonnet prompt, pass `model: haiku` or `model: sonnet` when you start it.
5. **Check.** Start one `pe-checker` per candidate, giving it `cases.json`, that candidate's answers,
   and output paths of the form `checks/<candidate>--<case>.json`. If a command can prove a check,
   run the command and correct the result.
6. **Judge.** `packets` writes two packets per case with the answers in opposite orders. Start one
   `pe-judge` for each packet, giving it only that packet and the same path ending in `.json`. Do
   not say which candidate is which or which is current.
7. **Count.** `score` counts votes and names the winner. Failed checks outrank votes. If it reports
   a bad file, run that subagent again; do not edit a verdict yourself.
8. **Report.** Show the table, why the winner won with one real example, and the winning prompt.
   Say plainly when the result is a tie or rests on few cases. Change the person's prompt file only
   after they agree.
