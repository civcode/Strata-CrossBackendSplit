# Handoff m0001: model check, builds, first tests

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28, on the Human User's word. Replaces the first version, which was never started.

## Tier
2

## Objective
The moved model files are intact, `ncx` is built for both cards, it answers on each card and through the Strata server, and the split's code is known to compile with ROCm 10.1.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** `git fetch origin`, a clean `git status`, then `git switch mistral/m0-pinned-checkpoints`. If the working directory has local changes, stop and report them.
- This branch is upstream 0.2.44 plus one fix: on AMD, saved conversation state is copied through a pinned buffer (`.ai/DIVERGENCE.md`).
- **Not tested on a GPU.** In the cloud `ncx_main.cu` compiled for sm_89 and passed a type check for gfx1201 with HIP 5.7 headers. The AMD build has never been made.
- The Human User moved the models to another disk because of missing space. **IQ2_XS is not there,** so the exact baseline is not part of this handoff.
- IQ3_XXS fits one R9700 only to about 82%; the other experts stay in RAM. On the 4070 most of them do.
- `ncx` ignores unknown options. Read the effective options back from its start-up lines.

## Tasks

### 1. The model files
In `~/data/models/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/`:

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `IQ3_XXS/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_XXS.gguf` | 37,009,231,456 | `2cf406d8e2e4d1ac09012c77a5e47a0933ff91d2a80b174dffa053b067285276` |
| `IQ3_S/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf` | 39,965,122,144 | `39f1a2f2c07d827973a198e65a7ede995d5e137cf6562e0012c11c0c21276409` |

Check size and `sha256sum` of both. **If IQ3_XXS is wrong, stop the GPU tasks** (3 to 5), do the rest and report. A wrong IQ3_S is only reported. Note how long the reading took: it shows how fast the new disk is. Also note the free space of the disks that hold `~/data` and the working directory, and whether the old model folder still exists. Delete nothing.

### 2. Build both engines
```bash
export PATH=/opt/rocm/core-10.1/bin:$PATH
cmake -G Ninja -S engine/src/nemochonk/hip -B build-ncx-hip -DCMAKE_BUILD_TYPE=Release -DNC_HIP_ARCH=gfx1201 -DCMAKE_PREFIX_PATH=/opt/rocm/core-10.1
cmake --build build-ncx-hip --target ncx
cmake -G Ninja -S engine/src/nemochonk -B build-ncx-cuda -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_COMPILER=/usr/local/cuda-13.0/bin/nvcc -DCMAKE_CUDA_ARCHITECTURES=89
cmake --build build-ncx-cuda --target ncx
```
Both programs are called `strata-nemochonk`. Expected: `--version` names HIP and CUDA. Correct build errors on this branch, as small as possible.

### 3. The engine alone on one R9700
Everything goes to `out/handoff-m0001/`. `M` is the IQ3_XXS file. Use `mixed_split/tools/after_run.py begin` and `end` around the runs.
```bash
export HSA_ENABLE_SDMA=0 HIP_VISIBLE_DEVICES=0
E=build-ncx-hip/strata-nemochonk; O=out/handoff-m0001; mkdir -p $O/golden-a $O/golden-b
python3 mixed_split/tools/ncx_prompts.py $O/prompts.json
C="--model $M --prompts $O/prompts.json --ctx 32768 --tmax 2048 --kv bf16"
$E gen $C --gen 128 > $O/gen.txt 2> $O/gen.log
$E golden $C --out $O/golden-a 2> $O/golden-a.log
$E golden $C --out $O/golden-b 2> $O/golden-b.log
diff -r $O/golden-a $O/golden-b && echo repeatable
```
Expected: no error, and finite output. `repeatable` is hoped for but not certain, because part of the experts comes from RAM. Either answer is a finding.

### 4. Strata's setup, then the server
Setup gets its own settings and data, so the Qwen installation is not touched. It downloads the drafter (1.08 GB), the tokenizer, Python packages and upstream's ready-made engine. **If it wants to download a model or more than 5 GB in all, stop it and report.**
```bash
env STRATA_SETTINGS_FILE="$HOME/workspace/Strata-data-mistral/settings.json" ./setup.sh --setup --yes --no-start \
  --family nemochonk --model GSQ-RCO-IQ3_XXS --backend hip --gpu 0 --vision no --context 131072 \
  --data-dir "$HOME/workspace/Strata-data-mistral" --models-dir "$HOME/data/models" \
  --gguf-dir "$HOME/data/models/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/IQ3_XXS"
```
Before and after it, compare a checksum of `~/.config/strata/settings.json`: it must not change.

