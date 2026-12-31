#include "strata/mixed_split/front_link.hpp"

#include <cstdio>
#include <sys/stat.h>

#include <algorithm>
#include <cerrno>
#include <cstddef>
#include <chrono>
#include <cstring>
#include <poll.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <unistd.h>
#include <utility>

#if !defined(__BYTE_ORDER__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "the front link's wire format is little-endian; both processes run on the same little-endian host"
#endif

namespace strata::mixed_split {
namespace {

constexpr size_t kHeader = 48;
constexpr uint32_t kImagesMagic = 0x31494653;   // "SFI1"
constexpr size_t kImagesHeader = 4 + 4 + 8 + 8 + 8 + 8;

using Clock = std::chrono::steady_clock;

struct Deadline {
    bool bounded;
    Clock::time_point at;
    explicit Deadline(int timeout_ms)
        : bounded(timeout_ms >= 0), at(Clock::now() + std::chrono::milliseconds(timeout_ms < 0 ? 0 : timeout_ms)) {}
    /// poll()'s timeout argument: what is left, -1 without a limit
    int left() const {
        if (!bounded) return -1;
        const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(at - Clock::now()).count();
        return ms <= 0 ? 0 : (int) ms;
    }
};

thread_local WhileWaiting* t_waiting = nullptr;

bool wait_io(int fd, short events, const Deadline& d, std::string& err) {
    if (t_waiting != nullptr && events == POLLIN)
        for (int us; d.left() != 0 && (us = t_waiting->due_us()) > 0;) {
            struct pollfd p {fd, events, 0};
            const struct timespec ts {us / 1000000, (us % 1000000) * 1000L};
            const int rc = ::ppoll(&p, 1, &ts, nullptr);
            if (rc > 0) return true;
            if (rc < 0 && errno != EINTR) break;   // (the wait below reports it)
            if (rc == 0) t_waiting->work();
        }
    for (;;) {
        struct pollfd p {};
        p.fd = fd;
        p.events = events;
        const int rc = ::poll(&p, 1, d.left());
        if (rc > 0) return true;   // readable/writable, or hung up: the read or write that follows reports it
        if (rc == 0) { err = "front link: timed out"; return false; }
        if (errno != EINTR) { err = std::string("front link: poll: ") + std::strerror(errno); return false; }
    }
}

template <typename T> void put(uint8_t*& p, T v) { std::memcpy(p, &v, sizeof v); p += sizeof v; }
template <typename T> T get(const uint8_t*& p) { T v; std::memcpy(&v, p, sizeof v); p += sizeof v; return v; }

bool write_rest(int fd, const uint8_t* p, size_t n, const Deadline& d, std::string& err) {
    while (n > 0) {
        if (!wait_io(fd, POLLOUT, d, err)) return false;
        const ssize_t w = ::send(fd, p, n, MSG_NOSIGNAL);
        if (w < 0) {
            if (errno == EINTR || errno == EAGAIN) continue;
            err = std::string("front link: send: ") + std::strerror(errno);
            return false;
        }
        p += w;
        n -= (size_t) w;
    }
    return true;
}

/// Reads exactly `n` bytes.  `eof_at_start` (may be null) is set when the peer closed before the first byte.
bool read_exact(int fd, uint8_t* p, size_t n, const Deadline& d, int* got_fd, bool* eof_at_start, std::string& err) {
    size_t have = 0;
    if (eof_at_start != nullptr) *eof_at_start = false;
    while (have < n) {
        if (!wait_io(fd, POLLIN, d, err)) return false;
        struct iovec iov {};
        iov.iov_base = p + have;
        iov.iov_len = n - have;
        alignas(struct cmsghdr) char ctl[CMSG_SPACE(sizeof(int))];
        struct msghdr msg {};
        msg.msg_iov = &iov;
        msg.msg_iovlen = 1;
        if (got_fd != nullptr) { msg.msg_control = ctl; msg.msg_controllen = sizeof ctl; }
        const ssize_t r = ::recvmsg(fd, &msg, MSG_CMSG_CLOEXEC);
        if (r < 0) {
            if (errno == EINTR || errno == EAGAIN) continue;
            err = std::string("front link: recv: ") + std::strerror(errno);
            return false;
        }
        if (got_fd != nullptr)
            for (struct cmsghdr* c = CMSG_FIRSTHDR(&msg); c != nullptr; c = CMSG_NXTHDR(&msg, c))
                if (c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_RIGHTS && c->cmsg_len >= CMSG_LEN(sizeof(int))) {
                    int v = -1;
                    std::memcpy(&v, CMSG_DATA(c), sizeof v);
                    if (*got_fd >= 0) (void) ::close(*got_fd);
                    *got_fd = v;
                }
        if (r == 0) {
            if (have == 0 && eof_at_start != nullptr) { *eof_at_start = true; return false; }
            err = "front link: the peer closed the socket inside a frame";
            return false;
        }
        have += (size_t) r;
    }
    return true;
}

bool send_reply(int fd, uint64_t seq, bool ok, const std::string& text, std::string& err) {
    Frame r;
    r.op = Op::Reply;
    r.seq = seq;
    r.a = ok ? 0 : 1;
    r.payload.assign(text.begin(), text.end());
    return send_frame(fd, r, -1, -1, err);
}

bool send_reply_bytes(int fd, uint64_t seq, std::vector<uint8_t>&& bytes, std::string& err) {
    Frame r;
    r.op = Op::Reply;
    r.seq = seq;
    r.a = 0;
    r.payload = std::move(bytes);
    return send_frame(fd, r, -1, -1, err);
}

// MtpDraft / MtpChain payloads (see Op)
std::vector<uint8_t> encode_draft(const DraftCall& c, bool chain) {
    const size_t n = chain ? 16 + 4 * (c.tokens.size() + c.force.size()) : 8 + 4 * c.tokens.size();
    std::vector<uint8_t> out(n);
    uint8_t* p = out.data();
    if (chain) {
        put<int32_t>(p, (int32_t) c.force.size());
        put<int32_t>(p, c.n_out);
        put<int32_t>(p, c.n_early);
        put<uint32_t>(p, c.seq);
    } else {
        put<int32_t>(p, c.max_drafts);
        put<float>(p, c.min_p);
    }
    for (int32_t t : c.tokens) put<int32_t>(p, t);
    if (chain) for (int32_t t : c.force) put<int32_t>(p, t);
    return out;
}

bool decode_draft(const Frame& f, bool chain, DraftCall& c, std::string& why) {
    c.T = (int) f.a;
    c.p = f.b;
    c.a = (int) f.c;
    if (f.a < 1 || f.a > kDraftRows || f.c < 0 || f.c >= f.a || f.b < 0) { why = "bad drafter window"; return false; }
    const uint8_t* p = f.payload.data();
    size_t need = chain ? 16 : 8;
    if (f.payload.size() < need) { why = "short drafter call"; return false; }
    int32_t n_force = 0;
    if (chain) {
        n_force = get<int32_t>(p);
        c.n_out = get<int32_t>(p);
        c.n_early = get<int32_t>(p);
        c.seq = get<uint32_t>(p);
        if (n_force < 0 || n_force > kDraftMaxOut || c.n_out < 1 || c.n_out > kDraftMaxOut || n_force > c.n_out || c.n_early < 0 ||
            c.n_early > c.n_out) {
            why = "bad drafter chain";
            return false;
        }
    } else {
        c.max_drafts = get<int32_t>(p);
        c.min_p = get<float>(p);
    }
    need += 4 * (size_t) (c.T + n_force);
    if (f.payload.size() != need) { why = "bad drafter call size"; return false; }
    c.tokens.resize((size_t) c.T);
    for (int32_t& t : c.tokens) t = get<int32_t>(p);
    c.force.resize((size_t) n_force);
    for (int32_t& t : c.force) t = get<int32_t>(p);
    return true;
}

} // namespace

std::string LinkIdentity::difference(const LinkIdentity& o) const {
    auto num = [](const char* name, auto a, auto b) {
        return std::string(name) + ": " + std::to_string(a) + " here, " + std::to_string(b) + " there";
    };
    if (protocol != o.protocol) return num("protocol", protocol, o.protocol);
    if (build_id != o.build_id) return "build_id: " + build_id + " here, " + o.build_id + " there";
    if (model_fingerprint != o.model_fingerprint) return "model_fingerprint: not the same model file";
    if (n_layers != o.n_layers) return num("n_layers", n_layers, o.n_layers);
    if (stage != o.stage) return num("stage", stage, o.stage);
    if (n_stages != o.n_stages) return num("n_stages", n_stages, o.n_stages);
    if (layer_begin != o.layer_begin) return num("layer_begin", layer_begin, o.layer_begin);
    if (layer_end != o.layer_end) return num("layer_end", layer_end, o.layer_end);
    if (hc != o.hc) return num("hc", hc, o.hc);
    if (n_embd != o.n_embd) return num("n_embd", n_embd, o.n_embd);
    if (max_rows != o.max_rows) return num("max_rows", max_rows, o.max_rows);
    if (chunk_rows != o.chunk_rows) return num("chunk_rows", chunk_rows, o.chunk_rows);
    if (kv_type != o.kv_type) return num("kv_type", kv_type, o.kv_type);
    if (max_context != o.max_context) return num("max_context", max_context, o.max_context);
    return "";
}

bool LinkIdentity::valid(std::string& why) const {
    if (n_layers <= 1 || n_layers > 4096) { why = "bad layer count"; return false; }
    if (n_stages < 2 || n_stages > 8 || stage < 0 || stage >= n_stages - 1) { why = "bad place in the chain"; return false; }
    if (layer_begin < 0 || layer_end <= layer_begin || layer_end >= n_layers || (layer_begin == 0) != (stage == 0)) {
        why = "a worker must hold some but not all layers, and only the first one starts at layer 0";
        return false;
    }
    if (hc <= 0 || hc > 64 || n_embd <= 0 || n_embd > (1 << 20)) { why = "bad model geometry"; return false; }
    if (max_rows <= 0 || max_rows > (1 << 20)) { why = "bad hand-off row count"; return false; }
    if (chunk_rows < 0 || chunk_rows > (1 << 20)) { why = "bad prompt chunk row count"; return false; }
    if (build_id.size() > kMaxBuildId) { why = "build name too long"; return false; }
    if (max_context <= 0) { why = "bad context size"; return false; }
    return true;
}

bool send_frame(int fd, const Frame& f, int pass_fd, int timeout_ms, std::string& err) {
    if (f.payload.size() > kLinkMaxPayload) { err = "front link: payload too large"; return false; }
    uint8_t head[kHeader];
    uint8_t* p = head;
    put<uint32_t>(p, kLinkMagic);
    put<uint16_t>(p, (uint16_t) f.op);
    put<uint16_t>(p, 0);
    put<uint64_t>(p, f.seq);
    put<int64_t>(p, f.a);
    put<int64_t>(p, f.b);
    put<int64_t>(p, f.c);
    put<uint32_t>(p, (uint32_t) f.payload.size());
    put<uint32_t>(p, 0);
    const Deadline d(timeout_ms);
    size_t sent = 0;
    if (pass_fd >= 0) {   // the descriptor rides on the header's first bytes
        for (;;) {
            if (!wait_io(fd, POLLOUT, d, err)) return false;
            struct iovec iov {};
            iov.iov_base = head;
            iov.iov_len = kHeader;
            alignas(struct cmsghdr) char ctl[CMSG_SPACE(sizeof(int))];
            std::memset(ctl, 0, sizeof ctl);
            struct msghdr msg {};
            msg.msg_iov = &iov;
            msg.msg_iovlen = 1;
            msg.msg_control = ctl;
            msg.msg_controllen = sizeof ctl;
            struct cmsghdr* c = CMSG_FIRSTHDR(&msg);
            c->cmsg_level = SOL_SOCKET;
            c->cmsg_type = SCM_RIGHTS;
            c->cmsg_len = CMSG_LEN(sizeof(int));
            std::memcpy(CMSG_DATA(c), &pass_fd, sizeof pass_fd);
            const ssize_t w = ::sendmsg(fd, &msg, MSG_NOSIGNAL);
            if (w < 0) {
                if (errno == EINTR || errno == EAGAIN) continue;
                err = std::string("front link: sendmsg: ") + std::strerror(errno);
                return false;
            }
            sent = (size_t) w;
            break;
        }
    }
    if (!write_rest(fd, head + sent, kHeader - sent, d, err)) return false;
    return f.payload.empty() || write_rest(fd, f.payload.data(), f.payload.size(), d, err);
}

void while_waiting(WhileWaiting* w) { t_waiting = w; }

Recv recv_frame(int fd, Frame& f, int* got_fd, int timeout_ms, std::string& err) {
    int passed = -1;
    uint8_t head[kHeader];
    const Deadline d(timeout_ms);
    bool eof = false;
    auto fail = [&]() {
        if (passed >= 0) (void) ::close(passed);
        if (got_fd != nullptr) *got_fd = -1;
        return eof ? Recv::Eof : Recv::Error;
    };
    if (!read_exact(fd, head, kHeader, d, &passed, &eof, err)) return fail();
    const uint8_t* p = head;
    const uint32_t magic = get<uint32_t>(p);
    const uint16_t op = get<uint16_t>(p);
    (void) get<uint16_t>(p);
    f.seq = get<uint64_t>(p);
    f.a = get<int64_t>(p);
    f.b = get<int64_t>(p);
    f.c = get<int64_t>(p);
    const uint32_t len = get<uint32_t>(p);
    if (magic != kLinkMagic) { err = "front link: not a front-link frame"; return fail(); }
    if (len > kLinkMaxPayload) { err = "front link: payload too large"; return fail(); }
    f.op = (Op) op;
    f.payload.resize(len);
    if (len > 0 && !read_exact(fd, f.payload.data(), len, d, nullptr, nullptr, err)) return fail();
    if (got_fd != nullptr) *got_fd = passed;
    else if (passed >= 0) (void) ::close(passed);
    return Recv::Ok;
}

namespace {

// the hello's fixed part: protocol, build name length, fingerprint, ten int32 and two unused, context, slot count
constexpr size_t kHelloFixed = 4 + 4 + 8 + 4 * 12 + 8 + 8;

// The hello's payload -> identity and the mapped region.  Takes ownership of `got` (the passed descriptor).
bool parse_hello(const Frame& f, int got, LinkIdentity& id, SharedRegion& region, std::string& why) {
    auto drop = [&](const char* w) {
        if (got >= 0) (void) ::close(got);
        why = w;
        return false;
    };
    const uint8_t* p = f.payload.data();
    if (f.payload.size() < 4) return drop("short hello");
    id.protocol = get<uint32_t>(p);
    if (id.protocol != kLinkProtocol) return drop("protocol version mismatch");   // (its layout is this version's)
    if (f.payload.size() < kHelloFixed) return drop("short hello");
    const uint32_t n_name = get<uint32_t>(p);
    id.model_fingerprint = get<uint64_t>(p);
    id.n_layers = get<int32_t>(p);
    id.layer_begin = get<int32_t>(p);
    id.layer_end = get<int32_t>(p);
    id.stage = get<int32_t>(p);
    id.n_stages = get<int32_t>(p);
    id.hc = get<int32_t>(p);
    id.n_embd = get<int32_t>(p);
    id.max_rows = get<int32_t>(p);
    id.chunk_rows = get<int32_t>(p);
    id.kv_type = get<int32_t>(p);
    (void) get<int32_t>(p);
    (void) get<int32_t>(p);
    id.max_context = get<int64_t>(p);
    const uint64_t n_slots = get<uint64_t>(p);
    std::vector<size_t> sizes;
    if (n_slots == 0 || n_slots > SharedRegion::kMaxSlots || n_name > LinkIdentity::kMaxBuildId ||
        f.payload.size() != kHelloFixed + n_slots * 8 + n_name)
        return drop("bad hello slot table");
    for (uint64_t i = 0; i < n_slots; ++i) sizes.push_back((size_t) get<uint64_t>(p));
    id.build_id.assign(reinterpret_cast<const char*>(p), n_name);
    std::string e;
    if (!id.valid(e)) { if (got >= 0) (void) ::close(got); why = "identity: " + e; return false; }
    if (got < 0) { why = "the hello carries no hand-off memory"; return false; }
    return SharedRegion::adopt(got, sizes, region, why);   // adopt owns `got` from here
}

int serve_loop(int fd, FrontBackend& backend, std::string& err, bool greeted, LinkIdentity id) {
    int window = 0;   // the rows of the window that waits for its commit
    int pl_t[2] = {0, 0};   // the rows of each parity's last pipelined window (0: none since the last other operation)
    std::vector<uint8_t> images;   // the image input received so far (Op::Images)
    int pf_pending = -1;           // the prompt row buffer of the chunk read ahead and not waited for (-1: none)
    for (;;) {
        Frame f;
        int got = -1;
        const Recv r = recv_frame(fd, f, &got, -1, err);
        if (r == Recv::Eof) return 0;   // the host closed the socket: a clean end
        if (r == Recv::Error) return 1;
        if (f.op != Op::Hello && got >= 0) { (void) ::close(got); got = -1; }
        std::string e;
        auto fatal = [&](const std::string& why) {
            std::string ignored;
            (void) send_reply(fd, f.seq, false, why, ignored);
            err = "front link: " + why;
            return 1;
        };
        if (f.op == Op::Hello) {
            if (greeted) { if (got >= 0) (void) ::close(got); return fatal("a second hello"); }
            SharedRegion region;
            if (!parse_hello(f, got, id, region, e)) return fatal(e);
            if (!backend.attach(id, std::move(region), e)) return fatal("refused: " + e);
            greeted = true;
            if (!send_reply(fd, f.seq, true, "", err)) return 1;
            continue;
        }
        if (!greeted) return fatal("an operation before the hello");
        bool ok = false;
        // a chunk read ahead ends with every operation the backend waits for it in: not the chunk's own, the drafter's, or
        // a session operation that leaves an open window alone (Drop: the host's cache may let a parked copy go while a
        // chunk is in flight, and the PfWait that follows must still find it)
        const bool beside_chunk = f.op == Op::PfStart || f.op == Op::PfWait || drafter_op(f.op) ||
                                  (f.op == Op::Session && f.a >= (int64_t) SessionOp::Reset && f.a <= (int64_t) kLastSessionOp &&
                                   !ends_window((SessionOp) f.a));
        if (!beside_chunk) pf_pending = -1;   // (the backend waits for the chunk first)
        std::vector<uint8_t> reply_bytes;   // an answer with data (MtpDraft)
        switch (f.op) {
        case Op::Run: {
            const int64_t T = f.a, pos0 = f.b;
            if (T < 1 || T > id.max_rows || f.payload.size() != (size_t) T * sizeof(int32_t) || pos0 < 0 ||
                pos0 + T > id.max_context) {
                e = "bad window";
                break;
            }
            if (window != 0) { e = "a window is still waiting for its commit"; break; }
            std::vector<int32_t> tok((size_t) T);
            std::memcpy(tok.data(), f.payload.data(), f.payload.size());
            pl_t[0] = pl_t[1] = 0;
            ok = backend.run((int) T, tok.data(), pos0, e);
            if (ok && !(T == 1 && backend.one_token_windows_commit())) window = (int) T;
            break;
        }
        case Op::PlRun: {
            const int64_t T = f.a, pos0 = f.b, q = f.c;
            if (q < 0 || q > 1 || T < 1 || T > id.max_rows || f.payload.size() != (size_t) T * sizeof(int32_t) || pos0 < 0 ||
                pos0 + T > id.max_context) {
                e = "bad pipelined window";
                break;
            }
            if (window != 0) { e = "a window is still waiting for its commit"; break; }
            std::vector<int32_t> tok((size_t) T);
            std::memcpy(tok.data(), f.payload.data(), f.payload.size());
            pl_t[q] = 0;   // (a failed launch leaves nothing to commit or undo)
            ok = backend.pl_run((int) q, (int) T, tok.data(), pos0, e);
            if (ok) pl_t[q] = (int) T;
            break;
        }
        case Op::PlCommit: {
            const int64_t n = f.a, q = f.c;
            if (q < 0 || q > 1) { e = "bad window parity"; break; }
            if (pl_t[q] == 0) { e = "no pipelined window of that parity to commit"; break; }
            if (n < 1 || n > pl_t[q]) { e = "bad commit length"; break; }
            ok = backend.pl_commit((int) q, (int) n, e);   // (the window stays: an undo may replay its commit)
            break;
        }
        case Op::PlUndo: {
            const int64_t q = f.c;
            if (q < 0 || q > 1) { e = "bad window parity"; break; }
            if (pl_t[q] == 0) { e = "no pipelined window of that parity to undo"; break; }
            ok = backend.pl_undo((int) q, e);
            break;
        }
        case Op::Commit: {
            if (window == 0) { e = "no window to commit"; break; }
            if (f.a < 1 || f.a > window) { e = "bad commit length"; break; }
            ok = backend.commit((int) f.a, e);
            window = 0;   // a failed commit leaves no window either: the host resets the session before it goes on
            break;
        }
        case Op::Prefill: {
            const int64_t n = f.a, pos0 = f.b;
            if (n < 1 || f.payload.size() != (size_t) n * sizeof(int32_t) || pos0 < 0 || pos0 + n > id.max_context) {
                e = "bad prompt chunk";
                break;
            }
            if (window != 0) { e = "a window is still waiting for its commit"; break; }
            pl_t[0] = pl_t[1] = 0;
            std::vector<int32_t> tok((size_t) n);
            std::memcpy(tok.data(), f.payload.data(), f.payload.size());
            ok = backend.prefill(tok.data(), n, pos0, f.c != 0, e);
            break;
        }
        case Op::PfStart: {
            const int64_t n = f.a, pos0 = f.b, buf = f.c;
            if (n < 1 || f.payload.size() != (size_t) n * sizeof(int32_t) || pos0 < 0 || pos0 + n > id.max_context || buf < 0 || buf > 1) {
                e = "bad prompt chunk";
                break;
            }
            if (window != 0) { e = "a window is still waiting for its commit"; break; }
            if (pf_pending >= 0) { e = "a prompt chunk is still in flight"; break; }
            pl_t[0] = pl_t[1] = 0;
            std::vector<int32_t> tok((size_t) n);
            std::memcpy(tok.data(), f.payload.data(), f.payload.size());
            ok = backend.prefill_start(tok.data(), n, pos0, (int) buf, e);
            if (ok) pf_pending = (int) buf;
            break;
        }
        case Op::PfWait: {
            if (f.c < 0 || f.c > 1 || pf_pending != (int) f.c) { e = "no prompt chunk in flight in that buffer"; pf_pending = -1; break; }
            pf_pending = -1;
            ok = backend.prefill_wait((int) f.c, e);
            break;
        }
        case Op::AheadBegin: {
            const int64_t count = f.a, pos0 = f.b;
            const size_t head = count > 0 && count <= (int64_t) kAheadMaxChunks ? (size_t) count * sizeof(AheadChunk) : 0;
            if (head == 0 || f.payload.size() < head || pos0 < 0) { e = "bad prompt plan"; break; }
            if (window != 0) { e = "a window is still waiting for its commit"; break; }
            std::vector<AheadChunk> chunks((size_t) count);
            std::memcpy(chunks.data(), f.payload.data(), head);
            int64_t n = 0;
            bool fits = true;
            for (const AheadChunk& c : chunks) { fits = fits && c.rows > 0 && c.rows <= id.chunk_rows; n += c.rows; }
            if (!fits || f.payload.size() != head + (size_t) n * sizeof(int32_t) || pos0 + n > id.max_context) { e = "bad prompt plan"; break; }
            pl_t[0] = pl_t[1] = 0;
            std::vector<int32_t> tok((size_t) n);
            std::memcpy(tok.data(), f.payload.data() + head, tok.size() * sizeof(int32_t));
            ok = backend.ahead_begin(chunks, tok.data(), pos0, e);
            break;
        }
        case Op::AheadEnd: {
            ok = backend.ahead_end(e);
            break;
        }
        case Op::PipeBegin:
            if (f.a < 0 || f.a > id.max_context) { e = "bad position"; break; }
            if (window != 0) { e = "a window is still waiting for its commit"; break; }
            pl_t[0] = pl_t[1] = 0;
            ok = backend.pipe_begin(f.a, e);
            break;
        case Op::PipeEnd:
            ok = backend.pipe_end(e);
            break;
        case Op::ChatPark:
        case Op::ChatResume:
        case Op::ChatKeep: {
            std::vector<int64_t> v(f.payload.size() / sizeof(int64_t));
            if (f.payload.size() % sizeof(int64_t) != 0 || v.size() > kLinkMaxKeep || (f.op == Op::ChatResume && !v.empty()) ||
                (f.op != Op::ChatKeep && (f.b < 1 || f.b > id.max_context))) {
                e = "bad conversation request";
                break;
            }
            if (!v.empty()) std::memcpy(v.data(), f.payload.data(), f.payload.size());
            if (window != 0 && f.op == Op::ChatPark) { e = "a window is still waiting for its commit"; break; }
            int64_t out[2] = {0, 0};
            if (f.op == Op::ChatPark) ok = backend.chat_park(f.a, f.c, f.b, v, out[0], e);
            else if (f.op == Op::ChatKeep) ok = backend.chat_keep(v, out[0], out[1], e);
            else {
                pl_t[0] = pl_t[1] = 0;
                window = 0;
                ok = backend.chat_resume(f.a, f.c, f.b, e);
                break;
            }
            reply_bytes.resize(sizeof out);
            std::memcpy(reply_bytes.data(), out, sizeof out);
            break;
        }
        case Op::Session: {
            if (f.a < (int64_t) SessionOp::Reset || f.a > (int64_t) kLastSessionOp) { e = "bad session operation"; break; }
            // a Snapshot may carry the host's checkpoint chain (its token counts); nothing else has a payload
            std::vector<int64_t> keep;
            if (!f.payload.empty()) {
                if ((SessionOp) f.a != SessionOp::Snapshot || f.payload.size() % sizeof(int64_t) != 0 ||
                    f.payload.size() / sizeof(int64_t) > kLinkMaxKeep) {
                    e = "bad session operation";
                    break;
                }
                keep.resize(f.payload.size() / sizeof(int64_t));
                std::memcpy(keep.data(), f.payload.data(), f.payload.size());
            }
            if (ends_window((SessionOp) f.a)) pl_t[0] = pl_t[1] = 0;
            ok = backend.session((SessionOp) f.a, f.b, f.c, e);
            if (ok && ends_window((SessionOp) f.a)) window = 0;   // a session operation ends a window not committed (not Drop)
            if (ok && !keep.empty()) ok = backend.keep_parts(keep, e);   // (after the part is saved: it is on the list)
            break;
        }
        case Op::Images: {   // one piece of a request's image input; the last one hands the whole to the backend
            const int64_t total = f.a, off = f.b;
            const uint64_t cap = kImagesHeader + (uint64_t) id.max_context * 24 + ((uint64_t) id.max_context + 4096) * 12 +
                                 (uint64_t) id.max_context * (uint64_t) id.n_embd * 4;
            if (off == 0) images.clear();
            if (total < (int64_t) kImagesHeader || (uint64_t) total > cap || off != (int64_t) images.size() ||
                f.payload.empty() || (uint64_t) off + f.payload.size() > (uint64_t) total) {
                images.clear();
                e = "bad image input piece";
                break;
            }
            if (window != 0) { images.clear(); e = "a window is still waiting for its commit"; break; }
            pl_t[0] = pl_t[1] = 0;
            if (off == 0) images.reserve((size_t) total);
            images.insert(images.end(), f.payload.begin(), f.payload.end());
            if ((int64_t) images.size() < total) { ok = true; break; }
            FrontImages im;
            ok = decode_images(images, id, im, e) && backend.images(im, e);
            images.clear();
            images.shrink_to_fit();
            break;
        }
        case Op::MtpPrefill: {   // (a window or a chunk in flight stays: the drafter is beside them)
            const int64_t n = f.a, cell0 = f.b, src = f.c;
            if (n < 1 || cell0 < 0 || cell0 + n > id.max_context || src < 0 || src > 3 || (src == 0 && n > kDraftRows) ||
                f.payload.size() != 8 + (size_t) n * sizeof(int32_t)) {
                e = "bad drafter rows";
                break;
            }
            const uint8_t* p = f.payload.data();
            const int64_t prompt_len = get<int64_t>(p);
            std::vector<int32_t> nxt((size_t) n);
            std::memcpy(nxt.data(), p, (size_t) n * sizeof(int32_t));
            ok = backend.mtp_prefill((int) src, n, cell0, prompt_len, nxt.data(), e);
            break;
        }
        case Op::MtpDraft: {
            DraftCall c;
            if (!decode_draft(f, false, c, e)) break;
            if (c.p + c.T > id.max_context) { e = "bad drafter window"; break; }
            DraftOut out;
            ok = backend.mtp_draft(c, out, e);
            if (ok) {
                const size_t k = out.drafts.size();
                if (out.probs.size() != k || k > (size_t) kDraftMaxOut) { ok = false; e = "the drafter returned a bad count of drafts"; break; }
                reply_bytes.resize(8 + 8 * k);
                uint8_t* p = reply_bytes.data();
                put<int32_t>(p, out.n_drafts);
                put<int32_t>(p, (int32_t) k);
                for (int32_t t : out.drafts) put<int32_t>(p, t);
                for (float v : out.probs) put<float>(p, v);
            }
            break;
        }
        case Op::MtpChain: {
            DraftCall c;
            if (!decode_draft(f, true, c, e)) break;
            if (c.p + c.T + c.n_out > id.max_context) { e = "bad drafter window"; break; }
            ok = backend.mtp_chain(c, e);
            break;
        }
        case Op::MtpChainExtend:
            if (f.a < 1 || f.a > kDraftMaxOut || f.c < 0 || f.c > (int64_t) 0xffffffffLL) { e = "bad drafter chain extension"; break; }
            ok = backend.mtp_chain_extend((uint32_t) f.c, (int) f.a, e);
            break;
        case Op::MtpKvRestore:
            if (f.a < 0 || f.a > id.max_context) { e = "bad drafter position"; break; }
            ok = backend.mtp_kv_restore(f.a, e);
            break;
        case Op::Shutdown:
            if (!send_reply(fd, f.seq, true, "", err)) return 1;
            return 0;
        default:
            return fatal("unknown operation");
        }
        if (!ok && e.empty()) e = "the front stage failed without a message";
        if (ok && !reply_bytes.empty()) {
            if (!send_reply_bytes(fd, f.seq, std::move(reply_bytes), err)) return 1;
            continue;
        }
        if (!send_reply(fd, f.seq, ok, ok ? "" : e, err)) return 1;
    }
}

} // namespace

int serve_front(int fd, FrontBackend& backend, std::string& err) { return serve_loop(fd, backend, err, false, LinkIdentity{}); }

int serve_front_greeted(int fd, FrontBackend& backend, const LinkIdentity& id, std::string& err) {
    return serve_loop(fd, backend, err, true, id);
}

Recv front_accept(int fd, LinkIdentity& id, SharedRegion& region, uint64_t& seq, std::string& err) {
    Frame f;
    int got = -1;
    const Recv r = recv_frame(fd, f, &got, -1, err);
    if (r != Recv::Ok) return r;
    seq = f.seq;
    std::string why;
    if (f.op != Op::Hello) {
        if (got >= 0) (void) ::close(got);
        why = "an operation before the hello";
    } else if (parse_hello(f, got, id, region, why)) {
        return Recv::Ok;
    }
    std::string ignored;
    (void) send_reply(fd, f.seq, false, why, ignored);
    err = "front link: " + why;
    return Recv::Error;
}

bool front_accept_reply(int fd, uint64_t seq, bool ok, const std::string& why, std::string& err) {
    return send_reply(fd, seq, ok, ok ? "" : "refused: " + why, err);
}

uint64_t model_fingerprint(const std::string& pack_dir, const std::vector<std::string>& files) {
    uint64_t h = 1469598103934665603ull;
    auto mix = [&](const void* p, size_t n) {
        const uint8_t* b = static_cast<const uint8_t*>(p);
        for (size_t i = 0; i < n; ++i) { h ^= b[i]; h *= 1099511628211ull; }
    };
    if (std::FILE* f = std::fopen((pack_dir + "/index.txt").c_str(), "rb")) {
        char buf[65536];
        size_t n = 0;
        while ((n = std::fread(buf, 1, sizeof buf, f)) > 0) mix(buf, n);
        std::fclose(f);
    }
    for (const std::string& p : files) {
        struct stat st {};
        const uint64_t v = ::stat(p.c_str(), &st) == 0 ? (uint64_t) st.st_size : ~0ull;
        mix(&v, sizeof v);
    }
    return h == 0 ? 1 : h;
}

uint64_t file_fingerprint(const std::string& path) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) return 0;
    constexpr long kEnd = 4l << 20;
    uint64_t h = 1469598103934665603ull;
    auto mix = [&](const void* p, size_t n) {
        const uint8_t* b = static_cast<const uint8_t*>(p);
        for (size_t i = 0; i < n; ++i) { h ^= b[i]; h *= 1099511628211ull; }
    };
    struct stat st {};
    bool ok = ::fstat(::fileno(f), &st) == 0 && st.st_size > 0;
    if (ok) {
        const uint64_t size = (uint64_t) st.st_size;
        mix(&size, sizeof size);
        std::vector<char> buf((size_t) std::min<uint64_t>(size, (uint64_t) kEnd));
        ok = std::fread(buf.data(), 1, buf.size(), f) == buf.size();
        if (ok) mix(buf.data(), buf.size());
        ok = ok && ::fseeko(f, (off_t) (size - buf.size()), SEEK_SET) == 0 && std::fread(buf.data(), 1, buf.size(), f) == buf.size();
        if (ok) mix(buf.data(), buf.size());
    }
    std::fclose(f);
    return !ok ? 0 : h == 0 ? 1 : h;
}

