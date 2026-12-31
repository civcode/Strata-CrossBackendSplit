#pragma once

// Check windows started ahead (milestone M7): the first cards already work on the next window while the last one checks
// this one.  The next window rests on a guess: every draft of this one is right, and so is its first token.
//
// While the host writes, it does not call the workers.  It puts commands into a ring in shared memory; every worker carries
// all of them out in order, on a thread of its own:
//
//   Run     a window
//   Ahead   a window while the one before is not decided yet: that one counts as wholly right, and what is needed to take
//           both back is kept
//   Commit  the last window keeps its first n rows
//   Undo    the last window was a wrong guess: it never ran, and the one before keeps its first n rows
//   End     no more windows
//
// At most two windows are undecided.  Window w lies in buffer w % 2 of a hop; its writer waits until the reader is done
// with the buffer.  A window whose guess is already known to be wrong is skipped by every stage that has not begun it.
// Nothing here touches CUDA or HIP.

#include "strata/mixed_split/prompt_ahead.hpp"

#include <sys/prctl.h>

namespace strata::mixed_split {

constexpr int kPipeRows = 8;
constexpr uint64_t kPipeRing = 16;   // the host never has more than a few commands under way
enum class PipeOp : int32_t { Run = 1, Commit = 2, Undo = 3, End = 4, Ahead = 5 };

struct PipeCmd {
    uint64_t seq;        ///< written last: the command's number, from 1
    uint64_t win;        ///< Run: the window's number, from 1
    int64_t pos0;
    int32_t op, n;       ///< n: Run the rows, Commit and Undo the rows to keep
    int32_t tok[kPipeRows];
};
static_assert(sizeof(PipeCmd) == 64);
/// One hop's two buffers.
struct PipeHop {
    struct Buffer { uint64_t win, taken; int64_t pos0; int32_t rows, pad; } b[2];
};
struct PipeControl {
    uint64_t undone;     ///< the last window known to be a wrong guess
    uint32_t stop, failed;
};
// in the mark pages, behind what prompt_ahead.hpp keeps there (the control and the commands in the first hop's)
constexpr size_t kPipeHopOffset = 1536, kPipeControlOffset = 2560, kPipeCmdOffset = 3072;
static_assert(kPipeCmdOffset + kPipeRing * sizeof(PipeCmd) <= 4096 && kPipeHopOffset + sizeof(PipeHop) <= kAheadControlOffset);
inline PipeHop* pipe_hop(void* mark_page) { return reinterpret_cast<PipeHop*>(static_cast<uint8_t*>(mark_page) + kPipeHopOffset); }
inline PipeControl* pipe_control(void* first) { return reinterpret_cast<PipeControl*>(static_cast<uint8_t*>(first) + kPipeControlOffset); }
inline PipeCmd* pipe_cmds(void* first) { return reinterpret_cast<PipeCmd*>(static_cast<uint8_t*>(first) + kPipeCmdOffset); }

template <class T> inline T pipe_load(const T* p) { return __atomic_load_n(p, __ATOMIC_ACQUIRE); }
template <class T> inline void pipe_store(T* p, T v) { __atomic_store_n(p, v, __ATOMIC_RELEASE); }
inline void pipe_fail(PipeControl* c) { pipe_store(&c->failed, 1u); pipe_store(&c->stop, 1u); }

inline bool pipe_ready(const PipeHop* h, uint64_t w) { return pipe_load(&h->b[w % 2].win) == w; }
inline bool pipe_free(const PipeHop* h, uint64_t w) { return pipe_load(&h->b[w % 2].taken) >= pipe_load(&h->b[w % 2].win); }
inline void pipe_publish(PipeHop* h, uint64_t w, int64_t pos0, int32_t rows) {
    PipeHop::Buffer& b = h->b[w % 2];
    b.pos0 = pos0;
    b.rows = rows;
    pipe_store(&b.win, w);
}
inline void pipe_taken(PipeHop* h, uint64_t w) { pipe_store(&h->b[w % 2].taken, w); }

/// Windows take a few milliseconds, so the waits look every 10 microseconds (the kernel's usual slack would make it 60).
inline void pipe_quick_timer() { (void) ::prctl(PR_SET_TIMERSLACK, 1000UL, 0UL, 0UL, 0UL); }
template <class Ready, class GiveUp>
bool pipe_wait(Ready ready, GiveUp give_up) {
    while (!ready()) {
        if (give_up()) return false;
        const struct timespec ts {0, 10000};
        (void) ::nanosleep(&ts, nullptr);
    }
    return true;
}

/// The host's side of the ring.
class PipeSender {
public:
    /// Before the workers are told to begin: nothing of an earlier request is left.
    void begin(PipeCmd* cmds, PipeControl* control, const std::vector<PipeHop*>& hops) {
        cmds_ = cmds;
        control_ = control;
        for (uint64_t i = 0; i < kPipeRing; ++i) cmds_[i] = PipeCmd{};
        *control_ = PipeControl{};
        for (PipeHop* h : hops) *h = PipeHop{};
        seq_ = win_ = 0;
    }
    uint64_t run(const int32_t* tok, int rows, int64_t pos0, bool ahead) { ++win_; send(ahead ? PipeOp::Ahead : PipeOp::Run, rows, pos0, tok); return win_; }
    void commit(int n) { send(PipeOp::Commit, n, 0, nullptr); }
    /// The last window is `win()`; the one before keeps n rows.
    void undo(int n) { pipe_store(&control_->undone, win_); send(PipeOp::Undo, n, 0, nullptr); }
    void end() { send(PipeOp::End, 0, 0, nullptr); }
    uint64_t win() const { return win_; }

private:
    void send(PipeOp op, int n, int64_t pos0, const int32_t* tok) {
        PipeCmd& c = cmds_[(seq_ + 1) % kPipeRing];
        c.win = win_;
        c.pos0 = pos0;
        c.op = (int32_t) op;
        c.n = n;
        for (int i = 0; tok != nullptr && i < n; ++i) c.tok[i] = tok[i];
        pipe_store(&c.seq, ++seq_);
    }
    PipeCmd* cmds_ = nullptr;
    PipeControl* control_ = nullptr;
    uint64_t seq_ = 0, win_ = 0;
};

/// What a worker does for the commands.
struct PipeStage {
    virtual ~PipeStage() = default;
    /// Read the rows from buffer w % 2 of the hop before, run the layers, write to buffer w % 2 of the hop behind, and wait
    /// until all of that is done.  `ahead`: first copy the state for `undo`, then keep the window before whole if it is open.
    virtual bool pipe_run(uint64_t w, const int32_t* tok, int rows, int64_t pos0, bool ahead, std::string& err) = 0;
    /// Again and again while there is nothing to do (every 10 microseconds), on the thread that runs the windows.
    virtual void pipe_idle() {}
    /// The open window keeps n rows.  (A window of one row is never open.)
    virtual bool pipe_commit(int n, std::string& err) = 0;
    /// The last window did not happen; the one before keeps n rows.
    virtual bool pipe_undo(int n, std::string& err) = 0;
};

/// A worker's thread.
class PipeRunner {
public:
    ~PipeRunner() { cancel(); }
    void start(PipeStage& stage, PipeCmd* cmds, PipeControl* control, PipeHop* in, PipeHop* out) {
        cancel();
        quit_.store(false);
        why_.clear();
        skipped = 0;
        active_ = true;
        thread_ = std::thread([this, &stage, cmds, control, in, out] { work(stage, cmds, control, in, out); });
    }
    bool active() const { return active_; }
    /// After the host's End (or a stop): wait for the thread.  False: a command failed.
    bool end(std::string& err) {
        if (!active_) { err = "no windows are run ahead"; return false; }
        thread_.join();
        active_ = false;
        err = why_;
        return why_.empty();
    }
    void cancel() {
        quit_.store(true);
        std::string ignored;
        if (active_) (void) end(ignored);
    }
    long skipped = 0;    ///< wrong guesses this stage never began (after `end`)

private:
    void work(PipeStage& stage, PipeCmd* cmds, PipeControl* control, PipeHop* in, PipeHop* out) {
        pipe_quick_timer();
        auto give_up = [&] { stage.pipe_idle(); return quit_.load() || pipe_load(&control->stop) != 0; };
        bool skipped_last = false;
        for (uint64_t k = 1;; ++k) {
            const PipeCmd& slot = cmds[k % kPipeRing];
            if (!pipe_wait([&] { return pipe_load(&slot.seq) == k; }, give_up)) return;
            const PipeCmd c = slot;
            bool ok = true;
            std::string err;
            switch ((PipeOp) c.op) {
                case PipeOp::Run:
                case PipeOp::Ahead: {
                    auto wrong = [&] { return pipe_load(&control->undone) == c.win; };
                    if (!pipe_wait([&] { return wrong() || ((in == nullptr || pipe_ready(in, c.win)) && pipe_free(out, c.win)); }, give_up)) return;
                    skipped_last = wrong();
                    if (skipped_last) {
                        ++skipped;
                        if (in != nullptr) pipe_taken(in, c.win);
                        break;
                    }
                    if (c.n < 1 || c.n > kPipeRows) { ok = false; err = "a window of " + std::to_string(c.n) + " rows"; break; }
                    if (in != nullptr && (in->b[c.win % 2].pos0 != c.pos0 || in->b[c.win % 2].rows != c.n)) { ok = false; err = "window " + std::to_string(c.win) + " is not the one expected"; break; }
                    ok = stage.pipe_run(c.win, c.tok, c.n, c.pos0, (PipeOp) c.op == PipeOp::Ahead, err);
                    if (!ok) break;
                    if (in != nullptr) pipe_taken(in, c.win);
                    pipe_publish(out, c.win, c.pos0, c.n);
                    break;
                }
                case PipeOp::Commit: ok = stage.pipe_commit(c.n, err); break;
                case PipeOp::Undo:
                    // a window that was skipped has not touched the one before: that one is still open
                    ok = skipped_last ? stage.pipe_commit(c.n, err) : stage.pipe_undo(c.n, err);
                    skipped_last = false;
                    break;
                case PipeOp::End: return;
                default: ok = false; err = "an unknown command"; break;
            }
            if (!ok) {
                why_ = err.empty() ? "a window failed" : err;
                pipe_fail(control);
                return;
            }
        }
    }
    std::thread thread_;
    std::string why_;    // the thread's until it has ended
    std::atomic<bool> quit_{false};
    bool active_ = false;
};

} // namespace strata::mixed_split
