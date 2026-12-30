# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tool calls | 1,726 | 505 | 161.9 | 3.42 | 21.11 | 67% | 4.59 |
| thinking | 3,537 | 1,825 | 108.4 | 1.94 | 17.89 | 49% | 2.90 |
| answer | 12 | 4 | 141.5 | 3.00 | 21.21 | 53% | 4.75 |
| all | 5,275 | 2,334 | 121.6 | 2.26 | 18.59 | 55% | 3.27 |

## The way of a window that was not started ahead (2,322 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.38 | 7% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 4.05 | 22% |
| hand-off to stage 1 | 0.02 | 0% |
| stage 1 works | 6.42 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 6.52 | 35% |
| commit sent | 0.13 | 1% |
| drafter catches up | 0.03 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **18.56** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 22% | 78% | 4.06 |
| stage-1 | 35% | 65% | 6.43 |
| host (with drafting) | 43% | 57% | 7.93 |

Cards at work at the same time: 0: 1%, 1: 99%.

## Prefill, by the place in the prompt

us per token. 'One every': the pace of the chunks; when no stage is near it, the host sets it.

| Tokens before the chunk | Chunks | One every | stage-0 | stage-1 |
| --- | ---: | ---: | ---: | ---: |
| 0K to 16K | 16 | 109.0 | 101.6 | 93.1 |
| 16K to 32K | 16 | 103.5 | 102.3 | 85.5 |
| 32K to 64K | 32 | 107.3 | 106.1 | 91.8 |
| 64K to 96K | 32 | 143.0 | 117.0 | 154.5 |
| 96K to 128K | 32 | 165.8 | 123.6 | 166.6 |
| 128K to 192K | 66 | 385.1 | 173.4 | 208.8 |
| over 192K | 2 | 246.9 | 210.5 | 243.7 |

## Requests

25 requests: prefill 68.6 s for 384,828 new tokens, decode 43.9 s, between requests 9.8 s (median 190 ms).

# Kernels of stage-0

930,282 kernels; 95% of their time lies in the steps of stage-0 (clock: realtime).

## Windows: 4.06 ms, 320 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 3.88 | 96% |
| gaps below 0.1 ms between them | 0.15 | 4% |
| longer gaps | 0.01 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.02 | 1% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 1.42 | 31% |
| experts | 1.21 | 26% |
| recurrent layers | 0.86 | 19% |
| attention | 0.76 | 17% |
| residual and norms | 0.24 | 5% |
| router | 0.07 | 2% |
| copies | 0.02 | 1% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_iq_q8` | matrices of the trunk | 39.1 | 23.0 | 0.897 |
| `k_gdp_in_iq6_fused` | recurrent layers | 11.0 | 67.2 | 0.740 |
| `k_iq_w1_single` | experts | 9.1 | 66.3 | 0.602 |
| `k_dsa_indexer_scores_window` | attention | 3.0 | 193.8 | 0.587 |
| `k_iq_w2_single` | experts | 9.1 | 63.1 | 0.573 |
| `k_bf16_gemv_m` | matrices of the trunk | 40.1 | 10.3 | 0.413 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 34.0 | 3.8 | 0.129 |
| `k_iq_quant_act` | matrices of the trunk | 50.1 | 1.8 | 0.091 |
| `k_gdp_verify_ro` | recurrent layers | 10.4 | 8.4 | 0.088 |
| `k_mqa_attn_mqa16` | attention | 3.0 | 26.5 | 0.080 |
| `k_moe_router_topk_par` | router | 9.0 | 7.7 | 0.070 |
| `k_wide_write_v4` | residual and norms | 25.0 | 2.3 | 0.058 |
| `k_expert_combine` | experts | 9.1 | 3.7 | 0.034 |
| `k_layernorm_bf16` | residual and norms | 6.0 | 5.3 | 0.032 |
| `k_tkp_find` | attention | 9.1 | 3.0 | 0.028 |
| `k_gdp_onorm_gated_strided_exact` | recurrent layers | 10.4 | 2.4 | 0.025 |
| `k_tkp_hist` | attention | 9.1 | 2.7 | 0.024 |
| `memcpy kind 2` | copies | 1.0 | 21.0 | 0.021 |
| `k_rmsnorm_tmpl` | residual and norms | 9.0 | 2.3 | 0.021 |
| `k_bf16_gemv_m1` | matrices of the trunk | 2.2 | 9.2 | 0.021 |
| `k_tkp_emit` | attention | 3.0 | 4.1 | 0.012 |
| `k_mqa_attn_merge` | attention | 3.0 | 3.0 | 0.009 |
| `k_tkp_count` | attention | 3.0 | 2.4 | 0.007 |
| `k_tkp_scan` | attention | 3.0 | 1.5 | 0.005 |
| `k_gdp_t1_fused` | recurrent layers | 0.6 | 8.3 | 0.005 |

## Prompt chunks before 64K: 213.07 ms, 635 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 211.02 | 99% |
| gaps below 0.1 ms between them | 0.60 | 0% |
| longer gaps | 0.74 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.72 | 0% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| experts | 100.86 | 48% |
| matrices of the trunk | 39.71 | 19% |
| recurrent layers | 25.25 | 12% |
| attention | 14.39 | 7% |
| copies | 13.39 | 6% |
| residual and norms | 11.81 | 6% |
| other | 4.93 | 2% |
| router | 0.69 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_iq_tc_w1` | experts | 9.0 | 6727.0 | 60.543 |
| `k_iq_tc_w2` | experts | 9.0 | 4323.6 | 38.912 |
| `k_pp_gemm` | matrices of the trunk | 83.0 | 390.5 | 32.408 |
| `k_gdp_wy_prep_c16` | recurrent layers | 11.0 | 1381.3 | 15.195 |
| `memcpy kind 2` | copies | 1.0 | 11497.3 | 11.497 |
| `k_mqa_prefill_tc_w4` | attention | 3.0 | 2219.6 | 6.659 |
| `k_wide_write_v4` | residual and norms | 25.0 | 246.2 | 6.155 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 34.0 | 156.8 | 5.332 |
| `k_gdp_wy_scan_c16` | recurrent layers | 11.0 | 482.1 | 5.303 |
| `k_gdp_conv1d_silu_tiled_inplace` | recurrent layers | 11.0 | 406.6 | 4.473 |
| `k_dsa_indexer_scores_fast` | attention | 57.4 | 69.4 | 3.981 |
| `k_topk_det_fast` | attention | 57.4 | 64.9 | 3.724 |
| `k_pack_6_bf16` | other | 11.0 | 274.0 | 3.014 |
| `k_pp_xq` | matrices of the trunk | 83.0 | 28.5 | 2.363 |
| `memcpy kind 1` | copies | 1.0 | 1888.1 | 1.888 |
| `k_expert_combine_f64` | experts | 9.0 | 155.7 | 1.401 |
| `k_decode_r4_to_q8_64` | matrices of the trunk | 56.0 | 24.0 | 1.342 |
| `Kernel2` | other | 22.9 | 58.3 | 1.334 |
| `ampere_bf16_s1688gemm_bf16_128x128_ldg8_f2f_stages_32x1_tn` | matrices of the trunk | 9.0 | 117.1 | 1.054 |
| `k_decode_iq_to_q8_64` | matrices of the trunk | 27.0 | 38.5 | 1.040 |
| `ampere_s16816gemm_bf16_128x128_ldg8_stages_64x3_tn` | matrices of the trunk | 9.0 | 78.7 | 0.708 |
| `k_moe_router_topk_par` | router | 9.0 | 76.9 | 0.692 |
| `ampere_bf16_s16816gemm_bf16_128x128_ldg8_f2f_stages_64x3_tn` | matrices of the trunk | 8.9 | 53.5 | 0.476 |
| `k_clamped_relu2_inplace` | other | 2.0 | 167.3 | 0.335 |
| `ampere_bf16_s16816gemm_bf16_128x64_ldg8_f2f_stages_64x4_tn` | matrices of the trunk | 14.0 | 22.9 | 0.320 |

