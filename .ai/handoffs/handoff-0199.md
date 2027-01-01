# Handoff 0199

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01, on the Human User's word.

## Tier
2

## Objective
**Does Unsloth's UD-Q4_K_XL run on 1+2 with the experts that do not fit VRAM kept in RAM, and how fast is it against IQ3_XXS?** 256K context and the picture reader on a card, as the Human User uses 1+2 now.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/ud-q4-test` (from `main`). No change to the engine or setup: only this handoff, its script and STATUS.
- **Why:** UD-Q4_K_XL picks Q8_0's top token 93.1% of the time, IQ3_XXS 84.5% (`docs/QUANTS.md`). Its experts are 71.7 GiB; the three cards have room for about 57 to 60 GiB. So roughly a fifth stays in RAM.
- **Never run before:** the split with experts missing on the AMD cards while the decode overlaps. On 1+1 with IQ3_XXS, half the experts in VRAM gave 91% hits and about 92 tok/s thinking (report 0192).
- **The configuration is report 0198's 1+2** (`out/handoff-0198/setup/12.json`) with the engines setup built there, and these changes:

| | IQ3_XXS, report 0198 | this test |
|---|---|---|
| Layers on the 4070 | 0-13, all experts | 0-5, all 3,072 experts |
| R9700s | 14-31, 32-47 | 6-26, 27-47, as many experts as fit, the most used first |
| Other experts | none | `--resident-budget-gib 30`: in RAM; also the ones whose slots a prompt borrows |

- **The comparison** is report 0198's `r12`, already done with the same engines, recording and settings (thinking 103.4, tool calls 162.3, prompts 2,183 tok/s). It is not run again.
- `STRATA_DECODE_TIMING=1` is on, to see where a slow window loses its time.

## Before the start
- **The model is already there:** `~/data/models/Qwen3.8-Flash-Next-GGUF/UD-Q4_K_XL` (four files, 111.3 GB). The script accepts both published versions: they hold the same tensors, cut into files differently. If it says the copy is not complete, stop and report. Do not download anything.
- The Mistral project uses the same cards: start only when nothing runs there.

## Tasks
1. `python3 .ai/runs/0199-runner.py prepare ~/data/models/Qwen3.8-Flash-Next-GGUF/UD-Q4_K_XL` (add `--hashed` if the Human User has checked the SHA-256 sums; otherwise it does, which takes a few minutes). It packs the small tensors into `out/handoff-0199/pack` (1.4 GB) and writes the three configurations. Exit 3: stop and report.
2. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0199-runner.py series` (`touch out/handoff-0199/stop` ends it after the current run; never `systemctl stop`).

| Run | What | About |
|---|---|---:|
| `chat` | start, a short chat, a long prompt with a question, a second question, a picture, Ctrl+C. **The gate:** if it does not start, an answer is wrong, or less than 4 GiB of RAM stay free, nothing else runs | 5 min |
| `overlap` | replay of `session-0156b`, 54 requests, with 1+2's usual overlapped decode | 10 to 15 min |
| `serial` | the same replay with the cards taking turns (`--pipeline-windows 0 --mtp-max-t 4`) | 10 to 20 min |

3. `python3 .ai/runs/0199-runner.py tables > out/handoff-0199/tables.md`, then the report.

- **No tuning, no extra run,** whatever the results are. If the first start fails only because memory on a card runs out, report the numbers from the log; do not change the split.
- **A fault of the script is yours to fix** (commit it, rename the failed run's files and folder to `...-try-1`, run the series again, say so). A fault of the engine is a result.
- **If an engine or a server is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- Nothing in `~/data/models`, `~/models`, `~/workspace/Strata-data` and `out/handoff-0198` is changed or deleted. No system setting.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip`, `out/handoff-0196/hip` or `out/handoff-0198/clone`.**

## Hardware Test Budget
60 minutes, above the default of 30. Expected: about 40. Hashing and packing are not counted.

## Completion Criteria
- The three runs done and the tables made; or where it stopped and why.

## Reporting
- **First, in two or three sentences:** does it run, how fast against IQ3_XXS in per cent (thinking, tool calls, prompts, each on its own), and which of the two modes is faster. Within about 3%: undecided. Whether the speed is acceptable is the Human User's decision, not the report's.
- The tables.
- **Where the experts are,** from `out/handoff-0199/sessions/chat-lines.txt`: slots and GiB per card, of how many; GiB in RAM and whether page-locked; the prompt path's borrowed slots and how many of them have a copy in RAM; VRAM still free per card.
- **Why it is as fast as it is:** hits in decode, and from the decode timing where an average window spends its time in both modes, above all waiting for the CPU's experts, per card.
- RAM: free before, loaded, lowest; swap. CPU watts and load against `r12`.
- Driver pauses, non-finite events, window or link errors, prompt mismatches, failed requests. Anything read from the SSD during the replays, if the log says so.
- Numbers only; no home paths, host or user names.
