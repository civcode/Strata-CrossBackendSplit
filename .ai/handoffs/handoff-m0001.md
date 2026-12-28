# Handoff m0001: engines, one-card baseline, M0 measurements

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28. The Human User builds and runs this himself, or gives it to a Tier 2 agent.

## Objective
Working `ncx` builds for both cards, a baseline of one R9700 for the later checks, and the numbers for gate 1.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m0-pinned-checkpoints`: upstream 0.2.44 plus one fix, pinned copies of saved state on AMD (`.ai/DIVERGENCE.md`).
- **Not tested on a GPU.** In the cloud: the copy logic passes its test with a fake runtime, `ncx_main.cu` compiles for sm_89 and passes a type check for gfx1201 (with HIP 5.7 headers, not ROCm 10.1). No engine was linked there.
- `ncx` ignores unknown options. Read the options back from the start-up lines.

## Tasks
1. **Build** (from the working directory; `build*/` is ignored by Git):
   ```bash
   export PATH=/opt/rocm/core-10.1/bin:$PATH
   cmake -G Ninja -S engine/src/nemochonk/hip -B build-ncx-hip -DCMAKE_BUILD_TYPE=Release -DNC_HIP_ARCH=gfx1201 -DCMAKE_PREFIX_PATH=/opt/rocm/core-10.1
   cmake --build build-ncx-hip --target ncx
   cmake -G Ninja -S engine/src/nemochonk -B build-ncx-cuda -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_COMPILER=/usr/local/cuda-13.0/bin/nvcc -DCMAKE_CUDA_ARCHITECTURES=89
   cmake --build build-ncx-cuda --target ncx
   ```
   Both programs are called `strata-nemochonk`. Expected: `--version` prints `HIP` and `CUDA`.
2. **Baseline on one R9700** with IQ2_XS, all experts in VRAM. Everything goes to `out/handoff-m0001/`:
   ```bash
   export HSA_ENABLE_SDMA=0 HIP_VISIBLE_DEVICES=0
   E=build-ncx-hip/strata-nemochonk; O=out/handoff-m0001; mkdir -p $O
   M=<path of the IQ2_XS file>; D=<path of the DMTP5 file>
   python3 mixed_split/tools/ncx_prompts.py $O/prompts.json
   C="--model $M --prompts $O/prompts.json --ctx 32768 --tmax 2048 --kv bf16"
   $E golden $C --out $O/golden-a
   $E golden $C --out $O/golden-b
   $E gen $C --gen 128 > $O/gen.txt
   $E ident2 $C --dmtp5 $D --first-prompt 1 --gen 200 > $O/ident2.txt
   $E spec2 $C --dmtp5 $D --gen 256 > $O/spec2.txt
   diff -r $O/golden-a $O/golden-b && echo repeatable
   ```
   The start must say `experts ... (full`. Expected: `repeatable`, and `0 rows differ` in `ident2.txt`. Any other result is a finding, not a failure: M1 and M2 are compared with it.
3. **Ceiling test:** IQ2_XS against IQ3_XXS on one R9700, `--ctx 131072`, drafter on, the same prompts through the server. IQ2_XS should fit completely, IQ3_XXS to about 82%.
4. **Task comparison** by the Human User: Nano IQ3_XXS and Qwen IQ3_XXS, each on one R9700, on his agent tasks.

For runs through the server, use a copy of the run config with `"exe"` set to the built program and `"--conversation-cache-mib", "0"` in `"args"`.

## Constraints
- After each GPU run, the abnormal-state check of `.ai/WORKFLOW.md`, Section 12.
- No change to the Qwen project's folders, configurations or settings.

## Hardware Test Budget
Tasks 1 and 2: 30 minutes. Tasks 3 and 4 are the Human User's decision.

## Completion Criteria
Both programs built, the baseline saved, the repeat test answered, and the commit named in the report.

## Reporting
Build errors with the first error line, the `PLAN` and `READY` lines, the repeat result, the summary lines of `ident2` and `spec2`, and anything new in the kernel log. No home paths or host names.
