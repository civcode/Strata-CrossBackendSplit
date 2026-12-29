# Handoff m0010: the picture encoder on the processor, loaded only when needed

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
With `--vision cpu`, the default, the encoder (about 1.8 GiB of RAM) is no longer loaded at the start. It comes with the first picture and leaves 60 s after the last one, as on the cards since m0009.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/vision`: `git fetch origin`, a clean `git status`, `git switch mistral/vision`, `git pull --ff-only`.
- **The Human User decided:** pictures on the processor by default; the option is now called `--vision` (`--vision-idle`), no longer `--pictures`.
- `./nano` now uses `build-ncx-*-pictures` by default. With the build of m0009 it still loads the encoder at the start (`split-info` has no `picture_helper_cpu`). `--build vision` is the way back.
- New: `--vision-exe EXE --vision-gpu cpu` starts the same helper with no card visible. The log says `pictures: on the processor, loaded when one comes`, then `helper started on the processor`.
- When a card's helper fails, the engine encodes that picture on the processor and frees the encoder afterwards; before, it stayed in RAM. A helper that dies is now named in the log.
- **Not tested on the hardware.** With stand-ins: 142 checks.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py` (five times, keep the output: it failed twice in 30 runs in m0009), and the stand-in tests into `out/handoff-m0010/fake` (142 checks).
2. **Before rebuilding,** with the build of m0009: `./nano triple-256k --port 8090`, one small picture, one full page, the coding request of m0006. Note first token, answers, tok/s, and the RAM of the engine process (PSS) after the start and after the pictures.
3. **Builds:** both `build-ncx-hip-pictures` and `build-ncx-cuda-pictures` again, in place, **only while the Human User's server is not running.** `split-info` of both: the same `build`, `"picture_helper_cpu":true`. Do not touch `...-vision` and `...-split`.
4. **The same as task 2 with the new build.** Answers at temperature 0 must be identical. RAM of engine and helper: after the start, while the page is encoded, 70 s after it. Also: two pictures 90 s apart (two starts, both right), and two within 60 s (one start).
5. **Ctrl+C while the full page is encoded on the processor** (it takes about 38 s): how long until everything has ended, does the server send a harder signal to the engine, and is any process left? If a SIGKILL reaches the engine, stop and report.
6. **The cards still work:** `--vision 4070` and `--vision r9700-1`, one small picture and one page each, right answers.
7. **`--vision-idle -1`:** the helper is there before the first picture and 90 s after it.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- Small corrections on this branch are allowed; repeat task 1 after any engine change.

## Hardware Test Budget
30 minutes. Builds and task 1 do not count.

## Completion Criteria
Tasks 1 to 7.

## Reporting
1. **Builds:** commit, corrections.
2. **One table, old build against new:** RAM after the start, while encoding, 70 s later; first token of the small picture and the page (first and later ones); tok/s of the coding request; answers identical or not.
3. **Tasks 5, 6, 7,** one line each with the log lines that show it.
4. **Abnormal-state check.**
5. **Recommendation:** merge `mistral/vision` into `mistral/m4-mixed-cards` and `feat/mistral-split`, yes or no.

No home paths, host or user names in the report.
