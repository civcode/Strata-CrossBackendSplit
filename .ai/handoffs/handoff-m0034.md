# Handoff m0034: the key search on the R9700s, read the keys in another way

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31.

## Tier
2

## Objective
Report m0033: the new kernel is right and much faster on the 4070, but on the R9700s it is no faster for windows of 1 and 2 rows, and `--fast` has mostly those. The likely reason is how it reads the keys. This build has two more ways to read. Find the fastest, and measure it in `--fast`.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- `ncx_idx_window.cuh`, first comment and the one of `k_idx_window_gfx12`: way 1 is the kernel of m0033, 2 reads whole keys into shared memory first, 3 does so only with the questions. **All compute the same sums, so all must give the same bits.** `idxbench` compares them.
- **Settings:** without any, the 4070 uses the new kernel and the R9700s the old one. `NCX_IDX_MMA=0`: the old one everywhere. `NCX_IDX_MMA_AMD=0..3`: for the R9700s alone.
- The setting under test is `./nano triple-256k --fast` (13,14,13, drafter on the 4070, one guess).

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-keys2` and `build-ncx-cuda-keys2`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in groups `exact` and `server`.
2. **`ncx idxbench`** on each R9700 at 20000, 100000, 182000 and 250000, twice each, and on the 4070 at 182000 once. The last line must be `ok`, "the same bits as new 1" `yes`. Otherwise stop and report.
3. **Choose the way for the R9700s:** the lowest sum of "with the choice of the best keys" over 1, 2 and 4 rows at 182,000 keys, mean of both cards. It counts only if it is not slower than the old kernel by more than 2% at 2 rows, at 100,000 and at 182,000. **If none does, the choice is 0** (old on the R9700s, new on the 4070). At equal results (2%) take the lower LDS use: 3 before 2.
4. **Correctness of the choice,** `--fast --build keys2`, temperature 0, identical in each pair, otherwise stop: `--fast` against `--fast --overlap-mtp off`, and drafting on and off; the coding request, and 800 tokens behind the 200,000-token prompt of m0033.
5. **Agent work:** the C++ replay (`--start 110 --limit 40`) with timeline and `system_probe.py`, two minutes of cooling before each:
   - `--fast`: all old (`NCX_IDX_MMA=0`), choice, choice, all old, choice, all old
   - one R9700 alone, all old, twice (see task 6)
6. **Without a card: why was one R9700 so fast in m0033?** Thinking 165.6 tok/s against 108.8 in m0031, the same setup but for the kernel. From the logs of both runs: tokens per window and accepted guesses (thinking, tool calls), number of thinking tokens, windows that copied text, and whether an answer repeated itself for long. Which of the two is the usual case? Task 5's two runs decide.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself (the second R9700 reached 108 C in this setting). Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no change of power limits, clocks or fan curves.
- No other build is changed, rebuilt or deleted; `nano`'s defaults stay. No repair of the kernel by the agent.

## Hardware Test Budget
90 minutes. If time runs short, leave out the third pair of `--fast`.

## Completion Criteria
Tasks 1 to 6, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** which way should the R9700s use (0 to 3), and what does the whole new setting bring with `--fast`.
2. `idxbench` as one table: old and every way, 1, 2, 3, 4, 5 and 8 rows, each length.
3. Task 5: thinking and tool calls in tok/s, tokens and ms per window, the fit at 2 and 4 rows and 180,000 tokens as in m0033, J/tok, power per card, highest hotspots, RAM and CPU. The spread of the equal runs. A gain within the spread of tok/s may still show in the fit; say which of both it is.
4. One R9700: what the yardstick really is, with task 6.
5. Task 4 as a table. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
