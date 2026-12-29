# Handoff m0014: the placement between 14+15+11 and 14+12+14

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
Find the placement with the most even load on the two R9700s under the Human User's rule: **the second R9700 may work more, as long as its fan does not run much faster than the first one's.** Read here as: at most 10% faster, average and maximum, while reading and during work.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m5-overlap`: `git fetch origin`, a clean `git status`, `git switch mistral/m5-overlap`, `git pull --ff-only`.
- **No build,** `build-ncx-*-overlap` as they are. No GPU run while the Human User's server is running; do not stop it yourself.
- New: `./nano triple-256k --layers 14,13,13`. The start line and the log name the layers.
- Expected, between the two layouts of report m0013 (highest fan speed, RPM, first / second R9700):

| Placement | Reading | Work |
| --- | --- | --- |
| 14+15+11 (measured) | 2,890 / 2,115 | 2,070 / 1,540 |
| 14+14+12 | 2,770 / 2,450 | 1,950 / 1,640 |
| 14+13+13 | 2,650 / 2,790 | 1,830 / 1,740 |
| 14+12+14 (measured) | 2,530 / 3,125 | 1,710 / 1,840 |

## Tasks
A is `--layers 14,15,11`, C is `--layers 14,14,12`, D is `--layers 14,13,13`. Conditions and scripts as in report m0013.
1. **Answers:** 21,249 and 102,850 tokens and the coding request, C and D, against the answers of m0013: identical.
2. **Reading load** (102,850 tokens five times in a row), in the order D, C, A, C, D.
3. **Work load** (40 turns), in the same order.
4. **Per run and card:** fan average and maximum, **in RPM and in percent**, for the AMD cards; hotspot, power; the meter's median and L90; time and read tok/s.
5. **Writing speed, old build against new:** the coding request five times each with `--build pictures`, `--build overlap`, `--build vision`, `--build overlap`, A placement, `--vision cpu`. Reports up to m0010 had 176 tok/s, m0013 has 170.5 with the same answer. Which build is slower, or none? Note processes that use the CPU meanwhile.

## Constraints
- One GPU job at a time. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Each load starts with every hotspot below 50 C and a quiet meter.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- No change to fan curves, power limits or the engine.

## Hardware Test Budget
30 minutes. Cooling down does not count.

## Completion Criteria
Tasks 1 to 5.

## Reporting
1. **One table for reading, one for work:** a row per placement and card with layers, fan RPM (average / maximum), fan percent, hotspot, watts; both runs where there are two.
2. **The rule:** second fan against first fan in percent, per placement. Which placements keep it?
3. Answers, speed, sound, task 5.
4. **Abnormal-state check.**
5. **Recommendation:** one placement.

No home paths, host or user names in the report.
