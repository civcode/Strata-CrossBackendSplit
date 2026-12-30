# Handoff m0021: the drafter on any card, second try

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Repeat what report m0020 had to stop, with the cause of the illegal access removed: the same answers with the drafter on each card, then speed, power and fans.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Cause of the fault** (an error of the engine, not of the card): for 9 or more prompt rows at once the CUDA build unpacks a whole matrix, 18.9 MB, into a buffer that the loader sizes by the model's layers. The drafter's process has no layers, so 2 bytes were allocated. What lay behind it was overwritten.
- **Fix:** one line in `ncx_drafter.inc` (`e.wscratch_elems`). The HIP build does not use this buffer.
- **The stand-in card now checks memory:** every launch in the drafter's process must fit into its buffers. The old engine fails there with `a matrix unpacked for a batch of rows: 18874368 bytes ... only 2 are allocated`.
- **Branch `mistral/m8-drafter-place`:** `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree. Build `build-ncx-hip-draft` and `build-ncx-cuda-draft` again; all other builds stay.
- Everything else as in handoff m0020: `--build draft --port 8090`, the log lines, 2.2 GiB for the drafter.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_after_run.py`, `test_nano.py`, `ctest`, and the stand-in tests (359 `ok` lines).
2. **Is the 4070 well?** With the daily build: `./nano triple-256k --port 8090`, one short request, the kernel log. A new NVRM message here: stop.
3. **The drafter alone on the 4070:** `two-128k --drafter 4070` with `CUDA_LAUNCH_BLOCKING=1` (a fault then names its place), and four requests with prompts of about 15, 40, 300 and 5,000 tokens, 100 tokens each. The log must not say `answers are written without it`; drafts must be accepted. Kernel log. **Only if this is clean go on.**
4. **It starts in every place:** `triple-256k` with `--drafter 4070` and with `r9700-1`, without `CUDA_LAUNCH_BLOCKING`: the four requests of task 3, memory of every card, kernel log after each.
5. **Tasks 4 to 8 of handoff m0020,** as written there: same answers, drafts accepted, speed, power and fans, lost and ended.

## Constraints
- As in handoff m0020. The `hogged CPU` line is allowed: report count and time. **Any NVRM or other amdgpu message: stop.**
- Read the whole kernel log after every run. `after_run.py` now reports every `NVRM: Xid` line; before, it said `normal` (report m0020).

## Hardware Test Budget
30 minutes. Builds, task 1 and cooling down do not count. If time runs short, leave out the first R9700 in the speed runs.

## Completion Criteria
Tasks 1 to 5, or a difference in an answer, or a kernel message.

## Reporting
As in handoff m0020, with one line each for tasks 2 and 3.
