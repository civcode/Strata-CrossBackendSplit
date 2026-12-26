# Report 0189

**Status: Blocked.** The configuration generator stopped with exit 3 before any GPU run: the `11-32` source `out/handoff-0174/configs/b-late-11-32.json` has no `STRATA_MIXED_FRONT_DRAFTER`, but the generator requires `1` for the tested configuration. In accordance with the handoff, the source was not changed and the series was not started. The `12` source passed this check. Resolve the source/configuration discrepancy before rerunning the fixed plan; no performance or correctness conclusion can be drawn yet, including about borrowed prefixes, checkpoints, prompt rows, or pipeline windows 1.

CPU checks: mixed-split CMake build and ctest passed (2/2); pytest passed (167/167); off-is-vanilla passed (13/13). HIP and CUDA engines built successfully at the handoff revision; no source fixes. Both builds use Release, mixed split enabled, tests off, and the respective documented backend, architecture and MMQ options matching the old caches. The documented HIP build additionally sets `CMAKE_BUILD_RPATH=/opt/rocm/lib`, absent from the old cache. Initially the new builds had tests enabled by default; they were reconfigured with tests off to match the old builds.

No GPU run was started, so there are no after-run results, replay tables or GPU-run processes to report. The old clone was left intact. Outputs and build logs are under `out/handoff-0189/`.
