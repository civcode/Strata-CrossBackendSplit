// ncx_idx_window.cuh - mixed split: the key search of a decode window (1 to 8 rows, 4 heads, 128 dims) with the cards' matrix units.
//
// k_dsa_indexer_scores_window reads every key once, but adds its products with a shuffle of five steps for every head of every row: on a
// conversation of 182,000 tokens 0.23 ms per layer on an R9700, three times what reading the keys takes (report m0029).  The matrix units add them
// up themselves.  Upstream does the same for models with 8 heads (k_dsa_indexer_scores_smallt_gfx12); this is the search of models with 4.
//
// The bits of a score must not depend on the window: drafting would change the answers (report m0027).  Here every score is the sum of the same
// steps in the same order, whatever the number of rows and the row's place: eight matrix steps of 16 dims, then the heads one after the other.
// Rows and keys that do not exist are zeros in the matrices and are not written.  `ncx idxbench` proves it on a card,
// mixed_split/tests/idx_window_test.cpp without one.
//
// Included from ncx_dsa_prefill.cuh (namespace ncx::dsapp).  NCX_IDX_MMA=0: the kernel of before; on an R9700 1 to 3
// are three ways to read the keys (below).
#pragma once

#if defined(STRATA_USE_HIP)
/// G groups of 4 rows: 4 rows x 4 heads are the 16 rows of a matrix step.  READ says how the operands come to the matrix units, the sums are the
/// same (same bits):
///   1  every lane reads its pieces from the card's memory: 128 keys per block.  A load then touches 16 keys at once, which costs an R9700 about
///      0.15 ms for 182,000 keys, however few the rows (report m0033); one row after the other with whole keys per load needs 0.10
///   2  the block reads whole keys and questions into its shared memory, 512 bytes in a row per load, and the lanes take their pieces there: 64 keys
///   3  the questions from shared memory, the keys as in 1
template <int G, int READ>
__global__ void __launch_bounds__(128, 4) k_idx_window_gfx12(
    const __nv_bfloat16* __restrict__ q_idx,
    const __nv_bfloat16* __restrict__ w_idx,
    const __nv_bfloat16* __restrict__ idx_k_cache,
    float* __restrict__ scores,
    int pos_start, int T, int score_stride, float w_scale) {
#if defined(__GFX12__)
    constexpr int KSTR = 136;                            // 128 dims and room against two lanes in one bank
    constexpr int KEYS = READ == 2 ? 64 : 128;           // of a block
    constexpr int NK = KEYS / 64;                        // matrices of 16 keys per warp
    const int tid = threadIdx.x;
    const int lane = tid & 31;
    const int row = lane & 15;  // a lane loads row `row` of a matrix, dims hi*8 to hi*8+7 ...
    const int hi = lane >> 4;   // ... and gets the results of the matrix rows hi*8 to hi*8+7 for key `row`
    const int max_kv = pos_start + T;
    const int jb = static_cast<int>(blockIdx.x) * KEYS;
    const int kb = (tid >> 5) * (16 * NK) + row;         // this lane's first key in the block

    __shared__ __align__(16) __nv_bfloat16 sK[READ == 2 ? 64 : 1][KSTR];
    __shared__ __align__(16) __nv_bfloat16 sQ[READ >= 2 ? G * 16 : 1][KSTR];
    if constexpr (READ >= 2) {
        #pragma unroll
        for (int it = 0; it < 2 * G; ++it) {
            const int i = tid + it * 128, th = i >> 4, d = (i & 15) << 3;
            *reinterpret_cast<uint4*>(&sQ[th][d]) = th < T * 4 ? *reinterpret_cast<const uint4*>(q_idx + (size_t)th * 128 + d) : make_uint4(0u, 0u, 0u, 0u);
        }
        if constexpr (READ == 2) {
            #pragma unroll
            for (int it = 0; it < 8; ++it) {
                const int i = tid + it * 128, j = i >> 4, d = (i & 15) << 3;
                *reinterpret_cast<uint4*>(&sK[j][d]) = jb + j < max_kv ? *reinterpret_cast<const uint4*>(idx_k_cache + (size_t)(jb + j) * 128 + d) : make_uint4(0u, 0u, 0u, 0u);
            }
        }
        __syncthreads();
    }

    const dsa_bf16x8_t zero_bf = __builtin_bit_cast(dsa_bf16x8_t, uint4{0u, 0u, 0u, 0u});
    dsa_f32x8_t dot[NK][G];
    #pragma unroll
    for (int n = 0; n < NK; ++n)
        #pragma unroll
        for (int g = 0; g < G; ++g) dot[n][g] = {0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f};
    #pragma unroll
    for (int d = hi * 8, step = 0; step < 8; ++step, d += 16) {
        dsa_bf16x8_t a[G];
        #pragma unroll
        for (int g = 0; g < G; ++g) {
            if constexpr (READ >= 2) a[g] = dsa_ld_bf16x8(&sQ[g * 16 + row][d]);
            else a[g] = g * 4 + (row >> 2) < T ? dsa_ld_bf16x8(q_idx + (size_t)(g * 16 + row) * 128 + d) : zero_bf;
        }
        #pragma unroll
        for (int n = 0; n < NK; ++n) {
            dsa_bf16x8_t b;
            if constexpr (READ == 2) b = dsa_ld_bf16x8(&sK[kb + n * 16][d]);
            else b = jb + kb + n * 16 < max_kv ? dsa_ld_bf16x8(idx_k_cache + (size_t)(jb + kb + n * 16) * 128 + d) : zero_bf;
            #pragma unroll
            for (int g = 0; g < G; ++g) dot[n][g] = dsa_gfx12_wmma_bf16(a[g], b, dot[n][g]);
        }
    }
    #pragma unroll
    for (int g = 0; g < G; ++g) {
        #pragma unroll
        for (int i = 0; i < 2; ++i) {
            const int t = g * 4 + hi * 2 + i;
            if (t >= T) continue;
            float w[4];
            #pragma unroll
            for (int h = 0; h < 4; ++h) w[h] = __bfloat162float(w_idx[(size_t)t * 4 + h]) * w_scale;
            #pragma unroll
            for (int n = 0; n < NK; ++n) {
                const int col = jb + kb + n * 16;
                float s = 0.0f;
                #pragma unroll
                for (int h = 0; h < 4; ++h) s = fmaf(w[h], fmaxf(0.0f, dot[n][g][i * 4 + h]), s);
                if (col <= pos_start + t) scores[(size_t)t * score_stride + col] = s;
            }
        }
    }
#else
    (void)q_idx; (void)w_idx; (void)idx_k_cache; (void)scores;
    (void)pos_start; (void)T; (void)score_stride; (void)w_scale;
#endif
}
#else
/// 64 keys per block, 16 per warp: they are the 16 rows of a matrix step, the 8 rows of the window its columns, one step per head.
/// Plain loads only: the keys may lie in the PC's memory.
__global__ void __launch_bounds__(128, 2) k_idx_window_mma(
    const __nv_bfloat16* __restrict__ q_idx,
    const __nv_bfloat16* __restrict__ w_idx,
    const __nv_bfloat16* __restrict__ idx_k_cache,
    float* __restrict__ scores,
    int pos_start, int T, int score_stride, float w_scale) {
#if defined(__CUDA_ARCH__) && (__CUDA_ARCH__ >= 800)
    constexpr int KSTR = 136;  // 128 dims and room against two lanes in one bank
    const int tid = threadIdx.x;
    const int r = (tid & 31) >> 2, c = tid & 3;
    const int j0 = static_cast<int>(blockIdx.x) * 64;
    const int jc = min(64, pos_start + T - j0);

    __shared__ __align__(16) __nv_bfloat16 sK[64][KSTR];
    __shared__ __align__(16) __nv_bfloat16 sQ[32][KSTR];
    __shared__ float sW[8][4];
    #pragma unroll
    for (int it = 0; it < 8; ++it) {
        const int i = tid + it * 128, j = i >> 4, d = (i & 15) << 3;
        *reinterpret_cast<uint4*>(&sK[j][d]) = j < jc ? *reinterpret_cast<const uint4*>(idx_k_cache + (size_t)(j0 + j) * 128 + d) : make_uint4(0u, 0u, 0u, 0u);
    }
    #pragma unroll
    for (int it = 0; it < 4; ++it) {
        const int i = tid + it * 128, th = i >> 4, d = (i & 15) << 3;
        *reinterpret_cast<uint4*>(&sQ[th][d]) = th < T * 4 ? *reinterpret_cast<const uint4*>(q_idx + (size_t)th * 128 + d) : make_uint4(0u, 0u, 0u, 0u);
    }
    if (tid < 32) sW[tid >> 2][tid & 3] = tid < T * 4 ? __bfloat162float(w_idx[tid]) * w_scale : 0.0f;
    __syncthreads();

    const int k = (tid >> 5) * 16 + r;  // this lane has the keys k and k + 8, the rows 2c and 2c + 1 of the window
    float dot[4][4] = {};
    #pragma unroll
    for (int d = 0; d < 128; d += 16) {
        uint32_t a[4];
        a[0] = *reinterpret_cast<const uint32_t*>(&sK[k][d + 2 * c]);
        a[1] = *reinterpret_cast<const uint32_t*>(&sK[k + 8][d + 2 * c]);
        a[2] = *reinterpret_cast<const uint32_t*>(&sK[k][d + 2 * c + 8]);
        a[3] = *reinterpret_cast<const uint32_t*>(&sK[k + 8][d + 2 * c + 8]);
        #pragma unroll
        for (int h = 0; h < 4; ++h)
            mqa_mma_bf16(dot[h], a, *reinterpret_cast<const uint32_t*>(&sQ[r * 4 + h][d + 2 * c]), *reinterpret_cast<const uint32_t*>(&sQ[r * 4 + h][d + 2 * c + 8]));
    }
    #pragma unroll
    for (int i = 0; i < 4; ++i) {
        const int t = 2 * c + (i & 1), col = j0 + k + (i >> 1) * 8;
        if (t >= T || col > pos_start + t) continue;
        float s = 0.0f;
        #pragma unroll
        for (int h = 0; h < 4; ++h) s = fmaf(sW[t][h], fmaxf(0.0f, dot[h][i]), s);
        scores[(size_t)t * score_stride + col] = s;
    }
#else
    (void)q_idx; (void)w_idx; (void)idx_k_cache; (void)scores;
    (void)pos_start; (void)T; (void)score_stride; (void)w_scale;
#endif
}
#endif
