# Handoff m0005: the 4070 with one R9700, then all three cards

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28, after report m0003. Replaces the first version, which was never started. Handoff m0004 is skipped on the Human User's word.

## Tier
2

## Objective
1. A CUDA and a HIP process run Nano together for the first time, with correct answers and stable sessions: the 4070 with one R9700 (`pair`), then the 4070 with both R9700s (`triple`).
2. Speed, power, temperature, fan and sound of four layouts, so that the Human User can choose one.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m4-mixed-cards`. No engine file changed since the builds of m0001. `N=$PWD/build-ncx-cuda-split/ncx`, `H=$PWD/build-ncx-hip-split/strata-nemochonk` (absolute paths), `R=$PWD/build-ncx-hip/strata-nemochonk` is the plain engine.
- **Never run on the cards:** a CUDA and a HIP process sharing one pinned mapping from `ncx` (the Qwen split does the same), three stages, and checkpoints in a split over a session. With the stand-in for the GPU runtime, two to four processes passed all of it.
- CUDA and HIP round differently. Files or answers identical to R9700s alone are **not** expected; a mixed layout is compared with itself, and `ncx_golden_diff.py` shows the distance.
- The goal is a quiet, even load at about the speed of one R9700 (`.ai/PROJECT.md`), not a record.
- Report m0003: one card needs `--tmax 2048 --kv bf16` and `NCX_PP_CHUNK=0` to read prompts in the split's chunks.
- `system_probe.py` now recognizes `ncx`. It reads fan, power and temperature per card, and the sound level meter if it is connected.

## Tasks

### 1. Without a GPU
`python3 mixed_split/tools/check_off_is_upstream.py`, `python3 mixed_split/tests/test_ncx_tools.py`, `python3 mixed_split/tests/test_system_probe.py`, and `split-info` of both builds: the same `build`. `O=out/handoff-m0005`.

### 2. Configs
`BASE` is the one-card IQ3_XXS config used in m0003. Cards free:
```bash
T=mixed_split/tools/ncx_mixed_setup.py
python3 $T plan   BASE.json --stage $N:0 --stage $H:0 --ctx 131072 | tee $O/plan-pair.txt
python3 $T config BASE.json $O/pair.json --stage $N:0 --stage $H:0 --ctx 131072
python3 mixed_split/tools/ncx_check_launch.py $O/pair.json
```
Start `pair` and ask one short question before anything longer. Then check the start's log with `--log LOG`, make the after-run check, and look at the kernel log. **Anything unusual there ends the GPU work of this handoff.**

### 3. The pair is correct
1. **Golden files,** IQ2_XS, options `C` and prompts of m0002: the 4070 alone (`$N`, with `NCX_PP_CHUNK=0`) and the pair (host `$H`, `--front-exe $N --front-layers 14 --front-gpu 0`). Then `python3 mixed_split/tools/ncx_golden_diff.py out/handoff-m0002/golden-one $O/golden-4070 $O/golden-pair`. Expected: the pair is no further from the R9700 than the 4070 alone is.
2. **`ident2`** on the pair with DMTP5, options as in m0003: `0 rows differ`.
3. **Session,** `pair.json`:
   ```bash
   S=mixed_split/tools/ncx_session.py
   python3 $S run $O/pair.json $O/pair-a.json --turns 14 --answer 150 --no-drafts
   python3 $S run $O/pair.json $O/pair-b.json --turns 14 --answer 150 --no-drafts
   python3 $S compare $O/pair-a.json $O/pair-b.json
   ```
   Expected: `complete` twice, `identical`, no `is lost` in the logs, tokens kept in all turns but the first and the one after the foreign conversation.
4. **Long prompt:** the smallest and the largest cut of `plan-pair.txt` (`config ... --layers K`), each with `$S run ... --turns 1 --start 125000 --answer 100`. Expected: both finish without running out of memory.

### 4. Three cards
1. Take the time per layer of the 4070 and of the R9700 from the `[split]` lines of a pair run (`NCX_SPLIT_TIME=1` in `env`). Choose the cut whose **three stages take about equal time per window**; the host also has the head and the drafter (about 2 ms). It must be in memory limits: `config` warns otherwise. Give the calculation in the report.
   ```bash
   python3 $T config BASE.json $O/triple.json --stage $N:0 --stage $H:0 --stage $H:1 --layers K1,K2 --ctx 131072
   ```
2. `ident2`, the session check and the 125,000-token prompt as in task 3, with this cut.
3. **A lost worker:** during an answer, SIGTERM to the middle stage. Expected: the request fails with a message, host and first stage end, no process stays. Then a normal start.

### 5. Four layouts
IQ3_XXS, 131,072 context, drafting on, conversation cache 0, equal settings, only if tasks 3 and 4 passed:
`one` (one R9700, `$R`, `NCX_PP_CHUNK=0`), `two` (the split config of m0003), `pair`, `triple`. `NCX_SPLIT_TIME=1` for the splits.

- **Speed:** the three requests of m0003 through the server at temperature 0. Report answer tokens, writing and reading speed, drafts accepted, and the `[split]` times per stage.
- **Load:** a sustained session, sampled from start to end:
  ```bash
  python3 mixed_split/tools/system_probe.py sample --out $O/<layout>-system.jsonl --root $$ & P=$!
  python3 $S run $O/<layout>.json $O/<layout>-load.json --turns 40 --start 20000 --answer 600 --grow 500
  kill -TERM $P
  ```
  Before the first one, one idle minute with the same probe (`$O/idle-system.jsonl`). Before each one, wait until the fans are back at the idle level, at most 5 minutes. Use the same R9700 for `one` and `pair`, and leave other programs alone. Then `system_probe.py report ... --idle $O/idle-system.jsonl`.

The first minute of each load is warm-up: give averages for the rest as well.

## Constraints
- One GPU job at a time; the processes of a split are one job. Never SIGKILL a GPU process.
- Swap growth while a model loads is only recorded. More than 64 MiB after `READY`, or less than 8 GiB of available RAM, ends the run.
- Correct obvious errors as small as possible on this branch, and repeat task 1 and the stand-in tests (`mixed_split/tests/fake_gpu/README.md`) after any engine change. Report anything that changes the design.
- Nothing is tuned beyond the choice of the cut. Fan curves and power limits stay as they are.
- Nothing under `~/data/models` is changed or deleted.

## Hardware Test Budget
90 minutes, above the default of 30. Waiting for the fans does not count. If time runs short: task 3, then 4, then 5.

## Completion Criteria
Tasks 3 and 4 as expected; both tables of task 5; or where and why it stopped.

## Reporting
1. **Correctness:** the golden comparison, `ident2`, sessions, long prompts and the lost worker, for `pair` and `triple`.
2. **Memory:** `PLAN` and `READY` per stage, VRAM left per card, lowest available RAM, for each layout.
3. **Speed table,** one row per layout and request.
4. **Load table,** one row per layout: per card power, busy %, junction temperature, fan % and RPM; the sound level, or that the meter was not there; total W; tokens written and tok/s of the session. One run each: say so.
5. **Where the time goes** per stage, and the cut for equal time.
6. **Abnormal-state check,** and corrections if there were any.
7. **Recommendation** in at most five lines: which layout fits the goal, and what the planner should offer by itself.

No home paths, host or user names in the report.
