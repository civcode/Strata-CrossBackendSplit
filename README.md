# Strata-MixedGPU

**Run one AI model on NVIDIA and AMD graphics cards at the same time.**

Most local AI software uses graphics cards of one make only. If your PC has an NVIDIA card next to AMD cards, one of
them sits idle. Strata-MixedGPU puts all of them to work on the same model, each card running the software it was made
for: CUDA on the NVIDIA card, HIP on the AMD cards.

It is a fork of [Strata](https://github.com/Niko1221/Strata), a fast local inference engine for Qwen models, and adds
only what is needed to connect the two kinds of card. Everything else is Strata as it is.

> [!NOTE]
> **Not a competing fork.** Strata-MixedGPU is where this feature is developed and tested with the community. If it
> proves useful, reliable and maintainable, and the Strata maintainer is interested, the goal is to contribute it back
> to [Strata](https://github.com/Niko1221/Strata).

> [!WARNING]
> **Preview.** Linux only, built from source, tested on one machine. See
> **[docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md)** for setup and known issues.

## How it works

A language model is a stack of layers, and every word passes through all of them. Strata can already spread those
layers over several cards of one make. The mixed split lets the stack cross from an NVIDIA card to AMD cards: the
NVIDIA card computes the first layers, then hands its intermediate result to the AMD cards, which compute the rest.

![Native split versus mixed split: vanilla Strata passes results between its GPUs through pinned host memory; the mixed split keeps vanilla's work on both sides, a CUDA process on the NVIDIA cards and a HIP process on the AMD cards, each with vanilla's layer split across its cards, connected through shared memory and a small control protocol](docs/media/mixedgpu-seam.svg)

The work on each card is Strata's own, unchanged. What is new is the connection in the middle: a shared piece of
memory that both sides can read and write, and a small set of messages that keeps them in step. **Keep Strata vanilla
wherever possible, and make the seam small, smart and fast.**

## Keeping every card busy

Splitting a model over cards only pays off if no card waits for another. The mixed split overlaps their work in the
two places where it matters.

**Reading your prompt.** A long prompt is read in pieces. While the AMD cards work on one piece, the NVIDIA card
already prepares the next, using two buffers in turn.

![Prefill overlap: the NVIDIA GPU prepares chunk 2 while the AMD GPUs process chunk 1, alternating between buffer A and buffer B](docs/media/mixedgpu-prefill-overlap.svg)

**Writing the answer.** Strata guesses a few words ahead and then checks the guesses all at once, which is much
faster than producing one word at a time. It also starts the next batch of guesses before the current check is
finished. If the check confirms the guesses, that head start is kept; if not, it is undone. The mixed split can
keep this overlap with one or more AMD cards. Requests with repetition penalties still run one window at a time.

![MTP overlap: window 2 starts on the NVIDIA GPU on a guess while the AMD GPUs still check window 1; if all of window 1 was accepted the head start is kept, otherwise window 2 is rolled back](docs/media/mixedgpu-mtp-overlap.svg)

## Results

On the test machine (an RTX 4070 Ti SUPER and two Radeon AI PRO R9700, with Qwen3.8-Flash-Next), a coding agent ran
at **146 tokens per second** over a whole 15-minute session with an earlier configuration, and at 163 while writing
tool calls. Speed depends strongly on the task.

Against the RTX 4070 Ti SUPER alone, over three recorded agent sessions (medians, one run each):

| | Decode | Reading prompts, average over a session |
|---|---|---|
| with one R9700 limited to 16 GB | on par (+1%) | 2.3 times as fast |
| with one R9700, 32 GB | +11% | 3 times as fast |
| with two R9700s ([`c3df14-32`](docs/MIXED_SPLIT.md#performance)) | +29% | 3.8 times as fast |

The 16 GB case is a simulation and will be measured again. Details: [docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md#performance).

The machine, its configuration and every result: **[docs/TEST_SETUP.md](docs/TEST_SETUP.md)**.

## Tested hardware

Only one PC so far, and that is where you can help: **which cards do you have?**

| NVIDIA card | AMD cards | NVIDIA driver | CUDA toolkit | ROCm | System | Model | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RTX 4070 Ti SUPER, 16 GB (sm_89) | 2x Radeon AI PRO R9700, 32 GB (gfx1201) | 580 | 13.0 | 10.1 | Ubuntu 24.04, Linux 7.0 | Qwen3.8-Flash-Next IQ3_XXS | ✅ works, in daily use |
| RTX 4070 Ti SUPER, 16 GB (sm_89) | 1x Radeon AI PRO R9700, 32 GB (gfx1201) | 580 | 13.0 | 10.1 | Ubuntu 24.04, Linux 7.0 | Qwen3.8-Flash-Next IQ3_XXS | ✅ works |
| Another RTX 20, 30, 40 or 50 | RX 9060 XT, RX 9070, RX 9070 XT (gfx1200, gfx1201) | | | | | | ❔ not tested yet: be the first |
| Another RTX 20, 30, 40 or 50 | RX 7700 XT to RX 7900 XTX (gfx1100, gfx1101) | | | | | | ❔ not tested yet: be the first |

✅ works · ⚠️ works with problems · ❌ does not work · ❔ not tested yet. Strata itself runs on the cards in the last two
rows, on one make at a time; nobody has reported the two makes together yet. A 16 GB AMD card has only been simulated so
far, by limiting an R9700.

**Add your PC in two steps:**

1. In the `Strata-MixedGPU` folder, print your cards, drivers and versions. This changes nothing and also works before setup:

   ```sh
   python3 mixed_split/tools/mixed_info.py --hardware
   ```

2. Paste the output into the pinned issue
   **[Which hardware do you run?](https://github.com/civcode/Strata-MixedGPU/issues)** and say whether it works.

The output has no serial numbers, and home folders, user and computer names are replaced. "It does not work" helps too.

## Try it

You need Linux, an NVIDIA card, at least one AMD card, the NVIDIA driver and ROCm.

```sh
git clone https://github.com/civcode/Strata-MixedGPU.git
cd Strata-MixedGPU
./setup.sh --setup        # answer 3: MixedGPU
```

**Already have a Strata install or the model?** Name them, and setup downloads nothing it can find:

```sh
./setup.sh --setup \
    --data-dir ~/Strata-data \
    --gguf-dir ~/models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/IQ3_XXS
```

- `--data-dir`: the `Strata-data` folder of your existing Strata install (prepared packs and the MTP draft layer).
- `--gguf-dir`: the folder with the model's GGUF files, under their original names.
- ROCm not in `/opt/rocm`? Put `ROCM_PATH=/path/to/rocm` in front of `./setup.sh`.

More on this: [using model files you already have](docs/MIXED_SPLIT.md#use-model-files-you-already-have).

Two rules before your first run: keep `HSA_ENABLE_SDMA=0` (setup writes it; it avoids a known AMD driver fault), and
stop the server with Ctrl-C, never `kill -9`. Everything else, including tuning and switching it off, is in
[docs/MIXED_SPLIT.md](docs/MIXED_SPLIT.md).

**Prefer to build it yourself?** The mixed split runs two engines built from the same source, one for HIP (the AMD
cards) and one for CUDA (the NVIDIA card); vanilla Strata builds one GPU backend at a time, so these are two separate
CMake builds by design. The exact commands of the tested build are in
[Build by hand](docs/MIXED_SPLIT.md#build-by-hand), and why it works this way is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#two-builds-two-processes).

## Measure your speed

After setup, one command measures your installation the way it is used:

```sh
./bench.sh
```

It starts the model, sends short questions, prompts of about 4,000 and 16,000 tokens and a short agent session, and
stops the model again. That takes about 3 to 10 minutes once the model has loaded. Close other programs first.

| To do this | Add |
| --- | --- |
| Test long prompts too, up to 256K | `--long 64k,128k,192k,256k` |
| Choose the configuration, if you have several | `--config strata-<model>.json` |
| Get a quick look: every test once instead of three times | `--runs 1` |
| Compare with an earlier run | `--compare bench/results/<older folder>` |

For example, everything up to the longest prompt that fits into a context of 256K:

```sh
./bench.sh --config strata-<model>.json --long 64k,128k,192k,256k
```

- Without `--config`, it takes the newest `strata-*.json` in the folder.
- If a Strata server is already running on the configuration's port, the benchmark uses that server, with the
  settings it was started with. Stop it first to test another configuration.
- Prompts that are longer than your context are skipped.

**Reading the result:** the prompt speeds show how fast your cards read. The writing speeds come from very short
answers with thinking turned off, so they do not show how fast a coding agent will run.

The report is saved in `bench/results/`; home folders, user and computer names are replaced. Read it once before you
share it. All tests and options: [docs/COMMUNITY_BENCHMARKS.md](docs/COMMUNITY_BENCHMARKS.md#run-the-benchmark).

## Contributing

This project is for people who like to dig in. If you have an NVIDIA card and AMD cards in one PC and can debug a
build or a crash yourself, or with an AI coding agent, your help is very welcome: **pull requests, and issues that come
with a diagnosis**. (To tell us only which cards work, use the [hardware table](#tested-hardware).) The developer cannot
work through reports that only say something went wrong. Start every report with the output of `python3 mixed_split/tools/mixed_info.py` (your cards, drivers, builds, config and logs, with
paths and names removed); for a report that it works, or about speed, add the report of `./bench.sh`.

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
| [docs/TEST_SETUP.md](docs/TEST_SETUP.md) | The test machine, its configuration and results |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it works inside: what is reused, what is added, how the pipelining works |
| [.ai/](.ai/) | The development record: every plan, handoff and report |
| [README.upstream.md](README.upstream.md) | Vanilla Strata's README: models, the desktop app, the API, other backends |

The mixed split was developed with AI assistance: a chat AI wrote most of the code, the plans and the reviews; a
coding agent built, ran and measured it on the test machine; a person set the goals and made the decisions.

Strata is by Niko1221 and the Strata contributors, under the MIT licence; see [LICENSE](LICENSE).