## Prompt chunks after 64K: 278.62 ms, 928 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 277.13 | 99% |
| gaps below 0.1 ms between them | 0.80 | 0% |
| longer gaps | 0.00 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.69 | 0% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| experts | 96.11 | 35% |
| attention | 92.17 | 33% |
| matrices of the trunk | 37.11 | 13% |
| recurrent layers | 23.24 | 8% |
| copies | 12.46 | 4% |
| residual and norms | 10.84 | 4% |
| other | 4.56 | 2% |
| router | 0.64 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_iq_tc_w1` | experts | 9.0 | 6426.7 | 57.841 |
| `k_topk_det_fast` | attention | 202.2 | 218.5 | 44.187 |
| `k_iq_tc_w2` | experts | 9.0 | 4108.1 | 36.973 |
| `k_dsa_indexer_scores_tc` | attention | 108.1 | 302.2 | 32.670 |
| `k_pp_gemm` | matrices of the trunk | 83.0 | 363.1 | 30.141 |
| `k_gdp_wy_prep_c16` | recurrent layers | 11.0 | 1272.6 | 13.999 |
| `memcpy kind 2` | copies | 1.0 | 10702.2 | 10.702 |
| `k_dsa_indexer_scores_fast` | attention | 93.1 | 92.9 | 8.646 |
| `k_mqa_prefill_tc_w4` | attention | 3.0 | 2126.7 | 6.380 |
| `k_wide_write_v4` | residual and norms | 25.0 | 227.4 | 5.684 |
| `k_gdp_wy_scan_c16` | recurrent layers | 11.0 | 445.5 | 4.901 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 34.0 | 142.7 | 4.852 |
| `k_gdp_conv1d_silu_tiled_inplace` | recurrent layers | 11.0 | 371.5 | 4.087 |
| `k_pack_6_bf16` | other | 11.0 | 253.8 | 2.792 |
| `k_pp_xq` | matrices of the trunk | 83.0 | 26.3 | 2.182 |
| `memcpy kind 1` | copies | 1.0 | 1759.0 | 1.759 |
| `k_decode_r4_to_q8_64` | matrices of the trunk | 56.0 | 23.9 | 1.337 |
| `k_expert_combine_f64` | experts | 9.0 | 143.8 | 1.294 |
| `Kernel2` | other | 23.7 | 51.4 | 1.215 |
| `k_decode_iq_to_q8_64` | matrices of the trunk | 27.0 | 38.0 | 1.025 |
| `ampere_bf16_s1688gemm_bf16_128x128_ldg8_f2f_stages_32x1_tn` | matrices of the trunk | 8.2 | 114.1 | 0.938 |
| `k_moe_router_topk_par` | router | 9.0 | 71.1 | 0.640 |
| `ampere_s16816gemm_bf16_128x128_ldg8_stages_64x3_tn` | matrices of the trunk | 8.0 | 77.4 | 0.623 |
| `ampere_bf16_s16816gemm_bf16_128x128_ldg8_f2f_stages_64x3_tn` | matrices of the trunk | 8.5 | 54.4 | 0.465 |
| `k_clamped_relu2_inplace` | other | 2.0 | 153.7 | 0.307 |
