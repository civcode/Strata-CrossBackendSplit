# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tool calls | 6,850 | 1,979 | 151.2 | 3.46 | 22.90 | 66% | 4.73 |
| thinking | 4,970 | 2,586 | 98.2 | 1.92 | 19.57 | 46% | 3.02 |
| answer | 9 | 3 | 150.1 | 3.00 | 19.99 | 86% | 3.33 |
| all | 11,829 | 4,568 | 123.2 | 2.59 | 21.01 | 58% | 3.76 |

## The way of a window that was not started ahead (4,556 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.41 | 7% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 4.30 | 20% |
| hand-off to stage 1 | 0.01 | 0% |
| stage 1 works | 7.46 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 7.63 | 36% |
| commit sent | 0.13 | 1% |
| drafter catches up | 0.06 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **21.01** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 20% | 80% | 4.30 |
| stage-1 | 35% | 65% | 7.46 |
| host (with drafting) | 43% | 57% | 9.10 |

Cards at work at the same time: 0: 1%, 1: 99%.

## Prefill, by the place in the prompt

us per token. 'One every': the pace of the chunks; when no stage is near it, the host sets it.

| Tokens before the chunk | Chunks | One every | stage-0 | stage-1 |
| --- | ---: | ---: | ---: | ---: |
| 0K to 16K | 16 | 112.2 | 100.4 | 97.8 |
| 16K to 32K | 16 | 115.3 | 101.3 | 114.5 |
| 32K to 64K | 32 | 108.7 | 105.3 | 91.9 |
| 64K to 96K | 32 | 152.2 | 116.0 | 164.1 |
| 96K to 128K | 32 | 168.2 | 122.5 | 169.0 |
| 128K to 192K | 66 | 796.4 | 172.0 | 210.9 |
| over 192K | 2 | 251.9 | 208.6 | 249.4 |

## Requests

25 requests: prefill 70.0 s for 384,584 new tokens, decode 96.6 s, between requests 10.4 s (median 192 ms).

# Kernels of host

2,212,515 kernels; 40% of their time lies in the steps of host (clock: monotonic).

