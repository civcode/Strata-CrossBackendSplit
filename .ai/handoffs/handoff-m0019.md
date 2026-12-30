# Handoff m0019: noise of write-ahead in real work, and the drafting settings

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Two answers for the Human User: what `--write-ahead on` costs in noise and power while real answers are written, and whether other drafting settings make the split faster **without** write-ahead, so without more noise.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Branch `mistral/m7-write-ahead`:** `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree. **No build:** the ones of m0018 in `build-ncx-hip-write` and `build-ncx-cuda-write`. Every `./nano` below gets `--build write --port 8090`.
- **Known** (report m0018): write-ahead makes answers 8, 6 and 7% faster (code, German, JSON), the answers are identical.
- **Never tuned for the split:** `NCX_MTP_DEPTH` (drafts per window, default 3, 1 to 7) and `NCX_DCUT` (a draft less likely than this ends the chain, default 0.35). On the split a check window costs more than on one card, so longer drafts may pay.
- These settings change only how much is guessed. **At temperature 0 every answer must stay identical.**

## Tasks
0. **Read only, m0016's SIGKILL:** report m0018 says that the watchdog of the original `run_shutdown.py` sent a second interrupt when the client's exception set the shared error list. Quote the lines from `out/handoff-m0016/`. How long after the first interrupt could the second one come, and to which processes? (`server.py` ends the engine with SIGKILL on a second one.)
1. **Noise and power in real work:** ten different coding requests one after another, answers of 600 to 2,000 tokens, in the order off, on, on, off, each run from a fresh start, each after two minutes of cooling down. From the second request to the end of the last one, per card: power, hotspot, fan in RPM and percent (average, and the highest 10-second average); tok/s; energy per written token; the sound meter if it is connected. The answers off and on must be identical.
2. **Drafting, write-ahead off:** the coding request and the German text of m0018, one start per setting:
   - `NCX_MTP_DEPTH` 2, 3, 4 and 5, each with `NCX_DCUT` 0.35 and 0.25; 3 and 5 also with 0.5
   - then the default and the two best ones three more times each, in turn
3. **The same with write-ahead on:** the default and the best setting of task 2, three times each, in turn.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No engine changes.

## Hardware Test Budget
30 minutes. Cooling down does not count. If time runs short, leave out task 3.

## Completion Criteria
Tasks 0 to 3, or a difference in an answer, or a kernel message.

## Reporting
1. **Task 0:** the lines, and yes or no: does it explain the SIGKILL?
2. **Task 1:** one table, both runs of each. The fan rule: is the second R9700's fan at most 10% faster than the first one's, as averages?
3. **Tasks 2 and 3:** one table: tok/s (median and all), ms per window, drafts accepted of drafted, power of all cards.
4. **Abnormal-state check,** with the kernel log.
5. **Recommendation:** the drafting setting for daily use, and when write-ahead is worth it.

No home paths, host or user names in the report.
