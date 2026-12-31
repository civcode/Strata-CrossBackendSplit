// The key search kernels of engine/src/nemochonk/ncx/ncx_idx_window.cuh on the processor: every lane is a thread, the matrix units are written out.
//   clang++ -std=c++20 -O1 -pthread mixed_split/tests/idx_window_test.cpp -o /tmp/t && /tmp/t           (the NVIDIA kernel)
//   the same with -DSTRATA_USE_HIP=1 -D__GFX12__=1 -DWAY=1, 2 or 3                                       (the AMD kernel)
// Proves: right scores, the same bits for every size of the window and place of the row, nothing written past a row's own key, nothing read
// outside.  It cannot prove what the real matrix units round: that is `ncx idxbench` on the card.
#include <algorithm>
#include <barrier>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <random>
#include <thread>
#include <vector>

using std::max;
using std::min;
#define __global__ static
#define __device__ static
#define __forceinline__ inline
#define __launch_bounds__(...)
#define __restrict__
#define __align__(n) __attribute__((aligned(n)))
#define __shared__ static
#define __CUDA_ARCH__ 890
struct uint2 { uint32_t x, y; };
struct alignas(16) uint4 { uint32_t x, y, z, w; };
static uint4 make_uint4(uint32_t a, uint32_t b, uint32_t c, uint32_t d) { return {a, b, c, d}; }
struct __nv_bfloat16 { uint16_t v; };
static float __bfloat162float(__nv_bfloat16 b) { const uint32_t u = (uint32_t)b.v << 16; float f; std::memcpy(&f, &u, 4); return f; }
static __nv_bfloat16 bf(float f) { uint32_t u; std::memcpy(&u, &f, 4); return {(uint16_t)((u + 0x7FFFu + ((u >> 16) & 1u)) >> 16)}; }
struct Idx { int x = 0, y = 0, z = 0; };
static thread_local Idx threadIdx, blockIdx;
constexpr int BLOCK = 128;
static std::barrier<>* g_block;
static std::vector<std::unique_ptr<std::barrier<>>> g_warp;
static void __syncthreads() { g_block->arrive_and_wait(); }
static void warp_sync() { g_warp[threadIdx.x >> 5]->arrive_and_wait(); }

#if defined(STRATA_USE_HIP)
struct dsa_bf16x8_t { __nv_bfloat16 v[8]; };
struct dsa_f32x8_t { float v[8]; float& operator[](int i) { return v[i]; } };
#define __builtin_bit_cast(T, ...) T{}
static dsa_bf16x8_t dsa_ld_bf16x8(const __nv_bfloat16* p) { dsa_bf16x8_t r; std::memcpy(&r, p, 16); return r; }
/// 16 x 16 x 16: lane l brings row l%16 of A and of B, dims (l/16)*8 on; it gets rows (l/16)*8 on of the result for B's row l%16.
static dsa_f32x8_t dsa_gfx12_wmma_bf16(dsa_bf16x8_t a, dsa_bf16x8_t b, dsa_f32x8_t c) {
    static dsa_bf16x8_t A[4][32], B[4][32];
    const int w = threadIdx.x >> 5, l = threadIdx.x & 31;
    warp_sync();
    A[w][l] = a; B[w][l] = b;
    warp_sync();
    for (int i = 0; i < 8; ++i) {
        const int m = (l >> 4) * 8 + i, n = l & 15;
        for (int k = 0; k < 16; ++k) c[i] = std::fmaf(__bfloat162float(A[w][m + (k >> 3) * 16].v[k & 7]), __bfloat162float(B[w][n + (k >> 3) * 16].v[k & 7]), c[i]);
    }
    warp_sync();
    return c;
}
#else
/// mma.sync m16n8k16: lane l, r = l/4, c = l%4, brings A[r], A[r+8] (dims 2c, 2c+1 and 2c+8, 2c+9) and B's column r; it gets C[r][2c], C[r][2c+1], C[r+8][2c], C[r+8][2c+1].
static void mqa_mma_bf16(float* x, const uint32_t* a, uint32_t b0, uint32_t b1) {
    static float A[4][16][16], B[4][8][16];
    const int w = threadIdx.x >> 5, l = threadIdx.x & 31, r = l >> 2, c = l & 3;
    auto part = [](uint32_t u, int i) { return __bfloat162float({(uint16_t)(u >> (16 * i))}); };
    warp_sync();
    for (int i = 0; i < 2; ++i) {
        A[w][r][2 * c + i] = part(a[0], i); A[w][r + 8][2 * c + i] = part(a[1], i);
        A[w][r][2 * c + 8 + i] = part(a[2], i); A[w][r + 8][2 * c + 8 + i] = part(a[3], i);
        B[w][r][2 * c + i] = part(b0, i); B[w][r][2 * c + 8 + i] = part(b1, i);
    }
    warp_sync();
    for (int i = 0; i < 4; ++i)
        for (int k = 0; k < 16; ++k) x[i] = std::fmaf(A[w][r + (i >> 1) * 8][k], B[w][2 * c + (i & 1)][k], x[i]);
    warp_sync();
}
#endif
#include "../../engine/src/nemochonk/ncx/ncx_idx_window.cuh"
#ifndef WAY
#define WAY 1
#endif

