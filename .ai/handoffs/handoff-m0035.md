# Handoff m0035: the repaired key search in real work, and the wake-up of the R9700s

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31.

## Tier
2

## Objective
1. Report m0034 found the cause of the slow search: loads that touch 16 keys at once get 210 GB/s, whole keys in a row 615. Way 2 reads that way and is within 7 to 13% of the reading alone. Prove its answers and measure what it brings with `--fast`.
2. An R9700 takes about half a millisecond for the first kernel after a rest. Find out when that starts, and whether an empty kernel sent in time avoids it. **Only measured here, nothing is built on it yet.**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **New defaults of this build:** the 4070 uses the new kernel, the R9700s its way 2. `NCX_IDX_MMA=0`: the old kernel on all cards, "old" below. All ways give the same bits, so what m0033 proved for way 1 should hold.
- `ncx restladder [spin|block]`: read the first comment of `ncx_rest_ladder.inc`.
- The setting under test is `./nano triple-256k --fast` (13,14,13, drafter on the 4070, one guess).

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-keys3` and `build-ncx-cuda-keys3`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in groups `exact` and `server`.
2. **`ncx idxbench`** at 20000, 182000 and 250000 on every card: the last line `ok`, and on the R9700s "the same bits as new 1: yes". Otherwise stop and report.
3. **`ncx restladder spin` and `block`** on every card, twice each. On the first R9700 once more with `HSA_ENABLE_INTERRUPT=0`. Sample the power of the card during the third table (a kernel every few ms) against a rest without kernels, if the sampling can tell them apart.
4. **Correctness,** `--fast --build keys3`, temperature 0, each pair identical, otherwise stop: `--fast` against `--fast --overlap-mtp off`, and drafting on and off; the coding request, and 800 tokens behind the 200,000-token prompt of m0033. Then the 20 facts.
5. **Agent work:** the C++ replay (`--start 110 --limit 40`) with timeline and `system_probe.py`, two minutes of cooling before each:
   - `--fast`: old, new, new, old, new, old
   - quiet (`./nano triple-256k --build keys3`): old, new
   - one R9700 alone, new: twice
6. **Without a card: why was one R9700 so fast in m0033?** Thinking 165.6 tok/s against 108.8 in m0031. From the logs of both runs and the two of task 5: tokens per window and accepted guesses for thinking and tool calls, the number of thinking tokens, windows that copied text, and whether an answer repeated itself for long.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself (an R9700 reached 107 C in m0034, 108 in this setting). Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no changed settings of cards or driver.
- No other build is changed, rebuilt or deleted; `nano`'s defaults stay. No repair of a kernel by the agent.

## Hardware Test Budget
110 minutes. If time runs short, leave out the third pair of `--fast`, then the second run on one R9700.

## Completion Criteria
Tasks 1 to 6, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** may the new search be the default on all cards, yes or no, and what does it bring with `--fast`.
2. Task 5 as one table: thinking and tool calls in tok/s, tokens and ms per window, J/tok, power per card, highest hotspots. **And the fit at 2, 3 and 4 rows and 180,000 tokens as in m0033**, which does not depend on the text. The spread of the equal runs. Expected from `idxladder`: about 0.5 ms less at 2 rows and 1.3 at 4.
3. `restladder` for the first R9700 and the 4070 side by side: from which rest on does the first kernel get slow, how long before must an empty kernel be sent, how often must one run to avoid it, and is it the card or the way the processor waits?
4. One R9700: what the yardstick really is (tasks 5 and 6), and quiet and `--fast` against it.
5. Tasks 2 and 4 as tables. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
