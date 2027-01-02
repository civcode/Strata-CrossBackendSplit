# Strata-CrossBackendSplit for Mistral 5 Nano

**Run Mistral 5 Nano on NVIDIA and AMD graphics cards at the same time.**

Strata-CrossBackendSplit is a fork of [Strata](https://github.com/Niko1221/Strata), a local inference engine. It runs one
model across CUDA and HIP. This branch does it for **Mistral 5 Nano** (`NemoChonk-Nano-95B-A7B-Preview`), based on
Strata 0.2.47. For Qwen3.8-Flash-Next, see the
[main branch](https://github.com/civcode/Strata-CrossBackendSplit).

> [!IMPORTANT]
> **In development.** It is in use on the developer's machine, Linux only. There is no automatic setup for other
> systems yet: the engines are built and configured by hand, see [Getting started](#getting-started).

## Why split across backends

- **The whole model in graphics memory.** The VRAM of all cards counts. The 3-bit model (37 GB) doesn't fit on one 32 GB
  card; on three cards there is also room for 4-bit files of 53 GB.
- **Less RAM.** No experts stay in RAM. In a test with the 3-bit model, the split used about 10 GiB of RAM and a single
  32 GB card about 38 GiB.
- **Each card uses its own backend.** The NVIDIA card runs CUDA and the AMD cards run HIP, each with the code written for
  it, instead of one common backend for both.
- **The load is shared.** Each card does part of the work and stays quieter than one card that does everything.

It isn't always faster: in its default setting, the split generates tokens at about the speed of one Radeon AI PRO R9700.
See [Performance](#performance).

## How it works

Each card computes some of the model's 40 layers and hands its intermediate results to the next card. The NVIDIA card
computes the first layers, the AMD cards compute the rest. Every card has a process of its own, built for its backend.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/mistral5-nano-overview-dark.svg">
  <img alt="Overview of the split. The NVIDIA card computes the first layers and puts its intermediate results into shared memory. The next AMD cards compute their layers and hand their results on in the same way. The last AMD card computes the last layers and the output head. Its generation loop keeps the correct words, the drafter guesses the next ones, and a control link carries them and the commands to the other cards." src="docs/media/mistral5-nano-overview-light.svg">
</picture>

The **drafter** is a small extra part of the model that guesses the next words. The **generation loop** checks the
guesses and keeps the correct ones. The drafter normally runs on the last card and can be moved to any other.

All layers of a card, with all their experts, must fit into its VRAM. If they don't, the engine refuses to start.

## Keeping every card busy

**Prompt processing.** A long prompt is read in parts. While one card works on part 1, the card before it already
computes part 2. This is on by default.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-reading-dark.svg">
  <img alt="Prompt processing: while the AMD card works on part 1, the NVIDIA card already computes part 2. Every further card adds a row and works on a part of its own at the same time." src="docs/media/cross-backend-reading-light.svg">
</picture>

**Token generation.** Strata guesses a few words ahead and then checks the guesses all at once, which is faster than
producing one word at a time. By default, the cards take turns here, which keeps them cool and quiet. With `--fast`, the
next round starts before the current check is finished. If the check confirms the guesses, this early start is kept; if
not, it is undone.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/mistral5-nano-writing-dark.svg">
  <img alt="Token generation with --fast: round 2 starts on the NVIDIA card while the AMD cards still check the guesses of round 1. If all guesses of round 1 were right, the early start is kept; otherwise round 2 is undone and starts again after the last correct word." src="docs/media/mistral5-nano-writing-light.svg">
</picture>

## Performance

Measured on one machine with an RTX 4070 Ti SUPER and two Radeon AI PRO R9700, `GSQ-RCO-IQ3_XXS`, 256K context. The
test repeats 40 requests of a real coding session with about 165,000 to 200,000 tokens of context.

| | One R9700 | Three cards, default | Three cards, `--fast` |
| --- | --- | --- | --- |
| Thinking | 114 tok/s | 113 tok/s | 120 tok/s |
| Tool calls | 181 tok/s | 184 tok/s | 203 tok/s |
| Power of all cards | 262 W | 283 W | 365 W |
| R9700 fans | 56–58% | 27–28% | 29–32% |
| Hottest R9700 (hotspot, peak) | 100 °C | 97 °C | 105 °C |
| Sound level while generating | 52 dB(A) | 43 dB(A) | 43 dB(A) |

These are averages of two or three runs. The answers differ from run to run, so differences of a few percent mean little.
The sound level depends on the case and the room.

Prompt processing on three cards, default setting, nothing cached:

| Prompt | Speed | Time to the first token |
| --- | --- | --- |
| 64K | 9,750 tok/s | 7 s |
| 128K | 9,460 tok/s | 14 s |
| 196K | 9,090 tok/s | 22 s |
| 256K | 8,590 tok/s | 31 s |

Details: [generation](.ai/reports/report-m0037.md), [prompt processing](.ai/reports/report-m0030.md).

## Model files

| File | Size | Status |
| --- | --- | --- |
| [ISTA-DASLab](https://huggingface.co/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF) `GSQ-RCO-IQ3_XXS` | 37.0 GB | In daily use, recommended |
| ISTA-DASLab `GSQ-RCO-IQ2_XS` | 31.1 GB | Used for tests |
| ISTA-DASLab `GSQ-RCO-IQ3_S` | 40.0 GB | Tested briefly, on two R9700 |
| [Unsloth](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF) `UD-Q4_K_XL` | 53.4 GB | Works on three cards; generates about 25% slower than `IQ3_XXS` and reads prompts about a third slower |
| Unsloth `UD-Q8_K_XL` | 58 GB | Not tested yet |

The split also supports pictures, the drafter (DMTP5) and a cache in RAM for earlier conversations.

## Hardware compatibility

| NVIDIA | AMD | OS | CUDA | ROCm | Status |
| --- | --- | --- | --- | --- | --- |
| RTX 4070 Ti SUPER | 2× R9700 | Ubuntu 24.04 | 13.0 | 10.1 | <img src="docs/media/status-developer-verified.svg" alt="Developer verified"> |
| RTX 4070 Ti SUPER | 1× R9700 | Ubuntu 24.04 | 13.0 | 10.1 | Passed its tests with an earlier version ([report](.ai/reports/report-m0005.md)) |

If you try another combination, please tell us how it went in the issue
**[Hardware compatibility](https://github.com/civcode/Strata-CrossBackendSplit/issues/1)**. Name the model, your cards
and the versions of CUDA and ROCm. Results from systems where something did not work are equally valuable.

## Getting started

These are the steps used on the developer's machine. They have not been tried on another system yet, so expect to adapt
them.

**Requirements**

| | |
| --- | --- |
| Operating system | Linux |
| Graphics cards | One NVIDIA card and at least one AMD card, with enough VRAM together for the whole model |
| Software | NVIDIA driver, CUDA toolkit, AMD `amdgpu` driver, ROCm, CMake, Ninja |

> [!IMPORTANT]
> - Keep `HSA_ENABLE_SDMA=0` in every run. It avoids a known fault in the AMD driver.
> - Stop the server with Ctrl+C once and allow it to finish. Terminating it with `kill -9` can leave the graphics driver
>   in an unstable state.

**1. Get the code**

```sh
git clone --branch feat/mistral-split https://github.com/civcode/Strata-CrossBackendSplit.git
cd Strata-CrossBackendSplit
```

**2. Build both engines**

Set the paths and the two architectures for your system: `gfx1201` is the R9700, `89` the RTX 40 series.

```sh
export PATH=/opt/rocm/bin:$PATH
cmake -G Ninja -S engine/src/nemochonk/hip -B build-ncx-hip-daily -DCMAKE_BUILD_TYPE=Release \
    -DSTRATA_MIXED_SPLIT=ON -DNC_HIP_ARCH=gfx1201 -DCMAKE_PREFIX_PATH=/opt/rocm
cmake --build build-ncx-hip-daily --target ncx

cmake -G Ninja -S engine/src/nemochonk -B build-ncx-cuda-daily -DCMAKE_BUILD_TYPE=Release \
    -DSTRATA_MIXED_SPLIT=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc
cmake --build build-ncx-cuda-daily --target ncx
```

**3. Run Strata's setup for one AMD card**

It downloads the model, the drafter and the Python packages, and writes a configuration for one card.

```sh
./setup.sh --setup --no-start --family nemochonk --model GSQ-RCO-IQ3_XXS \
    --backend hip --gpu 0 --vision no --context 131072
```

If you already have the model file, add `--gguf-dir` with its folder.

**4. Write the configuration for all cards**

Name the cards in the order of the layers, NVIDIA first. The number after the colon is the card's number in CUDA or HIP.
Leave out the last line if you have one AMD card. The tool checks how much memory is free and chooses the layers.

```sh
mkdir -p out
python3 mixed_split/tools/ncx_mixed_setup.py config \
    terminal/strata-nemochonk-gsq-rco-iq3_xxs.json out/mistral5-nano-split.json --ctx 131072 \
    --stage "$PWD/build-ncx-cuda-daily/ncx:0" \
    --stage "$PWD/build-ncx-hip-daily/strata-nemochonk:0" \
    --stage "$PWD/build-ncx-hip-daily/strata-nemochonk:1"
```

The first file is the one that setup wrote in step 3. The planned times per layer are those of the developer's cards; for
others, see `python3 mixed_split/tools/ncx_mixed_setup.py --help`.

**5. Start the server**

```sh
HSA_ENABLE_SDMA=0 NCX_DSA_FILTER=0 NCX_IDX_TILE=64 \
    terminal/.venv/bin/python terminal/serve/server.py \
    --engine strata --config out/mistral5-nano-split.json --port 8080
```

The two `NCX_` settings make long prompts faster. The server offers an OpenAI-compatible API at
`http://127.0.0.1:8080/v1`.

## The start command `mistral5-nano`

On the developer's machine, one command writes the configuration, checks it and starts the server:

```sh
./mistral5-nano triple-256k           # default: quiet, even load
./mistral5-nano triple-256k --fast    # faster, more power
```

**It doesn't work on other systems yet:** the cards, the number of layers and the location of the base configuration are
fixed in the script.

| Option | Purpose |
| --- | --- |
| `--fast` | Starts the next round early and moves the drafter to the NVIDIA card |
| `--model ud-q4_k_xl` | Selects another model file |
| `--layers 14,14,12` | Sets the layers per card |
| `--drafter`, `--vision` | Choose the card for the drafter and for reading pictures |
| `--conversation-cache-gib 8` | Sets the RAM for earlier conversations; `0` switches the cache off |
| `--dry-run` | Writes and checks the configuration without starting |

`./mistral5-nano --help` lists all options.

## Benchmarking

Strata's benchmark can measure a server that is already running:

```sh
terminal/.venv/bin/python terminal/tools/strata_bench.py --url http://127.0.0.1:8080
```

It uses short answers without thinking and does not reflect sustained use with a coding agent. The numbers under
[Performance](#performance) come from a recorded coding session instead.

## Contributing

Pull requests are welcome, and so are issues that come with logs and the steps to reproduce them.
[.ai/PROJECT.md](.ai/PROJECT.md) has the project's rules.

## Learn more

| | |
| --- | --- |
| [Specification](.ai/design/mistral-split-specification.md) | How the split works inside |
| [Roadmap](.ai/design/mistral-split-roadmap.md) | The milestones and what each one had to prove |
| [Changes to Strata](.ai/DIVERGENCE.md) | Every difference from the original, file by file |
| [.ai/](.ai/) | The development record: every plan, handoff and report |
| [README.upstream.md](README.upstream.md) | The README of the original Strata: models, the desktop app, the API, other backends |

The split was developed with AI assistance: a chat AI wrote most of the code, the plans and the reviews; a coding agent
built, ran and measured it on the test machine; a person set the goals and made the decisions.

Strata is by Niko1221 and the Strata contributors, under the MIT licence; see [LICENSE](LICENSE). Mistral 5 Nano is a
model by Mistral AI with a licence of its own.
