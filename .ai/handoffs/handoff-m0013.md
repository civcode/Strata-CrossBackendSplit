# Handoff m0013: both R9700s with the same number of layers

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
Measure the cut 14+12+14 (`triple-256k-even`) against today's 14+15+11 (`triple-256k`): speed, heat and sound. Then the Human User chooses his daily layout. His goal is a quiet setup with an even load.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m5-overlap`: `git fetch origin`, a clean `git status`, `git switch mistral/m5-overlap`, `git pull --ff-only`.
- **No build.** Use `build-ncx-*-overlap` from report m0012 (the default of `./nano`). They are the Human User's daily builds now: do not rebuild or change them. No GPU run while his server is running; do not stop it yourself.
- Report m0012: while reading, stage 1 (first R9700, 15 layers) is the slowest at 297 ms per chunk, the 4070 needs 285 ms, the second R9700 (11 layers) waits about 60% of the time. Expected for the new cut: about 7% faster reading, the same writing speed.
- **The other side:** the second R9700 (`07:00.0`) has the weaker cooler. At 300 W its hotspot was 47 C above its edge, against 31 C on the first, and its fan ran 1,000 RPM faster (`.ai/STATUS.md`). Three more layers there may cost more noise than they save on the first card.
- Only layers between two equal cards move, so the answers should be identical.

## Tasks
A is `triple-256k`, B is `triple-256k-even`. Read-ahead on, drafting on, temperature 0, `NCX_SPLIT_TIME=1`, port 8090.
1. **Start of B:** `./nano triple-256k-even --dry-run`, then a real start. Free memory of every card after `READY`, A and B.
2. **Same answers:** the prompts of m0012 (4,533, 21,249 and 102,850 tokens) and the coding request of m0006, A and B. If one differs, report the first differing token and go on.
3. **Reading:** the three prompts, three times each, always a fresh conversation. Median tok/s and seconds to the first token.
4. **Writing:** the coding request five times each. Every value and the median; milliseconds per window of every stage. (This also answers whether the 168 instead of 176 tok/s of report m0011 was scatter.)
5. **Heat and sound, reading:** the 102,850-token prompt five times in a row, in the order A, B, B, A.
6. **Heat and sound, work:** the 40-turn load of report m0005 (600 tokens per answer), in the order A, B, B, A.

For tasks 5 and 6, per card: highest and average hotspot, average and maximum power, average and maximum fan speed; the meter's median, L90 and maximum; energy; time. Start each run with every hotspot below 50 C and a quiet meter; note other noise in the room.

## Constraints
- One GPU job at a time. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- No change to fan curves, power limits or the engine.

## Hardware Test Budget
25 minutes. Cooling down does not count.

## Completion Criteria
Tasks 1 to 6.

## Reporting
1. **Same answers:** one line.
2. **One table, A against B:** reading per prompt length, writing, time per chunk and per window of every stage, free memory per card.
3. **Heat and sound:** one table for reading, one for work, both runs of A and of B side by side, so that the scatter shows.
4. **Abnormal-state check.**
5. **Recommendation:** which layout for daily work. A difference smaller than the scatter between two equal runs counts as none.

No home paths, host or user names in the report.
