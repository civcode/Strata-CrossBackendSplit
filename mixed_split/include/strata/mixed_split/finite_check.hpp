// Mixed split, diagnostics (handoff 0191): where non-finite values are when the guard for non-finite logits (#879) fires.  The engine then still
// holds, in ordinary memory, the checkpoints of this conversation and the rows the prompt's last chunks were handed on in.  Looking
// at them needs no GPU and happens only after the event, so it changes no timing before it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace strata::mixed_split {

struct NonFinite {
    size_t values = 0;   ///< how many floats were looked at
    size_t bad = 0;      ///< how many of them are infinite or not a number
    size_t first = 0;    ///< the index of the first such one (bad > 0)
};

/// Counts the infinities and NaNs among the floats in `bytes` bytes (a rest below four bytes is left out).
inline NonFinite count_nonfinite(const void* data, size_t bytes) {
    NonFinite r;
    r.values = bytes / 4;
    const unsigned char* p = (const unsigned char*) data;
    for (size_t i = 0; i < r.values; ++i) {
        uint32_t u;
        std::memcpy(&u, p + 4 * i, 4);
        if ((u & 0x7f800000u) != 0x7f800000u) continue;   // (by its bits: a build with fast math may assume there are none)
        if (r.bad++ == 0) r.first = i;
    }
    return r;
}

/// The rows of the last prompt chunk that went through a buffer: `n` rows from position `pos` (n 0: none yet).
struct RowsSeen {
    const float* rows = nullptr;
    int64_t pos = 0, n = 0;
};

}   // namespace strata::mixed_split
