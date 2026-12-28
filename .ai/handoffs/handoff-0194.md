# Handoff 0194

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28, on the Human User's word.

## Tier
2

## Objective
The quick benchmark with prompts up to 256K on four setups, each with 16 and with 8 CPU cores: how fast does each setup read, and does a smaller CPU change that? **The setups are `nv` (the 4070 alone), `r9700`, `11-16` (1+1, 16 GB simulated) and `11-32` (1+1, 32 GB), not the default `c3df14-32`** (the Human User's choice). No agent tasks.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/quick-cores` (from `release/mixed-split-preview`). Not merged by the agent. Handoff 0188 stays on hold; this does not replace it (no 1+2, no fresh installation).
- **The two CPU settings.** The main thread computes experts too, so it counts as one of the cores:

| | Main thread | Workers | The 4070's process of a 1+1 | Option |
|---|---|---|---|---|
| `c16`, as the engine does it by itself | CPU 0 | 1-15 | 16, and 17-31 | none |
| `c8` | CPU 0 | 1-7 | 16, and 17-23 | `--pool-cores 1-7` |

- Only the engines' main threads and workers are limited; the server, the drivers and other programs may use every core. So `c8` is close to a PC with 8 cores, not the same.
- **What to expect:** in report 0137, 4 workers instead of 15 left the prompt speeds nearly unchanged. The writing speeds here come from very short answers; they are a side note.
- **One value per length** (if N is 1): in report 0174 three equal prompts were often a few percent apart, 4K prompts more than 10%, and pauses of the graphics driver can hit a single prompt. So differences of up to 5% are marked undecided, and a larger one at a single length is a hint, not a finding.
- **No engine is built, no code changed:** `out/handoff-0191/hip/strata` and `out/handoff-0190/cuda/strata`. The configurations are report 0180's `nv-live`, report 0179's `16-off` and `32-off` (with `STRATA_MIXED_PF_PLAN=700`, as setup writes it now), and for `r9700` the one agreed in handoff 0188.
- **Checked without a GPU:** the runner on made-up files. The runs themselves were not tried. `r9700` has not run in this form before.

## Tasks
1. `python3 .ai/runs/0194-runner.py configs`; put the options it prints into the report. Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0194-runner.py series N`, **with the N the Human User gave in the prompt (1 or 3: how often each test is made in a run; 1 if he gave none).** `touch out/handoff-0194/stop` ends it after the current run; never `systemctl stop`. The order: `nv-c16`, `nv-c8`, `r9700-c8`, `r9700-c16`, `11-16-c16`, `11-16-c8`, `11-32-c8`, `11-32-c16`. Each is `--long 64k,128k,192k,256k`, thinking off.
3. The script compares the placement of the threads with the plan after every run and stops if it differs. If it prints "not in the log", say so in the report.
4. `python3 .ai/runs/0194-runner.py tables > out/handoff-0194/tables.md`, then the report.
- **A run that fails** ends the series: report. Nothing is repeated or added because of a result. No waits between the runs.

## Constraints
- No code change, no build, no other run, no system setting. `STRATA_ENGINE_NICE` is not set.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda` or `out/handoff-0191/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
With N = 1: 90 minutes, expected about 60. With N = 3: 160 minutes, expected about 120. Both are above the default of 30.

## Completion Criteria
- The eight runs done and the tables made; or where it stopped and why.

## Reporting
- **First the prompt speeds,** as the script prints them: the four setups beside each other with 16 cores, then 8 against 16 cores for each. Say how often each test was made.
- Did every setup read the longest prompt (about 260,800 tokens)? Skipped tests and failed requests.
- The time to the first token at 256K per setup.
- Experts in VRAM per card and setup, `r9700` above all: nobody has measured it in this form.
- CPU load and power with 16 and 8 cores, W per card.
- Driver pauses per run, and at which length if the log shows it; non-finite events, window or link errors, after-run checks.
- The writing speeds only with the note that they come from very short answers.
- The 16 GB are simulated: say so. Numbers only; no home paths, host or user names.
