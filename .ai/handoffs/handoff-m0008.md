# Handoff m0008: pictures encoded on the first R9700

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29, after report m0007.

**Replaced by handoff m0009 (2026-12-29). Do not execute.** `./nano --pictures gpu` no longer exists.

## Tier
2

## Objective
Decide whether `./nano` can encode pictures on the first R9700 by default: under a longer load that card stays clearly below its limit and quiet, and text works as before in the new card order.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/vision`: `git fetch origin`, a clean `git status`, `git switch mistral/vision`, `git pull --ff-only`. **No build needed;** do not touch `build-ncx-*-vision` and `build-ncx-*-split`.
- `./nano NAME --pictures gpu` now uses the order 4070, second R9700, first R9700. Without the option nothing changed.
- In report m0007 the first R9700 reached 92 C with 14 pictures, the second 108 C with 34. **So the two runs cannot be compared directly;** this handoff gives the first card the same load.
- Start no GPU run while the Human User's server is running; do not stop it yourself.

## Temperature limit
Sample hotspot, memory temperature, power and fan of all cards once per second, with a script that acts by itself. **If any hotspot is at 100 C or more for 10 seconds, or at 105 C once, send SIGINT to the server and end the GPU work of this handoff.** That is a complete result.

## Tasks
1. **Start** `./nano triple-256k --pictures gpu --port 8090`. In `out/nano/triple-256k.json`: `gpu` 0, workers on CUDA card 0 and HIP card 1. In the log: `vision encoder on GPU`. One small picture, then look at the temperatures before going on.
2. **The load of m0007:** the same 14 pictures, then the same twenty in a row, same order. Every answer right; hotspot, fan, power, sound level if the meter is there.
3. **Text in this order:** the coding request of m0006, once with `--pictures gpu` and once with `--pictures cpu`: same answer, speed of both. Then `ncx_session.py` with 14 turns, twice, on the config of `--pictures gpu` (leave out the drafter with `--no-drafts`): `identical`.
4. **A normal session** of about ten minutes: text and code, with a small screenshot every few turns. Temperatures at the end, and whether they still rise.
5. **The time difference:** the full page first after a 384-token, then after a 512-token picture, each in a fresh start. Is it 5 s or 16 s on this card, too?

## Constraints
- One GPU job at a time. Never SIGKILL a GPU process.
- Between runs wait until every hotspot is below 50 C.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- No change to fan curves, power limits, builds or engine files.

## Hardware Test Budget
40 minutes. Cooling down does not count.

## Completion Criteria
Tasks 1 to 5, or the temperature limit was reached.

## Reporting
1. **Temperature:** per run the highest hotspot, how long above 90 and 95 C, whether it had settled; fan, power, sound. Beside it the second card's values from m0007.
2. **Answers:** pictures right or wrong, text identical or not.
3. **Speed:** first token per picture size, writing speed in both orders.
4. **The time difference** of task 5.
5. **Abnormal-state check.**
6. **Recommendation:** `--pictures gpu` as the default, yes or no.

No home paths, host or user names in the report.
