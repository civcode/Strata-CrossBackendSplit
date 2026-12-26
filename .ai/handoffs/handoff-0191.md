# Handoff 0191

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-26, on the Human User's word. The third way of reading in the test is Claude Fable 5.2's idea (`review-0190-nonfinite.md`).

## Tier
2

## Objective
Find out where report 0190's non-finite logits come from: repeat the pattern of that request 1,200 times on 1+2 (`c3df14-32`), three ways in turn, with an engine that looks for the first bad values when it happens.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `feat/nonfinite-check` (from `feat/front-prompt-plan` with report 0190). Not merged by the agent. Handoff 0188 stays on hold.
- **Why it matters beyond the switch:** report 0132 lists 36 events after a checkpoint restore, most of them on plain Strata on AMD cards, all detected at the same place (5 tokens before the prompt's end). Their cause was never found. What is known and suspected is in `report-0190-nonfinite.md`.
- **The new code** (`finite_check.hpp`, `nf_report` in `generate.cpp`, inside `STRATA_MIXED_SPLIT`): when the guard for non-finite logits fires, the engine counts the bad values in what it still holds in RAM: every checkpoint's running state per local stage (0: layers 14-31, 1: layers 32-47), the front stage's rows of the last two chunks, and the last stage's final rows. Only then, so it changes no timing before. `STRATA_MIXED_NF_CHECK=3` does it once after the third prompt too, to show that a healthy state has none.
- **Checked without a GPU:** both type-checks, `mixed_split_tests`, pytest (167), `check_off_is_vanilla.py` (13 of 13), the client against a made-up server. **No engine was built.**

## Tasks
1. The CPU checks here: the seam library's `ctest`, `python3 -m pytest mixed_split/tests` (167), `python3 mixed_split/tools/check_off_is_vanilla.py`.
2. **Build the HIP engine** into `out/handoff-0191/hip` with the options of handoff 0190's. The CUDA engine stays report 0190's (`out/handoff-0190/cuda`), nothing in it changed. A compile error in the new lines may be fixed if the fix does not change what the code does; name it. Anything else: stop and report.
3. `python3 .ai/runs/0191-runner.py configs out/handoff-0191/hip/strata`. Exit 3: stop and report.
4. **The run,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0191-runner.py run`. 400 rounds; a round is one timed request each way, with a short untimed one before each. **It goes on after an event and ends after 400 rounds,** whatever comes out. Exit 4 (another number of tokens than planned) or a failed run: report, do not repeat.
5. `python3 .ai/runs/0191-runner.py tables > out/handoff-0191/tables.md`, then the report.

## Constraints
- No other code change, no other run. Setup and the defaults are not changed.
- **Never delete `out/handoff-0176/clone`.** Nothing in `out/` is deleted.

## Hardware Test Budget
45 minutes, above the default of 30. Expected: about 30. The build is not counted.

## Completion Criteria
- The engine built, the run done with 400 rounds, the tables made; or where it stopped and why.

## Reporting
- **First: how many events each way,** in the timed read and in the request before it, and whether the healthy state showed none.
- For every event the block of the tables: which parts had bad values, and the first layer. How to read it:

| Bad values in | Where it began |
|---|---|
| the checkpoint the request went back to (pinned) | before this request |
| only the checkpoint after the read | the restore or the read; the local stage says on which card, the front stage's rows say whether they already came in bad |
| none of them | later: the prompt's last tokens, the copying back of the experts, or K/V cells |

- What the ways say: events in `cut` and not in `today` point to the switch. Events in `today` and `cut` and none in `cut-batched` point to the prompt windows. Events in all three leave the read, the restore and the copying back open. If there are few, give the numbers and no conclusion.
- No events at all: say so. 400 reads without one mean fewer than about 1 in 130 that way.
- The reading time of each way, driver pauses, errors, the after-run check.
- Numbers only; no home paths, host or user names.
