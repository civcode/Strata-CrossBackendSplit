#pragma once

// Prompt chunks read ahead (milestone M5): every stage of the chain works on a chunk of its own.
//
// The host sends all chunks of a prompt to every worker at once (FrontStage::ahead_begin).  Each worker reads them in
// order on a thread of its own, without another message: what it may do next is written in shared memory.  A hop has two
// prompt buffers; chunk i lies in buffer i % 2.  The writer waits until the reader has taken chunk i - 2, the reader
// until chunk i is written.  `ahead_end` returns when a worker has finished its last chunk, or stopped.
//
// Both waits come before a stage starts a chunk, never inside it: a stop finds every stage between two chunks.
// Nothing here touches CUDA or HIP.

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <ctime>
#include <functional>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace strata::mixed_split {

constexpr int kAheadBuffers = 2;
constexpr size_t kAheadMaxChunks = 1u << 20;

/// One chunk of the plan: its tokens, and whether every stage keeps a checkpoint of the state after it.
struct AheadChunk {
    int32_t rows = 0;
    int32_t save = 0;
};

/// One hop's flow.  It lies in the hop's mark page, behind the HandoffMark.
struct AheadRing {
    uint64_t written;   ///< chunks of this plan the writer has finished
    uint64_t taken;     ///< chunks the reader has copied out
    int64_t pos0[kAheadBuffers];
    int32_t rows[kAheadBuffers];
};
/// For all stages, in the first hop's mark page.
struct AheadControl {
    uint32_t stop;      ///< no stage starts another chunk
    uint32_t failed;    ///< a worker had to stop: its reason comes with `ahead_end`
};
constexpr size_t kAheadRingOffset = 1024, kAheadControlOffset = 2048;   // in the 4096 bytes of a mark page
inline AheadRing* ahead_ring(void* mark_page) { return reinterpret_cast<AheadRing*>(static_cast<uint8_t*>(mark_page) + kAheadRingOffset); }
inline AheadControl* ahead_control(void* first_mark_page) { return reinterpret_cast<AheadControl*>(static_cast<uint8_t*>(first_mark_page) + kAheadControlOffset); }

inline bool ahead_stopped(const AheadControl* c) { return __atomic_load_n(&c->stop, __ATOMIC_ACQUIRE) != 0; }
inline void ahead_stop(AheadControl* c) { __atomic_store_n(&c->stop, 1u, __ATOMIC_RELEASE); }
inline void ahead_fail(AheadControl* c) { __atomic_store_n(&c->failed, 1u, __ATOMIC_RELEASE); ahead_stop(c); }

/// The writer: is the buffer of chunk i free?  /  chunk i is in it.
inline bool ahead_free(const AheadRing* r, uint64_t i) { return i < (uint64_t) kAheadBuffers + __atomic_load_n(&r->taken, __ATOMIC_ACQUIRE); }
inline void ahead_publish(AheadRing* r, uint64_t i, int64_t pos0, int32_t rows) {
    r->pos0[i % kAheadBuffers] = pos0;
    r->rows[i % kAheadBuffers] = rows;
    __atomic_store_n(&r->written, i + 1, __ATOMIC_RELEASE);
}
/// The reader: is chunk i there?  /  is it the one expected?  /  its buffer may be written again.
inline bool ahead_ready(const AheadRing* r, uint64_t i) { return __atomic_load_n(&r->written, __ATOMIC_ACQUIRE) > i; }
inline bool ahead_is(const AheadRing* r, uint64_t i, int64_t pos0, int32_t rows) {
    return r->pos0[i % kAheadBuffers] == pos0 && r->rows[i % kAheadBuffers] == rows;
}
inline void ahead_taken(AheadRing* r, uint64_t i) { __atomic_store_n(&r->taken, i + 1, __ATOMIC_RELEASE); }

/// Wait until `ready()`; false when `give_up()` says so first.  A chunk takes 100 ms and more, so a look every 50
/// microseconds costs nothing on either side.
template <class Ready, class GiveUp>
bool ahead_wait(Ready ready, GiveUp give_up) {
    while (!ready()) {
        if (give_up()) return false;
        const struct timespec ts {0, 50000};
        (void) ::nanosleep(&ts, nullptr);
    }
    return true;
}

/// A worker's side: reads the plan's chunks on a thread of its own, so that the link stays free meanwhile.
class AheadRunner {
public:
    /// Chunk `i`: read its rows from buffer i % 2 of the hop before (then ahead_taken), run the layers, write its rows to
    /// the hop behind (then ahead_publish).  Both buffers are ready when it is called.
    using Step = std::function<bool(uint64_t i, const int32_t* tokens, const AheadChunk& c, int64_t pos0, std::string& err)>;

    ~AheadRunner() { cancel(); }

    /// `in`: null for the first stage.
    void start(std::vector<AheadChunk> chunks, std::vector<int32_t> tokens, int64_t pos0, AheadRing* in, AheadRing* out, AheadControl* control, Step step) {
        cancel();
        chunks_ = std::move(chunks);
        tokens_ = std::move(tokens);
        at_ = pos0;
        ended_ = false;
        why_.clear();
        quit_.store(false);
        active_ = true;
        thread_ = std::thread([this, in, out, control, step = std::move(step)] { work(in, out, control, step); });
    }
    /// From `start` until `end` or `cancel`.  For the thread that serves the link, like all calls but `step`.
    bool active() const { return active_; }
    /// Wait until the state has reached `n` tokens, or the thread has ended.
    void reach(int64_t n) {
        std::unique_lock<std::mutex> lk(mu_);
        cv_.wait(lk, [&] { return at_ >= n || ended_; });
    }
    /// Wait for the last chunk.  False: a chunk failed.
    bool end(std::string& err) {
        if (!active_) { err = "no prompt is read ahead"; return false; }
        thread_.join();
        active_ = false;
        err = why_;
        return why_.empty();
    }
    /// The host has gone or gives up: the chunk that has begun is finished, no other one starts.
    void cancel() {
        quit_.store(true);
        std::string ignored;
        if (active_) (void) end(ignored);
    }

private:
    void work(AheadRing* in, AheadRing* out, AheadControl* control, const Step& step) {
        const int32_t* tok = tokens_.data();
        int64_t pos = at_;
        std::string why;
        for (uint64_t i = 0; i < chunks_.size(); ++i) {
            auto give_up = [&] { return quit_.load() || ahead_stopped(control); };
            if (give_up() || !ahead_wait([&] { return (in == nullptr || ahead_ready(in, i)) && ahead_free(out, i); }, give_up)) break;
            if (in != nullptr && !ahead_is(in, i, pos, chunks_[i].rows)) why = "prompt chunk " + std::to_string(i) + " is not the one expected";
            else if (!step(i, tok, chunks_[i], pos, why) && why.empty()) why = "a prompt chunk failed";
            if (!why.empty()) { ahead_fail(control); break; }
            tok += chunks_[i].rows;
            pos += chunks_[i].rows;
            { std::lock_guard<std::mutex> lk(mu_); at_ = pos; }
            cv_.notify_all();
        }
        { std::lock_guard<std::mutex> lk(mu_); why_ = why; ended_ = true; }
        cv_.notify_all();
    }
    std::vector<AheadChunk> chunks_;
    std::vector<int32_t> tokens_;
    std::thread thread_;
    std::mutex mu_;
    std::condition_variable cv_;
    int64_t at_ = 0;       // under mu_
    bool ended_ = true;    // under mu_
    std::string why_;      // under mu_ until the thread has ended
    std::atomic<bool> quit_{false};
    bool active_ = false;
};

} // namespace strata::mixed_split
