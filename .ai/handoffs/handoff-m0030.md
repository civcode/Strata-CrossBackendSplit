# Handoff m0030: prefill of long prompts, two existing switches

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Report m0029 found that `NCX_DSA_FILTER=0 NCX_IDX_TILE=64` reads a prompt of 200,000 tokens in 23.4 s instead of 32.8. Find out whether the answers stay right with them, and what they bring at every length. If so, `./nano` sets them by default.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree. **No build:** `v47` knows both switches; `NAME=VALUE ... ./nano ...` passes them to all three cards. Check in one worker's `/proc/PID/environ` that they arrived.
- **What they do** (`ncx_dsa_prefill.cuh`, and the search in `ncx_main.cu` around `dyn_tile`):
  - `NCX_DSA_FILTER=0`: the AMD cards leave out a shortcut for prompts over 64K. Its list holds 32,768 keys, which is what it needs on average, so 98% of its calls overflow and the full search runs as well.
  - `NCX_IDX_TILE=64`: the search always works on at least 64 rows at once. Today it is fewer above 64K, and above 128K (at 256K context) fewer than 32, where both makes change to slower kernels. Costs 48 MiB per card.
- **What is expected of the answers:** below 128K the same kernels as today, so identical (but for the 2% of the shortcut's calls that succeed). Above 128K other kernels add up the same products, so the last bits of a score may differ, and with them now and then the 2,048th key. **That alone is no fault,** as with `NCX_W2_COLSKIP`: then answers are only compared at the same setting. A fault is: a wrong answer, or a difference between two runs that both have the switches.
- "On" below means both switches set, "off" none. Always `triple-256k --build v47`, temperature 0 where answers are compared.

## Tasks
1. **Without a card:** `test_nano.py`, `test_ncx_tools.py` (now also under `pytest`), the stand-in group `profile`. The two faults of m0029 are corrected.
2. **On against off:** 800 tokens of answer behind prompts of about 2,000, 50,000, 100,000, 150,000 and 200,000 tokens. Identical, or the first token that differs. If one differs at 100,000 or below, repeat it with `NCX_DSA_FILTER=0` alone and with `NCX_IDX_TILE=64` alone.
3. **On against on, at about 200,000 tokens.** Every pair must be identical, otherwise stop and report:
   - the same request twice, from two starts
   - drafting on and off
   - `--fast` and default, both with `NCX_R4_EXPERTS=0`
   - overlapped prefill on and off (`--overlap-prefill`)
   - `ncx_session.py run --start 180000 --turns 12` twice: checkpoints, going back, another conversation in between
4. **Does it still find things?** A document of about 200,000 tokens with 20 made-up facts at even distances (a script in `out/`, no real data), then one question per fact. On and off: how many are right?
5. **Speed, off, on, on, off:** the prompts of `strata_bench.py` at 32K, 64K, 128K, 196K and 256K (the lengths the Human User measured), with `system_probe.py`: tok/s, first token, power, hotspot, fans in RPM and percent. At 256K one run per start is enough.
6. **Agent work:** the replay of m0029 (`--start 110 --limit 40`) once on and once off: seconds of prefill, seconds per request over the new tokens, decode for thinking and tool calls.
7. **Room on the cards:** VRAM left on each card after the start, on and off, also with `--fast`.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No build is made, changed or deleted. No engine change. `nano`'s defaults stay; Chat AI changes them after the report.

## Hardware Test Budget
45 minutes. If time runs short, leave out the second "on" and "off" of task 5, then task 6.

## Completion Criteria
Tasks 1 to 7, or a stop named above, or a kernel message.

## Reporting
1. **First sentence:** may `nano` set both switches by default, yes or no, and why.
2. Task 2 and 3 as one table: pair, identical or first token that differs.
3. Task 4: right answers of 20, on and off.
4. Task 5 as a table: prompt tok/s and first token by length, on and off, with the spread; power, hotspot, fans.
5. Task 6 and 7 in a few lines.
6. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
