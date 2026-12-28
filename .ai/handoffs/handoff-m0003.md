# Handoff m0003: M2, drafting and serving

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28.

## Tier
2

## Objective
The split on two R9700s writes with drafts, answers through the Strata server, and handles a failing worker.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m4-mixed-cards`, which contains this milestone. Start only after handoff m0002 has passed.
- **Not tested on a GPU.** With the stand-in runtime (`mixed_split/tests/fake_gpu`), two and three real processes give the answers of one process: plain, drafted, sampled, stopped, after a refused step. A lost and a stuck worker end the request and the host.
- **Not run anywhere: the DMTP5 drafter in a split.** The toy model has none. It runs on the host only.
- No checkpoints in this build: every request reads its whole prompt.
- `NCX_SPLIT_TIME=1` prints per request how long the host waited for each stage and how long its own part took.

## Tasks
1. Use the split builds of handoff m0001, or build again as described there if the engine has changed since: `build-ncx-hip-split/strata-nemochonk` and `build-ncx-cuda-split/ncx`. Run `python3 mixed_split/tools/check_off_is_upstream.py`, `python3 mixed_split/tests/test_ncx_tools.py`, and the stand-in tests.
2. **Fixed windows** (IQ2_XS, options as in handoff m0002, one cut near the middle):
   `ident2 ... --dmtp5 $D --first-prompt 1 --gen 200` and `spec2 ... --dmtp5 $D --gen 256`, with the split. Expected: the same summary as the baseline's `out/handoff-m0002/ident2-one.txt`, and `identical` for the same prompts as in `spec2-one.txt`.
3. **Through the server.** A copy of the run config in `out/handoff-m0003/`: `"exe"` the HIP split build, `"gpu": 1`, `"env"` with `HSA_ENABLE_SDMA`, and in `"args"` the worker's options plus `--conversation-cache-mib 0`; no vision. Check it with `python3 mixed_split/tools/ncx_check_launch.py CONFIG`, start it, then again with `--log LOG`.
4. Ten requests: short, 20,000 tokens, sampled, stopped in the middle, and two in a row with the same prompt and temperature 0. The last two must agree.
5. **A lost worker:** during an answer, send SIGTERM to the `front-stage` process. Expected: the request fails with a message, the host ends, no process stays. Then a normal start.

## Constraints
- Never SIGKILL. A worker that does not end is reported with its PID.

## Hardware Test Budget
45 minutes.

## Completion Criteria
Tasks 2 to 5 as expected, with one or more accepted drafts from DMTP5.

## Reporting
The `ident2` and `spec2` summaries beside the baseline's, the `[split]` lines of three requests, drafts used and accepted, build corrections, and the abnormal-state check.
