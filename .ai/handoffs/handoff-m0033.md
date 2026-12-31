# Handoff m0033: a new kernel for the key search of a decode window

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31, on the Human User's word (number 4 of the profile, report m0029).

## Tier
2

## Objective
Prove on the cards that the new kernel gives answers that do not depend on the window, and measure what it brings in long conversations. Expected: about 1 ms less per window at 180,000 tokens (5 to 6%), nothing in short ones.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **New:** `engine/src/nemochonk/ncx/ncx_idx_window.cuh`, one kernel for each make, with the matrix units. Read its first comment. `NCX_IDX_MMA=0` brings the kernel of before back; that is "off" below, no setting is "on". `ncx idxbench` checks and times both on one card without a model.
- **Not yet run on any card.** Checked so far: right scores and equal bits for windows of 1 to 8 rows on the processor (`mixed_split/tests/idx_window_test.cpp`), both compilers, the stand-in suite.
- **On and off round differently.** An answer that differs between them is no fault by itself, as with `NCX_IDX_TILE` (m0030). A fault is: a wrong answer, or a difference between two runs that are both on.
- **The setting under test is `./nano triple-256k --fast --build keys`** (the Human User's choice of 2026-12-31): layers **13,14,13**, drafter on the 4070, one guess per window, early from 15%, `--zero-skip off`. Without `--fast` ("quiet"): 14,14,12, drafter on the last card, no overlap.
- **The second R9700 reached 108 C in this setting** (m0032). The temperature watchdog runs in every run.

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-keys` and `build-ncx-cuda-keys`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in groups `exact`, `wide` and `server`.
2. **The kernel alone,** on the 4070 and on each R9700: `ncx idxbench 20000`, `100000`, `182000`, `250000`. "rows with other bits than alone" must be 0 for the new kernel and the last line `ok`. **Otherwise stop here and report.** If the new kernel is slower than the old one on a make, go on and say so first in the report.
3. **Correctness,** `--fast`, on, temperature 0. Each pair identical, otherwise stop and report:
   - drafting on and off: the coding request and the file request of m0028, and `ncx_session.py run --start 180000 --turns 12`
   - `--fast` against `--fast --overlap-mtp off` (the same layers and drafter): the coding request, and 800 tokens behind a prompt of about 200,000
   - overlapped prefill on and off, 800 tokens behind the same prompt
   - `ident_wide`, 1,500 tokens, as in m0027, with the layers 13,14,13
4. **On against off:** the coding request and 800 tokens behind about 50,000, 100,000 and 200,000 tokens: identical, or the first token that differs. Then the 20 facts of m0030, on: how many are right?
5. **Speed by length:** `ncx_decode_speed.py run` at its usual lengths up to 200,000, `--fast --overlap-mtp off`, off and on. ms per window and tokens per window.
6. **Agent work:** the C++ replay (`--start 110 --limit 40`, as in m0031) with the timeline and `system_probe.py`, at least two minutes of cooling before each:
   - `--fast`: off, on, on, off
   - quiet: off, on
   - one R9700 alone as in m0031, on: once (it gets the kernel too, so the yardstick moves)

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no change of power limits, clocks or fan curves.
- `v47`, `win`, `draft` and the older builds are not changed, rebuilt or deleted; `nano`'s defaults stay.
- If the kernel is wrong on a card, do not repair it: report the output of `idxbench`.

## Hardware Test Budget
100 minutes. If time runs short, leave out the quiet pair of task 6, then task 5.

## Completion Criteria
Tasks 1 to 6, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** may the new kernel be on by default, yes or no, and what does it bring with `--fast` and in the quiet mode.
2. `idxbench` as one table over the three cards: old and new in microseconds at 1, 2, 4 and 8 rows, each length; errors; keys chosen otherwise.
3. Tasks 3 and 4 as tables.
4. Task 5: ms per window by length, on and off.
5. Task 6: thinking and tool calls in tok/s, tokens and ms per window, and **the time per window at equal rows and length** (a fit as in m0029, because every answer is another text); J/tok, power per card. The spread between equal runs. Quiet and `--fast` against one R9700. The highest hotspot of the second R9700 in every run.
6. RAM used and CPU utilization of the runs of task 6 (average, highest 10 seconds).
7. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
