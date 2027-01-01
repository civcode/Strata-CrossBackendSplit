# Handoff 0197

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01, on the Human User's word.

## Tier
2

## Objective
Does 1+2 (`c3df14-32`) write faster when text copied from the conversation is checked in windows of up to 8 tokens (`--spec 8`) instead of 5 (`--spec 5`, as setup writes it)?

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/copy-windows` (from `chat/keep-awake`). Not merged by the agent. Handoff 0188 stays on hold.
- **Only after handoff 0196 is finished and reported,** its series ended by itself, its last after-run check normal, and no engine or server running. Otherwise do not start: report.
- **What changes:** one start option. The drafter's own windows stay at 2 tokens (`--mtp-max-t 2`) in both. Where the text repeats an earlier stretch, such as code in an edit, the engine proposes what followed there, today at most 5 tokens at once; the limit of the pipelined windows is 8. Report 0163 tried longer windows only together with longer drafts of the drafter, which made thinking slower.
- **What to expect:** open. The engine learns what a window of each size costs and takes a long one only where it expects it to pay. Ordinary text should not change.
- **No engine is built, no engine code changed:** `out/handoff-0196/hip/strata` and `out/handoff-0190/cuda/strata`, in report 0196's configuration of its `off` runs. The keep-awake option is off in every run.
- **Checked without a GPU:** both scripts against a made-up server.

## Tasks
1. `python3 .ai/runs/0197-runner.py configs`. Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0197-runner.py series` (`touch out/handoff-0197/stop` ends it after the current run; never `systemctl stop`). An idle minute without a model, then in this order:

| Runs | What | About |
|---|---|---:|
| `copy-5-1`, `copy-8-1`, `copy-8-2`, `copy-5-2` | a Python, a C++ and a JSON text printed again with one small change, and one text with nothing to copy; one uncounted round and four counted ones in each run | 14 min |
| `replay-5-1`, `replay-8-1`, `replay-8-2`, `replay-5-2`, `replay-5-3`, `replay-8-3` | a replay each of `session-0156b` from its start, 54 requests, `--as-live --length own --sampling recorded` | 51 min |

3. `python3 .ai/runs/0197-runner.py tables > out/handoff-0197/tables.md`, then the report.
- **A run that fails** ends the series: report. Exit 4 in a `copy` run means that a request was not decoded in overlapped windows: it is named, and the series goes on if the after-run check is normal. Nothing is repeated or added because of a result. No waits between the runs.

## Constraints
- No code change, no build, no other run, no system setting. `STRATA_ENGINE_NICE` is not set. Setup and the defaults are not changed.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip` or `out/handoff-0196/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
90 minutes, above the default of 30. Expected: about 70.

## Completion Criteria
- The ten runs done and the tables made; or where it stopped and why.

## Reporting
- **First the rule, point by point.** It was fixed before the runs: 8 is recommended only if all four hold.

| Point | Holds if |
|---|---|
| tool calls, replays | more than 3% faster with 8 (means of three), and all three runs above all three with 5 |
| thinking, replays | not more than 3% slower with 8 |
| J/tok, replays | at most 2% higher with 8 |
| errors | none that the runs with 5 do not have |

- **Then the requests that copy text:** tok/s with 5 and 8, tokens per window, whether the answers are the same, and the text with nothing to copy. They show the best case, not daily use, and are not part of the rule.
- Replays: thinking, tool calls and "Prompts, average of all, tok/s" with the reading seconds, each on its own; never one overall decode value. Tokens per window. How far the three runs of the same length are apart. W by card, fans, J/tok with its footnote.
- **Expert slots and VRAM of each card with 5 and with 8:** longer windows need larger buffers. If fewer experts fit with 8, say so first.
- Prompt mismatches, failed requests, driver pauses, non-finite events, window or link errors, after-run checks.
- One PC, one session, four texts: say so. Numbers only; no home paths, host or user names.
