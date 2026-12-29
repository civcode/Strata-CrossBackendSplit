#pragma once

// A chain of stages, one process per card (.ai/design/mistral-split-specification.md).
//
// Stages 0 .. N-2 are workers, stage N-1 is the host.  Rows go from each stage to the next through shared memory (a
// "hop"); the host calls the workers in layer order over one front link each.  This header holds what both sides need
// and no GPU runtime does: layer ranges, the slot table, the mark that says which rows a slot holds, and the host's
// fan-out of a step to all workers.

#include "strata/mixed_split/front_link.hpp"
#include "strata/mixed_split/front_session.hpp"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace strata::mixed_split {

constexpr int kMaxStages = 8;

/// Entries [begin, end) of the model's layer list.
struct StageRange {
    int begin = 0, end = 0;
    int size() const { return end - begin; }
};

/// The ranges of all stages from the layer counts of the workers; the host takes the rest.
inline bool split_layers(int n_layers, const std::vector<int>& worker_layers, std::vector<StageRange>& out, std::string& err) {
    out.clear();
    if (worker_layers.empty() || (int) worker_layers.size() > kMaxStages - 1) { err = "a split needs 1 to 7 workers"; return false; }
    int at = 0;
    for (size_t s = 0; s < worker_layers.size(); ++s) {
        const int k = worker_layers[s];
        if (k < 1) { err = "stage " + std::to_string(s) + " needs at least one layer (--front-layers)"; return false; }
        if (k >= n_layers - at) {
            err = "the workers take " + std::to_string(at + k) + " or more of the model's " + std::to_string(n_layers) +
                  " layers: at least one must stay for the host";
            return false;
        }
        out.push_back({at, at + k});
        at += k;
    }
    out.push_back({at, n_layers});
    return true;
}

// ---- the slot table: hop h joins stage h to stage h + 1
constexpr int kSlotsPerHop = 4;
constexpr size_t window_slot(int hop) { return (size_t) (hop * kSlotsPerHop); }
constexpr size_t mark_slot(int hop) { return (size_t) (hop * kSlotsPerHop + 1); }
constexpr size_t prompt_slot(int hop) { return (size_t) (hop * kSlotsPerHop + 2); }
constexpr size_t prompt_slot_b(int hop) { return (size_t) (hop * kSlotsPerHop + 3); }   // chunks read ahead (prompt_ahead.hpp)

inline std::vector<size_t> chain_slots(int n_stages, int max_rows, int chunk_rows, size_t row_bytes) {
    std::vector<size_t> v;
    for (int h = 0; h + 1 < n_stages; ++h) {
        v.push_back((size_t) max_rows * row_bytes);
        v.push_back(SharedRegion::kPage);
        v.push_back((size_t) chunk_rows * row_bytes);
        v.push_back((size_t) chunk_rows * row_bytes);
    }
    return v;
}

/// Which rows a hop's slots hold.  The writer fills the slot, waits until its card has finished, then publishes; the
/// reader checks before it reads.  In version 1 the writer's reply on the link comes after that, so a mark that does
/// not match is an error and never a reason to wait.
struct HandoffMark {
    uint64_t count;   ///< steps published on this hop since the start
    int64_t pos0;
    int32_t rows;
    int32_t window;   ///< 1: the window slot, 0: the prompt slot
};
inline void publish_mark(HandoffMark* m, int64_t pos0, int rows, bool window) {
    m->pos0 = pos0;
    m->rows = rows;
    m->window = window ? 1 : 0;
    __atomic_store_n(&m->count, __atomic_load_n(&m->count, __ATOMIC_RELAXED) + 1, __ATOMIC_RELEASE);
}
class MarkReader {
public:
    /// The mark must be the next one after the last read, for exactly this step.
    bool take(const HandoffMark* m, int64_t pos0, int rows, bool window, std::string& err) {
        const uint64_t c = __atomic_load_n(&m->count, __ATOMIC_ACQUIRE);
        if (c != seen_ + 1 || m->pos0 != pos0 || m->rows != rows || m->window != (window ? 1 : 0)) {
            err = "the hand-off holds step " + std::to_string(c) + " (" + std::to_string(m->rows) + " rows at " + std::to_string(m->pos0) +
                  "), expected step " + std::to_string(seen_ + 1) + " (" + std::to_string(rows) + " rows at " + std::to_string(pos0) + ")";
            return false;
        }
        seen_ = c;
        return true;
    }
    /// After a session operation: whatever the writer published before it is void.
    void resync(const HandoffMark* m) { seen_ = __atomic_load_n(&m->count, __ATOMIC_ACQUIRE); }
private:
    uint64_t seen_ = 0;
};

/// The host's calls to all workers, in layer order.  Every call returns false with "stage S: why" at the first worker
/// that fails; the host then resets the session or, when `broken()`, ends.
class StageChain {
public:
    void add(int fd, int timeout_ms) { w_.push_back(std::make_unique<RemoteFrontStage>(fd, timeout_ms)); ms_.push_back(0); }
    size_t workers() const { return w_.size(); }
    RemoteFrontStage& worker(size_t s) { return *w_.at(s); }

