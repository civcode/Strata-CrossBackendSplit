# Strata-CrossBackendSplit

**Run one AI model on NVIDIA and AMD graphics cards at the same time.**

Strata-CrossBackendSplit is a fork of [Strata](https://github.com/Niko1221/Strata), a local inference engine. It runs one
model across CUDA and HIP.

> [!IMPORTANT]
> **In development.** This branch is for Mistral 5 Nano (`NemoChonk-Nano-95B-A7B-Preview`). Linux only, tested on one
> machine. See **[docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md)** for installation and limits.

## Why split across backends

- **More memory for the model.** The VRAM of all cards counts.
- **Each card uses its own backend.** The NVIDIA card runs CUDA and the AMD cards run HIP, each with the code written for
  it, instead of one common backend for both.
- **The cards work at the same time.** They overlap when reading prompts and can also overlap when generating tokens.

It helps most when a model doesn't fit on one card. The experts that don't fit stay in RAM, and that slows down both
prompt processing and token generation. If the model does fit, the fastest card alone can be just as fast.

## How it works

Strata can already split a model's layers over several cards of one make. The cross-backend split, called *mixed split*
in the code and the documents, extends this across makes: the NVIDIA card computes the first layers and hands its
intermediate results to the AMD cards, which compute the rest.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-overview-dark.svg">
  <img alt="Overview of the mixed split. The NVIDIA cards compute the first layers and put their intermediate results into shared memory. The AMD cards compute the other layers, and the output head on the last AMD card computes the words. The generation loop keeps the correct words and starts the next round: the results for the next guess go through shared memory to the drafter on the NVIDIA side, which guesses the next words. A control link carries commands and replies between the two processes." src="docs/media/cross-backend-overview-light.svg">
</picture>

The two sides are connected by shared memory, which both can read and write, and by a control link for commands and
replies. The exact paths are in the [specification](.ai/design/mistral-split-specification.md).

The **drafter** is a small extra part of the model that guesses the next words. The **generation loop** checks the
guesses and keeps the correct ones.

The design allows one or more cards on each side. This version supports one NVIDIA card and one or more AMD cards;
support for several NVIDIA cards is planned.

The pictures on this page show the split for Qwen3.8-Flash-Next. Other models use the same idea, but details can differ.

## Keeping every card busy

Splitting a model over cards only pays off if no card waits for another. The mixed split overlaps their work in the
two places where it matters.

**Prompt processing.** A long prompt is read in parts. While the AMD cards work on one part, the NVIDIA card
already computes the next, using two buffers in turn.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-reading-dark.svg">
  <img alt="Prompt processing: while the AMD card works on part 1, the NVIDIA card already computes part 2. Every further card adds a row and works on a part of its own at the same time." src="docs/media/cross-backend-reading-light.svg">
</picture>

**Token generation.** Strata guesses a few words ahead and then checks the guesses all at once, which is much
faster than producing one word at a time. It can also start the next round of guesses before the current check is
finished. If the check confirms the guesses, this early start is kept; if not, it is undone. For Mistral 5 Nano it is an
option that is off by default, and the next round starts after the check.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-writing-dark.svg">
  <img alt="Token generation: round 2 starts on the NVIDIA card while the AMD card still checks the guesses of round 1. If all guesses of round 1 were right, the early start is kept; otherwise round 2 is undone and starts again after the last correct word." src="docs/media/cross-backend-writing-light.svg">
</picture>

## Performance

Benchmark results are in preparation and will be published here. To measure your own system, see
[Benchmarking](#benchmarking).

## Models

| Model | Status | How to get it |
| --- | --- | --- |
| Qwen3.8-Flash-Next | Preview | Follow [Getting started](https://github.com/civcode/Strata-CrossBackendSplit#getting-started) on the main branch |
| Mistral 5 Nano | In development | Not ready for general use yet; this branch, see [Getting started](#getting-started) |

Each model has its own engine in Strata, so the split is built and tested for each one separately.

## Hardware compatibility

Strata-CrossBackendSplit is developed on a single workstation. Reports from other systems help us learn which
combinations of cards work, and every contribution is appreciated.

| Model | NVIDIA | AMD | OS | CUDA | ROCm | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3.8-Flash-Next | RTX 4070 Ti SUPER | 1× or 2× R9700 | Ubuntu 24.04 | 13.0 | 10.1 | <img src="docs/media/status-developer-verified.svg" alt="Developer verified"> |
| Any | RTX 5080 | R9700 | – | – | – | <img src="docs/media/status-wanted.svg" alt="Wanted"> |
| Any | RTX 3090 | RX 7900 XTX | – | – | – | <img src="docs/media/status-wanted.svg" alt="Wanted"> |
| Any | RTX 4090 | RX 9070 XT | – | – | – | <img src="docs/media/status-wanted.svg" alt="Wanted"> |

The "Wanted" rows are examples. Any other combination of NVIDIA and AMD cards is just as welcome.

**Share your results**

1. Run `python3 mixed_split/tools/mixed_info.py --hardware`. It prints your model, cards and software
   versions.
2. Post the output in the pinned issue
   **[Hardware compatibility](https://github.com/civcode/Strata-CrossBackendSplit/issues/1)** and tell us how it went.

The output contains no serial numbers, and user names, computer names and home folders are replaced. Results from
systems where something did not work are equally valuable.

## Getting started

**Requirements**

| | |
| --- | --- |
| Operating system | Linux |
| Graphics cards | One NVIDIA card and at least one AMD card |
| Drivers | NVIDIA driver, AMD `amdgpu` driver |
| Software | ROCm, CUDA toolkit, CMake, Ninja |
| Memory | Tested with 64 GB of RAM |

**Installation**

```sh
git clone --branch feat/mistral-split https://github.com/civcode/Strata-CrossBackendSplit.git
cd Strata-CrossBackendSplit
```

Setup can't install the cross-backend split for Mistral 5 Nano yet. Continue with
[Build by hand](docs/MIXED_SPLIT.md#build-by-hand): you build both engines, let setup download the model and write the
configuration with a tool.

**Using existing files**

If you already have a Strata installation or the model files, setup can use them instead of downloading them again. Add
these options to the setup command. Without them, setup may move model files it finds in other Strata folders on the same
drive.

```sh
./setup.sh --setup \
    --data-dir ~/Strata-data \
    --gguf-dir ~/models/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/IQ3_XXS
```

| Option | Purpose |
| --- | --- |
| `--data-dir` | The `Strata-data` folder of an existing installation |
| `--gguf-dir` | The folder with the model's GGUF files, under their original names |

See [Use model files you already have](docs/MIXED_SPLIT.md#use-model-files-you-already-have) for details.

> [!IMPORTANT]
> - Keep `HSA_ENABLE_SDMA=0`, which the tool writes to the configuration. It avoids a known fault in the AMD driver.
> - Stop the server with Ctrl+C and allow it to finish. Terminating it with `kill -9` can leave the graphics driver in
>   an unstable state.

**Further information**

- [Mixed split guide](docs/MIXED_SPLIT.md): installation, start and limits
- [Build by hand](docs/MIXED_SPLIT.md#build-by-hand): the exact build commands for both engines
- [Architecture](https://github.com/civcode/Strata-CrossBackendSplit/blob/main/docs/ARCHITECTURE.md#two-builds-two-processes): why the mixed split uses two separate builds

## Benchmarking

`tools/bench.sh` measures the performance of your installation and saves a report that you can share.

```sh
tools/bench.sh
```

The standard run measures short chat requests, prompts of about 4,000 and 16,000 tokens, and a short agent session. It
takes about 3 to 10 minutes after the model has loaded. For consistent results, close other applications first.

| Option | Purpose |
| --- | --- |
| `--long` | Adds a prompt of about 32,000 tokens |
| `--config strata-<model>.json` | Selects a configuration (default: the most recent one) |
| `--runs 1` | Runs each test once instead of three times |
| `--compare bench/results/<folder>` | Compares the results with an earlier report |

Example with the longer prompt:

```sh
tools/bench.sh --config strata-<model>.json --long
```

**Notes**

- If a Strata server is already running on the configured port, the benchmark uses it with its current settings.
- Prompts that exceed the configured context are skipped.
- Prompt speeds are representative of long inputs. Generation speeds are based on short answers without thinking and do
  not reflect sustained use with a coding agent.

Reports are saved in `bench/results/`. User names, computer names and home folders are replaced; please review a report
before sharing it. See [Community benchmarks](docs/COMMUNITY_BENCHMARKS.md#run-the-benchmark) for all tests and options.

## Contributing

Pull requests are welcome, and so are issues that come with logs and the steps to reproduce them;
`python3 mixed_split/tools/mixed_info.py` collects what is needed. The [specification](.ai/design/mistral-split-specification.md)
explains how it works, and [.ai/PROJECT.md](.ai/PROJECT.md) has the project's rules.

## Learn more

| | |
| --- | --- |
| [docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md) | Installation, start, limits |
| [docs/TEST_SETUP.md](https://github.com/civcode/Strata-CrossBackendSplit/blob/main/docs/TEST_SETUP.md) | The test machine, its configuration and stability record |
| [Specification](.ai/design/mistral-split-specification.md) | How it works inside: what is reused, what is added, how the pipelining works |
| [.ai/](.ai/) | The development record: every plan, handoff and report |
| [README.upstream.md](README.upstream.md) | The README of the original Strata: models, the desktop app, the API, other backends |

The mixed split was developed with AI assistance: a chat AI wrote most of the code, the plans and the reviews; a
coding agent built, ran and measured it on the test machine; a person set the goals and made the decisions.

Strata is by Niko1221 and the Strata contributors, under the MIT licence; see [LICENSE](LICENSE).
