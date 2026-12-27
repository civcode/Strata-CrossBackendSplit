# Handoff 0193

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-27, on the Human User's word.

## Tier
2

## Objective
Does it help when the main threads of the two engine processes run on different physical CPU cores? Eight replays: the placement as today against a new one, on 1+2 (`c3df14-32`, the default) and **on `11-16`** (1+1 with the R9700 limited to 16 GB by the VRAM reserve, simulated), because there the CPU really computes experts.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/separate-cores` (from `release/mixed-split-preview`). Not merged by the agent. Handoff 0188 stays on hold.
- **Today** the two main threads share physical core 0: the R9700 process on CPU 0 (99% busy while writing), the 4070 process on CPU 16 (about 40%; report 0154). They have a thread each since report 0135, but not a core each.

| Placement | R9700 process | 4070 process |
|---|---|---|
| `same` (today) | main thread CPU 0, workers 1-15 | main thread CPU 16, workers 17-31 |
| `apart` | main thread CPU 0, workers 1-14 | main thread CPU 15, workers 17-30 |

- **Only existing options:** `apart` is `--pool-cores 1-14` and `--front-arg --host-core --front-arg last`; the engine derives the 4070 process's workers from the first list. `last` alone would put its main thread on a CPU that an R9700 worker uses.
- **What may speak against it:** one worker less in each process (it can matter on `11-16`), and core 15 is probably on the CPU's other chip than core 0, so the hand-off between the processes crosses chips.
- **What to expect:** a small effect or none. Under 3% the speeds stay undecided by the rule; the time per writing step and the CPU loads are there to help reading the result, not to replace the rule.
- **The priority stays as it is in daily use** (`nice +5` for both engine processes, the Human User's word). Do not set `STRATA_ENGINE_NICE`.
- **No engine is built, no engine code changed:** `out/handoff-0191/hip/strata` and `out/handoff-0190/cuda/strata`. `12` is report 0174's `b-late-12` with `STRATA_MIXED_PF_PLAN=700`; `11-16` is report 0192's 256K configuration.
- **Checked without a GPU:** the runner on made-up files, with the refusals and the stop when the placement is wrong. The runs themselves were not tried.

## Tasks
1. `python3 .ai/runs/0193-runner.py configs`. It checks the CPU's layout, that no placement option is set yet, the engines' libraries and the recording. Exit 3: stop and report.
2. Save `lscpu -e=CPU,CORE,CACHE,MAXMHZ` to `out/handoff-0193/cpu.txt`; the report says whether cores 0 and 15 share an L3 cache.
3. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0193-runner.py series` (`touch out/handoff-0193/stop` ends it after the current run; never `systemctl stop`). An idle minute without a model, then in this order: `12-same-1`, `12-apart-1`, `12-apart-2`, `12-same-2`, `11-16-same-1`, `11-16-apart-1`, `11-16-apart-2`, `11-16-same-2`. Each is `session-0156b` from its start, 54 requests, `--as-live --length own --sampling recorded`.
4. **The placement:** the script compares the engines' start-up lines with the plan after every run and stops if they differ. If it prints "not in the log", look at the CPU loads in `tables` after `12-apart-1`: CPU 16 has to be nearly idle and CPU 15 busy. If not, touch the stop file and report.
5. `python3 .ai/runs/0193-runner.py tables > out/handoff-0193/tables.md`, then the report.
- **A run that fails** ends the series: report. Nothing is repeated or added because of a result. No waits between the runs.

## Constraints
- No code change, no build, no other run, no system setting. Setup and the defaults are not changed.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda` or `out/handoff-0191/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
80 minutes, above the default of 30. Expected: about 60.

## Completion Criteria
- The eight runs done and the tables made; or where it stopped and why.

## Reporting
- **First the verdicts per setup, as the script prints them.** The rule was fixed before the runs: a value differs if the means are more than 3% apart and both runs of one placement are above both of the other; otherwise it is undecided. Thinking, tool calls and "Prompts, average of all, tok/s" with the reading seconds; never one overall decode value. The two setups are not compared with each other.
- How far the two runs of the same placement are apart, for each value.
- **Beside it:** the time per writing step, the loads of CPUs 0, 15, 16 and 31 and of the workers, W by card and J/tok with its footnote. Where the speeds are undecided, say what these show.
- Prompt mismatches, failed requests, driver pauses, non-finite events, after-run checks.
- No recommendation on the default is needed; the Human User decides.
- One session, two runs each, the 16 GB simulated: say so. Numbers only; no home paths, host or user names.
