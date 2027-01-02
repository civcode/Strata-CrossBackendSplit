#pragma once
// ncx_value_check.hpp - mixed split only. Diagnosis, off by default: NCX_CHECK_VALUES=1 (it makes changes of the conversation slower).
//   copies: every saved state (checkpoints, conversations, the drafter's cells) is read back from the card after each copy, in either
//           direction, and compared with RAM byte by byte; a conversation must not change in RAM while it waits
//   rows:   what each stage hands on, and the last stage's final rows, must be finite. ncx itself does not notice: the best token of a
//           row that is not finite is token 0, and sampling draws from arbitrary ones
// It only reports ("[ncx] check: ..."), it repairs nothing.
// NCX_TEST_DAMAGE=WHO:WHAT (tests): damages one value once. WHO: a stage's number or `drafter`; WHAT: card, ram, wait or rows.
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>

#include "strata/mixed_split/setting.hpp"

namespace ncx {

/// Values of a bf16 or f32 row that are infinite or not a number, by their bits (the build may assume finite arithmetic).
inline size_t not_finite(const void* p, size_t n, bool f32) {
    size_t bad = 0;
    if (f32) { const uint32_t* v = (const uint32_t*)p; for (size_t i = 0; i < n; ++i) bad += (v[i] & 0x7F800000u) == 0x7F800000u; }
    else { const uint16_t* v = (const uint16_t*)p; for (size_t i = 0; i < n; ++i) bad += (v[i] & 0x7F80u) == 0x7F80u; }
    return bad;
}

struct ValueCheck {
    const bool on = strata::mixed_split::setting_on("NCX_CHECK_VALUES");
    std::string who = "0";  // the stage's number, or `drafter`; set before the first copy
    std::atomic<uint64_t> copies{0}, bytes{0}, differ{0}, changed{0}, rows{0}, bad_rows{0};
    std::atomic<int> lines{0};
    std::atomic<bool> damaged{false};

    static ValueCheck& get() { static ValueCheck& c = *new ValueCheck(); return c; }  // never destroyed: processes end with _exit
    static bool& inside() { static thread_local bool b = false; return b; }

    bool damage(const char* what) {
        static const char* const t = strata::mixed_split::setting("NCX_TEST_DAMAGE");
        return t && !damaged && who + ":" + what == t && !damaged.exchange(true);
    }
    /// One finding. At most 60 lines per process; the totals count on.
    void say(const std::string& s) { if (lines++ < 60) std::fprintf(stderr, "[ncx] check: %s: %s\n", name().c_str(), s.c_str()); }
    std::string name() const { return who == "drafter" ? who : "stage " + who; }
    void totals(const char* when, long long tokens) {
        std::fprintf(stderr, "[ncx] check: %s: %s %lld tokens; so far %llu copies, %.1f MiB, %llu bytes differ; %llu changed in RAM; %llu rows, %llu not finite\n", name().c_str(), when,
                     tokens, (unsigned long long)copies, bytes / 1048576.0, (unsigned long long)differ, (unsigned long long)changed, (unsigned long long)rows, (unsigned long long)bad_rows);
    }
    /// T rows of n values each, already in RAM.
    void look(void* at, size_t n, bool f32, int T, long long pos) {
        if (T > 0 && damage("rows")) std::memset(at, 0xFF, 4);
        const size_t row = n * (f32 ? 4 : 2);
        int bad = 0, first = 0;
        size_t values = 0;
        for (int t = 0; t < T; ++t) {
            const size_t b = not_finite((const uint8_t*)at + (size_t)t * row, n, f32);
            if (b && !bad++) first = t;
            values += b;
        }
        rows += (uint64_t)T;
        if (!bad) return;
        bad_rows += (uint64_t)bad;
        say("NOT FINITE: " + std::to_string(values) + " values in " + std::to_string(bad) + " of " + std::to_string(T) + " rows, tokens " + std::to_string(pos) + " +" + std::to_string(T) +
            ", the first at " + std::to_string(pos + first));
    }
};

/// A conversation's bytes as one number, 8 at a time.
struct StateSum {
    uint64_t h = 1469598103934665603ull;
    void add(const void* p, size_t n) {
        const uint8_t* b = (const uint8_t*)p;
        for (; n >= 8; n -= 8, b += 8) { uint64_t v; std::memcpy(&v, b, 8); h = (h ^ v) * 0x9E3779B97F4A7C15ull; h ^= h >> 29; }
        uint64_t v = 0;
        if (n) { std::memcpy(&v, b, n); h = (h ^ v) * 0x9E3779B97F4A7C15ull; h ^= h >> 29; }
    }
};

}  // namespace ncx
