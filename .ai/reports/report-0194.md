## Prompt speed, tok/s

| | 4070 alone: 16 cores | 8 cores | difference | one R9700: 16 cores | 8 cores | difference |
|---|---:|---:|---:|---:|---:|---:|
| 4K | 664 | 664 | +0.0% (undecided) | - | 2,055 | - |
| 16K | 2,212 | 2,214 | +0.1% (undecided) | - | 3,116 | - |
| 32K | 2,229 | 2,227 | -0.1% (undecided) | - | 3,125 | - |
| 64K | 2,226 | 2,224 | -0.1% (undecided) | - | 3,218 | - |
| 128K | 2,171 | 2,171 | +0.0% (undecided) | - | 3,143 | - |
| 192K | 2,104 | 2,105 | +0.0% (undecided) | - | 3,038 | - |
| 256K | 2,047 | 2,047 | +0.0% (undecided) | - | 2,928 | - |

# Report 0194 — cancelled series

Each test was made once per run. The user cancelled the handoff; the stop file allowed the current run to finish. Three of the eight planned runs completed, in order: nv-c16, nv-c8, r9700-c8. The remaining five were not started; neither 1+1 setup was measured. The 16 GB 1+1 configuration was to have been simulated.

One run per setting: differences up to 5% are undecided; a larger difference at one length is a hint, not a finding. The two 4070 prompt runs are virtually identical. There is no 16-core R9700 run to compare.

All three completed runs read the longest prompt, approximately 254,481 tokens. No tests were skipped and no requests failed. All after-run checks were normal and all placements were as planned. HSA_ENABLE_SDMA=0 was set for every run. Thinking was off; MTP was used.

## Time to the first token, s

| | 4070 alone: 16 cores | 8 cores | difference | one R9700: 16 cores | 8 cores | difference |
|---|---:|---:|---:|---:|---:|---:|
| 4K | 6.07 | 6.08 | +0.1% | - | 1.98 | - |
| 16K | 7.28 | 7.27 | -0.1% | - | 5.18 | - |
| 32K | 14.41 | 14.42 | +0.1% | - | 10.29 | - |
| 64K | 28.81 | 28.83 | +0.1% | - | 19.94 | - |
| 128K | 59.00 | 59.00 | -0.0% | - | 40.78 | - |
| 192K | 91.23 | 91.21 | -0.0% | - | 63.21 | - |
| 256K | 124.41 | 124.40 | -0.0% | - | 87.00 | - |

## Writing, tok/s (very short answers, thinking off: a side note)

| | 4070 alone: 16 cores | 8 cores | difference | one R9700: 16 cores | 8 cores | difference |
|---|---:|---:|---:|---:|---:|---:|
| chat | 76.1 | 68.4 | -10.1% | - | 100.8 | - |
| agent turns | 102.0 | 106.6 | +4.5% | - | 103.3 | - |

## The runs

| run | tests, min | experts in VRAM | CPU, % | CPU, W | card, W | failed requests | driver pauses | non-finite / window / link | placement |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| nv-c16 | 6.1 | 5,499 | 6 | 44 | 4070: 183 | 0 | 0 / 0.0 s | 0 / 0 / 0 | as planned |
| nv-c8 | 6.2 | 5,499 | 5 | 42 | 4070: 183 | 0 | 0 / 0.0 s | 0 / 0 / 0 | as planned |
| r9700-c8 | 4.1 | 15,594 | 6 | 48 | R9700: 291 | 0 | 2 / 0.3 s | 0 / 0 / 0 | as planned |

The R9700 pauses were 154 ms during a 1,028-token request and 141 ms during the 32,049-token prompt. CPU and card figures are averages over the tests. The main engine thread counts as a core; only engine threads were limited, not the server or other programs.

## Configuration options printed by the checks

- **nv:** `--expert-cache auto --kv int8 --kv-resident 32768 --lookup-max-t 6 --max-context 262144 --mtp-max-t 4 --prefill auto --spec 4 --spec-min-p 0.5 --vision --vram-reserve-mib 300`; environment `HSA_ENABLE_SDMA=0 STRATA_DECODE_TIMING=1`.
- **r9700:** `--expert-cache auto --kv int8 --kv-resident 32768 --max-context 262144 --prefill auto --spec 4 --spec-min-p 0.5 --vision --vram-reserve-mib 700`; environment `HSA_ENABLE_SDMA=0 STRATA_HIP_ADAPT_KERNEL_COPY=1 STRATA_MIXED_RES_PATCH=1`.
- **11-16 (not run):** `--expert-cache auto --front-layers 14 --kv int8 --max-context 262144 --pipeline-windows 0 --prefill auto:16384 --spec 4 --spec-min-p 0.5 --vision --vram-reserve-mib 16950`, front `--expert-cache 7168 --vram-reserve-mib 300`; environment `HSA_ENABLE_SDMA=0 STRATA_HIP_ADAPT_KERNEL_COPY=1 STRATA_MIXED_FRONT_DRAFTER=1 STRATA_MIXED_RES_PATCH=1`.
- **11-32 (not run):** as 11-16 except `--vram-reserve-mib 700`, with `STRATA_MIXED_PF_PLAN=700` additionally in the environment.

The 8-core configurations add `--pool-cores 1-7`; the 16-core configurations use the engine default.
