# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| thinking | 49 | 23 | 137.9 | 2.13 | 15.45 | 68% | 2.65 |
| all | 49 | 23 | 137.9 | 2.13 | 15.45 | 68% | 2.65 |

## The way of a window that was not started ahead (22 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.27 | 8% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 2.98 | 19% |
| hand-off to stage 1 | 0.01 | 0% |
| stage 1 works | 5.54 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 5.67 | 36% |
| commit sent | 0.06 | 0% |
| drafter catches up | 0.07 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **15.61** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 19% | 81% | 2.94 |
| stage-1 | 36% | 64% | 5.50 |
| host (with drafting) | 45% | 55% | 6.92 |

Cards at work at the same time: 0: 1%, 1: 99%.

## Requests

1 requests: prefill 0.9 s for 24 new tokens, decode 0.4 s, between requests 0.0 s (median 0 ms).

# Kernels of host

13,256 kernels; 47% of their time lies in the steps of host (clock: monotonic).

## Windows: 5.64 ms, 288 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 3.74 | 66% |
| gaps below 0.1 ms between them | 1.38 | 24% |
| longer gaps | 0.00 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.52 | 9% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 1.84 | 49% |
| head and sampling | 0.75 | 20% |
| experts | 0.72 | 19% |
| residual and norms | 0.17 | 5% |
| recurrent layers | 0.11 | 3% |
| router | 0.09 | 2% |
| attention | 0.04 | 1% |
| other | 0.01 | 0% |
| copies | 0.00 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_iq_hip_fast3k_argmax` | head and sampling | 1.0 | 731.6 | 0.732 |
| `k_gemv_iq_hip_fast3k_grp` | matrices of the trunk | 22.0 | 30.9 | 0.681 |
| `k_gemv_iq_hip_fast3k` | matrices of the trunk | 38.0 | 14.5 | 0.553 |
| `k_expert_iq_w1_hip_preq` | experts | 8.0 | 54.9 | 0.439 |
| `k_gemv_iq_hip_fast_tiled` | matrices of the trunk | 12.0 | 26.9 | 0.323 |
| `k_expert_colw2_hip` | experts | 8.0 | 31.7 | 0.254 |
| `k_gemv_bf16_pair_hip` | matrices of the trunk | 10.0 | 10.2 | 0.102 |
| `k_quant_x_hip` | matrices of the trunk | 61.0 | 1.5 | 0.090 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 31.0 | 2.9 | 0.090 |
| `k_moe_router_topk_par` | router | 8.0 | 10.8 | 0.086 |
| `k_gdp_verify_ro` | recurrent layers | 7.0 | 10.8 | 0.075 |
| `k_bf16_gemv_m` | matrices of the trunk | 9.7 | 6.8 | 0.066 |
| `k_wide_write_v4` | residual and norms | 22.0 | 2.5 | 0.056 |
| `k_expert_combine_hip_3x` | experts | 8.0 | 3.6 | 0.029 |
| `k_bf16_gemv_m1` | matrices of the trunk | 4.3 | 6.4 | 0.027 |
| `k_rmsnorm_tmpl` | residual and norms | 8.0 | 3.0 | 0.024 |
| `k_reduce_blk_argmax` | head and sampling | 1.0 | 21.1 | 0.021 |
| `k_hip_gdp_fused` | recurrent layers | 3.0 | 6.3 | 0.019 |
| `k_mqa_attn_merge` | attention | 2.0 | 8.8 | 0.018 |
| `k_mqa_attn_mqa16` | attention | 2.0 | 7.8 | 0.016 |
| `k_quant_zb_hip` | other | 8.0 | 1.5 | 0.012 |
| `k_gdp_onorm_gated_strided_exact` | recurrent layers | 7.0 | 1.6 | 0.011 |
| `k_layernorm_bf16` | residual and norms | 2.0 | 2.3 | 0.005 |
| `k_idx_k_cache_append` | attention | 2.0 | 1.9 | 0.004 |
| `k_kv_cache_append` | attention | 2.0 | 1.9 | 0.004 |

## Drafting and catching up: 1.27 ms, 75 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 0.81 | 64% |
| gaps below 0.1 ms between them | 0.40 | 31% |
| longer gaps | 0.03 | 3% |
| before the first and after the last (copies, waiting, processor) | 0.03 | 3% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 0.32 | 40% |
| drafter | 0.26 | 33% |
| other | 0.12 | 15% |
| residual and norms | 0.07 | 9% |
| copies | 0.02 | 2% |
| recurrent layers | 0.01 | 1% |
| experts | 0.01 | 1% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_q8dg` | matrices of the trunk | 9.9 | 25.1 | 0.249 |
| `k_mtp_proxy_rescore` | drafter | 1.8 | 58.7 | 0.107 |
| `k_mtp_proxy_score` | drafter | 1.8 | 53.3 | 0.097 |
| `k_rmsnorm_tmpl` | residual and norms | 11.7 | 6.3 | 0.073 |
| `k_w1q` | other | 1.8 | 29.8 | 0.054 |
| `k_w2q` | other | 1.8 | 25.6 | 0.047 |
| `k_bf16_gemv_m1` | matrices of the trunk | 8.0 | 5.3 | 0.043 |
| `k_gemv_lds_tb` | matrices of the trunk | 1.2 | 20.0 | 0.023 |
| `k_mtp_router_topk` | drafter | 1.8 | 10.3 | 0.019 |
| `__amd_rocclr_copyBuffer` | copies | 7.9 | 2.3 | 0.018 |
| `k_dm_prep` | other | 11.0 | 1.4 | 0.015 |
| `k_mtp_mqa_combine` | drafter | 1.8 | 7.4 | 0.014 |
| `k_mtp_res3_rmsnorm` | drafter | 1.8 | 6.5 | 0.012 |
| `k_bf16_gemv_m` | matrices of the trunk | 1.1 | 5.9 | 0.007 |
| `k_gdp_commit` | recurrent layers | 0.3 | 18.5 | 0.006 |
| `k_expert_combine_hip_3x` | experts | 1.8 | 3.3 | 0.006 |
| `k_mtp_mqa_ring_i8` | drafter | 1.8 | 2.9 | 0.005 |
| `k_mtp_proxy_pack_rows` | drafter | 0.2 | 28.7 | 0.005 |
| `k_add_bf16` | other | 3.7 | 1.2 | 0.004 |
| `k_mtp_kv_ring_append_i8` | drafter | 1.8 | 1.6 | 0.003 |
| `k_mtp_proxy_quant_x` | drafter | 1.8 | 1.3 | 0.002 |