std::vector<uint8_t> encode_images(const FrontImages& im) {
    std::vector<uint8_t> out(kImagesHeader + im.images.size() * 24 + im.mrope.size() * sizeof(int32_t) +
                             im.rows.size() * sizeof(float));
    uint8_t* p = out.data();
    put<uint32_t>(p, kImagesMagic);
    put<uint32_t>(p, 0);
    put<int64_t>(p, im.n);
    put<uint64_t>(p, (uint64_t) im.images.size());
    put<uint64_t>(p, (uint64_t) im.mrope.size());
    put<uint64_t>(p, (uint64_t) im.rows.size());
    for (const ImageSpan& s : im.images) {
        put<int64_t>(p, s.start);
        put<uint64_t>(p, s.hash);
        put<int64_t>(p, s.rows);
    }
    if (!im.mrope.empty()) { std::memcpy(p, im.mrope.data(), im.mrope.size() * sizeof(int32_t)); p += im.mrope.size() * sizeof(int32_t); }
    if (!im.rows.empty()) std::memcpy(p, im.rows.data(), im.rows.size() * sizeof(float));
    return out;
}

bool decode_images(const std::vector<uint8_t>& bytes, const LinkIdentity& id, FrontImages& im, std::string& why) {
    if (bytes.size() < kImagesHeader) { why = "short image input"; return false; }
    const uint8_t* p = bytes.data();
    if (get<uint32_t>(p) != kImagesMagic) { why = "not an image input"; return false; }
    (void) get<uint32_t>(p);
    const int64_t n = get<int64_t>(p);
    const uint64_t n_img = get<uint64_t>(p), n_mrope = get<uint64_t>(p), n_rows = get<uint64_t>(p);
    if (n < 1 || n > id.max_context) { why = "image input: bad prompt length"; return false; }
    // (every count bounded before it is multiplied)
    const uint64_t max_cells = (uint64_t) id.max_context + 4096;
    if (n_img > (uint64_t) n || n_mrope > max_cells * 3 || n_mrope % 3 != 0 || n_rows > (uint64_t) n * (uint64_t) id.n_embd) {
        why = "image input: bad counts";
        return false;
    }
    if (bytes.size() != kImagesHeader + n_img * 24 + n_mrope * sizeof(int32_t) + n_rows * sizeof(float)) {
        why = "image input: bad size";
        return false;
    }
    if ((n_img == 0) != (n_mrope == 0)) { why = "image input: a position table goes with images and only with them"; return false; }
    im.n = n;
    im.images.resize((size_t) n_img);
    int64_t end = 0;
    uint64_t rows = 0;
    for (ImageSpan& s : im.images) {
        s.start = get<int64_t>(p);
        s.hash = get<uint64_t>(p);
        s.rows = get<int64_t>(p);
        if (s.start < end || s.rows < 1 || s.rows > n - s.start) { why = "image input: images outside the prompt or out of order"; return false; }
        end = s.start + s.rows;
        rows += (uint64_t) s.rows;
    }
    if (rows * (uint64_t) id.n_embd != n_rows) { why = "image input: the rows do not match the images"; return false; }
    im.mrope.resize((size_t) n_mrope);
    if (n_mrope > 0) { std::memcpy(im.mrope.data(), p, (size_t) n_mrope * sizeof(int32_t)); p += n_mrope * sizeof(int32_t); }
    im.rows.resize((size_t) n_rows);
    if (n_rows > 0) std::memcpy(im.rows.data(), p, (size_t) n_rows * sizeof(float));
    return true;
}

