# Handoff m0012: M5, prompts read by all cards at once

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
Long prompts are read with every card at a chunk of its own. Check that nothing but the speed changes, and measure speed, heat and sound.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **New branch `mistral/m5-overlap`**, from `mistral/vision`: `git fetch origin`, a clean `git status`, `git switch mistral/m5-overlap`, `git pull --ff-only`. No new worktree.
- **New build folders `build-ncx-hip-overlap` and `build-ncx-cuda-overlap`.** The daily builds `...-pictures`, and `...-vision`, `...-split`, stay as they are. Every `./nano` below gets `--build overlap --port 8090`.
- **How it works** (`prompt_ahead.hpp`): the host sends the whole prompt to all workers. Each reads its chunks (2,048 tokens) on a thread of its own and passes the rows on through two buffers per hop. Checkpoints at every 4,096 tokens are saved by each stage in passing. A prompt of one chunk is read as before. Protocol 10.
- **`NCX_SPLIT_AHEAD=0`** switches it off: the comparison, with the same build. `NCX_SPLIT_TIME=1` prints the times of every stage. Set both in the shell or in the config's `env`, and check in the engine's log that they took effect (`prompt chunks read ahead`).
- Expected for `triple-256k`, computed from report m0005: up to 2.4 times as fast on very long prompts, about 2 times at 21,000 tokens, 1.4 times at 4,000, no gain below 2,048.
- **Not tested on a card.** With stand-ins: 183 checks, among them a refused chunk, a stop, and a lost or frozen worker in the middle of a prompt.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py`, the CPU tests of `mixed_split/` (cmake, `ctest`), and the stand-in tests into `out/handoff-m0012/fake` (183 checks).
2. **Builds** as in handoff m0011, into the two new folders. The same `build` in both, protocol 10.
3. **Same answers:** `triple-256k`, temperature 0, drafting on, read-ahead off and on: prompts of about 1,500, 4,100, 21,240 (the document of m0005) and 100,000 tokens with a question about the text, 300 tokens each; then two follow-ups on the longest. **Every answer must be identical** off and on, and the follow-ups must resume from the same checkpoint. If one differs: stop here and report the first differing token.
4. **Speed:** the same prompts, three times each, off and on, always a fresh conversation. Read tok/s, time to the first token, and the `[split]` lines.
5. **`two-128k`:** the 21,240-token prompt, off and on: identical, and the speed.
6. **Sessions:** `ncx_session.py` with the `triple-256k` config, read-ahead on: identical to one with it off.
7. **Stop and end:** close the connection 1 s into the 100,000-token prompt; the next request is right. Ctrl+C 2 s into it: how long until everything has ended, no signal to the engine, kernel log clean.
8. **A picture** (`--vision cpu`) in a prompt of more than 4,100 tokens: read right.
9. **Heat and sound:** the 100,000-token prompt five times in a row, off and on. Per card: highest hotspot, power (average and maximum), fan; the meter's median and maximum; energy per run.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Between the runs of task 9 wait until every hotspot is below 50 C.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- Small corrections on this branch are allowed; repeat task 1 after any engine change.

## Hardware Test Budget
45 minutes. Builds, task 1 and cooling down do not count.

## Completion Criteria
Tasks 1 to 9, or a difference in task 3.

## Reporting
1. **Builds:** commit, corrections.
2. **Same answers:** one line per prompt.
3. **Speed:** a table, prompt length by off and on: read tok/s, seconds to the first token, gain.
4. **Where the time goes:** the `[split]` lines of the 100,000-token prompt; which stage is the slowest.
5. **Tasks 5 to 8,** one line each with evidence.
6. **Heat and sound:** a table, off and on.
7. **Abnormal-state check.**
8. **Recommendation:** read-ahead on by default, yes or no; and whether another cut would read faster without writing slower.

No home paths, host or user names in the report.
