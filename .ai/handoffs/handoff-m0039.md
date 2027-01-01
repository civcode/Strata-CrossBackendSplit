# Handoff m0039: an even load with UD-Q4_K_XL, short sweep

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01.

## Tier
2

## Objective
In m0038 the first R9700 had 18 layers and drew 160 W with `--fast`, the second had 13 and drew 107 W, the 4070 had 9 and drew 82 W. Find the layers that load the cards evenly, for `--fast` and for the quiet setting. The cause was the plan in `./nano`: it counted the drafter on the last card although `--fast` has it on the 4070 (corrected, not measured).

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree, **no new build:** `daily`.
- Everything with `./nano triple-256k --model ud-q4_k_xl` and the `--layers` named here, in the order 4070, first R9700, second R9700.
- The second R9700 has the weaker cooler. The Human User leaves the sound level meter on.

## Tasks
1. `test_nano.py` and `test_ncx_tools.py`.
2. **How long is enough?** From the telemetry of m0038 (`system_probe.py` of its six replays, no card needed): after how many seconds of load does the 20-second mean of every card's power and fan speed stay within 5% of its mean over the last minute of that replay? The slowest card of all runs gives the settling time. **T = settling time + 60 seconds of measuring, at least 2 and at most 4 minutes.** If nothing settles within 3 minutes, T = 4 minutes. One line per run in the report.
3. **The sweep.** Each run: a fresh start, then the C++ replay of m0038 from `--start 110` (same sampling and cache), cut to the smallest `--limit` that gives at least T of load by the times of m0038, the same `--limit` for all runs; with the timeline and `system_probe.py`. Then in the same server one prompt of about 196,000 tokens with one token of answer, nothing of it reused. Power, fans and sound count from the settling time on. One run directly after the other, so that the cards stay warm. In this order:

   | Run | Setting | Layers | Drafter |
   | --- | --- | --- | --- |
   | F0 | `--fast` | 9,18,13 (as in m0038, also the warm-up) | 4070 |
   | F1 | `--fast` | 9,16,15 | 4070 |
   | F2 | `--fast` | 9,15,16 | 4070 |
   | F3 | `--fast --drafter r9700-2` | 10,16,14 | second R9700 |
   | Q1 | quiet | 10,17,13 | second R9700 |
   | Q2 | quiet | 10,16,14 | second R9700 |

   The quiet reference is m0038 (9,18,13, two runs), evaluated over the same requests and the same span.
   - A layout that does not fit: one layer less on the 4070 and one more on the R9700 with fewer layers, once. Then leave it out.
4. **Choose** one layout for `--fast` and one for quiet by the rule below. Only if the two best of a setting are within 1 dB(A), 1% of the window time and 100 RPM of each other: run both once more. Otherwise no repetition.

**Rule.** Out: a window (fit at 3 rows and 180,000 tokens, thinking and tool calls averaged) more than 3% longer than the shortest of its setting; a hotspot of 108 C or more. Of the rest the lowest median sound level during decode. Within 1 dB(A): the smaller difference between the fans of the two R9700s in RPM. If the meter does not run: the fans decide.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. The handoff text from the Human User releases the GPUs: do not ask before a run (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- **No cooling breaks.** Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself and keeps running when the agent is interrupted. Kernel log after every run.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no changed settings of cards, fans or driver. Model files are neither changed nor deleted. `nano`'s defaults stay.

## Hardware Test Budget
30 minutes on the cards. If time runs short, leave out the repetitions of task 4, then F3.

## Completion Criteria
Tasks 1 to 4, or a stop named above.

## Reporting
1. **First sentence:** the layers for `--fast` and for quiet, and what they change against 9,18,13 in speed, in the power of the three cards and in sound.
2. T and the settling times of task 2. One table, a line per run, the two quiet runs of m0038 included: layers, drafter, thinking and tool calls in tok/s, ms per window (the fit of the rule), prefill at 196K, J/tok, and per card power, fan in RPM and percent, highest temperature; sound during decode and during the long prompt. Power, fans and sound **during decode only,** the long prompt apart.
3. From the timeline per card: milliseconds of work per window and its share, thinking and tool calls apart. This shows which card the others wait for.
4. Memory free on the 4070 at the end of every run. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
