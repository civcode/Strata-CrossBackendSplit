# Handoff 0201

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-02, on the Human User's word.

## Tier
2

## Objective
**Does our code make UD-Q4_K_XL worse than it is?** In the Human User's own benchmark it scored 73 to 84, IQ3_XXS 77 to 95. The ranges overlap, so chance is possible; this test does not depend on chance.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/ud-q4-check` (from `main`). No change to the engine or setup.
- **Why a fault is possible:** with UD-Q4_K_XL a part of the experts is in RAM, they are swapped with those in VRAM while it runs, and a long prompt borrows slots that are filled again afterwards. IQ3_XXS on 1+2 does none of this. In report 0200 the same path with a RAM copy in ordinary memory gave non-finite output from request 44 on. A milder fault would show no message.
- **Ruled out already:** the route tail skip. The Human User's log says it is off on the R9700s (71.7% of the experts cached); on the 4070 no expert is missing.
- **The method:** fixed texts go through the split and through Strata's ordinary path with the same model files, and the scores are compared token by token, as in vanilla's `tools/quant_quality.py` and `tools/force_check.py`. Those tools cannot start the split, so `.ai/runs/0201-runner.py` starts the engine with the server's own arguments and environment.

| Run | Configuration | |
|---|---|---|
| `q4-split` | report 0200's `7-ram-1`, which is the Human User's own | fresh, then again after work: 240,000 tokens read and 18,000 written |
| `q4-plain` | the same files on the two R9700s alone: no split, no RAM copy, no swaps, no overlap | the reference |
| `iq3-split` | report 0198's 1+2 with IQ3_XXS | the control |
| `iq3-plain` | IQ3_XXS on the two R9700s alone | its reference |

- **Changed for the measurement:** texts up to 1,064 tokens are read through the decode windows (`--short-read`), no prompt cache, no end tokens.
- **What it cannot show:** whether UD-Q4_K_XL is good at the Human User's tasks, and faults in the server (chat template, tools). It compares two ways of computing the same model.

## Tasks
1. `python3 .ai/runs/0201-runner.py configs`. Exit 3: stop and report.
2. **Four runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0201-runner.py series` (`touch out/handoff-0201/stop` ends it after the current run; never `systemctl stop`). Each about 8 to 15 minutes, in the order of the table.
3. `python3 .ai/runs/0201-runner.py tables > out/handoff-0201/tables.md`, then the report.

- No tuning, no run added or repeated because of a result.
- **A fault of the script is yours to fix** (commit it, rename that run's folder in `out/handoff-0201/runs/` to `...-try-1`, run the series again, say so). For example a request key or an argument the engine refuses. Do not change the limits or the texts.
- **If an engine is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- Nothing in `~/data/models`, `~/models`, `~/workspace/Strata-data` and the earlier `out/handoff-*` folders is changed or deleted. No system setting.
- The Human User's own configurations (`strata-*.json` in the checkout) are not touched. If a server of his or a benchmark is running on the cards, wait for his word.

## Hardware Test Budget
75 minutes, above the default of 30. Expected: about 45.

## Completion Criteria
- The four runs done and the tables made; or where it stopped and why.

## Reporting
- **First the verdicts as the script prints them.** The limits were fixed before the runs: normal is no worse than vanilla's own figures for the same file on two different cards (94.5% the same top token, mean KL 0.038) with some room.
- All tables from `tables.md`. If a point says "not measured", say why.
- **The control beside it:** is IQ3_XXS normal at the same points? If it is not either, say so first: then the measurement or the split as a whole is in question, not UD-Q4_K_XL.
- From `out/handoff-0201/runs/*/lines.txt`: experts in VRAM and RAM, the tail skip per engine, whether experts were swapped during the work and how many, and any warning.
- Perplexity of the ordinary path against the documentation's figure (4.068 and 4.119). A few per cent apart is expected: its K/V was FP16.
- Driver pauses, non-finite output, window or link errors.
- No conclusion about the benchmark scores. Numbers only; no home paths, host or user names.