bool RemoteFrontStage::call(Frame& req, int pass_fd, std::string& err, std::vector<uint8_t>* reply, int timeout_ms) {
    if (timeout_ms == kSameTimeout) timeout_ms = timeout_ms_;
    std::lock_guard<std::mutex> lk(mu_);   // a request and its reply are one exchange (calls from several threads)
    if (broken_) { err = broken_why_; return false; }
    auto broke = [&](const std::string& why) {
        broken_ = true;
        broken_why_ = why;
        err = why;
        return false;
    };
    req.seq = ++seq_;
    std::string e;
    if (!send_frame(fd_, req, pass_fd, timeout_ms, e)) return broke(e);
    Frame rep;
    const Recv r = recv_frame(fd_, rep, nullptr, timeout_ms, e);
    if (r == Recv::Eof) return broke("front link: the front stage worker closed the socket");
    if (r == Recv::Error) return broke(e);
    if (rep.op != Op::Reply || rep.seq != req.seq) return broke("front link: a reply out of order");
    if (rep.a != 0) {
        err.assign(rep.payload.begin(), rep.payload.end());
        if (err.empty()) err = "the front stage failed without a message";
        return false;
    }
    if (reply != nullptr) *reply = std::move(rep.payload);
    return true;
}

bool RemoteFrontStage::hello(const LinkIdentity& id, const SharedRegion& region, std::string& err, int timeout_ms) {
    if (greeted_) { err = "front link: a second hello"; return false; }
    std::string why;
    if (!id.valid(why)) { err = "front link: identity: " + why; return false; }
    if (!region.valid()) { err = "front link: no hand-off memory"; return false; }
    Frame f;
    f.op = Op::Hello;
    const size_t n = region.slots();
    f.payload.resize(kHelloFixed + n * 8 + id.build_id.size());
    uint8_t* p = f.payload.data();
    put<uint32_t>(p, id.protocol);
    put<uint32_t>(p, (uint32_t) id.build_id.size());
    put<uint64_t>(p, id.model_fingerprint);
    put<int32_t>(p, id.n_layers);
    put<int32_t>(p, id.layer_begin);
    put<int32_t>(p, id.layer_end);
    put<int32_t>(p, id.stage);
    put<int32_t>(p, id.n_stages);
    put<int32_t>(p, id.hc);
    put<int32_t>(p, id.n_embd);
    put<int32_t>(p, id.max_rows);
    put<int32_t>(p, id.chunk_rows);
    put<int32_t>(p, id.kv_type);
    put<int32_t>(p, 0);
    put<int32_t>(p, 0);
    put<int64_t>(p, id.max_context);
    put<uint64_t>(p, (uint64_t) n);
    for (size_t i = 0; i < n; ++i) put<uint64_t>(p, (uint64_t) region.slot_bytes(i));
    if (!id.build_id.empty()) std::memcpy(p, id.build_id.data(), id.build_id.size());
    if (!call(f, region.descriptor(), err, nullptr, timeout_ms)) {
        if (!broken_) { broken_ = true; broken_why_ = "front link: the front stage refused the hello: " + err; err = broken_why_; }
        return false;
    }
    greeted_ = true;
    return true;
}

