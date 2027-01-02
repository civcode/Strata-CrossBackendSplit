# Handoff 0202

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-02, on the Human User's word.

## Tier
2

## Objective
**UD-IQ4_XS on 1+2 with every expert in VRAM and the whole 256K KV cache in VRAM: does it hold while the model works, and how fast is it?**
The Human User: all experts in VRAM, "but not at the cost of kv cache", and "we should actively test whether all experts are in vram".

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/ud-iq4-test` (from `main`). No change to the engine or setup: only this handoff, its script and STATUS. The engines and the 1+2 configuration are report 0198's.
- **The file** is Unsloth's version of 2026-11-04 (`UD-IQ4_XS-v31` in `setup.py`), 56.24 GiB of experts. Their sizes differ per layer (0.72 to 1.37 GiB), so the placement is calculated from the real sizes:

| | 4070 | First R9700 | Second R9700 |
|---|---:|---:|---:|
| `f9-s28`: layers | 0-8 | 9-27 | 28-47 |
| experts | 10.17 GiB | 21.73 GiB | 24.34 GiB |
| left after loading, estimated from reports 0199 and 0200 | 0.7 GiB | 4.7 GiB | 2.9 GiB |

- **Why more than one placement:** while a prompt is read, the cards need buffers. An R9700 keeps buffers of its own only if they fit with 1.5 GiB to spare; otherwise it lends expert slots for that time and loads those experts again afterwards. Then not all experts are in VRAM all the time. So the script tries, in a fixed order, the other split and smaller prompt chunks, and eight layers on the 4070 only if nine do not hold. The KV cache is the same in all of them.
- **How it is checked** (the rules are at the top of the script): the slots and the engine's own "100% VRAM resident" per verifier; the cards' memory counters before and after loading; and while it runs: the engine looks before every step whether all experts of its layers are in VRAM and logs it if one is not, and it logs every expert the CPU had to look for. After the chat, after a prompt of more than 200,000 tokens, and over the whole replay.
- **The check is tried first on two older logs:** it has to pass IQ3_XXS (report 0198) and fail UD-Q4_K_XL (report 0199). If not, nothing starts.

## Before the start
- **The model:** `~/data/models/Qwen3.8-Flash-Next-GGUF/UD-IQ4_XS`, four files, 93.7 GB; the Human User downloads it. If the script says that it is not complete, stop and report. Do not download anything.
- The Mistral project and simd-bench use the same cards: start only when nothing runs there.

## Tasks
1. `python3 .ai/runs/0202-runner.py prepare ~/data/models/Qwen3.8-Flash-Next-GGUF/UD-IQ4_XS` (it checks the SHA-256 sums, a few minutes; `--hashed` only if the Human User has checked them). Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0202-runner.py series` (`touch out/handoff-0202/stop` ends it after the current run; never `systemctl stop`).

| Run | What | About |
|---|---|---:|
| `fit` | starts the placements in order until one keeps the rules; on that one the chat, the picture and the very long prompt | 8 to 30 min |
| `replay` | `session-0156b`, 54 requests, on the placement chosen | 10 to 15 min |

3. `python3 .ai/runs/0202-runner.py tables > out/handoff-0202/tables.md`, then the report.

- **No tuning, no placement of your own, no extra run,** whatever the results are.
- **A fault of the script is yours to fix** (commit it, rename the failed run's files and folders to `...-try-1`, run the series again, say so). That includes a log line that reads differently than the script expects; do not make a rule weaker to get a pass. A fault of the engine is a result.
- **If an engine or a server is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- Nothing in `~/data/models`, `~/models`, `~/workspace/Strata-data`, `out/handoff-0198`, `out/handoff-0199` and `out/handoff-0200` is changed or deleted. No system setting.
- The Human User's own `strata-*.json` files in the checkout are left alone. If his server is running, wait for his word. `0202-runner.py daily` is for him, not for you.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip`, `out/handoff-0196/hip`, `out/handoff-0198/clone`, `out/handoff-0199/pack` or `out/handoff-0202/pack`.**

## Hardware Test Budget
60 minutes, above the default of 30. Expected: 20 to 45. Hashing and packing are not counted.

## Completion Criteria
- Both runs done and the tables made; or where it stopped and why.

## Reporting
- **First, in two or three sentences:** were all experts and the whole KV cache in VRAM the whole time, yes or no, with which placement; and if not, which rule failed, when, and how many experts. If the `-ram` variant was used, say first that experts leave VRAM while a prompt is read, and how many.
- **Then the speed** against IQ3_XXS and UD-Q4_K_XL with seven layers (thinking, tool calls, prompts, each on its own). One replay each; within about 3%: undecided.
- The tables.
- VRAM free per card after loading and at the peak; per R9700 the size of its prompt buffers and the room it had; the prompt chunk.
- The prompt of more than 200,000 tokens: its length, seconds, right or wrong.
- RAM: free before, lowest; swap. CPU watts and load. Driver pauses, non-finite events, window or link errors, prompt mismatches, failed requests.
- Numbers only; no home paths, host or user names.
