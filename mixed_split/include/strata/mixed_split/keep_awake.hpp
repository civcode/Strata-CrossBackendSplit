// When a card that waits for its next window gets an empty kernel (STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS), and how long it waited.
// Times are the host's, in ms.  No GPU call here.
#pragma once

#include <cstdint>
#include <cstdio>
#include <string>

namespace strata::mixed_split {

class KeepAwake {
public:
    explicit KeepAwake(double every_ms) : every_(every_ms) {}
    /// The setting's value as an interval: 0 (off) for 0 and less, else at least 0.1 ms.
    static double interval(double ms) { return ms > 0.0 ? (ms < 0.1 ? 0.1 : ms) : 0.0; }

    /// Called while the card has no window: true, for one empty kernel, at most every `every_ms`.  Never when that is 0, and
    /// not once the wait is longer than a second.
    bool due(double now) {
        if (every_ <= 0.0 || now - last_ < every_ || now - waits_since_ > kLongestWaitMs) return false;
        last_ = now;
        ++sent_;
        return true;
    }
    void window_done(double now) {
        last_ = waits_since_ = now;   // it worked until now
        after_window_ = true;
    }
    void window_starts(double now) {
        if (!after_window_) return;   // the answer's first window
        const double rest = now - waits_since_;
        after_window_ = false;
        ++rests_;
        sum_ += rest;
        over2_ += rest >= 2.0;
        over5_ += rest >= 5.0;
    }

    int64_t rests() const { return rests_; }
    int64_t over2() const { return over2_; }
    int64_t over5() const { return over5_; }
    int64_t kernels() const { return sent_; }

    /// "rested 1200 times, 3.10 ms on average, 700 times for 2 ms and more, 300 for 5 and more; keep awake: ..."
    std::string report() const {
        char b[256];
        std::snprintf(b, sizeof b, "rested %lld times, %.2f ms on average, %lld times for 2 ms or more, %lld for 5 ms or more; ",
                      (long long) rests_, rests_ > 0 ? sum_ / (double) rests_ : 0.0, (long long) over2_, (long long) over5_);
        std::string s = b;
        if (every_ <= 0.0) return s + "keep awake: off";
        std::snprintf(b, sizeof b, "keep awake: every %.2f ms, %lld empty kernels", every_, (long long) sent_);
        return s + b;
    }

private:
    static constexpr double kLongestWaitMs = 1000.0;
    double every_ = 0.0, last_ = 0.0, waits_since_ = 0.0, sum_ = 0.0;
    bool after_window_ = false;
    int64_t sent_ = 0, rests_ = 0, over2_ = 0, over5_ = 0;
};

}  // namespace strata::mixed_split
