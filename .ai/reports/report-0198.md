# Report 0198 — fresh installation, second try

**Verdict: PASSED, every point**

All six runs completed, both generated configurations matched the fixed expectations, every after-run check was normal, and all six replay speed measures cleared their predetermined floors. This is one PC and one installation; model download was not tested. `HSA_ENABLE_SDMA=0` was set for every GPU run and in both configurations.

## First-time reader review

- README, Installation / Using existing files: the installation command precedes the warning that setup may move existing model files found in other Strata folders. Proposed wording before the first command: “If you have an existing Strata installation or model files, read Using existing files first; setup may otherwise move model files it finds on the same drive.”
- README, Using existing files: `ROCM_PATH` is listed beside command-line options rather than shown as an environment assignment. Proposed wording: “If ROCm is not in `/opt/rocm`, prefix the command with `ROCM_PATH=/path/to/rocm`.”
- Guide, Install / Choosing the AMD cards: the commands specify card indices but do not say explicitly that interactive backend selection still matters. Proposed wording: “Select Cross-backend split when prompted; these options select the AMD side.”
- Setup, after building: `[!]  no hipBLASLt tuning table for gfx1201 with hipBLASLt 100401 (have: gfx1201-hipblaslt-100202.txt, gfx1201-hipblaslt-100500.txt): the prompt's dense matrix products use plain hipBLAS (tools/hip/tune_hipblaslt makes a table: docs/AMD_HIP.md, Tuning table)`. Proposed addition: “The installation can continue; prompt speed may be lower until a matching tuning table is made.”
- Build output: `-- Warning: ccache not found - consider installing it for faster compilation or disable this warning with GGML_CCACHE=OFF`; compiler output also includes many warnings, including `659 warnings generated when compiling for host.` Proposed wording after the build: “These compiler warnings did not prevent the build.”
- Shutdown, first try: setup printed `[strata] stopping: the cards finish their step first ...` and `stopped.` even though the front engine was still present at the check. Proposed wording: “Stopping; waiting for both engines to exit.” Print `stopped` only after confirming both have exited. The code was fixed before this second try, in which all four stops were clean.
- Restart after a fresh build: `[!]  the installed engine (0.1.61) is older than this Strata expects: starting it as it is. Starting never updates anything; run ./update.sh (or `strata install --update`) to update it`. This was the engine just built by setup. Proposed wording: identify that the engine was built from this checkout when applicable, rather than suggesting an update.
- 1+1 setup: `[!]  256K with IQ3_XXS needs ~70 GB of RAM by setup's estimate (43 GB of experts + the context + room for the rest); this PC has 60. Kept as you chose: it may be slower or run out of RAM under load. 128K is the recommended size.` This warning is useful; proposed clarification: “This is an estimate, not a measured requirement; performance and memory use depend on the workload.”
- The deliberately obsolete setting produced `[strata] unknown setting STRATA_MIXED_C3: ignored (see docs/MIXED_SPLIT.md)`, as intended; no wording change proposed.

## First try and preparation

The first try stopped after s12: the server exited after 0.28 s and the front engine was still present at the safety check. The handoff identifies the cause as Python's subprocess Ctrl+C handling killing its child during shutdown; setup was changed to become the server process, and the runner now waits for both engines. The first try was preserved separately. The second try was fixed in advance and was not a repeat chosen because of a new result.

The second fresh public-address clone was at `66bba2684`. Tests: 185 passed, 2 skipped without `regex`; one Python `forkpty` deprecation warning. The vanilla-off check matched 13 of 13 files; preflight passed. The initial inventory contained 76 model/data files. Only `data/mtp/tensors/verified.json` changed in s12 and s11; the two restarts changed nothing in the inventory. No model, pack or drafter file was touched. Replay runs reused these files.

## Setup and start tests

Setup with both builds reached its last question in **4 min 33 s**, then became ready in **16 s**. Re-running setup without builds reached the last question in **7 s**, then became ready in **24 s**. Restart readiness was 13 s for s12-again and 19 s for s11-again.

| Question | s12 | s11 |
|---|---|---|
| Cards | 3, 1+2 | 4, 1+1 |
| NVIDIA layers | default 14 | default 14 |
| Model / size | 1 / 3, Qwen3.8-Flash-Next IQ3_XXS | same |
| Context | 6, 256K | 6, 256K |
| KV cache / experimental speed projection / quick benchmark | defaults | defaults |

| Configuration | s12, 1+2 | s11, 1+1 |
|---|---|---|
| Configuration as expected | yes | yes |
| Front / AMD | layers 0–13 / split 32, GPUs 0 and 1 | layers 0–13 / GPU 0 |
| Pipeline windows / spec | 2 / 5 | 0 / 4 |
| Vision | GPU | CPU |
| Drafting | MTP, front GPU | MTP, front GPU |
| Other fixed settings | mmap experts, MTP max 2, MTP window 16384; prefill cost 700, keep-awake interval 1 ms | prefill auto:16384; prefill cost 700, HIP adaptive copy and residency patch |

