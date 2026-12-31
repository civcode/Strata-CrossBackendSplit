# Handoff m0036: keep the R9700s awake between windows

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31.

## Tier
2

## Objective
The first kernel after a rest takes about half a millisecond on an R9700 (reports m0029, m0034). Find out when that starts, whether an empty kernel now and then avoids it, and what that brings with `--fast`. **All of it in this one handoff:** the diagnostic picks the setting, the replay judges it.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **The failed diagnostic of m0035 was a fault of the Chat AI:** on AMD the mark was written with a plain store, which the processor need not see before it waits for the card. Now it is an atomic store into coherent memory. `ncx restladder` counts the marks it did not see, says so and ends with 1.
- **New, off by default:** `NCX_KEEP_AWAKE_MS=X`. While a card waits for its next window during an answer, it gets an empty kernel every X ms. It works only with overlapped windows (`--fast`), on all three cards, on the thread that runs the windows. Without it the engine does what `keys3` does.
- The setting under test is `./nano triple-256k --fast` (13,14,13, drafter on the 4070, one guess).

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-awake` and `build-ncx-cuda-awake`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in groups `exact` and `write_ahead`, one after the other (`write_ahead` compares times and fails on a busy processor).
2. **`ncx restladder spin`** on every card, twice each. If it ends with 1 on an R9700, the column `ran` is worth nothing: go on with `returned` alone and say so.
   - **Choose X:** the longest period of the third table with which `returned` on both R9700s is at most 100 us above the value without a rest. Candidates 0.25, 0.5, 1, 2, 4.
   - **If no period does that: skip tasks 3 and 4** and report the tables. That is a result, not a failure.
3. **Correctness,** `--fast --build awake`, temperature 0, `NCX_KEEP_AWAKE_MS` X against unset: the coding request, and 800 tokens behind the 200,000-token prompt of m0033. Each pair identical, otherwise stop.
4. **Agent work:** the C++ replay (`--start 110 --limit 40`) with timeline and `system_probe.py`, `--fast --build awake`, two minutes of cooling before each: unset, X, X, unset, unset, X.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. The handoff text from the Human User releases the GPUs: do not ask before a run (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no changed settings of cards or driver.
- No other build is changed, rebuilt or deleted; `nano`'s defaults stay. No repair of the engine by the agent.

## Hardware Test Budget
75 minutes. If time runs short, leave out the third pair of task 4.

## Completion Criteria
Tasks 1 to 4, or task 2 without a usable period, or a stop named above.

## Reporting
1. **First sentence:** does keeping the cards awake make `--fast` faster, yes or no, and by how many ms per window.
2. `restladder` for both R9700s and the 4070 side by side: from which rest on the first kernel gets slow, how long before the end an empty kernel must be sent, which period avoids it, and X.
3. Task 4 as one table: thinking and tool calls in tok/s, tokens and ms per window, J/tok, power per card, highest hotspots, sound level if the meter is on. **The fit at 2, 3 and 4 rows and 180,000 tokens as in m0035 decides,** because it does not depend on the text; tok/s are shown beside it. The spread of the equal runs.
4. Task 3 and the abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
