# Handoff 0204

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-02, on the Human User's word.

## Tier
2

## State on 2027-01-02, 17:30: go on with the three runs that are left
Report 0204 stopped after `old-2` because of page faults of an R9700. What holds: **the old copy damages the K/V** (30 times in 695 restores on two cards; every event followed damage found just before it), `new-1` is clean. What is missing is how sure the new copy is.
1. The Human User restarts the PC first (his decision; he gives the word). If the boot is still the one of `old-2`, ask him.
2. **Without a GPU, from the logs of `old-2`:** when the page faults came (kernel time) and what the engine did then: between which requests, near which restore, and whether a damaged restore or the HTTP 400 and 503 belong to them. What the two failed requests were. Whether the engine started again during the run.
3. `python3 .ai/runs/0204-runner.py series` goes on with `new-2`, `new-3`, `new-4`. `old-1`, `new-1` and `old-2` are kept and not run again; **no further run with the old copy.** The engine in `out/handoff-0204/hip` is used as it is; do not build again. `prepare` is not needed again.
4. `tables`, then **add to `report-0204.md`** under "Continued": the result of all new-copy runs together first, then task 2. The budget for this part: 90 minutes.

The rules below stay. A page fault or another symptom in the after-run check of a new-copy run ends the series again: that would be an important result.

## Objective
**Report 0203 had output that is not finite three times while two agents used one server. Does the new copy from RAM to the AMD cards end it, and was the old copy the cause?**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/swap-copy-fix` (from `main`).
- **The suspect:** when the other agent takes over, its conversation is copied from ordinary memory to the cards. On HIP the card read that memory directly, while the kernel may move it. The opposite direction has gone through page-locked memory since 19 November. Now both do.
- **What changed in the engine** (`.ai/DIVERGENCE.md`, last entry): the copy; `STRATA_MIXED_PINNED_RESTORE=0` for the old one; `STRATA_MIXED_SWAP_CHECK=1`, which compares the K/V on each R9700 with the copy in RAM, byte by byte, after every park and restore; and when an event happens, the finite check also looks at the K/V on the R9700s.
- **Only the HIP engine is built.** The front stage's engine is report 0198's. It says "unknown setting STRATA_MIXED_SWAP_CHECK: ignored" at the start; that is expected, the 4070 is not checked.
- **Why the check matters:** an event needs a damaged value that is not finite. The check sees every damaged byte. So it can settle the cause even if few events come.
- **Six runs, one engine, the order fixed:**

| Run | Copy to the card | Check |
|---|---|---|
| `old-1` | direct, as before | on |
| `new-1` | page-locked buffers | on |
| `old-2` | direct, as before | on |
| `new-2` | page-locked buffers | on |
| `new-3`, `new-4` | page-locked buffers | off, as it would be used |

  Each is report 0203's `switch`: two agents, 360 turns, Q2_0 on 1+2.

## Before the start
- The Mistral project and simd-bench use the same cards: start only when nothing runs there. Do not download anything.
- `out/handoff-0203/configs/switch.json` and `out/handoff-0203/pack` are used as they are.

## Tasks
1. The CPU checks: `cmake -S mixed_split -B out/handoff-0204/ms -DCMAKE_BUILD_TYPE=Release`, build, `ctest`; `python3 -m pytest mixed_split/tests` (188; without the module `regex` 186 and 2 skipped); `python3 mixed_split/tools/check_off_is_vanilla.py` (16 of 16).
2. **Build the HIP engine,** with the options of report 0196:

   ```sh
   export ROCM_PATH=/opt/rocm/core-10.1 HIP_PLATFORM=amd
   export PATH="$ROCM_PATH/bin:$ROCM_PATH/lib/llvm/bin:$PATH"
   cmake -S . -B out/handoff-0204/hip -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF -DCMAKE_PREFIX_PATH="$ROCM_PATH" \
      -DCMAKE_HIP_ARCHITECTURES=gfx1201 -DSTRATA_PREFILL_MMQ=ON -DSTRATA_MMQ=OFF \
      -DSTRATA_MIXED_SPLIT=ON -DCMAKE_BUILD_RPATH=/opt/rocm/lib
   cmake --build out/handoff-0204/hip --target strata -j "$(nproc)"
   for d in 0196 0204; do grep -E '^(STRATA_|CMAKE_HIP_|CMAKE_BUILD_|CMAKE_PREFIX_PATH)' out/handoff-$d/hip/CMakeCache.txt | sort > out/handoff-0204/options-$d.txt; done
   diff out/handoff-0204/options-0196.txt out/handoff-0204/options-0204.txt
   ```

   - Name every difference `diff` shows. If one is a `STRATA_` option other than `STRATA_BUILD_TESTS`, or `CMAKE_BUILD_TYPE`, `CMAKE_HIP_ARCHITECTURES` or `CMAKE_HIP_FLAGS`, configure and build once more with the old value and say so.
   - A problem with the build itself (paths, generator, a tool installed elsewhere) is yours to solve as long as the options and the source stay as they are. Install nothing.
   - A compile error in the new lines may be fixed if the fix does not change what the code does; name it. Another compile error: stop and report.
3. `python3 .ai/runs/0204-runner.py prepare out/handoff-0204/hip/strata` (if the engine lies elsewhere in the build folder, give that path). Exit 3: stop and report.
4. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0204-runner.py series` (`touch out/handoff-0204/stop` ends it after the current run; never `systemctl stop`).
5. `python3 .ai/runs/0204-runner.py tables > out/handoff-0204/tables.md`, then the report.

- **An event, a difference or a wrong answer is a result:** nothing is stopped, repeated, tuned or added because of it. **That holds for the new copy too:** if it also shows differences or events, do not look for a fix; report it.
- **A fault of the script is yours to fix** (commit it, rename the failed run's folder to `...-try-1`, run the series again, say so).
- **If an engine or a server is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- Nothing in `~/data/models`, `~/models`, `~/workspace/Strata`, `~/workspace/Strata-data` and the folders of earlier handoffs is changed or deleted. No system setting.
- The Human User's own `strata-*.json` files and engines in the checkout are left alone. If his server is running, wait for his word.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip`, `out/handoff-0196/hip`, `out/handoff-0198/clone`, `out/handoff-0199/pack`, `out/handoff-0202/pack`, `out/handoff-0203/pack` or `out/handoff-0204/hip`.**

## Hardware Test Budget
180 minutes, above the default of 30: six runs of about 20 minutes; the check makes four of them longer. The build is not counted.

## Completion Criteria
- All six runs done and the tables made; or where it stopped and why.

## Reporting
- **First, in a few sentences:** did the old copy damage anything (swaps with a difference, out of how many; after a park or after a restore), did the new one; events with the old and with the new copy, out of how many restores; wrong answers with each.
- **The tables.**
- **For each event:** run, agent and turn if it can be told, position, the last restore, the `K/V in VRAM` lines that are not 0, and whether the last swap check before it showed a difference. The 60 log lines before it in `out/handoff-0204/`.
- **For each swap with a difference:** what the tables say, and whether a driver pause was logged within the 20 lines before it.
- What the new copy costs: milliseconds per 100,000 tokens, `new-3` and `new-4` against report 0203's `switch` (same line in its log).
- Lowest free RAM, swap, driver pauses, failed requests, window or link errors, after-run checks. The build's differences.
- Numbers only; no home paths, host or user names.