bool RemoteFrontStage::run(int T, const int32_t* tokens, int64_t pos0, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (T < 1 || tokens == nullptr) { err = "front link: bad window"; return false; }
    Frame f;
    f.op = Op::Run;
    f.a = T;
    f.b = pos0;
    f.payload.resize((size_t) T * sizeof(int32_t));
    std::memcpy(f.payload.data(), tokens, f.payload.size());
    return call(f, -1, err);
}

bool RemoteFrontStage::commit(int n_keep, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::Commit;
    f.a = n_keep;
    return call(f, -1, err);
}

bool RemoteFrontStage::prefill(const int32_t* tokens, int64_t n, int64_t pos0, bool last, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (n < 1 || tokens == nullptr || (size_t) n * sizeof(int32_t) > kLinkMaxPayload) {
        err = "front link: bad prompt chunk";
        return false;
    }
    Frame f;
    f.op = Op::Prefill;
    f.a = n;
    f.b = pos0;
    f.c = last ? 1 : 0;
    f.payload.resize((size_t) n * sizeof(int32_t));
    std::memcpy(f.payload.data(), tokens, f.payload.size());
    return call(f, -1, err);
}

bool RemoteFrontStage::session(SessionOp op, int64_t a, int64_t b, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::Session;
    f.a = (int64_t) op;
    f.b = a;
    f.c = b;
    return call(f, -1, err);
}

