# Report 0198 — fresh installation

**Verdict: NOT PASSED**

- s12: after-run check
- s12: Ctrl+C: the engine ended by itself
- s12-again: not done
- s11: not done
- s11-again: not done
- r12: not done
- r11: not done

**Stopped (safety).** After Ctrl+C, the server exited after 0.28 s, but the after-run check still saw the front-stage engine. The runner stopped the series; no further GPU run was started. The engine was no longer present when subsequently checked; its exact termination time and cause were not established. We did not send it a kill signal. The transient service exited unsuccessfully after the runner stopped; the result does not establish whether service cleanup affected the remaining process. The engine log says `strata serve: front stage: the link ended cleanly`, but that does not make the after-run check normal.

One PC, one installation. This does not establish 1+1 functionality or the replay performance verdict; downloading model files was outside the test's scope. `HSA_ENABLE_SDMA=0` was set for the run and in its generated configuration.

## First-time reader review

- README, Installation / Using existing files: the installation command precedes the warning that setup may move existing model files found in other Strata folders. Proposed wording before the first command: “If you have an existing Strata installation or model files, read Using existing files first; setup may otherwise move model files it finds on the same drive.”
- README, Using existing files: `ROCM_PATH` is listed beside command-line options rather than shown as an environment assignment. Proposed wording: “If ROCm is not in `/opt/rocm`, prefix the command with `ROCM_PATH=/path/to/rocm`.”
- Guide, Install / Choosing the AMD cards: the commands specify card indices but do not say explicitly that interactive backend selection still matters. Proposed wording: “Select Cross-backend split when prompted; these options select the AMD side.”
- Setup, after building: `[!]  no hipBLASLt tuning table for gfx1201 with hipBLASLt 100401 (have: gfx1201-hipblaslt-100202.txt, gfx1201-hipblaslt-100500.txt): the prompt's dense matrix products use plain hipBLAS (tools/hip/tune_hipblaslt makes a table: docs/AMD_HIP.md, Tuning table)`. Proposed addition: “The installation can continue; prompt speed may be lower until a matching tuning table is made.”
- Build output: `-- Warning: ccache not found - consider installing it for faster compilation or disable this warning with GGML_CCACHE=OFF`; compiler output also includes many warnings, including `659 warnings generated when compiling for host.` Proposed wording after the build: “These compiler warnings did not prevent the build.”
- Shutdown: setup printed `[strata] stopping: the cards finish their step first ...` and `stopped.` even though the front engine was still present at the check. Proposed wording: “Stopping; waiting for both engines to exit.” Print `stopped` only after confirming both have exited.

## Setup and checks

Public-address clone at `108acf75c`: 184 tests passed, 2 skipped (`regex` unavailable); the vanilla-off check matched 13 of 13 files. The preflight check passed with 76 files inventoried. Setup built both engines and reached its last question in **4 min 32 s**, then became ready in **14 s**. A separate setup time without builds was not measured, because s11 did not run. Only `data/mtp/tensors/verified.json` changed in the model/data inventory; no model, pack or drafter file was touched.

| Question | Answer |
|---|---|
| Which cards? | 3 (1+2) |
| Layers on NVIDIA | default, 14 |
| Model / size | 1 / 3, Qwen3.8-Flash-Next IQ3_XXS |
| Context | 6, 256K |
| KV cache / experimental speed projection / quick benchmark | defaults |

The 1+2 configuration matched all runner expectations: NVIDIA front layers 0–13, AMD split at layer 32, MTP on the front, pipeline windows 2, and vision on GPU. The expected environment settings, including SDMA disabled, were present.

| s12 check | Result |
|---|---|
| Short chat with thinking | Pass: 391, 0.8 s |
| Long prompt and question | Pass: 731946, 25,134 prompt tokens, 5.1 s |
| Second question / cache reuse | Pass: 80, 30 tokens read, 0.2 s |
| Picture | Pass: red, 0.7 s |
| Hardware report | Pass, exit 0 |
| Drafter on NVIDIA / unknown settings / non-finite, window or link errors | Pass / pass / pass |
| Ctrl+C, both engines ended before check | **Fail**: server 0.28 s, front engine still present |
| Model, pack and drafter unchanged | Pass |

The engine reported expert slots: NVIDIA 7,168 (10.03 GiB), first AMD 9,216 (14.60 GiB), second AMD 8,192 (15.33 GiB). Free VRAM with everything loaded: NVIDIA 477 MiB, first AMD 9,648 MiB, second AMD 10,386 MiB. Initial reported MemAvailable was 53.1 GiB on the host and 52.8 GiB on the front; no sampled minimum is available. The engine reported GPU pauses of 397 and 883 ms; the kernel reported `amdgpu_amdkfd_restore_userptr_worker [amdgpu] hogged CPU for >10000us 35 times`. No non-finite logits, window or link errors, prompt mismatches, or failed requests were reported in the completed checks. Swap usage during the run was not sampled.

The runner's full tables, terminal log, engine log, service log and kernel excerpt remain in `out/handoff-0198/`; the tables' local after-run line includes a machine-specific path omitted here. Replay timing, speed and session comparisons are unavailable.

## Hardware report from s12

| | |
|---|---|
| Model | Qwen3.8-Flash-Next (qwen3.8-flash-next-iq3_xxs) |
| NVIDIA | RTX 4070 Ti SUPER, 16 GB (sm_89) |
| AMD | 2x Radeon AI PRO R9700, 32 GB (gfx1201) |
| Built-in graphics (not used by the split) | Radeon Graphics (gfx1036) |
| PCIe | RTX 4070 Ti SUPER: gen4 x4; Radeon AI PRO R9700: gen5 x8; Radeon AI PRO R9700: gen5 x8 (gen4 x8 at the moment) |
| NVIDIA driver | 580.196.11 (supports CUDA 13.0) |
| CUDA toolkit | 13.0 |
| ROCm | 10.1.0 |
| AMD driver | amdgpu in kernel 7.0.0-56-generic |
| System | Ubuntu 24.04.5 LTS, Linux 7.0.0-56-generic |
| Processor and memory | AMD Ryzen 9 9950X 16-Core Processor, 32 threads; 60.5 GiB RAM, 16.0 GiB swap |
| Strata-CrossBackendSplit | mixed-split-0.2.15-preview-1-571-g108acf75c |
| Run config | 14 layers on the NVIDIA card, layer split 32, context 262144 |

**Status:**  
**Tests:**  
**Notes:**