## Windows: 7.64 ms, 324 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 5.21 | 68% |
| gaps below 0.1 ms between them | 1.71 | 22% |
| longer gaps | 0.19 | 2% |
| before the first and after the last (copies, waiting, processor) | 0.53 | 7% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 2.88 | 55% |
| experts | 0.92 | 18% |
| attention | 0.72 | 14% |
| head and sampling | 0.27 | 5% |
| residual and norms | 0.19 | 4% |
| recurrent layers | 0.13 | 3% |
| router | 0.09 | 2% |
| other | 0.01 | 0% |
| copies | 0.01 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_iq_hip_fast3k` | matrices of the trunk | 39.4 | 36.0 | 1.419 |
| `k_gemv_iq_hip_fast3k_grp` | matrices of the trunk | 22.2 | 34.4 | 0.765 |
| `k_expert_iq_w1_hip_preq` | experts | 8.1 | 72.3 | 0.584 |
| `k_dsa_indexer_scores_window` | attention | 2.0 | 235.6 | 0.476 |
| `k_gemv_iq_hip_fast_tiled` | matrices of the trunk | 12.1 | 29.0 | 0.351 |
| `k_expert_colw2_hip` | experts | 8.1 | 37.3 | 0.302 |
| `k_row_max_batch_f32` | head and sampling | 1.0 | 256.8 | 0.254 |
| `k_gemv_bf16_pair_hip` | matrices of the trunk | 10.1 | 13.0 | 0.132 |
| `k_bf16_gemv_m` | matrices of the trunk | 17.9 | 7.0 | 0.125 |
| `k_gdp_verify_ro` | recurrent layers | 9.9 | 11.6 | 0.115 |
| `k_quant_x_hip` | matrices of the trunk | 61.6 | 1.5 | 0.090 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 31.0 | 2.9 | 0.090 |
| `k_moe_router_topk_par` | router | 8.0 | 10.6 | 0.085 |
| `k_tkp_find` | attention | 6.1 | 12.2 | 0.074 |
| `k_mqa_attn_mqa16` | attention | 2.0 | 34.8 | 0.070 |
| `k_wide_write_v4` | residual and norms | 22.0 | 2.6 | 0.057 |
| `k_tkp_hist` | attention | 6.1 | 6.2 | 0.037 |
| `k_expert_combine_hip_3x` | experts | 8.1 | 3.7 | 0.030 |
| `k_rmsnorm_tmpl` | residual and norms | 8.0 | 3.0 | 0.024 |
| `k_layernorm_bf16` | residual and norms | 4.0 | 5.2 | 0.021 |
| `k_mqa_attn_merge` | attention | 2.0 | 8.7 | 0.018 |
| `k_tkp_emit` | attention | 2.0 | 8.4 | 0.017 |
| `k_gdp_onorm_gated_strided_exact` | recurrent layers | 9.9 | 1.6 | 0.016 |
| `k_filter_logits_batch` | head and sampling | 1.0 | 13.8 | 0.014 |
| `k_quant_zb_hip` | other | 8.1 | 1.5 | 0.012 |

## Drafting and catching up: 1.47 ms, 78 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 1.02 | 70% |
| gaps below 0.1 ms between them | 0.39 | 27% |
| longer gaps | 0.00 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.04 | 3% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| drafter | 0.46 | 45% |
| matrices of the trunk | 0.34 | 33% |
| other | 0.12 | 12% |
| residual and norms | 0.07 | 7% |
| copies | 0.02 | 2% |
| experts | 0.01 | 1% |
| recurrent layers | 0.00 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_q8dg` | matrices of the trunk | 10.6 | 25.2 | 0.268 |
| `k_mtp_mqa_ring_i8` | drafter | 1.9 | 98.1 | 0.190 |
| `k_mtp_proxy_rescore` | drafter | 1.9 | 58.3 | 0.113 |
| `k_mtp_proxy_score` | drafter | 1.9 | 53.5 | 0.103 |
| `k_rmsnorm_tmpl` | residual and norms | 12.1 | 6.2 | 0.075 |
| `k_w1q` | other | 1.9 | 27.6 | 0.053 |
| `k_bf16_gemv_m1` | matrices of the trunk | 8.7 | 5.6 | 0.048 |
| `k_w2q` | other | 1.9 | 24.2 | 0.047 |
| `k_gemv_lds_tb` | matrices of the trunk | 1.0 | 20.3 | 0.020 |
| `k_mtp_router_topk` | drafter | 1.9 | 10.1 | 0.020 |
| `__amd_rocclr_copyBuffer` | copies | 7.7 | 2.2 | 0.017 |
| `k_dm_prep` | other | 11.6 | 1.4 | 0.016 |
| `k_mtp_mqa_combine` | drafter | 1.9 | 7.9 | 0.015 |
| `k_mtp_res3_rmsnorm` | drafter | 1.9 | 6.6 | 0.013 |
| `k_expert_combine_hip_3x` | experts | 1.9 | 3.3 | 0.006 |
| `k_bf16_gemv_m` | matrices of the trunk | 1.0 | 5.9 | 0.006 |
| `k_add_bf16` | other | 3.9 | 1.2 | 0.005 |
| `k_mtp_kv_ring_append_i8` | drafter | 1.9 | 1.6 | 0.003 |
| `k_mtp_proxy_quant_x` | drafter | 1.9 | 1.3 | 0.003 |
| `k_mtp_proxy_pack_rows` | drafter | 0.1 | 28.2 | 0.002 |
| `k_gdp_commit` | recurrent layers | 0.1 | 15.9 | 0.002 |
| `k_gemm_i8_wmma_16x64` | matrices of the trunk | 0.0 | 31.4 | 0.000 |
| `k_gemm_i8_wmma_64` | matrices of the trunk | 0.0 | 53.5 | 0.000 |
| `rocblas_gemm_MT16x16x192` | matrices of the trunk | 0.0 | 8.9 | 0.000 |
| `k_hip_xq_i8` | other | 0.0 | 1.8 | 0.000 |

# Kernels of stage-1

2,276,717 kernels; 100% of their time lies in the steps of stage-1 (clock: boottime).