bool RemoteFrontStage::snapshot(int64_t key, int64_t n, const int64_t* keep, size_t count, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (count > kLinkMaxKeep || (count > 0 && keep == nullptr)) { err = "front link: bad checkpoint chain"; return false; }
    Frame f;
    f.op = Op::Session;
    f.a = (int64_t) SessionOp::Snapshot;
    f.b = key;
    f.c = n;
    f.payload.resize(count * sizeof(int64_t));
    if (count > 0) std::memcpy(f.payload.data(), keep, f.payload.size());
    return call(f, -1, err);
}

bool RemoteFrontStage::images(FrontImages& im, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    const std::vector<uint8_t> bytes = encode_images(im);
    for (size_t off = 0; off < bytes.size();) {
        const size_t len = std::min(kLinkMaxPayload, bytes.size() - off);
        Frame f;
        f.op = Op::Images;
        f.a = (int64_t) bytes.size();
        f.b = (int64_t) off;
        f.payload.assign(bytes.begin() + (std::ptrdiff_t) off, bytes.begin() + (std::ptrdiff_t) (off + len));
        if (!call(f, -1, err)) return false;
        off += len;
    }
    return true;
}

bool RemoteFrontStage::pl_run(int parity, int T, const int32_t* tokens, int64_t pos0, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (T < 1 || tokens == nullptr || parity < 0 || parity > 1) { err = "front link: bad pipelined window"; return false; }
    Frame f;
    f.op = Op::PlRun;
    f.a = T;
    f.b = pos0;
    f.c = parity;
    f.payload.resize((size_t) T * sizeof(int32_t));
    std::memcpy(f.payload.data(), tokens, f.payload.size());
    return call(f, -1, err);
}

