# Handoff m0011: the encoder on the processor ends with its engine; the rest of m0010

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29. Follows report m0010.

## Tier
2

## Objective
Repeat the Ctrl+C test of m0010 with the correction, and run its open tasks 6 and 7. Then the pictures can be merged.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **GPU runs are allowed again:** the Human User gives his word by starting this handoff. The process left over in m0010 used the processor only.
- Branch `mistral/vision`: `git fetch origin`, a clean `git status`, `git switch mistral/vision`, `git pull --ff-only`.
- **The correction** (`ncx_pictures.inc`, `ncx_serve.inc`): while the processor encodes, the engine looks for STOP and QUIT ten times a second and gives the picture up. The helper on the processor watches its socket and ends at once when the engine is gone. On a card nothing changed: a picture that has begun is finished there.
- With stand-ins: 147 checks, among them STOP, QUIT and SIGTERM in the middle of a picture.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py`, and the stand-in tests into `out/handoff-m0011/fake` (147 checks).
2. **Builds:** both `...-pictures` again in place, **only while the Human User's server is not running.** The same `build` in both. Do not touch `...-vision` and `...-split`.
3. **Processor, `./nano triple-256k --port 8090`:** one small picture and the coding request of m0006, identical to m0010.
4. **Ctrl+C 10 s into a full page on the processor:** seconds until server, engine, workers and helper have ended. Expected: a few seconds, no SIGTERM and no SIGKILL. Then start `./nano triple-256k` again at once: it must not say "already running".
5. **The client goes away:** close the connection 5 s into a full page. The log says `stopped after`; a small picture afterwards is read right.
6. **`--vision 4070` and `--vision r9700-1`:** one small picture and one page each, right answers. Ctrl+C during a page on the first R9700: everything ends, kernel log clean.
7. **`--vision-idle -1`** on the processor: the helper is there before the first picture and 90 s after it.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself.
- After-run check: give a helper on the processor 5 seconds before counting it as left over.
- Small corrections on this branch are allowed; repeat task 1 after any engine change.

## Hardware Test Budget
20 minutes. Builds and task 1 do not count.

## Completion Criteria
Tasks 1 to 7.

## Reporting
Builds and corrections; one line per task 3 to 7 with the log lines that show it, seconds for task 4; abnormal-state check; recommendation: merge `mistral/vision` into `mistral/m4-mixed-cards` and `feat/mistral-split`, yes or no.

No home paths, host or user names in the report.