## Windows: 7.46 ms, 396 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 5.05 | 68% |
| gaps below 0.1 ms between them | 1.85 | 25% |
| longer gaps | 0.04 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.52 | 7% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 2.13 | 42% |
| experts | 1.36 | 27% |
| attention | 1.05 | 21% |
| residual and norms | 0.23 | 5% |
| recurrent layers | 0.14 | 3% |
| router | 0.12 | 2% |
| other | 0.02 | 0% |
| copies | 0.00 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_iq_hip_fast3k_grp` | matrices of the trunk | 23.2 | 34.9 | 0.810 |
| `k_expert_iq_w1_hip_preq` | experts | 11.1 | 70.6 | 0.784 |
| `k_dsa_indexer_scores_window` | attention | 3.0 | 231.4 | 0.701 |
| `k_gemv_iq_hip_fast3k` | matrices of the trunk | 47.5 | 12.9 | 0.611 |
| `k_expert_colw2_hip` | experts | 11.1 | 48.1 | 0.534 |
| `k_gemv_iq_hip_fast_tiled` | matrices of the trunk | 14.1 | 20.7 | 0.292 |
| `k_bf16_gemv_m` | matrices of the trunk | 25.9 | 6.6 | 0.172 |
| `k_gemv_bf16_pair_hip` | matrices of the trunk | 11.1 | 13.0 | 0.144 |
| `k_gdp_verify_ro` | recurrent layers | 10.9 | 11.5 | 0.125 |
| `k_moe_router_topk_par` | router | 11.0 | 10.6 | 0.117 |
| `k_mqa_attn_mqa16` | attention | 3.0 | 34.1 | 0.103 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 36.0 | 2.9 | 0.103 |
| `k_quant_x_hip` | matrices of the trunk | 72.7 | 1.4 | 0.102 |
| `k_tkp_find` | attention | 9.1 | 10.8 | 0.098 |
| `k_wide_write_v4` | residual and norms | 25.0 | 2.6 | 0.065 |
| `k_tkp_hist` | attention | 9.1 | 6.5 | 0.059 |
| `k_expert_combine_hip_3x` | experts | 11.1 | 3.7 | 0.042 |
| `k_rmsnorm_tmpl` | residual and norms | 11.0 | 3.0 | 0.033 |
| `k_layernorm_bf16` | residual and norms | 6.0 | 5.1 | 0.031 |
| `k_mqa_attn_merge` | attention | 3.0 | 8.6 | 0.026 |
| `k_tkp_emit` | attention | 3.0 | 8.1 | 0.025 |
| `k_gdp_onorm_gated_strided_exact` | recurrent layers | 10.9 | 1.6 | 0.018 |
| `k_tkp_count` | attention | 3.0 | 5.8 | 0.017 |
| `k_quant_zb_hip` | other | 11.1 | 1.5 | 0.016 |
| `k_tkp_scan` | attention | 3.0 | 2.3 | 0.007 |

## Prompt chunks before 64K: 202.71 ms, 1329 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 174.59 | 86% |
| gaps below 0.1 ms between them | 7.68 | 4% |
| longer gaps | 14.57 | 7% |
| before the first and after the last (copies, waiting, processor) | 5.88 | 3% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| experts | 69.62 | 40% |
| matrices of the trunk | 37.96 | 22% |
| attention | 25.50 | 15% |
| recurrent layers | 22.92 | 13% |
| residual and norms | 12.28 | 7% |
| other | 5.06 | 3% |
| router | 1.25 | 1% |
| copies | 0.00 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_expert_iq_w1_fused_gfx12` | experts | 33.0 | 1108.3 | 36.574 |
| `k_expert_iq_w2_fast_gfx12` | experts | 33.0 | 967.2 | 31.918 |
| `rocblas_gemm_MT96x128x64` | matrices of the trunk | 61.0 | 447.7 | 27.308 |
| `k_mqa_prefill_tc_w4_gfx12` | attention | 3.0 | 4162.1 | 12.486 |
| `k_gdp_wy_prep_c16_gfx12` | recurrent layers | 352.0 | 32.7 | 11.496 |
| `k_gdp_wy_scan_c16_gfx12` | recurrent layers | 352.0 | 24.3 | 8.561 |
| `k_topk_det_fast` | attention | 57.4 | 120.8 | 6.931 |
| `k_wide_write_v4` | residual and norms | 25.0 | 266.7 | 6.668 |
| `k_dsa_indexer_scores_gfx12` | attention | 57.4 | 104.3 | 5.985 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 36.0 | 143.7 | 5.174 |
| `rocblas_gemm_MT128x256x32` | matrices of the trunk | 33.0 | 137.9 | 4.551 |
| `k_pack_6_bf16` | other | 11.0 | 343.2 | 3.775 |
| `k_decode_iq_mat` | matrices of the trunk | 105.0 | 30.7 | 3.219 |
| `k_gdp_conv1d_silu_tiled_inplace` | recurrent layers | 11.0 | 228.8 | 2.516 |
| `rocblas_gemm_MT64x64x32` | matrices of the trunk | 31.0 | 47.8 | 1.482 |
| `k_moe_router_topk_par` | router | 11.0 | 113.2 | 1.245 |
| `k_expert_combine_hip_3x` | experts | 11.0 | 102.3 | 1.125 |
| `rocblas_gemm_MT128x128x32` | matrices of the trunk | 11.0 | 81.3 | 0.894 |
| `k_clamped_relu2_inplace` | other | 11.0 | 57.5 | 0.632 |
| `k_group_pairs_bucket_hip` | other | 11.0 | 54.2 | 0.596 |
| `k_gdp_onorm_gated_strided` | recurrent layers | 11.0 | 27.7 | 0.305 |
| `k_rmsnorm_tmpl` | residual and norms | 11.0 | 24.3 | 0.267 |
| `rocblas_gemm_MT64x16x128` | matrices of the trunk | 11.0 | 22.3 | 0.245 |
| `rocblas_gemm_MT128x32x128` | matrices of the trunk | 2.9 | 67.7 | 0.197 |
| `k_layernorm_bf16` | residual and norms | 5.9 | 29.1 | 0.172 |