bool RemoteFrontStage::pl_commit(int parity, int n_keep, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::PlCommit;
    f.a = n_keep;
    f.c = parity;
    return call(f, -1, err);
}

bool RemoteFrontStage::pl_undo(int parity, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::PlUndo;
    f.c = parity;
    return call(f, -1, err);
}

bool RemoteFrontStage::prefill_start(const int32_t* tokens, int64_t n, int64_t pos0, int buf, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (n < 1 || tokens == nullptr || buf < 0 || buf > 1 || (size_t) n * sizeof(int32_t) > kLinkMaxPayload) {
        err = "front link: bad prompt chunk";
        return false;
    }
    Frame f;
    f.op = Op::PfStart;
    f.a = n;
    f.b = pos0;
    f.c = buf;
    f.payload.resize((size_t) n * sizeof(int32_t));
    std::memcpy(f.payload.data(), tokens, f.payload.size());
    return call(f, -1, err);
}

bool RemoteFrontStage::prefill_wait(int buf, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::PfWait;
    f.c = buf;
    return call(f, -1, err);
}

bool RemoteFrontStage::ahead_begin(const std::vector<AheadChunk>& chunks, const int32_t* tokens, int64_t pos0, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    size_t n = 0;
    for (const AheadChunk& c : chunks) n += c.rows > 0 ? (size_t) c.rows : 0;
    const size_t head = chunks.size() * sizeof(AheadChunk);
    if (chunks.empty() || chunks.size() > kAheadMaxChunks || n == 0 || tokens == nullptr || head + n * sizeof(int32_t) > kLinkMaxPayload) {
        err = "front link: bad prompt plan";
        return false;
    }
    Frame f;
    f.op = Op::AheadBegin;
    f.a = (int64_t) chunks.size();
    f.b = pos0;
    f.payload.resize(head + n * sizeof(int32_t));
    std::memcpy(f.payload.data(), chunks.data(), head);
    std::memcpy(f.payload.data() + head, tokens, n * sizeof(int32_t));
    return call(f, -1, err);
}

