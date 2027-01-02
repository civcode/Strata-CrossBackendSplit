// The carried pinned copy of saved state (engine/src/nemochonk/ncx/ncx_state_copy.hpp), driven by a fake runtime: no GPU needed.
// The fake only writes a destination when finish() is called, so reading or reusing the buffer too early shows as wrong bytes.
#define NCX_STATE_COPY_TEST 1
#ifndef STRATA_MIXED_SPLIT
#define STRATA_MIXED_SPLIT 1
#endif
#include "ncx_state_copy.hpp"
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <vector>

static int g_checks = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", what); std::exit(1); }
}

struct World {
    int allocs = 0, releases = 0, submits = 0, finishes = 0, fail_submit = 0, fail_finish = 0;
    bool fail_alloc = false, in_flight = false;
    void* dst = nullptr;
    const void* src = nullptr;
    size_t n = 0, largest = 0;
    void* buffer = nullptr;
};
static World* W = nullptr;

struct FakeOps {
    using Err = int;
    static constexpr Err ok = 0;
    Err allocate(void** p, size_t n) {
        ++W->allocs;
        if (W->fail_alloc) return 1;
        W->buffer = *p = std::malloc(n);
        return 0;
    }
    void release(void* p) { check(!W->in_flight, "the buffer is never freed while a copy runs"); ++W->releases; std::free(p); }
    Err submit(void* d, const void* s, size_t n) {
        check(!W->in_flight, "the buffer is never reused while a copy runs");
        W->in_flight = true; W->dst = d; W->src = s; W->n = n; W->largest = std::max(W->largest, n);
        return ++W->submits == W->fail_submit ? 2 : 0;
    }
    Err to_host(void* d, const void* s, size_t n) { return submit(d, s, n); }
    Err to_card(void* d, const void* s, size_t n) { return submit(d, s, n); }
    Err finish() {
        if (++W->finishes == W->fail_finish) return 3;
        if (W->in_flight) std::memcpy(W->dst, W->src, W->n);
        W->in_flight = false;
        return 0;
    }
};
using Copy = ncx::PinnedCopy<FakeOps>;

static std::vector<uint8_t> pattern(size_t n) {
    std::vector<uint8_t> v(n);
    for (size_t i = 0; i < n; ++i) v[i] = (uint8_t)((i * 37 + (i >> 8)) % 251);
    return v;
}

int main() {
    const size_t n = 2 * Copy::kPiece + 4099;
    const auto src = pattern(n);
    FakeOps ops;
    for (int up = 0; up < 2; ++up) {
        World w; W = &w;
        std::vector<uint8_t> out(n + 2, 0xa5);
        auto go = [&](Copy& c) { return up ? c.to_card(ops, out.data() + 1, src.data(), n) : c.to_host(ops, out.data() + 1, src.data(), n); };
        {
            Copy c;
            check(go(c) == 0, "a copy in three pieces succeeds");
            check(std::equal(src.begin(), src.end(), out.begin() + 1), "every byte arrives");
            check(out.front() == 0xa5 && out.back() == 0xa5, "nothing outside the destination is written");
            check(w.allocs == 1 && w.submits == 3 && w.finishes == 3 && w.largest == Copy::kPiece, "one bounded buffer, one wait per piece");
            check(go(c) == 0 && w.allocs == 1, "the buffer is kept for the next copy");
            check(c.to_host(ops, nullptr, nullptr, 0) == 0 && w.submits == 6, "an empty copy does nothing");
        }
        check(w.releases == 1, "the buffer is freed once");

        w = World(); w.fail_alloc = true;
        { Copy c; check(go(c) == 1 && w.submits == 0, "no pinned buffer: an error, never the pageable path"); }

        w = World(); w.fail_submit = 2;
        { Copy c; check(go(c) == 2 && !w.in_flight, "a refused copy is reported after the stream has drained"); }

        w = World(); w.fail_finish = 1;
        { Copy c; check(go(c) == 3, "a failed wait is reported"); }
        check(w.releases == 0, "after a failed wait the buffer is left alone");
        std::free(w.buffer);  // (only the test does this)
        w.in_flight = false;
    }
    {   // NCX_CHECK_VALUES: the card is read back and compared
        World w; W = &w;
        Copy c;
        auto card = src;
        size_t differ = 0, first = 0;
        check(c.compare(ops, card.data(), src.data(), n, differ, first) == 0 && differ == 0 && w.submits == 3, "equal bytes: nothing differs");
        for (size_t at : {n - 1, Copy::kPiece, (size_t)77}) {
            card[at] ^= 1;
            check(c.compare(ops, card.data(), src.data(), n, differ = 0, first) == 0 && first == at, "the first damaged byte is named, in any piece");
        }
        check(differ == 3, "every damaged byte is counted");
        w.fail_finish = w.finishes + 1;
        check(c.compare(ops, card.data(), src.data(), n, differ, first) == 3, "a failed read is an error, not a difference");
        std::free(w.buffer);
        w.in_flight = false;
    }
    std::printf("state copy: %d checks passed\n", g_checks);
    return 0;
}
