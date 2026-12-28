# Handoff 0195

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28, on the Human User's word.

## Tier
2

## Objective
The C++ agent session with 8 CPU cores on three setups: **`nv` (the 4070 alone), `r9700` (one R9700, 32 GB) and `11-16` (1+1, 16 GB simulated), not the default `c3df14-32`** (the Human User's choice). A first look at a PC with a smaller CPU, for a rough comparison with the results that exist with 16 cores.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/agent-8-cores` (from `release/mixed-split-preview`). Not merged by the agent. Handoff 0188 stays on hold.
- **8 cores:** the main thread on CPU 0 (it computes experts too) and 7 workers on 1-7 (`--pool-cores 1-7`); in `11-16` the 4070's process on the second threads of the same cores, as in report 0194. The server, the drivers and other programs may use every core.
- **The work:** `session-0156b` from its start, 54 requests, `--as-live --length own --sampling recorded`. This C++ session is chosen because results with 16 cores exist for it:

| Setup | With 16 cores on this session | How good is the comparison |
|---|---|---|
| `11-16` | four runs, reports 0192 (`256k-1`, `256k-2`) and 0193 (`11-16-same-1`, `-2`): thinking 88.6 to 92.3 tok/s, tool calls 123.4 to 125.7, prompts 1,511 to 1,519 | good: the same engines, options and replay method, another day |
| `nv` | one run, report 0157 (`b-early-nv`): thinking 91.9, tool calls 124.3 | rough: older engines, and a replay method that made thinking look too fast |
| `r9700` | none | none; report 0194 measured only reading |

- **What to expect:** reading does not depend on the cores on the 4070 alone (report 0194). Writing may: in report 0137, 4 workers instead of 15 cost the 4070 alone 7 to 22% in very short answers, 1+1 at 16 GB 1 to 4%.
- **No engine is built, no code changed.** The configurations are report 0194's.
- **Checked without a GPU:** the runner on made-up files. The runs themselves were not tried.

## Tasks
1. `python3 .ai/runs/0195-runner.py configs`. Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0195-runner.py series` (`touch out/handoff-0195/stop` ends it after the current run; never `systemctl stop`). An idle minute without a model, then `nv-c8`, `r9700-c8`, `11-16-c8`, once each.
3. The script compares the placement of the threads with the plan after every run and stops if it differs. If it prints "not in the log", say so in the report.
4. `python3 .ai/runs/0195-runner.py tables > out/handoff-0195/tables.md`, then the report.
- **A run that fails** ends the series: report. Nothing is repeated or added because of a result. No waits between the runs.

## Constraints
- No code change, no build, no other run, no system setting. `STRATA_ENGINE_NICE` is not set.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda` or `out/handoff-0191/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
45 minutes, above the default of 30. Expected: about 30.

## Completion Criteria
- The three runs done and the tables made; or where it stopped and why.

## Reporting
- **First the three setups beside each other:** thinking, tool calls, "Prompts, average of all, tok/s" with the reading seconds; never one overall decode value. Answering only if it has 1,000 tokens or more.
- **Then `11-16` with 8 cores against its four runs with 16,** as the script prints it. One run against four from other days: a value inside their range is no difference; one outside is a hint, not a finding.
- `nv` against report 0157 only in a sentence, with the reason why it is rough.
- Experts in VRAM, the hit rate, the time per writing step, CPU load and power, W per card, J/tok with its footnote.
- Prompt mismatches, failed requests, driver pauses, non-finite events, window or link errors, after-run checks.
- One session, one run each, the 16 GB simulated: say so. Numbers only; no home paths, host or user names.
