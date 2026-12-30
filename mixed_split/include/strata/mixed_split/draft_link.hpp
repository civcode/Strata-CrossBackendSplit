#pragma once

// The MTP drafter in a process of its own, on any card (milestone M8).
//
// The host decides everything: what is drafted, how deep, where in the text.  The drafter's process holds the draft block,
// its cells and the draft head, and carries out commands in order.  They come through a ring in shared memory, because a
// draft step takes less than a millisecond.  The rows it needs from the last stage lie in the same memory.
//
//   Begin   a request's prompt: the draft head learns its rare tokens
//   Note    tokens that were written
//   Cells   the cells of n tokens, from the trunk's hidden rows
//   Step    one draft; the reply is a token and how sure it is
//   Save, Load   all cells, for a conversation that is kept in RAM
//
// Every command names the position it works at, so the drafter has no state of its own that could fall out of step.
// Without work the process sleeps on its socket; the host sends a byte to wake it, and closes the socket to end it.
// A drafter that is lost costs speed and never a token: the host goes on without drafts.
// Nothing here touches CUDA or HIP.

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <poll.h>
#include <string>
#include <sys/socket.h>
#include <time.h>
#include <vector>

#include "strata/mixed_split/shared_region.hpp"

namespace strata::mixed_split {

constexpr int kDrafterRows = 8;         // the rows of a check window: they travel beside their command
constexpr uint64_t kDraftRing = 16;
enum class DraftOp : int32_t { Begin = 1, Note = 2, Cells = 3, Step = 4, Save = 5, Load = 6 };

struct DraftCmd {
    uint64_t seq;                     ///< written last: the command's number, from 1
    int64_t pos;                      ///< the host's position in the text
    int64_t mpos, mpos_lo, written;   ///< the drafter's cells: the next one, the oldest that counts, the end of what was written
    int64_t cell;                     ///< Step: where
    int64_t n;                        ///< tokens, rows or bytes
    int32_t op;
    int32_t kind;                     ///< Step: as Engine::mtp_draft_step
    int32_t flag;                     ///< Cells: keep the last row for the next step; Step: a hidden row comes along
    int32_t large;                    ///< the large buffer with the tokens and rows; -1: tok and the command's own rows
    int32_t tok[kDrafterRows];
    int32_t r_tok;                    ///< the reply
    float r_prob;
};
struct DraftControl {
    uint64_t done;                    ///< the last command carried out
    uint32_t asleep;
    int32_t window;                   ///< cells the drafter keeps
    uint64_t state_bytes;             ///< of Save and Load; 0: it cannot
};
constexpr size_t kDraftCmdOffset = 256;
static_assert(kDraftCmdOffset + kDraftRing * sizeof(DraftCmd) <= SharedRegion::kPage);

/// The drafter's shared memory: control and ring, the commands' own rows, two large buffers (tokens, then rows).
struct DraftLayout {
    size_t row_bytes = 0;
    int64_t rows = 0;                 ///< a large buffer's
    size_t token_bytes() const { return ((size_t) rows * 4 + 4095) / 4096 * 4096; }
    std::vector<size_t> slots(size_t at_least) const {
        const size_t large = std::max(token_bytes() + (size_t) rows * row_bytes, at_least);
        return {SharedRegion::kPage, kDraftRing * (size_t) kDrafterRows * row_bytes, large, large};
    }
};
struct DraftMemory {
    DraftControl* control = nullptr;
    DraftCmd* cmds = nullptr;
    uint8_t *small = nullptr, *large[2] = {nullptr, nullptr};
    size_t large_bytes = 0;
    DraftLayout lay;
    DraftMemory() = default;
    DraftMemory(SharedRegion& r, const DraftLayout& l) : lay(l) {
        control = static_cast<DraftControl*>(r.slot(0));
        cmds = reinterpret_cast<DraftCmd*>(static_cast<uint8_t*>(r.slot(0)) + kDraftCmdOffset);
        small = static_cast<uint8_t*>(r.slot(1));
        for (int i = 0; i < 2; ++i) large[i] = static_cast<uint8_t*>(r.slot(2 + (size_t) i));
        large_bytes = r.slot_bytes(2);
    }
    const int32_t* tokens(const DraftCmd& c) const { return c.large < 0 ? c.tok : reinterpret_cast<const int32_t*>(large[c.large]); }
    /// The rows of command number `seq`.
    uint8_t* rows(uint64_t seq, int32_t in) const {
        return in < 0 ? small + (seq % kDraftRing) * (size_t) kDrafterRows * lay.row_bytes : large[in] + lay.token_bytes();
    }
};

inline double draft_ms() { return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
/// Look all the time for `spin_ms`, then every 10 microseconds.  `give_up` is asked every few looks.
template <class Ready, class GiveUp>
bool draft_wait(Ready ready, GiveUp give_up, double spin_ms) {
    const double t0 = draft_ms();
    for (unsigned i = 0; !ready(); ++i) {
        if (i % 64 == 63 && give_up()) return false;
        if (i % 16 != 15 || draft_ms() - t0 < spin_ms) {
#if defined(__x86_64__)
            __builtin_ia32_pause();
#endif
            continue;
        }
        const struct timespec ts {0, 10000};
        (void) ::nanosleep(&ts, nullptr);
        if (give_up()) return false;
    }
    return true;
}

/// The host's side.
class DraftSender {
public:
    void begin(const DraftMemory& m, int socket, double limit_ms) {
        m_ = m;
        fd_ = socket;
        limit_ms_ = limit_ms;
        seq_ = used_[0] = used_[1] = 0;
        why_.clear();
    }
    bool alive() const { return m_.control != nullptr && why_.empty(); }
    const std::string& why() const { return why_; }
    const DraftMemory& memory() const { return m_; }

    /// The next command, empty.  Null: the drafter is lost.
    DraftCmd* next(DraftOp op) {
        if (!alive() || !reached(seq_ + 1 > kDraftRing ? seq_ + 1 - kDraftRing : 0)) return nullptr;
        DraftCmd& c = m_.cmds[(seq_ + 1) % kDraftRing];
        std::memset(reinterpret_cast<uint8_t*>(&c) + sizeof c.seq, 0, sizeof c - sizeof c.seq);  // (the drafter may look at seq)
        c.op = (int32_t) op;
        c.large = -1;
        return &c;
    }
    /// The command's rows, before it is sent.
    uint8_t* rows(const DraftCmd& c) const { return m_.rows(seq_ + 1, c.large); }
    /// Give the command a large buffer: the one used longer ago, once the drafter has read it.
    bool take_large(DraftCmd& c) {
        const int i = used_[0] <= used_[1] ? 0 : 1;
        if (!reached(used_[i])) return false;
        c.large = i;
        used_[i] = seq_ + 1;
        return true;
    }
    void send() {
        const uint64_t k = ++seq_;
        __atomic_store_n(&m_.cmds[k % kDraftRing].seq, k, __ATOMIC_SEQ_CST);
        if (__atomic_load_n(&m_.control->asleep, __ATOMIC_SEQ_CST) != 0 && __atomic_exchange_n(&m_.control->asleep, 0u, __ATOMIC_SEQ_CST) != 0) {
            const char b = 1;
            if (::send(fd_, &b, 1, MSG_NOSIGNAL) != 1) why_ = "it has ended";
        }
    }
    /// Wait for everything sent so far; then the last command, with its reply.  Null: the drafter is lost.
    const DraftCmd* finish() { return reached(seq_) ? &m_.cmds[seq_ % kDraftRing] : nullptr; }

private:
    bool reached(uint64_t k) {
        if (!why_.empty()) return false;
        const double t0 = draft_ms();
        double look = t0 + 5;
        return draft_wait([&] { return __atomic_load_n(&m_.control->done, __ATOMIC_ACQUIRE) >= k; }, [&] {
            const double t = draft_ms();
            if (t < look) return false;
            look = t + 5;
            pollfd p{fd_, POLLRDHUP, 0};
            if (::poll(&p, 1, 0) > 0 && (p.revents & (POLLRDHUP | POLLHUP | POLLERR | POLLNVAL)) != 0) why_ = "it has ended";
            else if (t - t0 > limit_ms_) why_ = "no reply in time";
            return !why_.empty();
        }, 2.0);
    }
    DraftMemory m_;
    int fd_ = -1;
    double limit_ms_ = 0;
    uint64_t seq_ = 0, used_[2] = {0, 0};
    std::string why_;
};

/// The drafter's side: `run(command)` for each one, until the host closes the socket.
template <class Run>
void draft_serve(const DraftMemory& m, int socket, Run run) {
    for (uint64_t k = 1;; ++k) {
        DraftCmd& c = m.cmds[k % kDraftRing];
        const auto there = [&] { return __atomic_load_n(&c.seq, __ATOMIC_SEQ_CST) == k; };
        for (;;) {
            const double t0 = draft_ms();
            if (draft_wait(there, [&] { return draft_ms() - t0 > 20; }, 0.05)) break;
            __atomic_store_n(&m.control->asleep, 1u, __ATOMIC_SEQ_CST);
            if (there()) { __atomic_store_n(&m.control->asleep, 0u, __ATOMIC_SEQ_CST); break; }
            char b[64];
            const ssize_t n = ::recv(socket, b, sizeof b, 0);
            if (n == 0 || (n < 0 && errno != EINTR)) return;
        }
        run(c);
        __atomic_store_n(&m.control->done, k, __ATOMIC_RELEASE);
    }
}

} // namespace strata::mixed_split
