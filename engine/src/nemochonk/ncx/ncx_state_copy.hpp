#pragma once
// ncx_state_copy.hpp - CARRIED FIX of civcode/Strata-MixedGPU (.ai/DIVERGENCE.md), not part of upstream.
//
// Copies of saved conversation state (checkpoints, parked conversations) between the card and ordinary RAM.
//   HIP:  through one small pinned buffer per thread. ROCm otherwise pins the pageable destination on the fly, the path suspected in a
//         host crash of the Qwen engine; its branch has the same fix (src/core/conversation_readback.hpp).
//   CUDA: exactly the call upstream makes (cudaMemcpyAsync on the caller's stream; the caller synchronizes).
// The staged copies are synchronous: they return when the bytes are in place, in the order of the caller's stream.
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace ncx {

// Ops: Err, ok, allocate(void**, size_t), release(void*), to_host(dst, src, n), to_card(dst, src, n), finish().
// The template knows nothing of the GPU runtime, so mixed_split/tests/state_copy_test.cpp drives it with a fake one.
template <class Ops>
class PinnedCopy {
public:
    static constexpr size_t kPiece = (size_t)4 << 20;
    using Err = typename Ops::Err;

    PinnedCopy() = default;
    PinnedCopy(const PinnedCopy&) = delete;
    PinnedCopy& operator=(const PinnedCopy&) = delete;
    ~PinnedCopy() { if (stage_) Ops{}.release(stage_); }

    Err to_host(Ops& ops, void* dst, const void* src, size_t bytes) {
        return run(ops, bytes, [&](size_t at, size_t n) { return ops.to_host(stage_, (const uint8_t*)src + at, n); },
                   [&](size_t at, size_t n) { std::memcpy((uint8_t*)dst + at, stage_, n); });
    }
    Err to_card(Ops& ops, void* dst, const void* src, size_t bytes) {
        return run(ops, bytes, [&](size_t at, size_t n) {
            std::memcpy(stage_, (const uint8_t*)src + at, n);
            return ops.to_card((uint8_t*)dst + at, stage_, n);
        }, [](size_t, size_t) {});
    }

#if defined(STRATA_MIXED_SPLIT)
    /// Reads `card` back and counts the bytes that are not those of `ram`; `first`: where the first one is.
    Err compare(Ops& ops, const void* card, const void* ram, size_t bytes, size_t& differ, size_t& first) {
        return run(ops, bytes, [&](size_t at, size_t n) { return ops.to_host(stage_, (const uint8_t*)card + at, n); },
                   [&](size_t at, size_t n) {
                       const uint8_t *a = (const uint8_t*)stage_, *b = (const uint8_t*)ram + at;
                       if (!std::memcmp(a, b, n)) return;
                       for (size_t i = 0; i < n; ++i) if (a[i] != b[i] && !differ++) first = at + i;
                   });
    }

#endif
private:
    template <class Submit, class Done>
    Err run(Ops& ops, size_t bytes, Submit submit, Done done) {
        if (!bytes) return Ops::ok;
        if (!stage_) {
            const Err e = ops.allocate(&stage_, kPiece);
            if (e != Ops::ok) { stage_ = nullptr; return e; }  // no fallback to the pageable path
        }
        for (size_t at = 0; at < bytes;) {
            const size_t n = std::min(kPiece, bytes - at);
            const Err submitted = submit(at, n);
            const Err finished = ops.finish();  // also after a failed submission: work may have been queued
            if (finished != Ops::ok) { stage_ = nullptr; return finished; }  // completion unknown: never free or reuse the buffer
            if (submitted != Ops::ok) return submitted;
            done(at, n);
            at += n;
        }
        return Ops::ok;
    }
    void* stage_ = nullptr;
};

}  // namespace ncx

#if !defined(NCX_STATE_COPY_TEST)
#include <cuda_runtime.h>
#if defined(STRATA_MIXED_SPLIT)
#include "ncx_value_check.hpp"
#endif

