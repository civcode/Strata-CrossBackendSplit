# Handoff m0029: what do the three cards spend their time on?

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
1

Why Tier 1: the result is an analysis. Timeline, kernel tables and power have to be read together.

## Objective
A table of the five largest costs of Nano on `triple-256k`, each with its evidence and an upper limit of what removing it could bring. The Human User picks from it. **Nothing is optimized in this handoff.**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree.
- **New in the engine:** `NCX_SPLIT_TRACE=DIR` (every process writes when it works and waits, `engine/src/nemochonk/ncx/ncx_trace.inc`) and `NCX_SOFT_EXIT=1`. Without the variables the engine does what `v47` does.
- **New tools:** `mixed_split/tools/ncx_profile_run.py` starts a config of `nano` with the timeline and, if asked for, with `rocprofv3` or `nsys`. `mixed_split/tools/ncx_profile.py report DIR` makes the tables. Read both docstrings. Tested with stand-in cards and stand-in profilers, **never yet with the real `rocprofv3` and `nsys`.**
- **What is known:** a window takes 15 to 17 ms, of it about 3.4 / 6.2 / 7.1 ms on the 4070, the first and the second R9700; without overlap one card works at a time. The cards draw 305 to 315 W together during decode, 340 to 361 with `--fast`; Flash Next with overlap 425. Thinking gets about 1.75 tokens per window (calculated), tool calls 2.7.
- **Two observations of the Human User, to be explained by this profile:**
  1. Benchmarks and short tests are faster than on Flash Next, agent work is not. The benchmark (`strata_bench.py`) asks at temperature 0, without thinking, with up to about 15,000 tokens of conversation.
  2. Prefill peaks at 64K (9,730 tok/s) and falls to 5,420 at 256K. The time fits 0.65 s + 67 us x N + 0.43 ns x N^2. Expected cause: the key search of the 8 layers with sparse attention (`k_dsa_*`, `k_topk*`), which compares every new token with all earlier ones.

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-prof` and `build-ncx-cuda-prof`. The same `build` in both, protocol 12, `"trace":true` in `split-info`. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, and the stand-in groups `profile`, `server` and `write_ahead`.
2. **The timeline changes nothing:** the coding request of m0028 at temperature 0 on `triple-256k`: `v47`, `prof`, and `prof` with the timeline. Three identical answers. Otherwise stop and report.
3. **Reference without timeline,** `./nano triple-256k --build prof --port 8090`:
   - the C++ replay as in m0028, but `--start 110 --limit 40`, with `system_probe.py`
   - on the same start: `strata_bench.py --url ... ` once as it is and once with `--think`
4. **Timeline** (`./nano ... --build prof --dry-run`, then `ncx_profile_run.py out/nano/triple-256k.json out/handoff-m0029/NAME`), each with `system_probe.py`, the same 40 requests, then one prompt of about 200,000 tokens with one token of answer:
   - `triple-256k`
   - `triple-256k --fast`
5. **AMD kernels:** the same with `--amd`, default options.
   - **First a short try:** start, one answer of 50 tokens, stop. `ncx_profile.py report` must show kernels of `host` and `stage-1`, most of their time inside the steps. If it does not work in 15 minutes, record what happened and go on with task 6.
   - Then `--limit 12` and the 200,000-token prompt.
6. **4070 kernels:** the same with `--nvidia`, the short try included, then `--limit 12` and the 200,000-token prompt.
7. **The reference of task 3 again** (replay only), to see the spread.
8. **The analysis.** `ncx_profile.py report` for every run, then the ranked table (below).

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. **The handoff text from the Human User releases the GPUs: do not ask before a run** (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- **Ending a profiled run:** SIGTERM to `ncx_profile_run.py`, once. The profilers write their files after the engine ended; the tool waits up to 15 minutes. If processes are left after that, report them, do not signal them.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- The profilers keep their records in RAM until the end: stop a run cooperatively when less than 10 GiB are available.
- `draft`, `v47` and the older builds are not changed, rebuilt or deleted; `nano`'s default stays.
- **A fault in the two new tools may be corrected** (they are tools, not the engine); say what and commit it apart. No engine changes.
- Traces, `.sqlite` and CSV files stay local under `out/handoff-m0029/`. Into the repository go only the printed tables and the `--json` files, in `.ai/runs/m0029/`. No prompts, answers, home paths, host or user names.

## Hardware Test Budget
**70 minutes.** If time runs short, leave out task 7, then `--fast` in task 4.

## Completion Criteria
Tasks 1 to 8, or a stop named above, or a kernel message. Without a working `rocprofv3` or `nsys` the handoff is still complete when tasks 3, 4 and 8 are done; say what is missing.

## Reporting
1. **First: the ranked table of the five largest costs.** For each: ms per window (or per 1,000 prompt tokens), share, the card, in which phase (thinking, tool calls, prefill), the run and number that prove it, the upper limit of the gain in tok/s if it were gone, and where a change would belong (the split, the drafting, upstream's kernels, the configuration). Mark what is measured and what is derived.
2. **Observation 1:** thinking, tool calls and benchmark side by side: tokens per window, ms per window, drafts accepted. What part of the difference comes from the drafts, what from the length of the conversation? The benchmark with and without `--think`.
3. **Observation 2:** us per token by place in the prompt, per card; the kernels that grow; which card sets the pace before and after 64K.
4. Per card: working and waiting, gaps between kernels, power and clock during decode. **Is the low power draw waiting, or light work?**
5. `--fast`: windows started ahead, how many of them right, thinking and tool calls apart, and what a wrong one costs.
6. The cost of the timeline and of each profiler (tok/s against task 3).
7. The abnormal-state check with the kernel log.