| Check | s12 | s12-again | s11 | s11-again |
|---|---|---|---|---|
| Short thinking chat | 391, 0.7 s | 391, 0.7 s | 391, 0.8 s | 391, 0.7 s |
| Long prompt question | 731946, 25,134 tokens, 5.3 s | — | 731946, 25,134 tokens, 7.1 s | — |
| Follow-up / tokens read | 80 / 30 | — | 80 / 30 | — |
| Picture | red, 0.6 s | — | red, 2.0 s | — |
| Hardware report | pass | — | pass | — |
| Drafter on NVIDIA; no non-finite, window or link errors | pass | pass | pass | pass |
| Unknown settings | none | old setting correctly flagged | none | none |
| Both engines ended / server ended after Ctrl+C | 1.40 / 1.50 s | 1.50 / 1.60 s, during answer after 347 tokens | 2.69 / 4.84 s | 1.79 / 3.24 s |
| Engines ended before server | yes | yes | yes | yes |
| After-run | normal | normal | normal | normal |

## Replays

One replay per configuration: r12 is the first 54 requests of session-0156b; r11 is live-1, 52 requests. Both used `--as-live --length own --sampling recorded`; they are different recordings and their columns are **not** a direct comparison. Earlier floors are 95% of the slowest earlier run: nine runs from reports 0196/0197 for r12, one run from report 0190 for r11. Single replays can differ by about 3%.

| Fixed acceptance measure, tok/s | r12 | Earlier / floor | r11 | Earlier / floor |
|---|---:|---:|---:|---:|
| Thinking | 103.4 | 101.7 / 96.6 | 96.9 | 97.7 / 92.8 |
| Tool calls | 162.3 | 151.6 / 144.0 | 134.9 | 134.7 / 128.0 |
| Prompts, average of all | 2,182.7 | 2,032 / 1,930.4 | 1,939.2 | 1,898 / 1,803.1 |

| Measure | r12 | r11 |
|---|---:|---:|
| Duration / after-run | 7.6 min / normal | 15.4 min / normal |
| Reading seconds / new tokens | 26.3 / 57,307 | 30.2 / 58,502 |
| Thinking tokens | 12,847 | 37,568 |
| Tool-call tokens | 33,091 | 54,884 |
| Answering tokens | 0 | 0 |
| Drafts accepted | 81.6% | 73.9% |
| Expert hits in decode | unavailable | 99.7% |
| Context | 262,144 | 262,144 |
| K/V streaming | no | no |
| Answers shortened / prompt mismatches / failed requests | 0 / 0 / 0 | 0 / 0 / 0 |
| Non-finite, window or link errors | 0 | 0 |
| Driver pauses | 15 / 3.7 s | 0 / 0.0 s |
| NVIDIA slots / first AMD slots / second AMD slots | 7,168 / 9,216 / 8,192 | 7,168 / 14,222 / — |
| NVIDIA peak VRAM | 15,625 MiB | 15,405 MiB |
| First AMD peak VRAM | 23,177 MiB | 31,990 MiB |
| Second AMD peak VRAM | 22,390 MiB | — |
| NVIDIA mean W / busy | 153 / 51% | 92 / 30% |
| First AMD mean W / busy | 193 / 80% | 239 / 88% |
| Second AMD mean W / busy | 134 / 54% | — |
| CPU mean W / busy | 45 / 6% | 77 / 35% |
| Minimum sampled MemAvailable / maximum swap used | 46,715 / 1,046 MiB | 8,891 / 1,023 MiB |

Physical cards: first AMD `0000:03:00.0`, second AMD `0000:07:00.0`, NVIDIA `0000:04:00.0`. The r12 engine reports 10.03 / 14.60 / 15.33 GiB of expert cache on those cards, respectively; r11 reports 10.03 / 24.50 GiB. Free VRAM with the engines loaded was 477 / 9,648 / 10,386 MiB for r12 and 844 / 673 MiB for r11, respectively. The four short sessions also logged GPU pauses of 187, 1,412 and 102 ms in total; replay r12's pauses are separately counted above. The service reported 1.0 GiB peak swap.

From `replay_session.py summary --ref nv`, normalized session times including pauses are **432 s** for r12 (56,410 recorded output tokens) and **762 s** for r11 (84,759 recorded output tokens). No NVIDIA reference was part of this fixed series, so speedup against NVIDIA is unavailable. These are individual recordings, not a nine-slice median. J/tok was not measured: the series did not collect an idle CPU baseline.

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
| Strata-CrossBackendSplit | mixed-split-0.2.15-preview-1-576-g66bba2684 |
| Run config | 14 layers on the NVIDIA card, layer split 32, context 262144 |

**Status:**  
**Tests:**  
**Notes:**