namespace ncx {

#if defined(STRATA_MIXED_SPLIT)
inline cudaError_t state_copy_checked(void* dst, const void* src, size_t bytes, cudaStream_t st, bool to_card);
#endif
#if defined(STRATA_USE_HIP)
struct StateCopyOps {
    using Err = cudaError_t;
    static constexpr Err ok = cudaSuccess;
    cudaStream_t st = nullptr;
    Err allocate(void** p, size_t n) { return cudaMallocHost(p, n); }
    void release(void* p) { (void)cudaFreeHost(p); }
    Err to_host(void* d, const void* s, size_t n) { return cudaMemcpyAsync(d, s, n, cudaMemcpyDeviceToHost, st); }
    Err to_card(void* d, const void* s, size_t n) { return cudaMemcpyAsync(d, s, n, cudaMemcpyHostToDevice, st); }
    Err finish() { return cudaStreamSynchronize(st); }
};
// never destroyed: at thread or process exit the GPU runtime may already be gone
inline PinnedCopy<StateCopyOps>& state_copy_stage() {
    static thread_local PinnedCopy<StateCopyOps>* s = new PinnedCopy<StateCopyOps>();
    return *s;
}
inline cudaError_t state_to_host(void* dst, const void* src, size_t bytes, cudaStream_t st) {
#if defined(STRATA_MIXED_SPLIT)
    if (ValueCheck::get().on && !ValueCheck::inside()) return state_copy_checked(dst, src, bytes, st, false);
#endif
    StateCopyOps ops;
    ops.st = st;
    return state_copy_stage().to_host(ops, dst, src, bytes);
}
inline cudaError_t state_to_card(void* dst, const void* src, size_t bytes, cudaStream_t st) {
#if defined(STRATA_MIXED_SPLIT)
    if (ValueCheck::get().on && !ValueCheck::inside()) return state_copy_checked(dst, src, bytes, st, true);
#endif
    StateCopyOps ops;
    ops.st = st;
    return state_copy_stage().to_card(ops, dst, src, bytes);
}
#else
inline cudaError_t state_to_host(void* dst, const void* src, size_t bytes, cudaStream_t st) {
#if defined(STRATA_MIXED_SPLIT)
    if (ValueCheck::get().on && !ValueCheck::inside()) return state_copy_checked(dst, src, bytes, st, false);
#endif
    return cudaMemcpyAsync(dst, src, bytes, cudaMemcpyDeviceToHost, st);
}
inline cudaError_t state_to_card(void* dst, const void* src, size_t bytes, cudaStream_t st) {
#if defined(STRATA_MIXED_SPLIT)
    if (ValueCheck::get().on && !ValueCheck::inside()) return state_copy_checked(dst, src, bytes, st, true);
#endif
    return cudaMemcpyAsync(dst, src, bytes, cudaMemcpyHostToDevice, st);
}
#endif

#if defined(STRATA_MIXED_SPLIT)
struct CheckOps {  // reads back through a pinned buffer of its own, on either backend
    using Err = cudaError_t;
    static constexpr Err ok = cudaSuccess;
    cudaStream_t st = nullptr;
    Err allocate(void** p, size_t n) { return cudaMallocHost(p, n); }
    void release(void* p) { (void)cudaFreeHost(p); }
    Err to_host(void* d, const void* s, size_t n) { return cudaMemcpyAsync(d, s, n, cudaMemcpyDeviceToHost, st); }
    Err finish() { return cudaStreamSynchronize(st); }
};
inline cudaError_t state_copy_checked(void* dst, const void* src, size_t bytes, cudaStream_t st, bool to_card) {
    static thread_local PinnedCopy<CheckOps>& back = *new PinnedCopy<CheckOps>();  // never destroyed, as the one above
    ValueCheck& c = ValueCheck::get();
    ValueCheck::inside() = true;
    cudaError_t e = to_card ? state_to_card(dst, src, bytes, st) : state_to_host(dst, src, bytes, st);
    ValueCheck::inside() = false;
    if (e == cudaSuccess) e = cudaStreamSynchronize(st);  // (on CUDA the copy is still under way)
    if (e != cudaSuccess || !bytes) return e;
    void* const card = to_card ? dst : const_cast<void*>(src);
    const void* const ram = to_card ? src : dst;
    if (!to_card && c.damage("ram")) ((uint8_t*)dst)[bytes / 2] ^= 0x10;
    if (to_card && c.damage("card")) {
        uint8_t wrong = (uint8_t)(((const uint8_t*)src)[bytes / 2] ^ 0x10);
        if ((e = cudaMemcpy((uint8_t*)dst + bytes / 2, &wrong, 1, cudaMemcpyHostToDevice)) != cudaSuccess) return e;
    }
    CheckOps ops;
    ops.st = st;
    size_t differ = 0, first = 0;
    if ((e = back.compare(ops, card, ram, bytes, differ, first)) != cudaSuccess) return e;
    ++c.copies;
    c.bytes += bytes;
    if (!differ) return e;
    c.differ += differ;
    c.say("COPY DIFFERS: " + std::to_string(differ) + " of " + std::to_string(bytes) + " bytes after a copy to " + (to_card ? "the card" : "RAM") + ", the first at " + std::to_string(first));
    return e;
}

#endif
}  // namespace ncx
#endif
