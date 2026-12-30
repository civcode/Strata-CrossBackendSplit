# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| thinking | 49 | 23 | 151.3 | 2.13 | 14.08 | 70% | 2.61 |
| all | 49 | 23 | 151.3 | 2.13 | 14.08 | 70% | 2.61 |

## The way of a window that was not started ahead (22 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.12 | 8% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 3.01 | 21% |
| hand-off to stage 1 | 0.01 | 0% |
| stage 1 works | 4.92 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 5.08 | 36% |
| commit sent | 0.03 | 0% |
| drafter catches up | 0.04 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **14.23** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 21% | 79% | 2.99 |
| stage-1 | 35% | 65% | 4.88 |
| host (with drafting) | 44% | 56% | 6.16 |

Cards at work at the same time: 0: 0%, 1: 100%.

## Requests

1 requests: prefill 0.8 s for 24 new tokens, decode 0.3 s, between requests 0.0 s (median 0 ms).

# Kernels of stage-0

11,968 kernels; 4% of their time lies in the steps of stage-0 (clock: realtime). **That is little: do both files belong to the same run?**

## Windows: 2.99 ms, 277 kernels each

| | ms | Share |
| --- | ---: | ---: |
| kernels run | 2.81 | 94% |
| gaps below 0.1 ms between them | 0.10 | 3% |
| longer gaps | 0.06 | 2% |
| before the first and after the last (copies, waiting, processor) | 0.02 | 1% |

| Kind of work | ms | Share of the kernels |
| --- | ---: | ---: |
| matrices of the trunk | 1.36 | 39% |
| experts | 1.03 | 29% |
| recurrent layers | 0.79 | 23% |
| residual and norms | 0.21 | 6% |
| router | 0.07 | 2% |
| attention | 0.03 | 1% |
| copies | 0.02 | 1% |

| Kernel | Kind | Calls | us each | ms |
| --- | --- | ---: | ---: | ---: |
| `k_gemv_iq_q8` | matrices of the trunk | 39.0 | 22.3 | 0.870 |
| `k_gdp_in_iq6_fused` | recurrent layers | 11.0 | 62.0 | 0.682 |
| `k_iq_w1_single` | experts | 9.0 | 56.5 | 0.508 |
| `k_iq_w2_single` | experts | 9.0 | 54.6 | 0.492 |
| `k_bf16_gemv_m` | matrices of the trunk | 25.0 | 11.4 | 0.286 |
| `k_wide_read_rmsnorm_v4` | residual and norms | 34.0 | 3.8 | 0.129 |
| `k_bf16_gemv_m1` | matrices of the trunk | 11.0 | 10.5 | 0.116 |
| `k_iq_quant_act` | matrices of the trunk | 50.0 | 1.7 | 0.087 |
| `k_moe_router_topk_par` | router | 9.0 | 7.5 | 0.068 |
| `k_gdp_verify_ro` | recurrent layers | 7.7 | 8.2 | 0.063 |
| `k_wide_write_v4` | residual and norms | 25.0 | 2.2 | 0.056 |
| `k_expert_combine` | experts | 9.0 | 3.7 | 0.033 |
| `k_gdp_t1_fused` | recurrent layers | 3.3 | 8.4 | 0.028 |
| `k_rmsnorm_tmpl` | residual and norms | 9.0 | 2.4 | 0.022 |
| `k_gdp_onorm_gated_strided_exact` | recurrent layers | 7.7 | 2.5 | 0.019 |
| `memcpy kind 2` | copies | 1.0 | 16.9 | 0.017 |
| `k_mqa_attn_mqa16` | attention | 3.0 | 4.2 | 0.013 |
| `k_mqa_attn_merge` | attention | 3.0 | 4.0 | 0.012 |
| `k_layernorm_bf16` | residual and norms | 3.0 | 1.7 | 0.005 |
| `k_kv_cache_append` | attention | 3.0 | 1.2 | 0.004 |
| `k_idx_k_cache_append` | attention | 3.0 | 1.0 | 0.003 |
| `memcpy kind 1` | copies | 1.0 | 2.2 | 0.002 |
| `k_embed_to_wide_streams` | residual and norms | 1.0 | 1.4 | 0.001 |
