# Handoff 0203

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-02, on the Human User's word.

## Tier
2

## Objective
**Q2_0 on 1+2: does it still give output that is not finite (NaN), and how fast is it?**
The Human User had such errors with it in November, mostly in tests of his own, with two agents on one server (`parallel` 1). He does not know whether the swaps of the conversations were the cause. He wants to use Q2_0 as the lowest step of a comparison of quants.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/q2-test` (from `main`). No change to the engine or setup: only this handoff, its script and STATUS. The engines and the 1+2 configuration are report 0198's; **only the model changes:** 14 / 18 / 16 layers, context 256K, int8, prompt chunks as with IQ3_XXS.
- **What is on record** (report 0132): 50 events, 46 from November's builds, 31 of them from one debug build of vanilla on an R9700; which model ran there is not recorded. Most came while a prompt was read after an earlier state of a conversation had been restored. Since then the snapshots were hardened and several fixes taken over; with IQ3_XXS the last event was one in report 0190, not reproduced in 0191.
- **What differs from November:** the engine, the split, and the pack: here the native one, as for the other quants. His old configuration is not tested. No event here means: not seen with today's setup; it does not name the old cause.
- **Three runs,** so that an event says something about when it comes:

| Run | What | About |
|---|---|---:|
| `chat` | short chat, long prompt, picture, a prompt of more than 200,000 tokens; experts and KV cache in VRAM (the rules of handoff 0202, noted only) | 4 min |
| `switch` | two agents at the same time on one slot, 180 turns each, conversations of 50,000 to 180,000 tokens: more than 300 swaps, a third of the turns go back to an earlier point, a third write with thinking and sampling; the other answers are checked | 15 to 30 min |
| `replay` | `session-0156b`, 54 requests, one agent | 10 to 15 min |

- An event is the engine's line `non-finite logits (#879)`. The engine then drops the output and reads the prompt again, so the user sees a pause or an error, not always a wrong answer.

## Before the start
- **The model is there:** `~/data/models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/Q2_0`, two files. If the script says that it is not complete, stop and report. Do not download anything.
- The Mistral project and simd-bench use the same cards: start only when nothing runs there.

## Tasks
1. `python3 .ai/runs/0203-runner.py prepare ~/data/models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/Q2_0` (it checks the SHA-256 sums). Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0203-runner.py series` (`touch out/handoff-0203/stop` ends it after the current run; never `systemctl stop`).
3. `python3 .ai/runs/0203-runner.py tables > out/handoff-0203/tables.md`, then the report.

- **An event, a wrong answer or a rule not kept is a result:** nothing is stopped, repeated, tuned or added because of it, and nothing is fixed in the engine.
- **A fault of the script is yours to fix** (commit it, rename the failed run's files and folders to `...-try-1`, run the series again, say so).
- **If an engine or a server is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- Nothing in `~/data/models`, `~/models`, `~/workspace/Strata`, `~/workspace/Strata-data` and the folders of earlier handoffs is changed or deleted. No system setting.
- The Human User's own `strata-*.json` files in the checkout are left alone. If his server is running, wait for his word. `0203-runner.py daily` is for him, not for you.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip`, `out/handoff-0196/hip`, `out/handoff-0198/clone`, `out/handoff-0199/pack`, `out/handoff-0202/pack` or `out/handoff-0203/pack`.**

## Hardware Test Budget
60 minutes, above the default of 30. Expected: 30 to 50. Hashing and packing are not counted.

## Completion Criteria
- All three runs done and the tables made; or where it stopped and why.

## Reporting
- **First, in two or three sentences:** how many events in which run, out of how many requests and restores; how many checked answers were wrong, and whether any gave the other agent's code.
- **For each event:** run, turn and agent if it can be told, position, the last restore before it, what the engine's own check (`finite check (event)`) found not finite, whether the request recovered, and the 40 log lines before it in `out/handoff-0203/`.
- **Then the speed** against IQ3_XXS and UD-IQ4_XS (thinking, tool calls, prompts, each on its own). One replay each; within about 3%: undecided.
- The tables. VRAM free per card, lowest free RAM, swap, driver pauses, failed requests, prompt mismatches, window or link errors.
- Numbers only; no home paths, host or user names.
