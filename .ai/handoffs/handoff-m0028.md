# Handoff m0028: is `v47` ready for daily use?

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Finish m0025 with the present `v47`: the open correctness pairs, prefill and decode speed, the replay and J/tok. And find out whether the spare-memory copy on the R9700s is worth its 15 GiB.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`, `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree. **No build:** the engine code has not changed since `9116ac30b002`.
- **Decision on m0027: `NCX_W2_COLSKIP` is accepted as "not comparable".** It adds the same products in another order. Answers are compared only with the same setting **and the same `hip-colw2: N/M` lines**, the same layers on the same cards and the same `NCX_R4_EXPERTS`.
- **New words (Human User):** *prefill* and *decode*, not "reading" and "writing". `./nano --overlap-prefill` was `--overlap-read` (the former name works). `ncx_writing_speed.py` is now `ncx_decode_speed.py`. Reports use the new words.

## Tasks
1. **Without a card:** `test_nano.py`, `test_ncx_tools.py`.
2. **The copy, measured by upstream's own test,** one process on the first R9700, IQ2_XS, options as in the one-card runs of m0027 (no split options): `strata-nemochonk colw2bench --model ... --ctx 8192`. It prints per kind of layer the time with and without the copy, the deviation (`relL2`) and `T1==T4`.
   - Expected: `relL2` below 1e-5 and `T1==T4 EXACT(0)` everywhere. **Otherwise stop and report.**
3. **Correctness, `v47` on `triple-256k`, temperature 0,** the coding request and the file request of m0027. Both sides of a pair with the same settings but the one named:
   - `NCX_W2_COLSKIP=0` on both sides: drafting on against off
   - `--overlap-mtp on` against off
   - `--drafter 4070` against the last card, both with `NCX_R4_EXPERTS=0`
   - one picture; two chats in turn; Ctrl+C during decode
   - Any difference: **stop and report,** with the `hip-colw2` lines of both sides.
4. **Speed on `triple-256k`,** `ncx_decode_speed.py` as in task 2 of m0024, with power per card:
   - in this order: `draft`, `v47`, `v47` with `NCX_W2_COLSKIP=0`, `v47`, `v47` with `NCX_W2_COLSKIP=0`, `draft`
   - then `v47 --fast --layers 13,15,12` (the layers `--fast` had in m0024)
   - prefill: the 102,850-token prompt of m0012, `draft` against `v47`, three times each
5. **The C++ replay** of task 3 of m0024 with `v47`, `triple-256k`, with `system_probe.py`. Tokens per window and the number of wide windows from the log (`ncx_decode_speed.py log`).
6. **J/tok** for tasks 4 and 5: energy of the three cards divided by the decoded tokens, prefill apart if the time stamps allow it; in the replay thinking and tool calls apart. Say how it was calculated.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No build is made, changed or deleted, and `nano`'s default stays `draft`.

## Hardware Test Budget
60 minutes. If time runs short, leave out `--fast` in task 4, then the second half of the replay.

## Completion Criteria
Tasks 1 to 6, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** may `v47` become the daily build, yes or no, and why.
2. Task 2: the `COLW2BENCH` lines, complete.
3. Task 3 as a table: pair, identical or not, first token that differs, `hip-colw2` lines.
4. Task 4 as one table: decode tok/s, tokens per window, ms per window, W per card, J/tok, by length and temperature; prefill in tok/s. **What does the copy bring in tok/s and J/tok,** and is it more than the scatter between two starts?
5. Task 5 beside m0024: decode for thinking and tool calls, prefill time, power, hotspot, fan in RPM and percent per card, J/tok.
6. The abnormal-state check with the kernel log.

No home paths, host or user names in the report.