Then copy the run config setup wrote to `out/handoff-m0001/nano-hip.json` and change the copy: `"exe"` = the absolute path of the program from task 2, `"env": {"HSA_ENABLE_SDMA": "0"}` added, `"--conversation-cache-mib", "0"` added to `"args"`, a free `"port"`. Start the server with the copy (the start script shows the command), and send five requests: a short question, a coding question of about 500 tokens of answer, a 20,000-token document with a question about it, a follow-up in that conversation, and one stopped in the middle. Expected: sensible text, `DMTP-5 loaded` and accepted drafts in the log, no `auto conversation cache` line, and the follow-up does not read the whole document again.

### 5. A session with checkpoints
This exercises the pinned copies, the only change on this branch:
```bash
T=mixed_split/tools/ncx_session.py
python3 $T run $O/nano-hip.json $O/session-a.json --turns 14 --start 20000 --answer 150
python3 $T run $O/nano-hip.json $O/session-b.json --turns 14 --start 20000 --answer 150
python3 $T compare $O/session-a.json $O/session-b.json
```
The tool starts the engine itself; stop the server first. Expected: `complete` twice, and most turns show kept tokens. `identical` is again a finding, not a condition. Record RAM and swap before, during and after. **If swap grows, end the run with QUIT and report.**

### 6. The 4070, briefly
`build-ncx-cuda/strata-nemochonk gen` with the options of task 3, `--max-prompts 2 --gen 64`, `CUDA_VISIBLE_DEVICES=0`. Expected: it answers. Skip it if less than 45 GB of RAM are free.

### 7. Compile the split, without a GPU
`git switch mistral/m4-mixed-cards`, then both CMake lines of task 2 with `-DSTRATA_MIXED_SPLIT=ON` into `build-ncx-hip-split` and `build-ncx-cuda-split`. Then:
```bash
build-ncx-hip-split/strata-nemochonk split-info; build-ncx-cuda-split/strata-nemochonk split-info
python3 mixed_split/tools/check_off_is_upstream.py
python3 mixed_split/tests/test_ncx_tools.py
cmake -G Ninja -S mixed_split -B build-ms -DCMAKE_BUILD_TYPE=Release && cmake --build build-ms && ctest --test-dir build-ms
CUDA=/usr/local/cuda-13.0 mixed_split/tests/fake_gpu/build.sh out/handoff-m0001/fake
python3 mixed_split/tests/fake_gpu/run_split_tests.py out/handoff-m0001/fake
```
Expected: the two `split-info` lines have the same `build`, then `off is the base`, `OK`, all tests passed, `all passed`. The last two commands use no card and need about 3 GB of RAM and 1 GB of disk. Correct small build errors and commit them on this branch; Chat AI moves them to where they belong. **Do not run the split on the cards yet.** Switch back to `mistral/m0-pinned-checkpoints` for the report.

## Constraints
- One GPU job at a time. Never SIGKILL a GPU process; the server and the engine get SIGINT, then SIGTERM.
- Nothing under `~/data/models` is changed or deleted, except the extras that setup adds in `nemochonk/`.
- No change to the Qwen project's folders, configurations or settings. If the Qwen models were moved, too, only say so.

## Hardware Test Budget
45 minutes, above the default of 30. Builds, hashes and task 7 do not count.

## Completion Criteria
Both hashes checked; both engines built; tasks 3 to 6 run, or where and why they stopped; task 7 with the result of every command.

## Reporting
In this order:
1. **The files:** hash and size per file, read time, free space per disk, old folder there or not.
2. **Builds:** commit, corrections, compile time, the first error line of anything that failed.
3. **Tests:** the `PLAN` and `READY` lines per card, `repeatable` or not, the five requests in one line each, drafts used and accepted, tokens per second as the engine prints them (single runs: no comparison), and the session's kept tokens, RAM and swap.
4. **Split code:** the result of each command of task 7.
5. **Abnormal-state check.**
6. **Recommendation for the next handoff** in at most five lines: is anything here in the way of the IQ2_XS baseline and the first split run on two R9700s, and is there room for 31.1 GB more?

No home paths, host or user names in the report.
