# Handoff m0020: the drafter on any card

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
The MTP drafter can run on the 4070 or the first R9700 (`./nano ... --drafter 4070`). Check that no answer changes, and measure what it does to speed, power and fans. **Comes after m0019.**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **New branch `mistral/m8-drafter-place`,** from `mistral/m7-write-ahead`: `git fetch origin`, a clean `git status`, `git switch mistral/m8-drafter-place`, `git pull --ff-only`. No new worktree. Report m0019 is not in it; use its best drafting settings as environment variables if it has any.
- **New build folders `build-ncx-hip-draft` and `build-ncx-cuda-draft`.** All older builds stay. Every `./nano` below gets `--build draft --port 8090`.
- **How it works** (specification, section 7, "The drafter on any card"; `ncx_drafter.inc`, `draft_link.hpp`): a process of its own, `draft-worker`, with the draft block, its cells and the output head. The host sends it commands through shared memory. It starts after the stages and refuses to start with less than 2.2 GiB free.
- **Without `--drafter` nothing changes:** the drafter stays in the host's process on the last card.
- On the 4070 its stage goes without the R4 cache then (`NCX_R4_EXPERTS=0`), so that 2.2 GiB stay free. That may make the 4070's own layers slower: see `stage 0 ... ms` in the log.
- The log: `[ncx] drafter: a process of its own on card ...`, and with `NCX_SPLIT_TIME=1` per request `[split] drafter: N steps, each X ms, and Y ms waiting for its card`.
- **Not tested on a card:** the real drafter in an engine without layers, on CUDA and HIP; two processes on one card; the memory it needs. With stand-ins: 359 checks.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py` (no other engine running), `ctest` of `mixed_split/`, and the stand-in tests into `out/handoff-m0020/fake` (359 `ok` lines).
2. **Builds** as in handoff m0015, into the two new folders. The same `build` in both, protocol 12, `"far_drafter":true`.
3. **It starts:** `triple-256k` with `--drafter 4070`, then `r9700-1`, and `two-128k --drafter 4070`. For each: free and used memory of every card before and after, the seconds the start takes longer, one short answer, the kernel log.
4. **Same answers,** temperature 0, against `triple-256k` without `--drafter`. Every answer must be identical; if one is not, stop and report the first differing token.
   - the coding request, the German text and the document question (21,249 tokens) of m0018, with `--drafter 4070` and with `r9700-1`
   - with `--drafter 4070 --write-ahead on`: the coding request and the 40-turn session
   - with `--drafter 4070`: `ncx_session.py` with `--chats 3 --start 20000 --turns 4`. After going back to a chat drafts must be accepted again.
5. **The drafter is as good there:** accepted of drafted tokens per request, for the last card, the 4070 and the first R9700.
6. **Speed:** the coding request and the German text, three times each, in turn: write-ahead off and on, each with the drafter on the last card, the 4070 and the first R9700. tok/s, ms per window, `stage 0` ms, the drafter's ms per step.
7. **Power and fans:** the ten coding requests of m0019 task 1, once per setting, two minutes of cooling down before each: write-ahead off and on, each with the drafter on the last card and on the 4070. Per card: power, fan in RPM and percent (average, highest 10-second average), hotspot; the sound meter if it is connected.
8. **Lost and ended:** `NCX_DRAFT_TEST_DIE=50` with `--drafter 4070`: the answer is still right, the log says `answers are written without it`, the next request works. Ctrl+C while it writes: seconds until all has ended, the drafter's process too; no signal 9; kernel log clean.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- Small corrections on this branch are allowed; repeat task 1 after any engine change.

## Hardware Test Budget
30 minutes. Builds, task 1 and cooling down do not count. If time runs short, leave out the first R9700 in tasks 5 and 6.

## Completion Criteria
Tasks 1 to 8, or a difference in an answer, or a kernel message.

## Reporting
1. **Builds** and corrections.
2. **Task 3:** a table of the memory per card.
3. **Same answers:** one line per request.
4. **Tasks 5 and 6:** one table.
5. **Task 7:** one table. The fan rule: is the second R9700's fan, as averages, at most 10% faster than the first one's?
6. **Task 8,** one line each.
7. **Abnormal-state check,** with the kernel log.
8. **Recommendation:** where should the drafter be for daily use, with write-ahead off and on? Would another placement of the layers fit better then?

No home paths, host or user names in the report.
