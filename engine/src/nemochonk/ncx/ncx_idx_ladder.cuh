// ncx_idx_ladder.cuh - mixed split: the steps of the key search one by one, for `ncx idxladder` (a measurement, no part of the engine's work).
// Included from ncx_dsa_prefill.cuh (namespace ncx::dsapp).  Every rung reads the same keys (256 bytes each) and does nothing with them.
#pragma once

/// Keeps the compiler from leaving the reading out; practically never writes.
#define LAD_SINK(acc) do { if ((acc) == 0x5EED1234u) out[threadIdx.x] = (acc); } while (0)

__device__ __forceinline__ uint32_t lad_x(uint2 v) { return v.x ^ v.y; }
__device__ __forceinline__ uint32_t lad_x(uint4 v) { return v.x ^ v.y ^ v.z ^ v.w; }
__device__ __forceinline__ uint32_t lad_x(uint32_t v) { return v; }

__global__ void k_lad_mark(uint32_t* mark, uint32_t value) {
    if (threadIdx.x != 0) return;
#if defined(STRATA_USE_HIP)
    __atomic_store_n(mark, value, __ATOMIC_SEQ_CST);  // for the whole system at once: a plain store stays in the card's cache until the host waits (report m0035)
#else
    *(volatile uint32_t*)mark = value;
#endif
}

__global__ void k_lad_empty(uint32_t* out) { if (out == nullptr) return; }

/// One after the other: every lane loads a V, next to its neighbour's; LOADS times.
template <class V, int THREADS, int LOADS>
__global__ void __launch_bounds__(THREADS) k_lad_read(const char* __restrict__ keys, size_t bytes, uint32_t* __restrict__ out) {
    uint32_t acc = 0u;
    const size_t base = (size_t)blockIdx.x * THREADS * LOADS;
    #pragma unroll
    for (int l = 0; l < LOADS; ++l) {
        const size_t at = (base + (size_t)l * THREADS + threadIdx.x) * sizeof(V);
        if (at + sizeof(V) <= bytes) acc ^= lad_x(*reinterpret_cast<const V*>(keys + at));
    }
    LAD_SINK(acc);
}

/// As way 1 of ncx_idx_window.cuh: a load touches 16 keys, 32 bytes of each.
__global__ void __launch_bounds__(128) k_lad_scatter(const char* __restrict__ keys, size_t bytes, uint32_t* __restrict__ out) {
    const int lane = threadIdx.x & 31;
    const size_t key = (size_t)blockIdx.x * 128 + (threadIdx.x >> 5) * 32 + (lane & 15);
    uint32_t acc = 0u;
    #pragma unroll
    for (int d = 0; d < 8; ++d)
        #pragma unroll
        for (int n = 0; n < 2; ++n) {
            const size_t at = (key + n * 16) * 256 + d * 32 + (lane >> 4) * 16;
            if (at + 16 <= bytes) acc ^= lad_x(*reinterpret_cast<const uint4*>(keys + at));
        }
    LAD_SINK(acc);
}

/// As way 2: whole keys into shared memory, and out of it as the matrix units want them.
__global__ void __launch_bounds__(128) k_lad_shared(const char* __restrict__ keys, size_t bytes, uint32_t* __restrict__ out) {
    __shared__ __align__(16) uint4 sK[64][17];
    const int tid = threadIdx.x, lane = tid & 31;
    #pragma unroll
    for (int l = 0; l < 8; ++l) {
        const int i = tid + l * 128;
        const size_t at = ((size_t)blockIdx.x * 1024 + i) * 16;
        sK[i >> 4][i & 15] = at + 16 <= bytes ? *reinterpret_cast<const uint4*>(keys + at) : make_uint4(0u, 0u, 0u, 0u);
    }
    __syncthreads();
    uint32_t acc = 0u;
    #pragma unroll
    for (int d = 0; d < 8; ++d) acc ^= lad_x(sK[(tid >> 5) * 16 + (lane & 15)][d * 2 + (lane >> 4)]);
    LAD_SINK(acc);
}

