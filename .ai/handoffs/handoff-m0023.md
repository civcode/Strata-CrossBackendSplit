# Handoff m0023: last checks of M7 and M8, then one build for everything

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Test what report m0022 left open. If all is well, the `draft` builds become the daily ones, so `--write-ahead` and `--drafter` work without `--build`. **Both stay off by default.**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Known** (reports m0016 to m0022): write-ahead and the drafter on each card give identical answers, if the layers, the cards and `NCX_R4_EXPERTS` are the same. A drafter that ends costs no token.
- **Open:** Ctrl+C with the drafter in a process of its own; power and fans with write-ahead on for both places of the drafter; the `draft` builds against the daily `chats2` builds with every option off.
- Branch `mistral/m8-drafter-place`, `git pull --ff-only`. **No build, no engine change:** the `draft` builds of m0021. Every `./nano` below gets `--port 8090`.

## Tasks
1. **As in daily use:** `triple-256k` with `--build chats2` and with `--build draft`, no other option, `NCX_R4_EXPERTS` not set: the coding request, the German text and the document question, twice each. All answers identical, the same speed, the same memory per card at readiness.
2. **Ctrl+C while it writes,** `--build draft --drafter 4070 --write-ahead on`, sent to the process group of `nano`: once; and three times within one second. Then once with `--drafter r9700-1`. Each time: seconds until all has ended, `draft-worker` too, no signal 9 in the console log, kernel log clean. Then one normal start and a short answer.
3. **Power and fans with write-ahead on:** the ten coding requests of m0022 task 4, `NCX_R4_EXPERTS=0`, the drafter on the last card and on the 4070, two minutes of cooling down before each. The same table as in m0022.
4. **Only if 1 and 2 pass: make them the daily builds.** In `nano`, the default of `--build` becomes `draft` (and the usage line); the build paths in `test_nano.py` likewise; `test_nano.py` again; `.ai/STATUS.md`: "Daily use" names the new builds and their commit, `chats2` becomes the first way back. Do not delete or rebuild `chats2`.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- If a check fails, stop and report.

## Hardware Test Budget
20 minutes. Cooling down does not count. If time runs short, leave out task 3.

## Completion Criteria
Tasks 1 to 4, or a failed check, or a kernel message.

## Reporting
One line per run of tasks 1 and 2 with evidence, the table of task 3, the kernel log, the commit of the daily builds. No home paths, host or user names in the report.