static int g_bad = 0;
static void check(bool ok, const char* what) {
    std::printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
    g_bad += !ok;
}

template <class F> static void launch(int grid, F&& kernel) {
    std::barrier block(BLOCK);
    g_block = &block;
    g_warp.clear();
    for (int i = 0; i < BLOCK / 32; ++i) g_warp.push_back(std::make_unique<std::barrier<>>(32));
    std::vector<std::thread> lanes;
    for (int t = 0; t < BLOCK; ++t)
        lanes.emplace_back([&, t] {
            for (int b = 0; b < grid; ++b) {
                threadIdx.x = t; blockIdx.x = b;
                kernel();
                block.arrive_and_wait();
            }
        });
    for (auto& l : lanes) l.join();
}

static constexpr float NOTHING = -12345.0f;
/// The scores of rows [first, first + T) of a conversation, each at the key pos + row.  The inputs are copies of just what a window may read.
static std::vector<float> window(const std::vector<__nv_bfloat16>& q, const std::vector<__nv_bfloat16>& w, const std::vector<__nv_bfloat16>& k, int pos, int first, int T) {
    const int start = pos + first, max_kv = start + T;
    auto part = [](const std::vector<__nv_bfloat16>& v, size_t from, size_t n) {  // exactly this much: a sanitizer sees any other read
        auto* p = static_cast<__nv_bfloat16*>(std::aligned_alloc(16, n * 2));
        std::copy_n(v.begin() + from, n, p);
        return std::unique_ptr<__nv_bfloat16, decltype(&std::free)>(p, &std::free);
    };
    auto qp = part(q, (size_t)first * 512, (size_t)T * 512), kp = part(k, 0, (size_t)max_kv * 128);
    std::vector<__nv_bfloat16> wp(w.begin() + first * 4, w.begin() + (first + T) * 4);
    std::vector<float> out((size_t)T * max_kv, NOTHING);
    const float scale = 1.0f / std::sqrt(512.0f);
#if defined(STRATA_USE_HIP)
    auto kernel = T <= 4 ? k_idx_window_gfx12<1, WAY> : k_idx_window_gfx12<2, WAY>;
    const int keys = WAY == 2 ? 64 : 128;
    launch((max_kv + keys - 1) / keys, [&] { kernel(qp.get(), wp.data(), kp.get(), out.data(), start, T, max_kv, scale); });
#else
    launch((max_kv + 63) / 64, [&] { k_idx_window_mma(qp.get(), wp.data(), kp.get(), out.data(), start, T, max_kv, scale); });
#endif
    return out;
}

int main() {
    std::mt19937 rnd(7);
    std::normal_distribution<float> n01;
    for (int pos : {1, 63, 120, 257}) {
        auto fill = [&](size_t n) { std::vector<__nv_bfloat16> v(n); for (auto& x : v) x = bf(n01(rnd)); return v; };
        const auto k = fill((size_t)(pos + 8) * 128), q = fill(8 * 512), w = fill(8 * 4);
        std::vector<std::vector<float>> one;
        for (int t = 0; t < 8; ++t) one.push_back(window(q, w, k, pos, t, 1));
        double worst = 0;
        bool full = true;
        for (int t = 0; t < 8; ++t)
            for (int j = 0; j <= pos + t; ++j) {
                double s = 0;
                for (int h = 0; h < 4; ++h) {
                    double d = 0;
                    for (int i = 0; i < 128; ++i) d += (double)__bfloat162float(q[(size_t)(t * 4 + h) * 128 + i]) * __bfloat162float(k[(size_t)j * 128 + i]);
                    s += __bfloat162float(w[t * 4 + h]) / std::sqrt(512.0) * std::max(0.0, d);
                }
                full &= one[t][j] != NOTHING;
                worst = std::max(worst, std::fabs(s - one[t][j]));
            }
        char text[160];
        std::snprintf(text, sizeof text, "%d keys: every score is there and right (largest error %.1e)", pos, worst);
        check(full && worst < 1e-5, text);
        bool same = true, clean = true;
        for (int T = 2; T <= 8; ++T)
            for (int first = 0; first + T <= 8; ++first) {
                const auto got = window(q, w, k, pos, first, T);
                const int max_kv = pos + first + T;
                for (int t = 0; t < T; ++t)
                    for (int j = 0; j < max_kv; ++j) {
                        const float v = got[(size_t)t * max_kv + j];
                        if (j <= pos + first + t) same &= std::memcmp(&v, &one[first + t][j], 4) == 0;
                        else clean &= v == NOTHING;
                    }
            }
        std::snprintf(text, sizeof text, "%d keys: windows of 2 to 8 rows give the bits of single rows", pos);
        check(same, text);
        check(clean, "and write nothing behind a row's own key");
    }
    std::printf("%s\n", g_bad ? "FAILED" : "all ok");
    return g_bad != 0;
}