bool RemoteFrontStage::ahead_end(std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::AheadEnd;
    return call(f, -1, err);
}

bool RemoteFrontStage::call_numbers(Frame& f, const std::vector<int64_t>& payload, int64_t* out, size_t count, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (payload.size() > kLinkMaxKeep) { err = "front link: too many numbers"; return false; }
    f.payload.resize(payload.size() * sizeof(int64_t));
    if (!payload.empty()) std::memcpy(f.payload.data(), payload.data(), f.payload.size());
    std::vector<uint8_t> rep;
    if (!call(f, -1, err, &rep)) return false;
    if (rep.size() < count * sizeof(int64_t)) { err = "front link: a reply of the wrong size"; return false; }
    if (count > 0) std::memcpy(out, rep.data(), count * sizeof(int64_t));
    return true;
}

bool RemoteFrontStage::chat_park(int64_t id, int64_t key, int64_t n, const std::vector<int64_t>& lens, int64_t& bytes, std::string& err) {
    Frame f;
    f.op = Op::ChatPark;
    f.a = id;
    f.b = n;
    f.c = key;
    return call_numbers(f, lens, &bytes, 1, err);
}

bool RemoteFrontStage::chat_resume(int64_t id, int64_t key, int64_t n, std::string& err) {
    Frame f;
    f.op = Op::ChatResume;
    f.a = id;
    f.b = n;
    f.c = key;
    return call_numbers(f, {}, nullptr, 0, err);
}

