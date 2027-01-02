// ncx's launch functions without the arithmetic, for the fake runtime.
//
// A row of any width is reduced to one 64-bit value, stored in its first (and, for the streams, also its last) 8 bytes.
// Every function mixes what the real one depends on: its input rows, the weights it is given (by their first 16 bytes),
// the recurrent state or the cached rows before it.  So a missing layer, wrong weights, a lost or doubled state step, a wrong
// position or an incomplete copy changes every token that follows, while the same steps always give the same tokens.
// The prompt kernels and the decode kernels agree here, so a prompt read again must give what the written tokens gave.
#include "fake_cuda.hpp"
#include "nc_kernels.cuh"
#include "ncx_kernels.hpp"
#include "ncx_pack.hpp"
#include <cstdlib>
#include <cstring>
#include <vector>

using bf16 = __nv_bfloat16;
using u64 = uint64_t;
namespace {
u64 mix(u64 h, u64 v) { h ^= v + 0x9e3779b97f4a7c15ull + (h << 6) + (h >> 2); h *= 0xff51afd7ed558ccdull; return (h ^ (h >> 33)) & 0xBFFFBFFFBFFFBFFFull; }   // finite as bf16 and as f32 (NCX_CHECK_VALUES)
u64 rd(const void* p) { u64 v; std::memcpy(&v, p, 8); return v; }
void wr(void* p, u64 v) { std::memcpy(p, &v, 8); }
u64 id(const void* w) { return w ? mix(rd(w), 1) : 77; }                       // weights by their first bytes (3 floats: 8 bytes do)
u64 id16(const void* w) { return mix(rd(w), rd((const char*)w + 8)); }
template <class F> void each(int T, F f) { fake::enqueue([=] { for (int t = 0; t < T; ++t) f(t); }); }
// a wide row [R, H]: head and tail of every stream
u64 rd_streams(const float* s, int H, int R) { u64 h = 3; for (int r = 0; r < R; ++r) h = mix(mix(h, rd(s + (size_t)r * H)), rd(s + (size_t)(r + 1) * H - 2)); return h; }
// recurrent state of one layer: the ends of the SSM block and of the three convolution tails
struct State { bf16 *q, *k, *v; float* ssm; };
constexpr size_t kQ = 3072 * 3, kK = 9216 * 3, kV = 4608 * 3, kS = 24 * 64 * 128;
u64 rd_state(const State& s) {
    u64 h = mix(rd(s.ssm), rd(s.ssm + kS - 2));
    for (auto p : {s.q, s.q + kQ - 4, s.k, s.k + kK - 4, s.v, s.v + kV - 4}) h = mix(h, rd(p));
    return h;
}
void wr_state(const State& s, u64 h) {
    wr(s.ssm, h); wr(s.ssm + kS - 2, mix(h, 1));
    int i = 2;
    for (auto p : {s.q, s.q + kQ - 4, s.k, s.k + kK - 4, s.v, s.v + kV - 4}) wr(p, mix(h, (u64)i++));
}
constexpr int kPart[6] = {0, 3072, 12288, 16896, 18432, 18456};                // q k v gate decay beta in a fused row
u64 rd_fused(const bf16* f) { u64 h = 5; for (int p : kPart) h = mix(h, rd(f + p)); return h; }
u64 step(u64 state, u64 in, const void* A, const void* dt, const void* conv) { return mix(mix(mix(state, in), id(A)), mix(id(dt), id(conv))); }
void state_kept(const State& s, u64 h, u64& local) { wr_state(s, h); local = rd_state(s); }
/// `n` rows of `width` elements must lie in the card's memory.
void fits(const char* what, const void* p, long n, long width, size_t bytes) { if (n > 0) fake::need(what, p, (size_t)n * (size_t)width * bytes); }
}  // namespace

