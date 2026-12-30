# Handoff m0027: the key search behind the difference, then the rest of m0025

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
1

## Objective
Show whether the new key search of 0.2.47 makes the answers of `v47` depend on drafting (report m0026), build the correction, and finish m0025.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`, `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree.
- **Suspect, found in the code:** every attention layer scores all earlier positions and keeps the best 2,048. Until 0.2.46 one kernel did this for 1 to 8 rows (`k_dsa_indexer_scores_vec`). 0.2.47 has a new one for 2 to 8 rows only (`k_dsa_indexer_scores_window`, in `ncx_dsa_prefill.cuh`). It promises the same numbers, but it adds in another order: 32 threads with 4 products each instead of 16 with 8. In the compiled code for the 4070 this is plain to see. In a simulation 39% of the scores differ in their last bits. Now and then another position then becomes the 2,048th.
- **Why it fits report m0026:** one row against two or more, any window size, only at some tokens, on NVIDIA and AMD, and not in `draft` (it does not have the kernel).
- **What does not fit yet:** the simulation with random data expects it about 15 times less often than measured. So it is a suspect, not a proven cause. Task 1 decides.
- **An answer to a question of m0026:** single steps do repeat. After each difference `ident_wide` went back and took tokens 208 and 251 in single steps, and the windows after them were clean. So it is one row against several, not the first pass against the second.
- **The R4 cache may be a coincidence:** without it the text changes, and the two tokens may never come up.
- **Off switch, no build needed:** `NCX_IDX_WIN=0` uses the old kernel for all window sizes. Single steps stay the same, so the text of m0026 comes up again, with the same tokens 208, 251 and 162.
- **Your message after m0026:** its proposed runs a) and b) are answered by the point on single steps, c) and d) are replaced by task 1. If task 1 is not clean, they come back (see there). Your point 7 is right: task 3 has real text now.
- **The correction** (split build only): one row uses the new kernel, too.

## Tasks
1. **Proof with the present `v47`,** `NCX_IDX_WIN=0`, `NCX_IDENT_GRAPHS=1`, all sizes, the R4 cache on as normal:
   - a) `ident` on `triple-256k`, as 2a of m0026
   - b) `ident` on one R9700 with IQ2_XS, as 2d of m0026
   - c) the 14-turn session, drafting on against off
   - All clean: the cause is shown, go on. **Any difference:** run the one that differs once more with `NCX_R4_EXPERTS=0` added (only a and c), and once with `NCX_IDENT_SIZES=1`. Then stop and report, with the `IDENT_WIDE` lines.
2. **Without a card:** build `v47` again (HIP and CUDA, no other build), the same `build` in both, `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in suite.
3. **The corrected `v47`, without the switch:**
   - a) `ident` on `triple-256k` and on one R9700, `--gen 1500`, all sizes
   - b) the 14-turn session, drafting on against off. **Both sides new:** single steps use the other kernel now, so stored runs of `v47` no longer compare.
   - c) **real text:** the coding request of m0018 and its German text, temperature 0, drafting on against off (`--spec 0` in the config's `args`)
   - Any difference: stop and report.
4. **The open parts of m0025:** its task 3 from the third point (with the comparison of `NCX_SPEC_WIDE_T=8` against the default, which is back in), then tasks 4 and 5. Windows at their default size.
5. **In the replay also J/tok:** energy of the three cards divided by the written tokens, and thinking and tool calls apart if the time stamps allow it. Say how it was calculated.

## Constraints
- One GPU job at a time; the Human User's server must be off: ask him, do not stop it. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task. The second R9700 alone reached 105 C in m0026: use the first R9700 for the one-card runs.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- `draft` and all older builds are not touched, and `nano`'s default stays `draft`.
- Do not correct calculation code. A cause you see in the code goes into the report.

## Hardware Test Budget
70 minutes. Tasks 1 and 3 should need about 12. If time runs short, leave out the replay, then `--fast`.

## Completion Criteria
Tasks 1 to 5, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** was it the key search, yes or no, and may `v47` become the daily build.
2. The `IDENT_WIDE` lines of tasks 1 and 3.
3. The pairs of tasks 1, 3 and 4 as a table: identical or not, first token that differs.
4. Speed, memory and replay as in points 2, 4 and 5 of m0025's reporting, and J/tok.
5. The abnormal-state check with the kernel log.

No home paths, host or user names in the report.
