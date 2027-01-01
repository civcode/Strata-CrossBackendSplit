# Handoff 0200

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01, on the Human User's word.

## Tier
2

## Objective
**UD-Q4_K_XL on 1+2: does a seventh layer on the 4070 make it faster, and do the driver pauses go away if the experts outside VRAM are not held in page-locked RAM?**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/ud-q4-layer7` (from `main`). No change to the engine or setup. The configurations come from report 0199's overlapped one (`out/handoff-0199/configs/overlap.json`), with report 0198's engines.
- **The seventh layer:** in report 0199 the 4070 was 27% busy with 1,897 MiB free after loading. Layer 6 has 1.46 GiB of experts. It relieves the first R9700, which limits the overlap. That it fits is a calculation.
- **The driver pauses** were 41 s in report 0199's overlapped replay, 2 to 15 s with IQ3_XXS. Report 0120's finding: the driver stops the cards while Linux moves memory that they have registered. Report 0122 cut them by registering less. IQ3_XXS on 1+2 needs no such copy; UD-Q4_K_XL has one of 17.7 GiB. So the cause is plausible, not proven.
- **Three ways to hold the experts outside VRAM** (the Human User asked whether they can be read from the SSD):

| Runs | 4070 | The other experts |
|---|---|---|
| `6-ram` (report 0199's `overlap` is the first) | 6 layers | a page-locked copy in RAM |
| `7-ram` | 7 layers | the same |
| `7-free` | 7 layers | the copy in ordinary memory, `STRATA_RESIDENT_PIN=0` |
| `7-file` | 7 layers | no copy: from the model files, `--mmap-experts`; Linux keeps what was read in free RAM |

- **Expected:** `7-free` and `7-file` pause less; prompts may be slower, because the cards cannot fetch experts directly from such memory.

## Tasks
1. `python3 .ai/runs/0200-runner.py configs`. Exit 3: stop and report.
2. **Seven replays,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0200-runner.py series` (`touch out/handoff-0200/stop` ends it after the current run; never `systemctl stop`). In this order: `7-ram-1`, `7-free-1`, `7-file-1`, `6-ram-2`, `7-file-2`, `7-free-2`, `7-ram-2`. Each about 12 minutes: `session-0156b`, 54 requests.
3. `python3 .ai/runs/0200-runner.py tables > out/handoff-0200/tables.md`, then `python3 mixed_split/tools/pause_probe.py report` over the files `out/handoff-0200/pauses-*.jsonl`, then the report.

- **If `7-ram-1` does not start because the 4070 is too small,** that is the answer to the first question: report it with the numbers from the log. Do not change the layers.
- No tuning, no cool-down, no run added or repeated because of a result.
- **A fault of the script is yours to fix** (commit it, rename the failed run's folder to `...-try-1`, run the series again, say so). A fault of the engine is a result.
- **If an engine or a server is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- Nothing in `~/data/models`, `~/models`, `~/workspace/Strata-data`, `out/handoff-0198` and `out/handoff-0199` is changed or deleted. No system setting, no memory setting of Linux.
- `strata-ud-q4_k_xl.json` in the checkout is the Human User's own configuration (`.ai/runs/daily-ud-q4.py`): leave it alone. If his server is running, wait for his word.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip`, `out/handoff-0196/hip`, `out/handoff-0198/clone` or `out/handoff-0199/pack`.**

## Hardware Test Budget
100 minutes, above the default of 30. Expected: about 85.

## Completion Criteria
- The seven runs done and the tables made; or where it stopped and why.

## Reporting
- **First the verdicts as the script prints them,** the rule was fixed before the runs: more than 3% and both runs of one above both of the other; for the pauses only the second condition.
- The tables, from `tables.md`.
- **The pauses:** seconds during and between requests per run; from the probe, how much of the paused time fell into seconds in which Linux moved memory, per kind.
- **The 4070 with seven layers:** slots, VRAM free after loading and at the peak, any `LOW` line; watts and busy share of all three cards against `6-ram`.
- **Where the experts came from,** from `out/handoff-0200/lines/`: GiB in RAM, page-locked or not; read from the SSD after the first request; hits in decode.
- RAM: lowest MemAvailable, swap. Non-finite events, window or link errors, prompt mismatches, failed requests.
- Which of the four you would use for daily work, one sentence with the reason. The Human User decides.
- Numbers only; no home paths, host or user names.
