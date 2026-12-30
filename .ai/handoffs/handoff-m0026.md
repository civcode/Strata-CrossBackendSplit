# Handoff m0026: why drafting changes an answer, then the rest of m0025

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
1

## Objective
Find which window size and which card make the answers of `v47` differ on `triple-256k` (report m0025). If windows of up to 8 rows are right, finish m0025 with that limit.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **The repository has a new name:** `civcode/Strata-CrossBackendSplit`. `git remote -v` in the working folder already shows it. The folder on the disk keeps its name.
- Branch `mistral/m9-strata-0.2.47`, `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree.
- **No test on a card has compared windows of more than 8 rows with single steps yet.** `ident2` stops at 8 rows. The 6-turn session of m0025 had long windows on both sides, so it shows that one card and two agree, not that either is right.
- Read in the code and not the cause, as far as reading can tell: the expert step and its sum (slices of 8), attention and its key search (slices of 8), the recurrent step and its commit, the residual write and read. The 16-row pass on the 4070 is new in 0.2.47 and looks right on paper, too.
- **New: `ident_wide`.** It writes 300 tokens in single steps, then runs the same tokens in windows of 1 to 32 rows, and compares every row bit for bit **on every card**. It says which window size differs and on which stage it begins. After a difference it starts again from a clean state; after 8 it stops. Tested on the stand-in, also with a planted fault.
  `python3 mixed_split/tools/ncx_session.py ident CONFIG.json` runs it with a run config, on the first 23,400 tokens of the session of m0025. Settings go in front: `NCX_IDENT_GRAPHS=1`, `NCX_IDENT_SIZES=2,5,3`, `NCX_R4_EXPERTS=0`. A value in the config's `env` wins over one in front, so look there first.
- Both stand-in checks of m0025 are corrected (the time check compares windows of equal length now; the other one had no guaranteed drafts).

## Tasks
1. **Without a card:** build `v47` again in its two folders (no other build). Same `build` in both. `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the whole stand-in suite. The engine's calculation has not changed, so the stored runs of m0025 stay valid.
2. **`ident`**, with the `triple-256k` config of m0025 (IQ3_XXS, drafter on the last card):
   - a) `NCX_IDENT_GRAPHS=1`, all sizes
   - b) `NCX_IDENT_GRAPHS=1 NCX_IDENT_SIZES=2,5,3,8,1,4,6,7`
   - c) only if a) or b) differs, the same run again with one change each: `NCX_IDENT_GRAPHS=0` (this changes the last card only); `NCX_R4_EXPERTS=0` if it begins on the 4070; `NCX_W2_COLSKIP=0` if it begins on an R9700
   - d) only if a) differs: one R9700 alone with IQ2_XS, all sizes
3. **The session of m0025** (14 turns, same options):
   - a) `v47`, drafting on, `NCX_SPEC_WIDE_T=8`, against the stored `trip-off.json`
   - b) `draft`, drafting on against off. This decides whether the difference is older than 0.2.47.
4. **Go on or stop:**
   - **2b without a difference and 3a identical:** go on with the open parts of m0025, task 3 from its third point, then tasks 4 and 5, **with `NCX_SPEC_WIDE_T=8` in every `v47` run.** Its comparison of 8 against the default is dropped.
   - **Anything else:** stop and report. If `draft` differs in 3b, say so in the first sentence: it is the daily build.
5. **In task 5 of m0025, also J/tok:** energy of the three cards over the replay divided by the written tokens, and the same for thinking and tool calls apart if the time stamps allow it. Say how it was calculated.

## Constraints
- One GPU job at a time; the Human User's server must be off: ask him, do not stop it. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- `draft` and all older builds are not touched, and `nano`'s default stays `draft`.
- Do not correct calculation code. A cause you see in the code goes into the report.

## Hardware Test Budget
70 minutes, what is left of m0025. Tasks 2 and 3 should need about 15. If time runs short, leave out the replay, then `--fast`.

## Completion Criteria
Task 4 decided, and its open parts of m0025 done if it says so; or a kernel message.

## Reporting
1. **First sentence:** which window sizes differ, on which card it begins, and whether `draft` has it, too.
2. The `IDENT_WIDE` lines of every run of task 2, complete.
3. Task 3 as a table: pair, identical or not, first token that differs.
4. If task 4 went on: points 1 and 3 to 5 of m0025's reporting, and J/tok.
5. The abnormal-state check with the kernel log.

No home paths, host or user names in the report.