# Kernels of stage-1

14,460 kernels; 42% of their time lies in the steps of stage-1 (clock: boottime). **That is little: do both files belong to the same run?**

## Windows: 5.50 ms, 348 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 3.49 | 64% |
| gaps below 0.1 ms between them | 1.51 | 27% |
| longer gaps | 0.00 | 0% |
| before the first and after the last (copies, waiting, processor) | 0.49 | 9% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 1.93 | 55% |
| experts | 1.04 | 30% |
| residual and norms | 0.21 | 6% |
| recurrent layers | 0.12 | 3% |
| router | 0.12 | 3% |
| attention | 0.05 | 2% |
| other | 0.02 | 0% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_iq_hip_fast3k_grp` | matrices of the trunk | 23.0 | 31.6 | 0.726 |
| `k_gemv_iq_hip_fast3k` | matrices of the trunk | 47.0 | 12.7 | 0.597 |
| `k_expert_iq_w1_hip_preq` | experts | 11.0 | 54.0 | 0.594 |
| `k_expert_colw2_hip` | experts | 11.0 | 37.2 | 0.409 |
| `k_gemv_iq_hip_fast_tiled` | matrices of the trunk | 14.0 | 18.9 | 0.264 |
| `k_moe_router_topk_par` | router | 11.0 | 10.6 | 0.116 |
| `k_gemv_bf16_pair_hip` | matrices of the trunk | 11.0 | 10.0 | 0.110 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 36.0 | 2.8 | 0.102 |
| `k_quant_x_hip` | matrices of the trunk | 72.0 | 1.4 | 0.101 |
| `k_bf16_gemv_m` | matrices of the trunk | 13.9 | 6.6 | 0.092 |
| `k_gdp_verify_ro` | recurrent layers | 7.7 | 10.6 | 0.081 |
| `k_wide_write_v4` | residual and norms | 25.0 | 2.9 | 0.072 |
| `k_bf16_gemv_m1` | matrices of the trunk | 6.1 | 6.5 | 0.039 |
| `k_expert_combine_hip_3x` | experts | 11.0 | 3.5 | 0.039 |
| `k_rmsnorm_tmpl` | residual and norms | 11.0 | 3.0 | 0.033 |
| `k_hip_gdp_fused` | recurrent layers | 3.3 | 8.5 | 0.029 |
| `k_mqa_attn_merge` | attention | 3.0 | 7.6 | 0.023 |
| `k_mqa_attn_mqa16` | attention | 3.0 | 6.6 | 0.020 |
| `k_quant_zb_hip` | other | 11.0 | 1.5 | 0.016 |
| `k_gdp_onorm_gated_strided_exact` | recurrent layers | 7.7 | 1.6 | 0.012 |
| `k_layernorm_bf16` | residual and norms | 3.0 | 2.1 | 0.006 |
| `k_idx_k_cache_append` | attention | 3.0 | 1.8 | 0.005 |
| `k_kv_cache_append` | attention | 3.0 | 1.8 | 0.005 |
