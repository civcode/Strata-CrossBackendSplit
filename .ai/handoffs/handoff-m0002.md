# Handoff m0002: M1, the cut is exact

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28.

## Objective
Two `ncx` processes on two R9700s give exactly the numbers of one process: prompts and plain steps, no drafting, no server.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m1-exact-cut`, on top of `mistral/m0-pinned-checkpoints`. Needs the baseline of handoff m0001.
- **Not tested on a GPU, and the HIP build only type-checked** (gfx1201, HIP 5.7 headers).
- Checked in the cloud: the full CUDA build with the option links; the CPU tests pass; the real `ncx` with a stand-in for the GPU runtime gives byte-identical results at every cut of a toy model, with two to four processes (`mixed_split/tests/fake_gpu`).
- Options on the host, one group per worker in layer order: `--front-exe` (absolute path), `--front-layers`, `--front-gpu` (the card's number in that worker's runtime), `--front-arg` (passed on). Only `golden`, `gen`, `run` and `dumptaps` accept a split in this build.

## Tasks
1. **Build** both programs again with `-DSTRATA_MIXED_SPLIT=ON` in the CMake line of handoff m0001, into `build-ncx-hip-split` and `build-ncx-cuda-split`.
2. **Without a GPU:** `python3 mixed_split/tools/check_off_is_upstream.py`, and the two commands of `mixed_split/tests/fake_gpu/README.md`. Expected: `off is the base`, `all passed`.
3. **The split on two R9700s.** `O`, `M` and `C` as in handoff m0001, but with `O2=out/handoff-m0002`:
   ```bash
   export HSA_ENABLE_SDMA=0 HIP_VISIBLE_DEVICES=1
   E=$PWD/build-ncx-hip-split/strata-nemochonk
   for K in 20 <a cut before a DSA layer> <a cut before an expert layer>; do
     S="--front-exe $E --front-layers $K --front-gpu 0"
     $E golden $C $S --out $O2/golden-$K && diff -r $O/golden-a $O2/golden-$K && echo "cut $K: identical"
     $E gen $C $S --gen 128 > $O2/gen-$K.txt
   done
   ```
   The start names each stage's layers. Compare the token lists of `gen` with the baseline (the times differ).
4. **If something differs:** the same prompt with `dumptaps --taps DIR` in both setups. The host numbers its blocks from 0, so add K. The first block that differs shows where to look.

## Constraints
- No speed comparison in this milestone.
- Fix obvious build errors yourself; report anything that changes the design.

## Hardware Test Budget
30 minutes.

## Completion Criteria
Golden files byte-identical and answers identical at all three cuts, both processes end by themselves, nothing new in the kernel log.

## Reporting
The commit, build corrections, the result per cut, the `PLAN` and `READY` lines of both stages, and the abnormal-state check.