bool RemoteFrontStage::chat_keep(const std::vector<int64_t>& ids, int64_t& attention, int64_t& recurrent, std::string& err) {
    Frame f;
    f.op = Op::ChatKeep;
    int64_t out[2] = {0, 0};
    if (!call_numbers(f, ids, out, 2, err)) return false;
    attention = out[0];
    recurrent = out[1];
    return true;
}

bool RemoteFrontStage::pipe_begin(int64_t pos0, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::PipeBegin;
    f.a = pos0;
    return call(f, -1, err);
}

bool RemoteFrontStage::pipe_end(std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::PipeEnd;
    return call(f, -1, err);
}

bool RemoteFrontStage::hung_up() const {
    pollfd p{fd_, POLLRDHUP, 0};
    return ::poll(&p, 1, 0) > 0 && (p.revents & (POLLRDHUP | POLLHUP | POLLERR | POLLNVAL)) != 0;
}

bool RemoteFrontStage::mtp_prefill(int src, int64_t n, int64_t cell0, int64_t prompt_len, const int32_t* next_tokens, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (n < 1 || next_tokens == nullptr || src < 0 || src > 3 || (src == 0 && n > kDraftRows) ||
        8 + (size_t) n * sizeof(int32_t) > kLinkMaxPayload) {
        err = "front link: bad drafter rows";
        return false;
    }
    Frame f;
    f.op = Op::MtpPrefill;
    f.a = n;
    f.b = cell0;
    f.c = src;
    f.payload.resize(8 + (size_t) n * sizeof(int32_t));
    uint8_t* p = f.payload.data();
    put<int64_t>(p, prompt_len);
    std::memcpy(p, next_tokens, (size_t) n * sizeof(int32_t));
    return call(f, -1, err);
}

bool RemoteFrontStage::mtp_draft(const DraftCall& c, DraftOut& out, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (c.T < 1 || c.T > kDraftRows || (int) c.tokens.size() != c.T || c.a < 0 || c.a >= c.T) { err = "front link: bad drafter window"; return false; }
    Frame f;
    f.op = Op::MtpDraft;
    f.a = c.T;
    f.b = c.p;
    f.c = c.a;
    f.payload = encode_draft(c, false);
    std::vector<uint8_t> rep;
    if (!call(f, -1, err, &rep)) return false;
    const uint8_t* p = rep.data();
    const int32_t n = rep.size() >= 8 ? get<int32_t>(p) : 0;
    const int32_t k = rep.size() >= 8 ? get<int32_t>(p) : -1;
    if (k < 0 || k > kDraftMaxOut || rep.size() != 8 + 8 * (size_t) k) {
        std::lock_guard<std::mutex> lk(mu_);
        broken_ = true;
        broken_why_ = err = "front link: a drafter reply of the wrong size";
        return false;
    }
    out.n_drafts = n;
    out.drafts.resize((size_t) k);
    out.probs.resize((size_t) k);
    for (int32_t& t : out.drafts) t = get<int32_t>(p);
    for (float& v : out.probs) v = get<float>(p);
    return true;
}

bool RemoteFrontStage::mtp_chain(const DraftCall& c, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (c.T < 1 || c.T > kDraftRows || (int) c.tokens.size() != c.T || c.a < 0 || c.a >= c.T || c.n_out < 1 ||
        c.n_out > kDraftMaxOut || (int) c.force.size() > c.n_out || c.n_early < 0 || c.n_early > c.n_out) {
        err = "front link: bad drafter chain";
        return false;
    }
    Frame f;
    f.op = Op::MtpChain;
    f.a = c.T;
    f.b = c.p;
    f.c = c.a;
    f.payload = encode_draft(c, true);
    return call(f, -1, err);
}

bool RemoteFrontStage::mtp_chain_extend(uint32_t seq, int n_out, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    if (n_out < 1 || n_out > kDraftMaxOut) { err = "front link: bad drafter chain extension"; return false; }
    Frame f;
    f.op = Op::MtpChainExtend;
    f.a = n_out;
    f.c = (int64_t) seq;
    return call(f, -1, err);
}

bool RemoteFrontStage::mtp_kv_restore(int64_t upto, std::string& err) {
    if (!greeted_) { err = "front link: no hello yet"; return false; }
    Frame f;
    f.op = Op::MtpKvRestore;
    f.a = upto;
    return call(f, -1, err);
}

bool send_drafter_status(int fd, bool loaded, int max_t, const std::string& why, std::string& err) {
    Frame f;
    f.op = Op::MtpStatus;
    f.a = loaded ? 1 : 0;
    f.b = kLinkProtocol;
    f.c = max_t;
    f.payload.assign(why.begin(), why.end());
    return send_frame(fd, f, -1, -1, err);
}

bool recv_drafter_status(int fd, int timeout_ms, bool& loaded, int& max_t, std::string& why, std::string& err) {
    Frame f;
    const Recv r = recv_frame(fd, f, nullptr, timeout_ms, err);
    if (r == Recv::Eof) { err = "front link: the front stage worker closed the socket before it said where the drafter is"; return false; }
    if (r != Recv::Ok) return false;
    if (f.op != Op::MtpStatus) { err = "front link: expected the drafter's status first"; return false; }
    if (f.b != (int64_t) kLinkProtocol) { err = "front link: protocol version mismatch"; return false; }
    loaded = f.a == 1;
    max_t = (int) f.c;
    why.assign(f.payload.begin(), f.payload.end());
    return true;
}

bool RemoteFrontStage::shutdown(std::string& err) {
    Frame f;
    f.op = Op::Shutdown;
    const bool ok = call(f, -1, err);
    std::lock_guard<std::mutex> lk(mu_);
    if (!broken_) { broken_ = true; broken_why_ = "front link: closed by shutdown"; }
    return ok;
}

} // namespace strata::mixed_split