namespace strata::nemochonk {
void nc_embed_to_wide_streams(const bf16* e, float* s, int T, int H, int R, cudaStream_t) {
    each(T, [=](int t) { for (int r = 0; r < R; ++r) { float* p = s + ((size_t)t * R + r) * H; wr(p, mix(rd(e + (size_t)t * H), r)); wr(p + H - 2, mix(rd(p), 9)); } });
}
void nc_wide_read_rmsnorm(const float* s, const float* rp, const bf16* w, bf16* out, int T, int H, int R, float, cudaStream_t, bool, uint8_t*) {
    each(T, [=](int t) { wr(out + (size_t)t * H, mix(rd_streams(s + (size_t)t * R * H, H, R), mix(id(rp), id(w)))); });
}
void nc_wide_write(float* s, const bf16* u, const bf16* u2, const float* wp, const float* rp, float, int T, int H, int R, cudaStream_t, bool) {
    each(T, [=](int t) {
        const u64 add = mix(mix(rd(u + (size_t)t * H), u2 ? rd(u2 + (size_t)t * H) : 4), mix(id(wp), id(rp)));
        for (int r = 0; r < R; ++r) { float* p = s + ((size_t)t * R + r) * H; const u64 h = mix(mix(rd(p), rd(p + H - 2)), mix(add, r)); wr(p, h); wr(p + H - 2, mix(h, 9)); }
    });
}
void nc_rmsnorm_bf16(const bf16* x, const bf16* w, bf16* y, int T, int H, float, cudaStream_t) { fits("rmsnorm", x, T, H, 2); fits("rmsnorm", y, T, H, 2); each(T, [=](int t) { wr(y + (size_t)t * H, mix(rd(x + (size_t)t * H), id(w))); }); }
void nc_add_bf16(const bf16* a, const bf16* b, bf16* o, int64_t n, cudaStream_t) { fits("sum", a, n, 1, 2); fits("sum", b, n, 1, 2); fits("sum", o, n, 1, 2); }
void nc_layernorm_bf16(const bf16* x, const bf16* w, const bf16* b, bf16* y, int T, int H, float, cudaStream_t, uint8_t*) {
    each(T, [=](int t) { wr(y + (size_t)t * H, mix(rd(x + (size_t)t * H), mix(id(w), id(b)))); });
}
void nc_bf16_linear(cublasHandle_t, const bf16* x, const bf16* w, bf16* y, int M, int N, int K, cudaStream_t, bf16*) { fits("linear, x", x, M, K, 2); fits("linear, matrix", w, N, K, 2); fits("linear, y", y, M, N, 2); each(M, [=](int t) { wr(y + (size_t)t * N, mix(rd(x + (size_t)t * K), id(w))); }); }
void nc_bf16_linear_f32(cublasHandle_t, const bf16* x, const bf16* w, float* y, int M, int N, int K, cudaStream_t, bf16*) { fits("linear, x", x, M, K, 2); fits("linear, matrix", w, N, K, 2); fits("linear, y", y, M, N, 4); each(M, [=](int t) { wr(y + (size_t)t * N, mix(rd(x + (size_t)t * K), id(w))); }); }
void nc_clamped_relu2_inplace(bf16*, int64_t, float, cudaStream_t, uint8_t*, int) {}
void nc_gdp_t1_fused(const bf16* q, bf16* qs, const bf16* qw, const bf16* k, bf16* ks, const bf16*, const bf16* v, bf16* vs, const bf16*, const bf16* d, const bf16* b, const float* A, const float* dt,
                     float* ssm, const bf16* g, const bf16* on, bf16* out, int, float, float, cudaStream_t) {
    each(1, [=](int) {
        u64 in = 5;
        for (const bf16* p : {q, k, v, g, d, b}) in = mix(in, rd(p));
        const State s{qs, ks, vs, ssm};
        u64 h = step(rd_state(s), in, A, dt, qw);
        wr(out, mix(h, id(on)));
        state_kept(s, h, h);
    });
}
void nc_kv_cache_append(const bf16* k, const bf16* v, void* kc, void* vc, int p0, int T, int hd, cudaStream_t, NcKvType kt) {
    const size_t rb = nc_kv_row_bytes(hd, kt);
    each(T, [=](int t) { wr((char*)kc + (size_t)(p0 + t) * rb, rd(k + (size_t)t * hd)); wr((char*)vc + (size_t)(p0 + t) * rb, rd(v + (size_t)t * hd)); });
}
void nc_idx_k_cache_append(const bf16* k, bf16* c, int p0, int T, int d, cudaStream_t) { each(T, [=](int t) { wr(c + (size_t)(p0 + t) * d, rd(k + (size_t)t * d)); }); }
static void attend(const bf16* q, const void* kc, const void* vc, const int32_t* sparse, int topk, bf16* o, int p0, int T, int heads, int hd, size_t rb) {
    fake::enqueue([=] {
        u64 h = 11;
        for (int c = 0; c < p0; ++c) h = mix(h, mix(rd((const char*)kc + (size_t)c * rb), rd((const char*)vc + (size_t)c * rb)));
        for (int t = 0; t < T; ++t) {
            h = mix(h, mix(rd((const char*)kc + (size_t)(p0 + t) * rb), rd((const char*)vc + (size_t)(p0 + t) * rb)));
            wr(o + (size_t)t * heads * hd, mix(mix(h, rd(q + (size_t)t * heads * hd)), sparse && p0 + t + 1 > 2048 ? rd(sparse + (size_t)t * topk) : 6));
        }
    });
}
void nc_mqa_attention(const bf16* q, const void* kc, const void* vc, const int32_t* sp, int topk, bf16* o, float*, float*, int p0, int T, int heads, int hd, cudaStream_t, uint8_t*, NcKvType kt, bool) {
    attend(q, kc, vc, sp, topk, o, p0, T, heads, hd, nc_kv_row_bytes(hd, kt));
}
void nc_moe_router_topk(const float* r, const float* bias, int32_t* ids, float* w, int T, int E, int K, float, bool, cudaStream_t) {
    each(T, [=](int t) {
        u64 h = mix(rd(r + (size_t)t * E), id(bias));
        for (int i = 0; i < K; ++i) { h = mix(h, i); ids[(size_t)t * K + i] = (int32_t)(h % (u64)E); w[(size_t)t * K + i] = (float)(h >> 40); }
    });
}
void nc_argmax_f32(const float* l, int V, int32_t* out, float* val, cudaStream_t) {
    each(1, [=](int) { int b = 0; for (int i = 1; i < V; ++i) if (l[i] > l[b]) b = i; *out = b; if (val) *val = l[b]; });
}
}  // namespace strata::nemochonk

