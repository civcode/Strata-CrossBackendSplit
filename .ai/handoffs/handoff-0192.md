# Handoff 0192

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-27, on the Human User's word.

## Tier
2

## Objective
Does a context setting of 128K instead of 256K make 1+1 with a 16 GB card faster? Four replays of the same recorded session. **The configuration is `11-16`** (one R9700, limited to 16 GB by the VRAM reserve, simulated; 14 layers and the drafter on the 4070), **not the default `c3df14-32`**: on 1+2 every expert is in VRAM already, so a smaller context has nothing to give there.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/context-128k` (from `release/mixed-split-preview`). Not merged by the agent. Handoff 0188 stays on hold.
- **Why it may help:** this setup keeps the whole context's K/V in VRAM (since report 0178), and the R9700 holds only about 5,000 of its 17,408 experts. Half the context frees about 1.4 GB there, room for about 800 more experts (calculated). On the 4070 all 7,168 experts are held either way.
- **What to expect:** in report 0179, 777 more experts on this setup went with prompts +5%, thinking +3% and tool calls +1%, one run each. So the writing speed may well end up undecided.
- **What it costs:** the longest conversation is halved. Whether anything changes in setup is the Human User's decision afterwards.
- **No engine is built, no code changed:** the engines are `out/handoff-0191/hip/strata` and `out/handoff-0190/cuda/strata`; the configuration is report 0179's `16-off` with only `--max-context` changed. `STRATA_MIXED_PF_PLAN` stays off, as setup writes it for 16 GB.
- **Checked without a GPU:** the runner's `configs`, `series` and `tables` on made-up files. The runs themselves were not tried.

## Tasks
1. `python3 .ai/runs/0192-runner.py configs`. It checks the source configuration, the engines' libraries and that the session fits into 128K. Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0192-runner.py series` (`touch out/handoff-0192/stop` ends it after the current run; never `systemctl stop`). An idle minute without a model, then in this order:

| Run | Context | Work |
|---|---|---|
| `128k-1` | 131,072 | `session-0156b` from its start, 54 requests, `--as-live --length own --sampling recorded` |
| `256k-1` | 262,144 | the same |
| `256k-2` | 262,144 | the same |
| `128k-2` | 131,072 | the same |

3. **After `256k-1`,** compare the first two runs in `tables`: the engine reports 131,072 and 262,144, "K/V streaming" is "no" in both, and the R9700 holds more experts at 128K. If one of these does not hold, touch the stop file and report: the runs would not test the question.
4. `python3 .ai/runs/0192-runner.py tables > out/handoff-0192/tables.md`, then the report.
- **A run that fails** ends the series: report. Nothing is repeated or added because of a result. No waits between the runs.

## Constraints
- No code change, no build, no other run. Setup and the defaults are not changed.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda` or `out/handoff-0191/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
45 minutes, above the default of 30. Expected: about 35.

## Completion Criteria
- The four runs done and the tables made; or where it stopped and why.

## Reporting
- **First the verdicts, as the script prints them.** The rule was fixed before the runs: a value differs if the means are more than 3% apart and both runs of one setting are above both of the other; otherwise it is undecided. Thinking, tool calls and "Prompts, average of all, tok/s" with the reading seconds; never one overall decode value. Answering only if it has 1,000 tokens or more.
- How far the two runs of the same setting are apart, for each value.
- Experts on the R9700 and the hit rate at both settings: did 128K bring the calculated 800 or so?
- **Power:** W by card and J/tok with its footnote, for both settings. Where the speeds are undecided, say what the power shows.
- Answers shortened to the context (they would make the 128K runs' work different), prompt mismatches, failed requests, driver pauses, non-finite events, after-run checks.
- It is a simulation on a 32 GB card, and one session: say so.
- Numbers only; no home paths, host or user names.
