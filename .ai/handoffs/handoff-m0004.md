# Handoff m0004: M3, sessions

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28.

**Skipped on the Human User's word (2026-12-28). Do not execute.** Its session check is part of handoff m0005.

## Tier
2

## Objective
A long agent conversation continues from its checkpoints on two R9700s, with the answers of one process. The result is the first version for daily use (gate 2).

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m4-mixed-cards`, which contains this milestone. Start only after handoff m0003 has passed.
- **Not tested on a GPU.** With the stand-in runtime, two and three processes give the answers of one process and go on from the same checkpoints, also after going back, after another conversation, with room for two checkpoints only, and after a lost part.
- On AMD every checkpoint copy goes through the pinned buffer; one process passed with it in m0001. The conversation cache in RAM stays off.
- `mixed_split/tools/ncx_session.py` replaces the Qwen replay tools here: it talks to `ncx serve` directly, with made-up token IDs. A replay of a recorded session through the server is not part of this handoff.

## Tasks
1. Use the split builds of handoff m0001, or build again as described there if the engine has changed since: `build-ncx-hip-split/strata-nemochonk` and `build-ncx-cuda-split/ncx`. Repeat the checks without a GPU.
2. **Two configs** in `out/handoff-m0004/`, both `"backend": "hip"`, IQ2_XS, context 131072, `--tmax 2048 --kv bf16`: one process (the same split build, no `--front-*`), and the split.
3. **The session:**
   ```bash
   T=mixed_split/tools/ncx_session.py; O=out/handoff-m0004
   python3 $T run $O/one.json   $O/one-a.json   --no-drafts
   python3 $T run $O/one.json   $O/one-b.json   --no-drafts
   python3 $T run $O/split.json $O/split-a.json --no-drafts
   python3 $T compare $O/one-a.json $O/one-b.json
   python3 $T compare $O/one-a.json $O/split-a.json
   python3 $T run $O/split.json $O/split-drafts.json
   ```
   Expected: `identical` twice, no `is lost` in the logs. The last run shows drafting in a long session; its answers may differ only if one process with drafting differs, too.
4. **RAM and swap** before, during and after the last run.
5. **Gate 2 numbers**, only after tasks 3 and 4: the drafting session with IQ3_XXS and IQ3_S on the split, and IQ3_XXS on one R9700 with the plain engine. Report `read_ms` and `write_ms` totals and tokens.

## Constraints
- Watch the first long run. On swap growth or anything new in the kernel log, stop with QUIT.

## Hardware Test Budget
90 minutes, above the default of 30.

## Completion Criteria
Task 3 as expected, RAM stable, and the table of task 5.

## Reporting
The compare results, checkpoints used, RAM and swap, the gate 2 table (one run each: say so), and the abnormal-state check.
