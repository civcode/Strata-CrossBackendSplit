# Mixed split: Mistral 5 Nano on an NVIDIA card and AMD cards together

**In development.** Strata-CrossBackendSplit, a fork of [Strata](https://github.com/Niko1221/Strata), splits one model
across GPUs of both makes. This page calls the cross-backend split by its short name in the code, the *mixed split*, and
covers **Mistral 5 Nano** (`NemoChonk-Nano-95B-A7B-Preview`). For Qwen3.8-Flash-Next, see the
[guide on the main branch](https://github.com/civcode/Strata-CrossBackendSplit/blob/main/docs/MIXED_SPLIT.md).

- Base: vanilla Strata **0.2.47**.
- Linux only, built from source.
- With the mixed split switched off, the engine is vanilla 0.2.47 plus the changes listed in
  [DIVERGENCE.md](../.ai/DIVERGENCE.md).

## Before you start: two rules for your system's safety

- **`HSA_ENABLE_SDMA=0` in every run.** It avoids a known fault in the AMD driver. `ncx_mixed_setup.py` writes it to the
  configuration.
- **Never end the engine with `kill -9`.** Press Ctrl+C once and wait. Ending it in the middle of a step can leave the
  graphics driver in an unstable state.

## Use model files you already have

Add these options to the setup command in step 2 below:

| Option | Purpose |
| --- | --- |
| `--data-dir` | The `Strata-data` folder of an existing installation |
| `--gguf-dir` | The folder with the model's GGUF file, under its original name |

Without `--data-dir`, setup uses the data folder it remembers and may move model files it finds in other Strata folders
on the same drive into it.

## Build by hand

Setup can't install the mixed split for this model yet. These are the steps of the test machine; they have not been
tried on another system.

**1. Build both engines.** The mixed split needs two engines from the same commit: one for HIP and one for CUDA. Change
the architectures (`gfx1201`, `89`) and the paths for your cards and toolkits.

```sh
export ROCM_PATH=/opt/rocm                               # your ROCm folder
export HIP_PLATFORM=amd                                  # else hipcc may pick NVIDIA on a PC with CUDA installed
export PATH="$ROCM_PATH/bin:$PATH"

# HIP engine, for the AMD cards
cmake -G Ninja -S engine/src/nemochonk/hip -B build-ncx-hip-daily \
   -DCMAKE_BUILD_TYPE=Release \
   -DCMAKE_PREFIX_PATH="$ROCM_PATH" \
   -DNC_HIP_ARCH=gfx1201 \
   -DSTRATA_MIXED_SPLIT=ON
cmake --build build-ncx-hip-daily --target ncx

# CUDA engine, for the NVIDIA card
cmake -G Ninja -S engine/src/nemochonk -B build-ncx-cuda-daily \
   -DCMAKE_BUILD_TYPE=Release \
   -DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc \
   -DCMAKE_CUDA_ARCHITECTURES=89 \
   -DSTRATA_MIXED_SPLIT=ON
cmake --build build-ncx-cuda-daily --target ncx
```

The HIP program is called `strata-nemochonk`, the CUDA program `ncx`.

**2. Run Strata's setup for one AMD card.** It downloads the model, the draft layer and the Python packages, and writes a
run config for one card, `terminal/strata-nemochonk-gsq-rco-iq3_xxs.json`. That config is only the template for the next
step; don't start it.

```sh
./setup.sh --setup --no-start --family nemochonk --model GSQ-RCO-IQ3_XXS \
    --backend hip --gpu 0 --vision no --context 131072
```

**3. Write the run config for all cards.** Name the cards in the order of the layers, the NVIDIA card first. The number
after the colon is the card's number in CUDA or HIP. With one AMD card, leave out the last `--stage`.

```sh
python3 mixed_split/tools/ncx_mixed_setup.py config \
    terminal/strata-nemochonk-gsq-rco-iq3_xxs.json terminal/strata-mistral5-nano-split.json --ctx 131072 \
    --stage "$PWD/build-ncx-cuda-daily/ncx:0" \
    --stage "$PWD/build-ncx-hip-daily/strata-nemochonk:0" \
    --stage "$PWD/build-ncx-hip-daily/strata-nemochonk:1"
```

The tool reads the free memory of each card and chooses how many layers it gets. It plans with the times of the test
machine's cards; `--help` explains how to give it others.

## Start

```sh
HSA_ENABLE_SDMA=0 NCX_DSA_FILTER=0 NCX_IDX_TILE=64 \
    terminal/.venv/bin/python terminal/serve/server.py \
    --engine strata --config "$PWD/terminal/strata-mistral5-nano-split.json" --port 8080
```

The two `NCX_` settings make long prompts faster. With `NCX_OVERLAP_MTP=1` in front as well, the next round of guesses
starts before the current check is finished. The server offers the same OpenAI- and Anthropic-compatible API on localhost
as vanilla.

`./mistral5-nano` in the main folder does all this in one command, but only on the test machine: the cards, the layers
and the location of the template are fixed in the script.

## Limits

- All layers of a card, with all their experts, must fit into its VRAM. Otherwise the engine refuses to start.
- One request at a time.
- Tested with one NVIDIA card and one or two AMD cards, mostly with ISTA-DASLab's GSQ-RCO files.
- From a source checkout only; setup, the desktop app and `strata launch` do not know the mixed split for this model.
