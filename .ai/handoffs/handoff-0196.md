# Handoff 0196

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01, on the Human User's word.

## Tier
2

## Objective
1. **Does 1+2 (`c3df14-32`) write faster when the second R9700 is kept awake while it waits?** `STRATA_MIXED_KEEP_AWAKE_MS=1` against off.
2. **Does a split engine end by itself** when its server gets Ctrl+C twice, or its terminal is closed, in the middle of an answer?

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/keep-awake` (from `main`). Not merged by the agent. Handoff 0188 stays on hold.
- **The option** (`keep_awake.hpp`, `generate.cpp`, off by default): while the second R9700 has no decode window, it gets an empty kernel every millisecond. In the Mistral split an R9700 that rested for 2 ms started its next kernel about 0.3 ms late, after 5 ms 0.45 ms, and keeping it awake made the windows 4 to 8% shorter (its reports m0036, m0037).
- **What to expect here:** at most 2 to 3%, because only the second R9700 rests; the first one waits in a kernel. Replays differ by up to about 3% from run to run, so they cannot show a gain of this size. The test with the same request on one server can.
- **The stop** (`mixed_split_stop_once` in `serve/server.py`): a second Ctrl+C, SIGTERM or closed terminal only prints a line for a split config; before, it ended the engine with SIGKILL. Not changed: an engine that has not ended about 25 s after the stop is still killed by the server. The test notes whether the server wanted to, and **replaces that kill by SIGTERM, so no engine is force-killed here**.
- **Checked without a GPU:** the type-check of `generate.cpp` with CUDA headers, `mixed_split_tests`, pytest (181), `check_off_is_vanilla.py` (13 of 13), and the three scripts against a made-up server, with the cases that have to stop them. **No engine was built.**

## Tasks
1. The CPU checks here: the seam library's `ctest` (`cmake -S mixed_split -B out/handoff-0196/ms -DCMAKE_BUILD_TYPE=Release`, build, `ctest`), `python3 -m pytest mixed_split/tests` (181; without the module `regex` 179 and 2 skipped), `.venv/bin/python mixed_split/tests/test_server_stop.py` (4), `python3 mixed_split/tools/check_off_is_vanilla.py`.
2. **Build the HIP engine** (changed on 2027-01-01 after two tries that stopped while configuring: ROCm was not found, then the folder belonged to another generator). It starts in a new folder; the old one is only renamed:

   ```sh
   export ROCM_PATH=/opt/rocm/core-10.1 HIP_PLATFORM=amd
   export PATH="$ROCM_PATH/bin:$ROCM_PATH/lib/llvm/bin:$PATH"
   mv out/handoff-0196/hip out/handoff-0196/hip-try-1        # the folder of the first tries: kept, not used
   cmake -S . -B out/handoff-0196/hip -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF -DCMAKE_PREFIX_PATH="$ROCM_PATH" \
      -DCMAKE_HIP_ARCHITECTURES=gfx1201 -DSTRATA_PREFILL_MMQ=ON -DSTRATA_MMQ=OFF \
      -DSTRATA_MIXED_SPLIT=ON -DCMAKE_BUILD_RPATH=/opt/rocm/lib
   cmake --build out/handoff-0196/hip --target strata -j "$(nproc)"
   for d in 0191 0196; do grep -E '^(STRATA_|CMAKE_HIP_|CMAKE_BUILD_|CMAKE_PREFIX_PATH)' out/handoff-$d/hip/CMakeCache.txt | sort > out/handoff-0196/options-$d.txt; done
   diff out/handoff-0196/options-0191.txt out/handoff-0196/options-0196.txt
   ```

   - **The engine of `out/handoff-0191/hip` is the reference.** Name every difference `diff` shows. If one is a `STRATA_` option other than `STRATA_BUILD_TESTS`, or `CMAKE_BUILD_TYPE`, `CMAKE_HIP_ARCHITECTURES` or `CMAKE_HIP_FLAGS`, configure and build once more with the old value and say so.
   - **A problem with the build itself (configuring, generator, paths, a missing tool that is installed elsewhere) is yours to solve,** as long as the options above and the source stay as they are: `out/handoff-0191/hip/CMakeCache.txt` shows what worked. Rename a folder that is in the way (`hip-try-2`, ...); that is not deleting. Say in the report what you did. Install nothing and change no system setting.
   - A compile error in the new lines may be fixed if the fix does not change what the code does; name it. Another compile error: stop and report.
   - The CUDA engine stays report 0190's (`out/handoff-0190/cuda`); nothing in the front stage changed.
- **State on 2027-01-01, 01:10:** tasks 1 and 2 are done and stay valid; the engine in `out/handoff-0196/hip` is used as it is, **do not build again**. The first `ab-12` is not valid for `code`: without thinking the server adds the model card's `presence_penalty` 1.5, and a request with a penalty is decoded in the serial loop. A fault of the test, not of the engine; the scripts now send `presence_penalty` 0. **Go on here:** `mv out/handoff-0196/replay-ab-12 out/handoff-0196/first-ab-12` (kept for the report), then task 3. `ab-12` runs again in full, decided before its new result.
3. `python3 .ai/runs/0196-runner.py configs`. Exit 3: stop and report.
4. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0196-runner.py series` (`touch out/handoff-0196/stop` ends it after the current run; never `systemctl stop`). An idle minute without a model, then in this order:

| Runs | What | About |
|---|---|---:|
| `ab-12` | 1+2, one server: three texts (thinking, code, a story behind about 180,000 tokens), each 10 times off and 10 times on in turn, 1,000 tokens each | 12 min |
| `off-1`, `on-1`, `on-2`, `off-2`, `off-3`, `on-3` | 1+2, a replay each of `session-0156b` from its start, 54 requests, `--as-live --length own --sampling recorded` | 51 min |
| `ab-2x` | as `ab-12` on the two R9700s without the 4070 | 12 min |
| `stop-12-ctrlc`, `stop-12-close`, `stop-11-ctrlc`, `stop-11-close` | 1+2 and 1+1 at 32 GB: Ctrl+C twice, or the terminal closed, 5 s after an answer began | 8 min |

5. `python3 .ai/runs/0196-runner.py tables > out/handoff-0196/tables.md`, then the report.
- **A run that fails** ends the series: report. Exit 4 in an `ab` run means that at least one text cannot be used (the switch did not work, or the engine's lines are missing): the script says which and why, the other texts are still measured, and the series goes on if the after-run check is normal. Nothing is repeated or added because of a result. No waits between the runs.
- **A stop test in which the server wanted to kill the engine is a result,** not a failed run; the series goes on. If an engine or server is still running after a stop test, the series ends: report, and kill nothing.

## Constraints
- No other code change, no other run, no system setting. `STRATA_ENGINE_NICE` is not set. Setup and the defaults are not changed.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda` or `out/handoff-0191/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
110 minutes, above the default of 30. Expected: about 85. The build is not counted.

## Completion Criteria
- The engine built, the twelve runs done and the tables made; or where it stopped and why.

## Reporting
- **Replace the text of `report-0196.md`** and mention the blocked tries in one sentence. The complete thinking text of the first `ab-12` (`python3 .ai/runs/0196-ab.py show out/handoff-0196/first-ab-12/results/ab-12/ab.json`) goes beside the new one, as a second measurement of the same text on another start; it does not count for the rule.
- **First the verdict of `ab-12`,** as the script prints it, with the table: ms per window off and on, the difference with its range, in how many rounds it was shorter.
- **Then the rule, point by point.** It was fixed before the runs: the option is recommended as the default for 1+2 only if all four hold.

| Point | Holds if |
|---|---|
| windows, `ab-12` | at least 1% shorter in all three texts (median over the rounds) |
| replays | neither thinking nor tool calls more than 3% slower with it (means of three) |
| J/tok, replays | at most 2% higher with it (means of three) |
| errors | none that the runs without it do not have |

- **How often and how long the second R9700 rests** without the option, in `ab-12` and in the replays. This says why it helps or does not.
- Answers: whether both ways wrote the same ones. If the ten without the option already differ from each other, say so; then a difference between the ways means nothing.
- Replays: thinking, tool calls and "Prompts, average of all, tok/s" with the reading seconds, each on its own; never one overall decode value. W by card, fans, J/tok with its footnote. How far the three runs of the same way are apart.
- `ab-2x` in a table of its own: it is not part of the rule; it says whether plain Strata on two AMD cards could gain from it.
- **The stop tests:** the seconds until the engine and the server had ended, and whether the server wanted to kill the engine.
- Prompt mismatches, failed requests, driver pauses, non-finite events, window or link errors, after-run checks.
- One PC, one session, three texts: say so. Numbers only; no home paths, host or user names.
