// Swapping conversations on an AMD card (report 0203).  A parked conversation lies in ordinary memory.  HIP copies from there to a card by letting
// the card read those pages directly while the kernel may move them; here every byte goes through two small page-locked buffers instead.
// The other direction has done so since 2026-11-19 (src/core/conversation_readback.hpp).  Also the check that compares both sides after a swap.
// No GPU code here: the copies are the caller's (`Ops`), so mixed_split_tests runs all of it.
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace strata::mixed_split {

/// Host memory to a card through two page-locked buffers in turn: one is filled while the card reads the other.
/// Ops: `Error`, `Stream`, `ok(Error)`, `allocate(void**, n)`, `release(void*)`, `submit(dst, src, n, stream)` (queues a copy), `synchronize(stream)`, `progress()`.
template <class Ops> class PinnedUpload {
public:
    static constexpr size_t piece_bytes = 4 * 1024 * 1024;
    using Error = typename Ops::Error;
    Ops ops;
    PinnedUpload() = default;
    PinnedUpload(const PinnedUpload&) = delete;
    PinnedUpload& operator=(const PinnedUpload&) = delete;
    ~PinnedUpload() { for (void* p : stage_) if (p) ops.release(p); }

    /// Complete on return, whatever it returns; never falls back to a direct copy.
    Error copy(void* dst, const void* src, size_t bytes, typename Ops::Stream stream) {
        Error e{};
        if (bytes == 0) return e;
        for (void*& p : stage_)
            if (!p && !ops.ok(e = ops.allocate(&p, piece_bytes))) { p = nullptr; return e; }
        auto* out = static_cast<uint8_t*>(dst);
        const auto* in = static_cast<const uint8_t*>(src);
        int k = 0;
        for (size_t at = 0; at < bytes; k ^= 1) {
            const size_t n = std::min(piece_bytes, bytes - at);
            std::memcpy(stage_[k], in + at, n);                         // (its last copy ended at the synchronize of the piece before)
            if (!ops.ok(e = ops.synchronize(stream))) return lost(e);   // the other buffer's copy has ended
            if (!ops.ok(e = ops.submit(out + at, stage_[k], n, stream))) {
                const Error s = ops.synchronize(stream);                // a failed submission may have queued something
                return ops.ok(s) ? e : lost(s);
            }
            ops.progress();
            at += n;
        }
        e = ops.synchronize(stream);
        return ops.ok(e) ? e : lost(e);
    }

private:
    Error lost(Error e) { stage_[0] = stage_[1] = nullptr; return e; }   // the card may still read them: kept until the process ends
    void* stage_[2] = {nullptr, nullptr};
};

/// What a comparison of a conversation's K/V in host memory with the card's found.  Parts: k, v, K scales, V scales, block index.
struct KvDiff {
    static constexpr const char* part_name[5] = {"K", "V", "K scales", "V scales", "block index"};
    size_t compared = 0, differ = 0;        ///< bytes
    size_t not_finite = 0;                  ///< values among the card's scales (16 bit) and block index (32 bit)
    int64_t first_layer = -1, bad_layer = -1;       ///< its attention layer, counted in this stage; -1: none
    int first_part = 0, bad_part = 0;
    int64_t first_token = 0, last_token = 0, bad_first_token = 0, bad_last_token = 0;     ///< in that layer and part, to a page (K/V) or block (index)

    void note(bool finite, int64_t layer, int part, int64_t from, int64_t to) {
        int64_t& l = finite ? first_layer : bad_layer;
        int& p = finite ? first_part : bad_part;
        int64_t& a = finite ? first_token : bad_first_token;
        int64_t& z = finite ? last_token : bad_last_token;
        if (l < 0) { l = layer; p = part; a = from; z = to; }
        else if (l == layer && p == part) { a = std::min(a, from); z = std::max(z, to); }
    }
};

inline bool not_finite_at(const uint8_t* p, size_t width) {       // by its bits, as finite_check.hpp
    if (width == 2) { uint16_t u; std::memcpy(&u, p, 2); return (u & 0x7c00u) == 0x7c00u; }
    uint32_t u; std::memcpy(&u, p, 4); return (u & 0x7f800000u) == 0x7f800000u;
}

/// One piece of part `part` of layer `layer`: `n` bytes from byte `at` of the part, `unit` bytes of which hold `tokens` tokens (a page or a block).
/// `host` null: only looks for values that are not finite.
inline void kv_diff_piece(KvDiff& d, int64_t layer, int part, size_t at, const uint8_t* card, const uint8_t* host, size_t n, size_t unit, int64_t tokens) {
    auto place = [&](size_t i) { return unit > 0 ? (int64_t) ((at + i) / unit) * tokens : 0; };
    if (host != nullptr) {
        d.compared += n;
        if (std::memcmp(card, host, n) != 0)
            for (size_t i = 0; i < n; ++i)
                if (card[i] != host[i]) { ++d.differ; d.note(true, layer, part, place(i), place(i) + tokens - 1); }
    }
    const size_t width = part == 2 || part == 3 ? 2 : part == 4 ? 4 : 0;
    if (width == 0) return;
    for (size_t i = (width - at % width) % width; i + width <= n; i += width)
        if (not_finite_at(card + i, width)) { ++d.not_finite; d.note(false, layer, part, place(i), place(i) + tokens - 1); }
}

}   // namespace strata::mixed_split
