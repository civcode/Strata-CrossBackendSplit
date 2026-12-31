# Handoff m0034: where does the key search lose its time on an R9700?

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31. **Replaces the earlier m0034** (trying two more kernels); the Human User: "back to the drawing board for the R9700".

## Tier
2

## Objective
Find the cause before anybody writes another kernel. No model, no replay, no choice of a kernel: one diagnostic on each card.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **What report m0033 says on a second look:** the time divided by the bytes read is constant on the R9700s, about 450 GB/s with the old kernel and 310 with the new one, of 640 GB/s the card is rated for. On the 4070 the new kernel seemed to read 1,660 GB/s, which its memory cannot do: `idxbench` reads the same keys again and again, and they stayed in the cache. **Its times for the 4070 are too good for the real work.**
- **New:** `ncx idxladder [KEYS]` (`ncx_idx_ladder.inc`, read its first comment). It times every step alone: an empty kernel, reading in seven ways, the matrix steps without reading, the whole kernels, the choice of the best keys. Each with the same keys, with six sets in turn, and after 15 ms of rest.

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-keys2` and `build-ncx-cuda-keys2`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_ncx_tools.py`.
2. **How the AMD code is built,** without a card: the full compiler command for `ncx_kernels.cu` in the HIP build (optimization level, `-mcumode` or not, wave size, every `-mllvm`), ROCm, compiler and kernel driver version.
3. **State of the cards,** read only: memory error correction (ECC) on or off on the R9700s, power profile and performance level, the highest core and memory clock the driver lists.
4. **`ncx idxladder`** on each R9700 and on the 4070, at 20000, 100000, 182000 and 250000 keys, twice each. While it runs, sample core and memory clock and power of that card at least 10 times a second (sysfs, only reading) and note the clocks for "again", "other" and "rested" if they differ.
5. **Once more on the first R9700** at 182000 with `GPU_MAX_HW_QUEUES=1`, and once with `HIP_FORCE_DEV_KERNARG=1`. Only if a variable is known to this ROCm; otherwise leave it out and say so.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Kernel log after every task; stop at the first amdgpu or NVRM message. Temperature limit of `.ai/PROJECT.md`.
- No sudo. Nothing is configured: no clocks, no ECC, no power profile, no driver option.
- No other build is changed, rebuilt or deleted. No engine change, no new kernel, no tuning.

## Hardware Test Budget
30 minutes.

## Completion Criteria
Tasks 1 to 5, or a stop named above, or a kernel message.

## Reporting
1. **First: the ladder at 182,000 keys as one table,** first R9700 and 4070 side by side, all rungs, "other" and "rested".
2. The full output of every run in `.ai/runs/m0034/` (it holds numbers only).
3. In a few lines, what the numbers say to these questions, each with the rung that shows it:
   - What is the most an R9700 reads per second, and in which way? How far is the old kernel's reading below that, how far the new one's?
   - Do the matrix steps alone cost anything worth mentioning?
   - Is a whole kernel slower than its reading alone?
   - Does the first launch after a rest cost more, and do the clocks explain it?
   - Why does "then the choice" cost about 100 us after the new kernel and 50 after the old one (m0033)?
4. Tasks 2 and 3 as a list. Anything unusual there first.
5. The abnormal-state check with the kernel log.
