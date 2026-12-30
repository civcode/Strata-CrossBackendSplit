# Strata-CrossBackendSplit

**Run one AI model on NVIDIA and AMD graphics cards at the same time.**

Most local AI software uses graphics cards of one make only. If your PC has an NVIDIA card next to AMD cards, one of
them sits idle. Strata-CrossBackendSplit puts all of them to work on the same model, each card running the software it
was made for: CUDA on the NVIDIA card, HIP on the AMD cards.

It is a fork of [Strata](https://github.com/Niko1221/Strata), a fast local inference engine for Qwen models, and adds
only what is needed to connect the two kinds of card. Everything else is Strata as it is.

> [!NOTE]
> **Not a competing fork.** Strata-CrossBackendSplit is where this feature is developed and tested with the community.
> If it proves useful, reliable and maintainable, and the Strata maintainer is interested, the goal is to contribute it
> back to [Strata](https://github.com/Niko1221/Strata).

> [!WARNING]
> **Preview.** Linux only, built from source, tested on one machine. See
> **[docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md)** for setup and known issues.

## How it works

A language model is a stack of layers, and every word passes through all of them. Strata can already spread those layers
over several cards of one make. The cross-backend split, called *mixed split* in the code and the documents, lets the
stack cross from an NVIDIA card to AMD cards: the NVIDIA card computes the first layers, then hands its intermediate
result to the AMD cards, which compute the rest.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-overview-dark.svg">
  <img alt="Overview of the mixed split. The NVIDIA cards compute the first layers and put their intermediate results into shared memory. The AMD cards compute the other layers, and the output head on the last AMD card computes the words. The generation loop keeps the correct words and starts the next round: the results for the next guess go through shared memory to the drafter on the NVIDIA side, which guesses the next words. A control link carries commands and replies between the two processes." src="docs/media/cross-backend-overview-light.svg">
</picture>

The **drafter** is a small extra part of the model that guesses the next words. The **generation loop** checks the
guesses and keeps the correct ones.

The design allows one or more cards on each side. This preview supports one NVIDIA card and one or more AMD cards;
support for several NVIDIA cards is planned.

The pictures on this page show the split for Qwen3.8-Flash-Next. Other models use the same idea, but details can differ.

The work on each card is Strata's own, unchanged. What is new is the connection in the middle: a shared piece of
memory that both sides can read and write, and a small set of messages that keeps them in step. The exact paths are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). **Keep Strata vanilla wherever possible, and make the seam small, smart and
fast.**

## Keeping every card busy

Splitting a model over cards only pays off if no card waits for another. The mixed split overlaps their work in the
two places where it matters.

**Reading your prompt.** A long prompt is read in parts. While the AMD cards work on one part, the NVIDIA card
already computes the next, using two buffers in turn.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-reading-dark.svg">
  <img alt="Reading a prompt: while the AMD card works on part 1, the NVIDIA card already computes part 2. Every further card adds a row and works on a part of its own at the same time." src="docs/media/cross-backend-reading-light.svg">
</picture>

**Writing the answer.** Strata guesses a few words ahead and then checks the guesses all at once, which is much
faster than producing one word at a time. It can also start the next round of guesses before the current check is
finished. If the check confirms the guesses, this early start is kept; if not, it is undone. The mixed split uses it by
default with two or more AMD cards. With one AMD card it is a preview option, and the next round starts after the check.
Requests with repetition penalties always run one round at a time.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cross-backend-writing-dark.svg">
  <img alt="Writing an answer: round 2 starts on the NVIDIA card while the AMD card still checks the guesses of round 1. If all guesses of round 1 were right, the early start is kept; otherwise round 2 is undone and starts again after the last correct word." src="docs/media/cross-backend-writing-light.svg">
</picture>

## Performance

Benchmark results for this preview are in preparation and will be published here. To measure your own system, see
[Benchmarking](#benchmarking).

## Models

| Model | Status | How to get it |
| --- | --- | --- |
| Qwen3.8-Flash-Next | Preview | Follow [Getting started](#getting-started) |
| Mistral 5 Nano | In development | Not ready for general use yet; follow the work on the branch [`feat/mistral-split`](https://github.com/civcode/Strata-CrossBackendSplit/tree/feat/mistral-split) |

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
   versions, and also works before installation.
2. Post the output in the pinned issue
   **[Hardware compatibility](https://github.com/civcode/Strata-CrossBackendSplit/issues)** and tell us how it went.

The output contains no serial numbers, and user names, computer names and home folders are replaced. Results from
systems where something did not work are equally valuable.

## Getting started

**Requirements**

| | |
| --- | --- |
| Operating system | Linux |
| Graphics cards | One NVIDIA card and at least one AMD card |
| Drivers | NVIDIA driver, AMD `amdgpu` driver |
| Software | ROCm. The CUDA toolkit is installed by setup if it is missing. |
| Memory | Tested with 64 GB of RAM |

**Installation**

```sh
git clone https://github.com/civcode/Strata-CrossBackendSplit.git
cd Strata-CrossBackendSplit
./setup.sh --setup
```

When setup asks which cards to use, select **Cross-backend split**. Setup then builds both engines, downloads the model
and writes the configuration. To start the server again later, run `./setup.sh`.

**Using existing files**

If you already have a Strata installation or the model files, setup can use them instead of downloading them again:

```sh
./setup.sh --setup \
    --data-dir ~/Strata-data \
    --gguf-dir ~/models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/IQ3_XXS
```

| Option | Purpose |
| --- | --- |
| `--data-dir` | The `Strata-data` folder of an existing installation |
| `--gguf-dir` | The folder with the model's GGUF files, under their original names |
| `ROCM_PATH=/path/to/rocm` | Set before `./setup.sh` if ROCm is not in `/opt/rocm` |

See [Use model files you already have](docs/MIXED_SPLIT.md#use-model-files-you-already-have) for details.

> [!IMPORTANT]
> - Keep `HSA_ENABLE_SDMA=0`, which setup writes to the configuration. It avoids a known fault in the AMD driver.
> - Stop the server with Ctrl+C and allow it to finish. Terminating it with `kill -9` can leave the graphics driver in
>   an unstable state.

**Further information**

- [Mixed split guide](docs/MIXED_SPLIT.md): configuration, tuning and known issues
- [Build by hand](docs/MIXED_SPLIT.md#build-by-hand): the exact build commands for both engines
- [Architecture](docs/ARCHITECTURE.md#two-builds-two-processes): why the mixed split uses two separate builds

## Benchmarking

`bench.sh` measures the performance of your installation and saves a report that you can share.

```sh
./bench.sh
```

The standard run measures short chat requests, prompts of about 4,000 and 16,000 tokens, and a short agent session. It
takes about 3 to 10 minutes after the model has loaded. For consistent results, close other applications first.

| Option | Purpose |
| --- | --- |
| `--long 64k,128k,192k,256k` | Adds long prompts, up to the full context |
| `--config strata-<model>.json` | Selects a configuration (default: the most recent one) |
| `--runs 1` | Runs each test once instead of three times |
| `--compare bench/results/<folder>` | Compares the results with an earlier report |

Example with prompts of up to 256K tokens:

```sh
./bench.sh --config strata-<model>.json --long 64k,128k,192k,256k
```

**Notes**

- If a Strata server is already running on the configured port, the benchmark uses it with its current settings.
- Prompts that exceed the configured context are skipped.
- Prompt speeds are representative of long inputs. Generation speeds are based on short answers without thinking and do
  not reflect sustained use with a coding agent.

Reports are saved in `bench/results/`. User names, computer names and home folders are replaced; please review a report
before sharing it. See [Community benchmarks](docs/COMMUNITY_BENCHMARKS.md#run-the-benchmark) for all tests and options.

## Contributing

This project is for people who like to dig in. If you have an NVIDIA card and AMD cards in one PC and can debug a
build or a crash yourself, or with an AI coding agent, your help is very welcome: **pull requests, and issues that come
with a diagnosis**. Reports that include logs and a description of the steps are the easiest to act on. Please start
with the output of `python3 mixed_split/tools/mixed_info.py` (your cards, drivers, builds, config and logs, with
paths and names removed); for a report that it works, or about speed, add the report of `./bench.sh`. To share only
which cards you run, see [Hardware compatibility](#hardware-compatibility).

To get up to speed, you or your agent can start with [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (how it works),
[.ai/DIVERGENCE.md](.ai/DIVERGENCE.md) (every change against vanilla Strata and why) and
[.ai/PROJECT.md](.ai/PROJECT.md) (the project's rules, including the safety rules for GPU runs). The whole development
record, written for AI agents to pick up, is in [.ai/](.ai/). Problems that also happen with vanilla Strata belong
[upstream](https://github.com/Niko1221/Strata/issues).

The aim is a change Strata can take over, so the rules follow Strata's own: the mixed split is opt-in, every engine
change sits behind the `STRATA_MIXED_SPLIT` build flag, and with that flag off the build is vanilla Strata
(`mixed_split/tools/check_off_is_vanilla.py` checks this). Please keep contributions in that shape.

## Learn more

| | |
| --- | --- |
| [docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md) | Setup, configuration, tuning, limits, known issues |
| [docs/TEST_SETUP.md](docs/TEST_SETUP.md) | The test machine, its configuration and stability record |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it works inside: what is reused, what is added, how the pipelining works |
| [.ai/](.ai/) | The development record: every plan, handoff and report |
| [README.upstream.md](README.upstream.md) | Vanilla Strata's README: models, the desktop app, the API, other backends |

The mixed split was developed with AI assistance: a chat AI wrote most of the code, the plans and the reviews; a
coding agent built, ran and measured it on the test machine; a person set the goals and made the decisions.

Strata is by Niko1221 and the Strata contributors, under the MIT licence; see [LICENSE](LICENSE).
