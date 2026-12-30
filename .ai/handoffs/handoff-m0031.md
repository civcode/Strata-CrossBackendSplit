# Handoff m0031: how many guesses per window, and when to start early

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30. **Runs as part A of handoff m0032, not by itself.**

## Tier
2

## Objective
Find the best setting for overlapping windows in agent work, thinking and tool calls apart. Nano's `--fast` brings tool calls 10% and thinking nothing (report m0029).

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`. `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **Settings** (environment, passed on by `./nano`), each one number, or two: while thinking, for the rest.
  - `NCX_OVERLAP_DRAFTS` (new): the drafter's guesses per window, at most, also in the windows started early. Without it up to 3 in a normal one, more in an early one. Copied text is not limited, and may follow two or more guesses.
  - `NCX_WRITE_AHEAD_MIN` (0.3): how likely everything must be right before the next window starts early.
- **From m0029:** a right early window saves about 10 ms, a wrong one costs 2.1 ms while thinking and 0.1 ms in tool calls. Only 10% of the thinking windows start early. **From Flash Next (report 0163):** one guess per window was best for thinking (114 against 103 tok/s with three), three for tool calls.
- Every guess is checked, so the answers must not change.
- **`--zero-skip off` in every run** (the Human User, 2026-12-31), on both sides of every pair, the one R9700 too (`NCX_W2_COLSKIP=0`). See handoff m0032.
- **New since m0030:** with builds of Strata 0.2.47 `./nano` sets `NCX_DSA_FILTER=0`, `NCX_IDX_TILE=64` and `NCX_R4_EXPERTS=0` by itself. Values given in the shell win.
- **Why m0030's answers differed below 128K (Chat AI, from the source, not yet proven):** not the search. The larger blocks take 48 MiB more on the 4070, and with that the room for the smallest second form of its experts (64 of them, about 230 MiB) was gone. The report's memory table shows it: 180 MiB more free with the switches on. That form rounds differently (report m0022).

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-win` and `build-ncx-cuda-win`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in group `write_ahead`.
2. **Correctness,** temperature 0, `triple-256k --fast --build win`, the coding request and the file request of m0028: without the new setting, with `NCX_OVERLAP_DRAFTS=1 NCX_WRITE_AHEAD_MIN=0.15`, and with `NCX_OVERLAP_DRAFTS=1,3 NCX_WRITE_AHEAD_MIN=0.15,0.05`. All identical, otherwise stop and report.
   - **Proof for m0030:** its requests of about 2,000, 50,000 and 100,000 tokens, `triple-256k --build v47`: as `./nano` starts it now, against `NCX_DSA_FILTER=1 NCX_IDX_TILE=16`. `NCX_R4_EXPERTS=0` on both sides, check it in the config. Expected: identical. If not, report the first token that differs and go on.
3. **The replay of m0029** (`--start 110 --limit 40`), `--fast`, each from a fresh start with the timeline (`ncx_profile_run.py`) and `system_probe.py`, in this order:

   | Run | `NCX_OVERLAP_DRAFTS` | `NCX_WRITE_AHEAD_MIN` |
   | --- | --- | --- |
   | `ref-1` | - | - |
   | `early` | - | 0.15 |
   | `one` | 1 | 0.15 |
   | `two` | 2 | 0.15 |
   | `mixed` | 1,3 | 0.15,0.05 |
   | `default` (without `--fast`) | - | - |
   | `ref-2` | - | - |
4. **One R9700 alone, the yardstick:** the same replay on the first R9700 with the HIP engine of the same build, the one-card config `out/handoff-m0001/nano-hip.json` as a copy (the file itself stays as it is), no split, 256K context, the engine's own defaults. If it does not start with 256K, the largest context that holds the replay's conversations; if none does, say so and leave it out. The goal of the Human User: every setup with more cards is at least as fast as one, as the overlapped ones were with Flash Next.
5. **The best one again,** and `ref-3`, if the best is more than 3% ahead in thinking or tool calls.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself (the second R9700 reached 106 C with `--fast` in m0029). Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- `draft`, `v47`, `prof` and the older builds are not changed, rebuilt or deleted; `nano`'s defaults stay.

## Hardware Test Budget
90 minutes. If time runs short, leave out task 5, then `two`. Task 4 stays.

## Completion Criteria
Tasks 1 to 5, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** which setting should `--fast` use, and what does it bring for thinking and for tool calls.
2. One table over the runs of tasks 3 to 5, thinking and tool calls apart: tok/s, tokens and ms per window, windows started early, how many of them right. Then J/tok over all, and per card: working share, power, hotspot, fan in RPM and percent.
3. **Against one R9700 (task 4):** default and the best setting, in percent, thinking, tool calls and prefill apart; how many experts the one card holds in its own memory.
4. The spread of the references. A difference within it is no finding.
5. How far is each run from Flash Next's use of the cards (44 / 69 / 48% working, 138 / 169 / 118 W, report 0170)?
6. Task 2 as a table. The abnormal-state check with the kernel log.