/// The matrix steps for 4 rows (AMD) or 8 (NVIDIA) without any memory: 128 keys per block (AMD), 64 (NVIDIA).
__global__ void __launch_bounds__(128) k_lad_matrix(uint32_t seed, uint32_t* __restrict__ out) {
#if defined(STRATA_USE_HIP)
#if defined(__GFX12__)
    const uint32_t s = (seed ^ (uint32_t)(blockIdx.x * 128 + threadIdx.x)) & 0x3FFF3FFFu;
    dsa_bf16x8_t a = __builtin_bit_cast(dsa_bf16x8_t, uint4{s, s ^ 1u, s ^ 2u, s ^ 3u});
    dsa_bf16x8_t b = __builtin_bit_cast(dsa_bf16x8_t, uint4{s ^ 4u, s ^ 5u, s ^ 6u, s ^ 7u});
    dsa_f32x8_t x = {0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f}, y = x;
    #pragma unroll
    for (int d = 0; d < 8; ++d) { x = dsa_gfx12_wmma_bf16(a, b, x); y = dsa_gfx12_wmma_bf16(b, a, y); }
    float sum = 0.0f;
    #pragma unroll
    for (int i = 0; i < 8; ++i) sum += x[i] + y[i];
    if (sum == 12345.678f) out[threadIdx.x] = 1u;
#endif
#elif defined(__CUDA_ARCH__) && (__CUDA_ARCH__ >= 800)
    const uint32_t s = (seed ^ (uint32_t)(blockIdx.x * 128 + threadIdx.x)) & 0x3FFF3FFFu;
    const uint32_t a[4] = {s, s ^ 1u, s ^ 2u, s ^ 3u};
    float dot[4][4] = {};
    #pragma unroll
    for (int d = 0; d < 8; ++d)
        #pragma unroll
        for (int h = 0; h < 4; ++h) mqa_mma_bf16(dot[h], a, s ^ (4u + h), s ^ (8u + d));
    float sum = 0.0f;
    #pragma unroll
    for (int h = 0; h < 4; ++h) sum += dot[h][0] + dot[h][1] + dot[h][2] + dot[h][3];
    if (sum == 12345.678f) out[threadIdx.x] = 1u;
#endif
    (void)seed; (void)out;
}

/// Starts the rung `r`; its name, or nullptr after the last one.  *read: the bytes it reads.
static const char* launch_idx_ladder(int r, const void* keys_v, int n_keys, uint32_t* out, size_t* read, cudaStream_t st) {
    const char* keys = static_cast<const char*>(keys_v);
    const size_t bytes = (size_t)n_keys * 256;
    auto blocks = [&](size_t per_block) { return (int)((bytes + per_block - 1) / per_block); };
    *read = bytes;
    switch (r) {
    case 0: *read = 0; k_lad_empty<<<1, 256, 0, st>>>(out); return "an empty kernel";
    case 1: k_lad_read<uint32_t, 256, 8><<<blocks(256 * 8 * 4), 256, 0, st>>>(keys, bytes, out); return "in a row, 4 bytes per lane";
    case 2: k_lad_read<uint2, 256, 8><<<blocks(256 * 8 * 8), 256, 0, st>>>(keys, bytes, out); return "in a row, 8 bytes per lane";
    case 3: k_lad_read<uint4, 256, 8><<<blocks(256 * 8 * 16), 256, 0, st>>>(keys, bytes, out); return "in a row, 16 bytes per lane";
    case 4: k_lad_read<uint4, 128, 8><<<blocks(128 * 8 * 16), 128, 0, st>>>(keys, bytes, out); return "the same, 128 lanes per block";
    case 5: k_lad_read<uint2, 256, 1><<<blocks(256 * 8), 256, 0, st>>>(keys, bytes, out); return "one key per warp and no more (the old kernel's reading)";
    case 6: k_lad_scatter<<<blocks(128 * 256), 128, 0, st>>>(keys, bytes, out); return "16 keys at once (way 1's reading)";
    case 7: k_lad_shared<<<blocks(64 * 256), 128, 0, st>>>(keys, bytes, out); return "whole keys through shared memory (way 2's reading)";
#if defined(STRATA_USE_HIP)
    case 8: *read = 0; k_lad_matrix<<<(n_keys + 127) / 128, 128, 0, st>>>((uint32_t)n_keys, out); return "the matrix steps alone";
#else
    case 8: *read = 0; k_lad_matrix<<<(n_keys + 63) / 64, 128, 0, st>>>((uint32_t)n_keys, out); return "the matrix steps alone";
#endif
    default: return nullptr;
    }
}
#undef LAD_SINK