## Prompt chunks after 64K: 358.83 ms, 2769 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 321.85 | 90% |
| gaps below 0.1 ms between them | 24.48 | 7% |
| longer gaps | 7.43 | 2% |
| before the first and after the last (copies, waiting, processor) | 5.07 | 1% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| attention | 186.09 | 58% |
| experts | 59.76 | 19% |
| matrices of the trunk | 37.13 | 12% |
| recurrent layers | 20.92 | 6% |
| residual and norms | 11.33 | 4% |
| other | 4.63 | 1% |
| router | 1.13 | 0% |
| copies | 0.87 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_topk_det_fast` | attention | 197.6 | 312.1 | 61.657 |
| `k_dsa_scores_filter_hip_wmma` | attention | 201.2 | 262.1 | 52.738 |
| `k_expert_iq_w1_fused_gfx12` | experts | 33.0 | 899.7 | 29.690 |
| `k_expert_iq_w2_fast_gfx12` | experts | 33.0 | 879.9 | 29.038 |
| `k_dsa_topk_from_cands` | attention | 201.2 | 132.1 | 26.574 |
| `rocblas_gemm_MT96x128x64` | matrices of the trunk | 58.1 | 455.7 | 26.484 |
| `k_dsa_indexer_scores_hip_wmma` | attention | 105.4 | 126.4 | 13.326 |
| `k_dsa_indexer_scores_gfx12` | attention | 91.1 | 132.4 | 12.068 |
| `k_gdp_wy_prep_c16_gfx12` | recurrent layers | 328.2 | 31.9 | 10.472 |
| `k_mqa_prefill_tc_w4_gfx12` | attention | 3.0 | 2779.3 | 8.338 |
| `k_dsa_coarse_bound` | attention | 201.2 | 40.9 | 8.226 |
| `k_gdp_wy_scan_c16_gfx12` | recurrent layers | 328.2 | 23.8 | 7.815 |
| `k_wide_write_v4` | residual and norms | 25.0 | 246.8 | 6.171 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 36.0 | 131.6 | 4.737 |
| `rocblas_gemm_MT128x256x32` | matrices of the trunk | 31.0 | 135.8 | 4.210 |
| `k_pack_6_bf16` | other | 11.0 | 314.1 | 3.455 |
| `k_decode_iq_mat` | matrices of the trunk | 105.0 | 30.2 | 3.168 |
| `k_dsa_coarse_scores_hip_wmma` | attention | 201.2 | 14.2 | 2.853 |
| `k_gdp_conv1d_silu_tiled_inplace` | recurrent layers | 11.0 | 209.5 | 2.304 |
| `rocblas_gemm_MT64x64x32` | matrices of the trunk | 29.5 | 46.8 | 1.379 |
| `k_moe_router_topk_par` | router | 11.0 | 102.5 | 1.128 |
| `k_expert_combine_hip_3x` | experts | 11.0 | 94.3 | 1.037 |
| `rocblas_gemm_MT128x128x32` | matrices of the trunk | 12.2 | 82.0 | 1.003 |
| `k_clamped_relu2_inplace` | other | 11.0 | 51.4 | 0.565 |
| `k_group_pairs_bucket_hip` | other | 11.0 | 50.4 | 0.554 |
