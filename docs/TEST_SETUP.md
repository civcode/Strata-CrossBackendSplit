# Test setup: the developer's workstation

The mixed split was developed and tested on one machine. This page describes that machine, its
configuration, the workload it was tested with and its stability record. For setting up your own machine, see
[MIXED_SPLIT.md](MIXED_SPLIT.md).

![Workstation hardware topology: Ryzen 9 9950X, 64 GB DDR5, two Radeon AI PRO R9700 on PCIe 5.0 x8 each, an RTX 4070 Ti SUPER over OCuLink on PCIe 4.0 x4](media/cross-backend-topology.svg)

## Hardware

| Part | Model | Connection |
| --- | --- | --- |
| CPU | AMD Ryzen 9 9950X, 16 cores / 32 threads | |
| Mainboard | ASUS ProArt X870E-Creator WiFi, BIOS 2503 | |
| Memory | 64 GB DDR5-5600, Crucial 2× 32 GB (CT2K32G56C46U5) | |
| GPU 1 | Gigabyte Radeon AI PRO R9700, 32 GB GDDR6 (gfx1201) | PCIEX16(G5)_1, PCIe 5.0 x8 from the CPU |
| GPU 2 | Gigabyte Radeon AI PRO R9700, 32 GB GDDR6 (gfx1201) | PCIEX16(G5)_2, PCIe 5.0 x8 from the CPU; the link currently runs at 4.0 x8 |
| GPU 3 | ASUS GeForce RTX 4070 Ti SUPER, 16 GB GDDR6X (sm_89) | M.2_1 (CPU lanes) with an M.2-to-OCuLink adapter, PCIe 4.0 x4 |

80 GB of VRAM in total, on three separate devices (not one memory pool). The NVIDIA card sits on the narrowest link
of the three. What crosses it per draft window is small (the activation rows of the window's tokens), but the effect
of a wider link was not measured.

## Software

| | |
| --- | --- |
| System | Ubuntu 24.04, Linux 7.0, 16 GB swap |
| NVIDIA | driver 580, CUDA toolkit 13.0 |
| AMD | ROCm 10.1 |
| Strata | vanilla 0.2.15 with the mixed split: tag `mixed-split-0.2.15-tested-1plus2` for the two weeks, tag `mixed-split-0.2.15-preview-1` for the release check (see the stability record) |
| Build | HIP: `STRATA_PREFILL_MMQ=ON`, `STRATA_MMQ=ON`, `STRATA_MIXED_SPLIT=ON`, gfx1201; CUDA: `STRATA_MIXED_SPLIT=ON`, sm_89; Release; the commands are in [MIXED_SPLIT.md](MIXED_SPLIT.md#build-by-hand). Setup builds the same way. |
| Model | Qwen3.8-Flash-Next, GSQ-RCO IQ3_XXS (daily use and most measurements); Q2_0 in earlier tests |

## Current configuration: `c3df14-32`

Setup writes this configuration for these cards; its options are listed under
[Reference configuration](MIXED_SPLIT.md#reference-configuration).
The file: [`iq3_xxs-c3df14-32.example.json`](../mixed_split/configs/iq3_xxs-c3df14-32.example.json).

| Device | Layers | Role |
| --- | --- | --- |
| RTX 4070 Ti SUPER (CUDA process) | 0 – 13 (14 layers) | front stage, MTP drafter |
| First R9700 (HIP process) | 14 – 31 (18 layers) | host |
| Second R9700 (HIP process) | 32 – 47 (16 layers) | host, output head |

Up to December 2026 the machine used an **earlier configuration** with 15 layers on the NVIDIA card and the drafter on the
second R9700: [`iq3_xxs-mixed.example.json`](../mixed_split/configs/iq3_xxs-mixed.example.json).

## Workload

The pi coding agent working on real code: up to 256K tokens of context, compaction at 92% of it, several compactions
per long session, and an extension that prunes old tool calls.

## Stability record

- Two weeks of daily use with the earlier configuration (up to 2026-12-10): no crash, no driver fault, no non-finite
  logits. **Tested version: tag `mixed-split-0.2.15-tested-1plus2`.** The build used for those two weeks was made during
  development from engine sources identical to that tag's (`src/`, `include/`, `mixed_split/`, the CMake files); the
  only difference is two comment lines in the CMake files.
- **Preview 1** (tag `mixed-split-0.2.15-preview-1`) adds support for one AMD card
  ([reports 0099–0101](../.ai/reports/)): three engine changes, all inside the `STRATA_MIXED_SPLIT` guard. One of them
  moves the code that connects the front stage into a helper that the two-AMD path uses too, so that path's code
  changed as well. Preview 1 was checked on 2026-12-10 from a fresh clone, with both AMD cards and with one: setup,
  start, `./bench.sh`, clean stop, no GPU faults. That is a short check, not two weeks of use.
- Non-finite logits after a conversation restore, seen only with a special replay tool, never in an agent run. The
  tool re-sends the recorded prompts of an earlier agent session; because those contain the original session's replies
  instead of the ones just generated, the engine restores an earlier cached state at almost every request, a load
  pattern a normal agent run does not produce. Under this replay it happened twice, both times right after restoring
  the same 106,783-token conversation, with the engine code of this release. Vanilla's guard caught it: no wrong tokens
  were sent. It has not appeared in the two weeks of live use.
- 19 November: one host crash in a synthetic long-context stress run (214K tokens, swap in use). It ran an earlier
  build, before the snapshot hardening that this release carries, and a different configuration. The cause was not
  found; the hardening and the `HSA_ENABLE_SDMA=0` rule were the response.

See [MIXED_SPLIT.md](MIXED_SPLIT.md#known-issues).