namespace ncx {
using namespace strata::nemochonk;
void launch_decode_bf16(int code, const uint8_t* s, int rows, int cols, bool, const uint8_t*, bf16* o, cudaStream_t) { fits("decode", o, rows, cols, 2);
    const size_t rb = (size_t)matrix_bytes(code, 1, (uint64_t)cols);
    each(rows, [=](int t) { const uint8_t* p = s + (size_t)t * rb; const u64 h = rb >= 16 ? id16(p) : rd(p); if (h != id16("\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0")) wr(o + (size_t)t * cols, h); });
}
void launch_gemv_iq_bf16(int, const uint8_t* w, const bf16* x, int M, int N, int K, bool, float, bf16* y, cudaStream_t) {
    // FAKE_WIDE_FAULT=CARD: on that card a pass of more than 8 rows gets its tenth row wrong (for the test of `ident_wide`)
    static const char* const fault = std::getenv("FAKE_WIDE_FAULT");
    static const char* const card = std::getenv("CUDA_VISIBLE_DEVICES");
    static const bool wrong = fault && card && std::strcmp(fault, card) == 0;
    each(M, [=](int t) { wr(y + (size_t)t * N, mix(rd(x + (size_t)t * K), mix(id16(w), wrong && M > 8 && t == 9 ? 2 : 1))); });  // = nc_bf16_linear with the decoded weights
}
// prompts through 8-bit weights (upstream 0.2.47): decoded to them once per layer, the same rows as above
void launch_decode_iq_to_q8_64(int, const uint8_t* s, int rows, int cols, int8_t* q, float*, cudaStream_t) { fits("decode to 8 bits", q, rows, cols, 1); fake::enqueue([=] { std::memcpy(q, s, 16); }); }
void launch_pp_gemm_bf16(const int8_t* q, const float*, const bf16* x, int M, int N, int K, bool, bool, float, bf16* y, cudaStream_t) {
    each(M, [=](int t) { wr(y + (size_t)t * N, mix(rd(x + (size_t)t * K), mix(id16(q), 1))); });
}
// logits: a favourite token and a few others, so that drafts from the history are right now and then
void launch_gemv_iq_f32(int, const uint8_t* w, const bf16* x, int M, int N, int K, float* y, cudaStream_t) {
    each(M, [=](int t) {
        const u64 h = mix(rd(x + (size_t)t * K), id16(w));
        float* r = y + (size_t)t * N;
        std::memset(r, 0, (size_t)N * 4);
        for (int i = 0; i < 6; ++i) r[1000 + (h >> (i * 9)) % 5000] = 1.0f + (float)((h >> (i * 5)) & 1023) / 2048.0f;
        r[h % 10 < 6 ? 1000 : 1001 + (h >> 7) % 8] = 2.0f + (float)(h & 0xffff) / 65536.0f;
    });
}
bool launch_repack_iq_to_r4(int, const uint8_t* s, uint8_t* d, int64_t, cudaStream_t) { fake::enqueue([=] { std::memcpy(d, s, 16); }); return true; }
void launch_pack_6_bf16(const bf16* a0, int n0, const bf16* a1, int n1, const bf16* a2, int n2, const bf16* a3, int n3, const bf16* a4, int n4, const bf16* a5, int n5, bf16* d, int T, cudaStream_t) {
    each(T, [=](int t) {
        const bf16* a[6] = {a0, a1, a2, a3, a4, a5};
        const int n[6] = {n0, n1, n2, n3, n4, n5};
        for (int i = 0; i < 6; ++i) wr(d + (size_t)t * 18528 + kPart[i], rd(a[i] + (size_t)t * n[i]));
    });
}
void launch_gdp_prefill_fused(bf16* f, bf16* q, bf16* k, bf16* v, const bf16* cw, const float* A, const float* dt, float* ssm, const bf16* on, bf16*, bf16* out, void*, size_t, int T, int, float, float,
                              cudaStream_t) {
    each(T, [=](int t) { const State s{q, k, v, ssm}; u64 h = step(rd_state(s), rd_fused(f + (size_t)t * 18528), A, dt, cw); wr(out + (size_t)t * 1536, mix(h, id(on))); state_kept(s, h, h); });
}
// a check window: the same steps on a copy of the state, which stays as it is until launch_gdp_commit
void launch_gdp_verify_ro(const GdpCommitDesc& d0, const bf16* on, bf16*, bf16* out, int T, int, float, float, cudaStream_t) {
    const GdpCommitDesc d = d0;
    fake::enqueue([=] {
        std::vector<bf16> q(kQ), k(kK), v(kV);
        std::vector<float> ssm(kS);
        std::memcpy(q.data(), d.q_conv, kQ * 2); std::memcpy(k.data(), d.k_conv, kK * 2); std::memcpy(v.data(), d.v_conv, kV * 2); std::memcpy(ssm.data(), d.ssm, kS * 4);
        const State s{q.data(), k.data(), v.data(), ssm.data()};
        for (int t = 0; t < T; ++t) { u64 h = step(rd_state(s), rd_fused(d.ver_fused + (size_t)t * 18528), d.A_log, d.dt_bias, d.conv_w); wr(out + (size_t)t * 1536, mix(h, id(on))); state_kept(s, h, h); }
    });
}
void launch_gdp_commit(const GdpCommitDesc* ds, int n, int keep, int, float, cudaStream_t) {
    fake::enqueue([=] {
        for (int i = 0; i < n; ++i) {
            const GdpCommitDesc& d = ds[i];
            const State s{d.q_conv, d.k_conv, d.v_conv, d.ssm};
            for (int t = 0; t < keep; ++t) wr_state(s, step(rd_state(s), rd_fused(d.ver_fused + (size_t)t * 18528), d.A_log, d.dt_bias, d.conv_w));
        }
    });
}
int idx_window_mma(int) { return 0; }
void empty_kernel(cudaStream_t) {}
void rest_ladder_kernel(uint32_t* mark, uint32_t value, cudaStream_t) { *mark = value; }
const char* idx_ladder(int, const void*, int, uint32_t*, size_t*, cudaStream_t) { return nullptr; }
void launch_block_copy(const BlockCopy* d, int n, cudaStream_t) {
    fake::enqueue([=] { for (int i = 0; i < n; ++i) std::memcpy(d[i].dst, d[i].src, (size_t)d[i].words * 4); });
}
bool launch_mqa_prefill_whole_row(const bf16* q, const bf16* kc, const bf16* vc, const int32_t* sp, int topk, bf16* o, int p0, int T, int heads, int, cudaStream_t) {
    attend(q, kc, vc, sp, topk, o, p0, T, heads, 256, 512);
    return true;
}
bool launch_dsa_indexer_scores_fast(const bf16* q, const bf16* w, const bf16* c, float* sc, int p0, int T, int heads, int d, int, cudaStream_t) {
    fake::enqueue([=] {
        u64 h = 21;
        for (int i = 0; i < p0; ++i) h = mix(h, rd(c + (size_t)i * d));
        for (int t = 0; t < T; ++t) { h = mix(h, rd(c + (size_t)(p0 + t) * d)); wr(sc + (size_t)t * 2, mix(h, mix(rd(q + (size_t)t * heads * d), rd(w + (size_t)t * heads)))); }
    });
    return true;
}
static void topk(const float* sc, int32_t* o, int T, int k) { each(T, [=](int t) { wr(o + (size_t)t * k, rd(sc + (size_t)t * 2)); }); }
bool launch_topk_par(const float* s, int, int32_t* o, int, int T, int k, uint32_t*, size_t, cudaStream_t) { topk(s, o, T, k); return true; }
void launch_topk_det_fast(const float* s, int, int32_t* o, int, int T, int k, cudaStream_t) { topk(s, o, T, k); }
bool launch_topk_det_fast_mb(const float*, int, int32_t*, int, int, int, cudaStream_t) { return false; }
bool launch_dsa_indexer_topk_filtered(const bf16*, const bf16*, const bf16*, float*, size_t, int32_t*, int, int, int, int, int, cudaStream_t) { return false; }
static bool g_iq = true;  // GSQ-RCO experts need two planes of activations, MXFP4 ones (Unsloth) one
void set_gguf_iq_experts(bool on) { g_iq = on; }
void launch_routed_experts(const ExpDesc* tab, const int* ids, const float* w, const bf16* z, int T, int K, float, const uint8_t*, ExpertScratch& sc, bf16* o, cudaStream_t) {
    fits("experts, zp", sc.zp, T, 768, 4);
    fits("experts, zh", sc.zh, T, 768, 4);
    fits("experts, y", sc.y, (long)T * K, 768, 4);
    if (sc.h) fits("experts, h", sc.h, (long)T * K, 4096, 4);
    if (sc.aq) fits("experts, aq", sc.aq, (long)T * K, g_iq ? 8192 : 4096, 1);
    if (sc.as) fits("experts, as", sc.as, (long)T * K, 32, 4);
    each(T, [=](int t) {
        u64 h = rd(z + (size_t)t * 768);
        for (int i = 0; i < K; ++i) { const ExpDesc& e = tab[ids[(size_t)t * K + i]]; h = mix(mix(h, mix(id16(e.base), id16(e.base + e.w2off))), (u64)w[(size_t)t * K + i]); }
        wr(o + (size_t)t * 768, h);
    });
}

// ---- the drafter's: no imitation, only the memory every one of them touches.  What it drafts means nothing here.
static void s8(const int8_t* q, const float* sc, int N, int K) { fits("S8 matrix", q, N, K, 1); fits("S8 scales", sc, N, K / 64, 4); }
void launch_dequant_q8(const int8_t* q, const float* sc, int N, int K, bool, bf16* out, cudaStream_t) { s8(q, sc, N, K); fits("a matrix unpacked for a batch of rows", out, N, K, 2); }
void launch_pp_dp4a_gemm_bf16(const int8_t* q, const float* sc, const bf16* x, int M, int N, int K, bool, bool, float, bf16* y, bool x16, void* scratch, cudaStream_t) {
    s8(q, sc, N, K); fits("batch, x", x, M, K, 2); fits("batch, y", y, M, N, 2); fake::need("batch, scratch", scratch, pp_dp4a_bytes(M, K, x16));
}
void launch_gemv_dm_bf16(const int8_t* q, const float* sc, const bf16* x, int M, int N, int K, bool, bool, float, bf16* y, cudaStream_t) { s8(q, sc, N, K); fits("window, x", x, M, K, 2); fits("window, y", y, M, N, 2); }
void launch_gemv_q8f_bf16(const int8_t* q, const float* sc, const bf16* x, int N, int K, bool, bool, float, bf16* y, cudaStream_t) { s8(q, sc, N, K); fits("one row, x", x, 1, K, 2); fits("one row, y", y, 1, N, 2); }
void launch_xprep(const bf16* x, int M, int K, bool, float* xh, cudaStream_t) { fits("xprep, x", x, M, K, 2); fits("xprep, xh", xh, M, K, 4); }
void launch_xprep_act(const bf16* x, int M, int K, bool, float, float* xh, cudaStream_t) { fits("xprep, x", x, M, K, 2); fits("xprep, xh", xh, M, K, 4); }
void launch_gemv_q8_bf16(const int8_t* q, const float* sc, const float* xh, int M, int N, int K, bf16* y, cudaStream_t) { s8(q, sc, N, K); fits("gemv, xh", xh, M, K, 4); fits("gemv, y", y, M, N, 2); }
void launch_split_q8_cols(const int8_t* q, const float* sc, int8_t* ql, float* scl, int8_t* qr, float* scr, int N, int H, cudaStream_t) { s8(q, sc, N, 2 * H); s8(ql, scl, N, H); s8(qr, scr, N, H); }
void launch_mtp_router_topk(const float* l, const float* b, const uint8_t* mask, int32_t* ids, float* w, int T, int E, int K, float, int, cudaStream_t) {
    fits("draft router", l, T, E, 4); fits("draft router, bias", b, 1, E, 4); fits("draft router, ids", ids, T, K, 4); fits("draft router, weights", w, T, K, 4);
    if (mask) fits("draft router, mask", mask, 1, E, 1);
}
static void ring(const int8_t* kc, const int8_t* vc, const float* ks, const float* vs, int W) { fits("cells, keys", kc, W, 256, 1); fits("cells, values", vc, W, 256, 1); fits("cells, key scales", ks, W, 1, 4); fits("cells, value scales", vs, W, 1, 4); }
void launch_mtp_kv_ring_append(const bf16* k, const bf16* v, int8_t* kc, int8_t* vc, float* ks, float* vs, const MtpRingMeta* m, int, int N, int W, cudaStream_t) {
    ring(kc, vc, ks, vs, W); fits("new cells, keys", k, N, 256, 2); fits("new cells, values", v, N, 256, 2);
    if (m) fits("cells, position", m, 1, 1, sizeof *m);
}
void launch_mtp_mqa_ring(const bf16* q, const int8_t* kc, const int8_t* vc, const float* ks, const float* vs, const MtpRingMeta* m, int, int, int N, int W, int splits, float* so, float* sm, bf16* out, cudaStream_t) {
    ring(kc, vc, ks, vs, W); fits("draft attention, q", q, N, 4096, 2); fits("draft attention, out", out, N, 4096, 2);
    if (splits > 1) { fits("draft attention, parts", so, (long)N * splits, 4096, 4); fits("draft attention, maxima", sm, (long)N * splits, 32, 4); }
    if (m) fits("cells, position", m, 1, 1, sizeof *m);
}
void launch_mtp_res3_rmsnorm(const bf16* a, const bf16* b, const bf16* c, const bf16* w, bf16* out, int N, int H, float, cudaStream_t) {
    for (const bf16* p : {a, b, c, (const bf16*)out}) fits("draft output", p, N, H, 2);
    fits("draft output, norm", w, 1, H, 2);
}
static void head(const MtpLmHeadView& lm) {
    if (code_is_gguf_iq(lm.code)) fake::need("output head", lm.raw, matrix_bytes(lm.code, 262144, 3072));
    else if (lm.code == C_S8_K) s8(lm.q, lm.sc, 262144, 3072);
}
void launch_mtp_proxy_pack_rows(const MtpLmHeadView& lm, const int32_t* r, const int32_t* t, int n, int32_t* voc, uint4* codes, __half2* scales, cudaStream_t) {
    head(lm); fits("draft head, tokens", t, n, 1, 4); fits("draft head, words", voc, 33280, 1, 4); fits("draft head, codes", codes, 1040, 48 * 32, 16); fits("draft head, scales", scales, 1040, 48 * 32, 4);
    if (r) fits("draft head, rows", r, n, 1, 4);
}
void launch_mtp_proxy_head(const bf16* x, bool, const MtpLmHeadView& lm, const int32_t* voc, const uint4* codes, const __half2* scales, int tiles, float* xr, MtpActBlk32* act, float* tm, float* tz, float* cv, int32_t* cr, MtpProxyResult* out, cudaStream_t) {
    head(lm); fits("draft head, x", x, 1, 3072, 2); fits("draft head, words", voc, tiles, 32, 4); fits("draft head, codes", codes, tiles, 48 * 32, 16); fits("draft head, scales", scales, tiles, 48 * 32, 4);
    fits("draft head, x turned", xr, 1, 3072, 4); fits("draft head, x in blocks", act, 96, 1, sizeof *act); fits("draft head, maxima", tm, tiles, 1, 4); fits("draft head, sums", tz, tiles, 1, 4);
    fits("draft head, candidates", cv, tiles, 4, 4); fits("draft head, candidate rows", cr, tiles, 4, 4); fits("draft head, result", out, 1, 1, sizeof *out);
}
}  // namespace ncx
