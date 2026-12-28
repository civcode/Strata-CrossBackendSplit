# Handoff m0005: M4, mixed cards

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28.

## Tier
2

## Objective
The RTX 4070 Ti SUPER runs the first layers, one R9700 the rest, with correct answers. Then the numbers for gate 3.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m4-mixed-cards`, which contains this milestone. Start only after handoff m0004 has passed.
- **Not tested on a GPU.** The engine code is M3's plus `plan-stages`. What is new on the cards: a CUDA and a HIP process sharing one pinned mapping from `ncx`. The Qwen split does the same.
- CUDA and HIP round differently: files identical to one card are not expected.
- `mixed_split/tools/ncx_mixed_setup.py` lists the cuts that fit and writes the run config. The base config is only read.

## Tasks
1. Use the split builds of handoff m0001, or build again as described there if the engine has changed since: `build-ncx-hip-split/strata-nemochonk` and `build-ncx-cuda-split/ncx`. Repeat the checks without a GPU, and `python3 mixed_split/tests/test_ncx_tools.py`.
2. **Cuts and config**, with the cards free. `H` and `N` are the absolute paths of the HIP and the CUDA split build:
   ```bash
   T=mixed_split/tools/ncx_mixed_setup.py; O=out/handoff-m0005
   python3 $T plan   <base config of IQ3_XXS> --stage $N:0 --stage $H:0 --ctx 131072
   python3 $T config <base config of IQ3_XXS> $O/mixed.json --stage $N:0 --stage $H:0 --ctx 131072
   python3 mixed_split/tools/ncx_check_launch.py $O/mixed.json
   ```
   Start the smallest and the largest cut that `plan` lists, and read a prompt of about 130,000 tokens with each. Expected: both load, neither runs out of memory.
3. **Golden files** with IQ2_XS, 32K context, options as in handoff m0002: the 4070 alone (part of the experts in RAM) and the mixed pair (`--front-exe $N`). Then
   `python3 mixed_split/tools/ncx_golden_diff.py out/handoff-m0002/golden-one $O/golden-4070 $O/golden-mixed`.
   Expected: the mixed pair is no further from the R9700 than the 4070 alone is.
4. **The checks of M2 and M3 on the mixed pair:** `ident2` with `0 rows differ`; `ncx_session.py run` twice without drafts, `compare` says `identical`.
5. **Gate 3 numbers** with `NCX_SPLIT_TIME=1`: `ncx_session.py run` with IQ3_XXS at 128K on the mixed pair, on two R9700s, and on one R9700 with the plain engine. Drafting on, the same options.

## Constraints
- The cards take turns in this version. A slower result than two R9700s is a finding, not a failure.

## Hardware Test Budget
90 minutes, above the default of 30.

## Completion Criteria
Tasks 2 to 4 as expected, and the table of task 5.

## Reporting
The `plan` table, the golden comparison, the session comparison, per setup the read and write totals, and the `[split]` lines: how long the host waited for the 4070, and how long the 4070 says it was busy. The difference is the link. Then the abnormal-state check.
