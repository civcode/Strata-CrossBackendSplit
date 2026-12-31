# Handoff m0037: the quiet setting with cards that stay awake, and the build for daily use

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31.

## Tier
2

## Objective
1. m0036 showed 5 to 6% shorter windows with `--fast` when the cards stay awake. Without overlap each R9700 rests about 10 ms per window, so the quiet setting should gain, too: expected 0.9 ms of about 17 (0.45 per R9700). Measure it.
2. The quiet setting was 7 to 10% behind one R9700 (m0035, one run). See what is left, also with the drafter on the 4070.
3. `daily` is the candidate for the default build of `./nano`: everything of `awake`, the new names of the settings, and this. The Human User decides after the report.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **The settings have new names,** list with the former ones: `mixed_split/tools/ncx_settings.py`. `./nano` translates for older builds, shows the `NCX_` settings of the shell and writes them into the config. The engine of this build reads the new names only; an empty value counts as not set.
- `NCX_KEEP_GPU_AWAKE_EVERY_MS` (was `NCX_KEEP_AWAKE_MS`): with `--fast` it is 1 by default on the R9700s, the 4070 needs none. **New: it works without overlap, too, off by default there.** "Awake" below is the value 1 in the shell, "as before" is 0.
- `NCX_STAGE_TIMES=1` (was `NCX_SPLIT_TIME`) prints `[split] stage N: K empty kernels to stay awake` after every request.

## Tasks
1. **Builds** as in handoff m0025, into the new folders `build-ncx-hip-daily` and `build-ncx-cuda-daily`. The same `build` in both, protocol 12. Then `check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, the stand-in groups `exact`, `server` and `write_ahead`, one after the other.
2. **Correctness,** temperature 0, the coding request, and 800 tokens behind the 200,000-token prompt of m0033. Each pair identical, otherwise stop:
   - quiet (`./nano triple-256k --build daily`): awake against as before
   - `--fast --build daily` against `--fast --build awake` (`./nano` sets one guess, 15% and 1 ms for both)
   - With `NCX_STAGE_TIMES=1`: the empty kernels per window on every stage, quiet awake and as before, and `--fast`.
3. **After an answer the cards must rest:** quiet, awake, the server idle: average power of each R9700 from 5 to 25 s after an answer, against the same as before.
4. **Agent work:** the C++ replay (`--start 110 --limit 40`) with timeline and `system_probe.py`, all with `--build daily`, two minutes of cooling before each, in this order:
   - quiet: as before, awake, awake, as before
   - quiet, awake, `--drafter 4070`: once
   - one R9700 alone: once
   - quiet: as before, awake
   - quiet, awake, `--drafter 4070`: once
   - one R9700 alone: once
   - `--fast`: twice

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. The handoff text from the Human User releases the GPUs: do not ask before a run (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no changed settings of cards or driver.
- No other build is changed, rebuilt or deleted; `nano`'s defaults stay. No repair of the engine by the agent.

## Hardware Test Budget
70 minutes on the cards, cooling not counted. **This replaces the 30 minutes of the project file for this handoff.** If time runs short, leave out the second `--fast`, then the second run with `--drafter 4070`.

## Completion Criteria
Tasks 1 to 4, or a stop named above.

## Reporting
1. **First sentence:** does keeping the cards awake make the quiet setting faster, yes or no, and by how many ms per window.
2. Task 4 as one table: thinking and tool calls in tok/s, tokens and ms per window, J/tok, power per card, highest hotspots, fan speed in RPM and percent, median sound level of decode and of prefill apart. **The fit at 2, 3 and 4 rows and 180,000 tokens as in m0036 decides.** The spread of equal runs.
3. Quiet awake, quiet awake with the drafter on the 4070, and `--fast` against one R9700, from this handoff's runs.
4. Tasks 2 and 3 as tables, and the abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