    /// A step of T tokens at pos0.  `check`: a window that waits for its commit.  One token without `check` commits itself.
    /// Everything else is a prompt chunk.
    bool step(const int32_t* tok, int T, int64_t pos0, bool check, std::string& err) {
        const bool window = check || T == 1;
        return each([&](RemoteFrontStage& f, std::string& e) {
            return window ? f.run(T, tok, pos0, e) : f.prefill(tok, T, pos0, false, e);
        }, err);
    }
    bool commit(int n_keep, std::string& err) {
        return each([&](RemoteFrontStage& f, std::string& e) { return f.commit(n_keep, e); }, err);
    }
    bool session(SessionOp op, int64_t a, int64_t b, std::string& err) {
        return each([&](RemoteFrontStage& f, std::string& e) { return f.session(op, a, b, e); }, err);
    }
    /// Save a checkpoint on every worker; `keep`: the token counts of all checkpoints the host holds, this one among them.
    bool snapshot(int64_t key, int64_t n, const std::vector<int64_t>& keep, std::string& err) {
        return each([&](RemoteFrontStage& f, std::string& e) { return f.snapshot(key, n, keep.data(), keep.size(), e); }, err);
    }
    /// A whole prompt to every worker; the caller has cleared the rings before.
    bool ahead_begin(const std::vector<AheadChunk>& chunks, const int32_t* tok, int64_t pos0, std::string& err) {
        return each([&](RemoteFrontStage& f, std::string& e) { return f.ahead_begin(chunks, tok, pos0, e); }, err);
    }
    /// Wait for every worker, also after one of them has failed; `err` is the first reason.
    bool ahead_end(std::string& err) {
        bool ok = true;
        for (size_t s = 0; s < w_.size(); ++s) {
            std::string e;
            if (w_[s]->ahead_end(e)) continue;
            if (ok) err = "stage " + std::to_string(s) + ": " + e;
            ok = false;
        }
        return ok;
    }
    bool pipe_begin(int64_t pos0, std::string& err) { return each([&](RemoteFrontStage& f, std::string& e) { return f.pipe_begin(pos0, e); }, err); }
    /// Wait for every worker, also after one of them has failed; `err` is the first reason that is not a missing begin.
    bool pipe_end(std::string& err) {
        bool ok = true;
        for (size_t s = 0; s < w_.size(); ++s) {
            std::string e;
            if (w_[s]->pipe_end(e)) continue;
            if (ok) err = "stage " + std::to_string(s) + ": " + e;
            ok = false;
        }
        return ok;
    }
    /// Conversations in RAM.  `bytes`, `attention` and `recurrent` are the sums over all workers.
    bool chat_park(int64_t id, int64_t key, int64_t n, const std::vector<int64_t>& lens, int64_t& bytes, std::string& err) {
        bytes = 0;
        return each([&](RemoteFrontStage& f, std::string& e) { int64_t b = 0; const bool ok = f.chat_park(id, key, n, lens, b, e); bytes += b; return ok; }, err);
    }
    bool chat_resume(int64_t id, int64_t key, int64_t n, std::string& err) {
        return each([&](RemoteFrontStage& f, std::string& e) { return f.chat_resume(id, key, n, e); }, err);
    }
    bool chat_keep(const std::vector<int64_t>& ids, int64_t& attention, int64_t& recurrent, std::string& err) {
        attention = recurrent = 0;
        return each([&](RemoteFrontStage& f, std::string& e) {
            int64_t a = 0, r = 0;
            const bool ok = f.chat_keep(ids, a, r, e);
            attention += a;
            recurrent += r;
            return ok;
        }, err);
    }
    bool hung_up() const {
        for (const auto& f : w_) if (f->hung_up()) return true;
        return false;
    }
    bool broken() const {
        for (const auto& f : w_) if (f->broken()) return true;
        return false;
    }
    void shutdown() {
        for (auto& f : w_) { std::string ignored; if (!f->broken()) (void) f->shutdown(ignored); }
    }
    /// Milliseconds spent waiting for worker `s` since the last call of take_ms(s).
    double take_ms(size_t s) { const double v = ms_.at(s); ms_[s] = 0; return v; }

private:
    std::vector<std::unique_ptr<RemoteFrontStage>> w_;
    std::vector<double> ms_;
    template <class F>
    bool each(F f, std::string& err) {
        for (size_t s = 0; s < w_.size(); ++s) {
            const auto t0 = std::chrono::steady_clock::now();
            std::string e;
            const bool ok = f(*w_[s], e);
            ms_[s] += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
            if (!ok) { err = "stage " + std::to_string(s) + ": " + e; return false; }
        }
        return true;
    }
};

} // namespace strata::mixed_split
