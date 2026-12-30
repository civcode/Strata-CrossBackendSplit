// The stage chain without a GPU (stage_chain.hpp): a toy model whose layers carry state, run once in one piece and once
// cut into two and three stages that talk over real sockets and shared memory.  Every token must come out the same.
#include "strata/mixed_split/draft_link.hpp"
#include "strata/mixed_split/stage_chain.hpp"
#include "strata/mixed_split/worker_process.hpp"

#include <cstdio>
#include <cstring>
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <map>
#include <mutex>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>

using namespace strata::mixed_split;

static int g_failed = 0, g_checks = 0;
#define CHECK(x) do { ++g_checks; if (!(x)) { ++g_failed; std::fprintf(stderr, "FAILED %s:%d: %s\n", __FILE__, __LINE__, #x); } } while (0)

namespace {
constexpr int kLayers = 9, kWidth = 16, kRows = 8, kChunk = 32;
using Row = std::array<uint32_t, kWidth>;

/// Layers [begin, end) of the toy model.  A checked window leaves the state alone until its commit, as ncx does.
struct Toy {
    int begin, end;
    std::vector<uint32_t> state;
    std::vector<std::vector<Row>> pending;   // per layer: the inputs of the open window
    Toy(int b, int e) : begin(b), end(e), state((size_t) (e - b), 7u), pending((size_t) (e - b)) {}
    void reset() { state.assign(state.size(), 7u); }
    static uint32_t mix(uint32_t h, uint32_t v) { return (h ^ v) * 16777619u + 13u; }
    static uint32_t next(uint32_t s, const Row& in, int layer) { for (uint32_t v : in) s = mix(s, v); return mix(s, (uint32_t) layer); }
    void forward(std::vector<Row>& rows, bool check) {
        for (int l = begin; l < end; ++l) {
            uint32_t s = state[(size_t) (l - begin)];
            if (check) pending[(size_t) (l - begin)] = rows;
            for (Row& r : rows) { s = next(s, r, l); for (int i = 0; i < kWidth; ++i) r[(size_t) i] = mix(r[(size_t) i], s + (uint32_t) i); }
            if (!check) state[(size_t) (l - begin)] = s;
        }
    }
    void commit(int n) {
        for (int l = begin; l < end; ++l)
            for (int t = 0; t < n; ++t) state[(size_t) (l - begin)] = next(state[(size_t) (l - begin)], pending[(size_t) (l - begin)][(size_t) t], l);
    }
};
Row embed(int32_t tok) { Row r; for (int i = 0; i < kWidth; ++i) r[(size_t) i] = (uint32_t) tok * 2654435761u + (uint32_t) i; return r; }
int32_t choose(const Row& r) { uint32_t h = 1; for (uint32_t v : r) h = Toy::mix(h, v); return (int32_t) (h % 50); }

struct Ends {   // one stage's view of its hops
    SharedRegion* region = nullptr;
    int in = -1, out = -1;
    MarkReader reader;
    bool take(std::vector<Row>& rows, int64_t pos0, bool window, std::string& err) {
        if (!reader.take(static_cast<HandoffMark*>(region->slot(mark_slot(in))), pos0, (int) rows.size(), window, err)) return false;
        std::memcpy(rows.data(), region->slot(window ? window_slot(in) : prompt_slot(in)), rows.size() * sizeof(Row));
        return true;
    }
    void give(const std::vector<Row>& rows, int64_t pos0, bool window) {
        std::memcpy(region->slot(window ? window_slot(out) : prompt_slot(out)), rows.data(), rows.size() * sizeof(Row));
        publish_mark(static_cast<HandoffMark*>(region->slot(mark_slot(out))), pos0, (int) rows.size(), window);
    }
};

struct ToyWorker : FrontBackend, PipeStage {
    Toy toy;
    int stage;
    SharedRegion region;
    Ends ends;
    int64_t pos = 0, win0 = 0;
    std::vector<int32_t> hist;
    std::map<std::pair<int64_t, int64_t>, std::vector<uint32_t>> parts;
    bool refuse_next = false, lose_parts = false;
    ToyWorker(int b, int e, int s) : toy(b, e), stage(s) {}
    bool one_token_windows_commit() const override { return true; }
    bool attach(const LinkIdentity&, SharedRegion&& r, std::string&) override {
        region = std::move(r);
        ends.region = &region; ends.in = stage - 1; ends.out = stage;
        return true;
    }
    bool step(const int32_t* tok, int T, int64_t pos0, bool window, bool check, std::string& err) {
        if (refuse_next) { refuse_next = false; err = "refused for the test"; return false; }
        if (pos0 != pos) { err = "does not continue"; return false; }
        std::vector<Row> rows((size_t) T);
        if (stage == 0) for (int t = 0; t < T; ++t) rows[(size_t) t] = embed(tok[t]);
        else if (!ends.take(rows, pos0, window, err)) return false;
        toy.forward(rows, check);
        ends.give(rows, pos0, window);
        win0 = pos0;
        if (!check) pos += T;
        return true;
    }
    bool run(int T, const int32_t* tok, int64_t pos0, std::string& err) override { return step(tok, T, pos0, true, T > 1, err); }
    bool commit(int n, std::string&) override { toy.commit(n); pos = win0 + n; return true; }
    bool prefill(const int32_t* tok, int64_t n, int64_t pos0, bool, std::string& err) override { return step(tok, (int) n, pos0, false, false, err); }
    bool session(SessionOp op, int64_t a, int64_t b, std::string& err) override {
        if (ahead.active() && op == SessionOp::Snapshot) {
            ahead.reach(b);
            std::lock_guard<std::mutex> lk(mu);
            auto it = saved_at.find(b);
            if (it == saved_at.end()) { err = "not planned"; return false; }
            parts[{a, b}] = it->second;
            return true;
        }
        if (stage > 0) ends.reader.resync(static_cast<HandoffMark*>(region.slot(mark_slot(ends.in))));
        if (op == SessionOp::Reset) { toy.reset(); pos = 0; return true; }
        if (op == SessionOp::Snapshot) { parts[{a, b}] = toy.state; return true; }
        if (op == SessionOp::Restore) {
            auto it = parts.find({a, b});
            if (it == parts.end() || lose_parts) { err = "no part"; return false; }
            toy.state = it->second; pos = b;
            return true;
        }
        err = "refused"; return false;
    }
    // a prompt read ahead: chunks take a time that varies, so that every stage is the slow one now and then
    std::atomic<int> refuse_chunk{-1}, sleep_us{0}, busy{0};
    static inline std::atomic<int> at_once{0}, most{0};
    AheadRunner ahead;
    bool ahead_begin(const std::vector<AheadChunk>& chunks, const int32_t* tok, int64_t pos0, std::string& err) override {
        if (pos0 != pos) { err = "does not continue"; return false; }
        size_t n = 0;
        for (const auto& c : chunks) n += (size_t) c.rows;
        AheadRing* in = stage ? ahead_ring(region.slot(mark_slot(ends.in))) : nullptr;
        AheadRing* out = ahead_ring(region.slot(mark_slot(ends.out)));
        ahead.start(chunks, std::vector<int32_t>(tok, tok + n), pos0, in, out, ahead_control(region.slot(mark_slot(0))),
                    [this, in, out](uint64_t i, const int32_t* t, const AheadChunk& c, int64_t at, std::string& why) {
            if (refuse_chunk == (int) i) { why = "refused for the test"; return false; }
            std::vector<Row> rows((size_t) c.rows);
            auto slot = [&](int hop) { return region.slot(i % 2 ? prompt_slot_b(hop) : prompt_slot(hop)); };
            if (in) { std::memcpy(rows.data(), slot(ends.in), rows.size() * sizeof(Row)); ahead_taken(in, i); }
            else for (int k = 0; k < c.rows; ++k) rows[(size_t) k] = embed(t[k]);
            const int now = ++at_once;
            for (int m = most; now > m && !most.compare_exchange_weak(m, now);) {}
            if (sleep_us > 0) std::this_thread::sleep_for(std::chrono::microseconds((int) ((i * 7 + (uint64_t) stage * 5) % 4) * sleep_us));
            toy.forward(rows, false);
            --at_once;
            pos = at + c.rows;
            if (c.save) { std::lock_guard<std::mutex> lk(mu); saved_at[pos] = toy.state; }
            std::memcpy(slot(ends.out), rows.data(), rows.size() * sizeof(Row));
            ahead_publish(out, i, at, c.rows);
            return true;
        });
        return true;
    }
    std::mutex mu;
    std::map<int64_t, std::vector<uint32_t>> saved_at;
    bool ahead_end(std::string& err) override { return ahead.end(err); }
    // windows started ahead: `cur` is the last window, `before` the one it was started upon
    struct Win { int64_t pos0 = 0; int rows = 0; bool open = false; } cur, before;
    std::vector<uint32_t> kept_state;
    std::vector<std::vector<Row>> kept_pending;
    std::atomic<int> refuse_window{-1};
    PipeRunner pipe;
    bool pipe_begin(int64_t pos0, std::string& err) override {
        if (pos0 != pos) { err = "stands elsewhere"; return false; }
        cur = before = Win{};
        void* first = region.slot(mark_slot(0));
        pipe.start(*this, pipe_cmds(first), pipe_control(first), stage ? pipe_hop(region.slot(mark_slot(ends.in))) : nullptr, pipe_hop(region.slot(mark_slot(ends.out))));
        return true;
    }
    bool pipe_end(std::string& err) override { return pipe.end(err); }
    bool pipe_run(uint64_t w, const int32_t* tok, int rows, int64_t pos0, bool ahead_of, std::string& err) override {
        if (refuse_window == (int) w) { err = "refused for the test"; return false; }
        if (ahead_of) { kept_state = toy.state; kept_pending = toy.pending; }
        else if (cur.open) { err = "the window before is still open"; return false; }
        if (cur.open) { toy.commit(cur.rows); pos = cur.pos0 + cur.rows; }
        if (pos0 != pos) { err = "does not continue"; return false; }
        before = cur;
        cur = {pos0, rows, rows > 1};
        auto slot = [&](int hop) { return region.slot(w % 2 ? prompt_slot(hop) : window_slot(hop)); };
        std::vector<Row> v((size_t) rows);
        if (stage) std::memcpy(v.data(), slot(ends.in), v.size() * sizeof(Row));
        else for (int t = 0; t < rows; ++t) v[(size_t) t] = embed(tok[t]);
        const int now = ++at_once;
        for (int m = most; now > m && !most.compare_exchange_weak(m, now);) {}
        if (sleep_us > 0) std::this_thread::sleep_for(std::chrono::microseconds((int) ((w * 7 + (uint64_t) stage * 5) % 4) * sleep_us));
        toy.forward(v, rows > 1);
        --at_once;
        if (rows == 1) pos += 1;
        std::memcpy(slot(ends.out), v.data(), v.size() * sizeof(Row));
        return true;
    }
    bool pipe_commit(int n, std::string& err) override {
        if (!cur.open) { err = "nothing is open"; return n == 1 && cur.rows == 1; }
        toy.commit(n);
        pos = cur.pos0 + n;
        cur.open = false;
        return true;
    }
    bool pipe_undo(int n, std::string& err) override {
        toy.state = kept_state;
        toy.pending = kept_pending;
        cur = before;
        if (cur.rows > 1) { cur.open = true; return pipe_commit(n, err); }
        pos = cur.pos0 + n;
        return true;
    }
    std::map<int64_t, std::pair<int64_t, std::vector<uint32_t>>> chats;
    bool chat_park(int64_t id, int64_t, int64_t n, const std::vector<int64_t>& lens, int64_t& bytes, std::string& err) override {
        if (n != pos || lens.empty()) { err = "stands elsewhere"; return false; }
        chats[id] = {n, toy.state};
        bytes = 100 + stage;
        return true;
    }
    bool chat_resume(int64_t id, int64_t, int64_t n, std::string& err) override {
        auto it = chats.find(id);
        if (it == chats.end() || it->second.first != n) { err = "not kept"; return false; }
        toy.state = it->second.second;
        pos = n;
        if (stage > 0) ends.reader.resync(static_cast<HandoffMark*>(region.slot(mark_slot(ends.in))));
        return true;
    }
    bool chat_keep(const std::vector<int64_t>& ids, int64_t& a, int64_t& r, std::string&) override {
        for (auto it = chats.begin(); it != chats.end();) it = std::find(ids.begin(), ids.end(), it->first) == ids.end() ? chats.erase(it) : std::next(it);
        a = 2; r = 5 + stage;
        return true;
    }
    bool images(FrontImages&, std::string& err) override { err = "no images"; return false; }
    bool pl_run(int, int, const int32_t*, int64_t, std::string& err) override { err = "no"; return false; }
    bool pl_commit(int, int, std::string& err) override { err = "no"; return false; }
    bool pl_undo(int, std::string& err) override { err = "no"; return false; }
};

/// The host: the last layers and the loop.  With no workers it is the whole model.
struct Host {
    std::vector<std::unique_ptr<ToyWorker>> workers;
    std::vector<std::thread> threads;
    std::vector<int> fds;
    SharedRegion region;
    StageChain chain;
    std::unique_ptr<Toy> toy;
    Ends ends;
    int64_t pos = 0;
    std::string err;

    explicit Host(const std::vector<int>& cut) {
        std::vector<StageRange> r;
        if (cut.empty()) { toy = std::make_unique<Toy>(0, kLayers); return; }
        CHECK(split_layers(kLayers, cut, r, err));
        const int n = (int) r.size();
        CHECK(SharedRegion::create(chain_slots(n, kRows, kChunk, sizeof(Row)), region, err));
        for (int s = 0; s + 1 < n; ++s) {
            int p[2];
            CHECK(::socketpair(AF_UNIX, SOCK_STREAM, 0, p) == 0);
            workers.push_back(std::make_unique<ToyWorker>(r[(size_t) s].begin, r[(size_t) s].end, s));
            ToyWorker* w = workers.back().get();
            threads.emplace_back([w, fd = p[1]] { std::string e; (void) serve_front(fd, *w, e); ::close(fd); });
            fds.push_back(p[0]);
            chain.add(p[0], 5000);
            LinkIdentity id;
            id.model_fingerprint = 5; id.n_layers = kLayers; id.layer_begin = r[(size_t) s].begin; id.layer_end = r[(size_t) s].end;
            id.stage = s; id.n_stages = n; id.hc = 1; id.n_embd = kWidth; id.max_rows = kRows; id.chunk_rows = kChunk; id.max_context = 4096;
            id.build_id = "test";
            CHECK(chain.worker((size_t) s).hello(id, region, err));
        }
        toy = std::make_unique<Toy>(r.back().begin, r.back().end);
        ends.region = &region; ends.in = n - 2;
    }
    ~Host() { for (int f : fds) ::close(f); for (auto& t : threads) t.join(); }

    bool forward(const std::vector<int32_t>& tok, bool check, std::vector<int32_t>& out) {
        const int T = (int) tok.size();
        const bool window = check || T == 1;
        std::vector<Row> rows((size_t) T);
        if (chain.workers() == 0) for (int t = 0; t < T; ++t) rows[(size_t) t] = embed(tok[(size_t) t]);
        else if (!chain.step(tok.data(), T, pos, check, err) || !ends.take(rows, pos, window, err)) return false;
        toy->forward(rows, check);
        out.clear();
        for (const Row& r : rows) out.push_back(choose(r));
        if (!check) pos += T;
        return true;
    }
    bool commit(int n) { toy->commit(n); pos += n; return chain.commit(n, err); }
    /// All of `tok` in chunks of the given sizes, read ahead.  `stop_after`: the host stops after that many chunks.
    bool read_ahead(const std::vector<int32_t>& tok, const std::vector<AheadChunk>& chunks, std::vector<int32_t>& out, int stop_after = -1) {
        const int hop = ends.in;
        for (int h = 0; h <= hop; ++h) *ahead_ring(region.slot(mark_slot(h))) = AheadRing{};
        AheadControl* ctl = ahead_control(region.slot(mark_slot(0)));
        *ctl = AheadControl{};
        if (!chain.ahead_begin(chunks, tok.data(), pos, err)) return false;
        AheadRing* r = ahead_ring(region.slot(mark_slot(hop)));
        for (uint64_t i = 0; i < chunks.size() && (int) i != stop_after; ++i) {
            std::vector<Row> rows((size_t) chunks[i].rows);
            if (!ahead_wait([&] { return ahead_ready(r, i); }, [&] { return ahead_stopped(ctl) || chain.hung_up(); })) break;
            CHECK(ahead_is(r, i, pos, chunks[i].rows));
            std::memcpy(rows.data(), region.slot(i % 2 ? prompt_slot_b(hop) : prompt_slot(hop)), rows.size() * sizeof(Row));
            ahead_taken(r, i);
            toy->forward(rows, false);
            pos += chunks[i].rows;
            out.clear();
            for (const Row& x : rows) out.push_back(choose(x));
            if (chunks[i].save) CHECK(chain.snapshot(1, pos, {pos}, err));
        }
        if (stop_after >= 0) ahead_stop(ctl);
        return chain.ahead_end(err);
    }
    /// Write `count` tokens after `y` with windows started ahead.  Drafts and guesses are the right tokens (`truth`), some of
    /// them spoiled.  `out`: what was written.
    struct Rnd { uint32_t s; uint32_t operator()(uint32_t n) { s = s * 1664525u + 1013904223u; return (s >> 8) % n; } };
    bool write_ahead(const std::vector<int32_t>& truth, uint32_t seed, int spoil, std::vector<int32_t>& out, int* right = nullptr, int* wrong = nullptr) {
        const int hop = ends.in;
        void* first = region.slot(mark_slot(0));
        std::vector<PipeHop*> hops;
        for (int h = 0; h <= hop; ++h) hops.push_back(pipe_hop(region.slot(mark_slot(h))));
        PipeControl* ctl = pipe_control(first);
        PipeSender tx;
        tx.begin(pipe_cmds(first), ctl, hops);
        if (!chain.pipe_begin(pos, err)) return false;
        Rnd rnd{seed};
        out.assign(1, truth[0]);
        std::vector<int32_t> cur, next;
        // rows of truth from index `at` on, each spoiled now and then
        auto window = [&](size_t at) {
            std::vector<int32_t> v;
            for (int k = 0, n = 1 + (int) rnd(kRows); k < n && at + (size_t) k < truth.size(); ++k) v.push_back(rnd(100) < (uint32_t) spoil ? truth[at + (size_t) k] + 1 : truth[at + (size_t) k]);
            return v;
        };
        bool ok = true;
        while (ok && out.size() < truth.size()) {
            const size_t at = out.size() - 1;
            uint64_t w = tx.win();
            if (cur.empty()) { cur = window(at); cur[0] = truth[at]; w = tx.run(cur.data(), (int) cur.size(), pos, false); }
            next.clear();
            if (at + cur.size() < truth.size() && rnd(4) != 0) {
                next = window(at + cur.size());
                (void) tx.run(next.data(), (int) next.size(), pos + (int64_t) cur.size(), true);
            }
            if (!pipe_wait([&] { return pipe_ready(hops.back(), w); }, [&] { return pipe_load(&ctl->stop) != 0 || chain.hung_up(); })) { ok = false; break; }
            const PipeHop::Buffer& b = hops.back()->b[w % 2];
            CHECK(b.pos0 == pos && b.rows == (int) cur.size());
            std::vector<Row> rows(cur.size());
            std::memcpy(rows.data(), region.slot(w % 2 ? prompt_slot(hop) : window_slot(hop)), rows.size() * sizeof(Row));
            pipe_taken(hops.back(), w);
            toy->forward(rows, true);
            size_t n = 1;
            while (n < cur.size() && choose(rows[n - 1]) == cur[n]) ++n;
            const int32_t bonus = choose(rows[n - 1]);
            toy->commit((int) n);
            pos += (int64_t) n;
            for (size_t k = 1; k < n; ++k) out.push_back(cur[k]);
            out.push_back(bonus);
            const bool good = !next.empty() && n == cur.size() && bonus == next[0] && out.size() < truth.size();
            if (!next.empty() && right) ++*(good ? right : wrong);
            if (good) { cur = next; continue; }
            if (!next.empty()) { tx.undo((int) n); pipe_taken(hops.back(), tx.win()); }
            else tx.commit((int) n);
            cur.clear();
        }
        if (ok) tx.end();
        const bool ended = chain.pipe_end(err);
        return ok && ended;
    }
    bool reset() {
        toy->reset(); pos = 0;
        if (chain.workers()) ends.reader.resync(static_cast<HandoffMark*>(region.slot(mark_slot(ends.in))));
        return chain.session(SessionOp::Reset, 0, 0, err);
    }
};

/// One conversation: two prompts, answers with good and bad drafts, and a return to the first checkpoint.
std::vector<int32_t> talk(Host& h, bool drafts) {
    std::vector<int32_t> all, out;
    CHECK(h.reset());
    std::vector<int32_t> live;
    auto read = [&](int n, int seed) {
        for (int o = 0; o < n;) {
            const int T = std::min(kChunk, n - o);
            std::vector<int32_t> c;
            for (int t = 0; t < T; ++t) c.push_back((seed * 31 + (o + t) * 7) % 50);
            CHECK(h.forward(c, false, out));
            live.insert(live.end(), c.begin(), c.end());
            o += T;
        }
    };
    auto write = [&](int n) {
        int32_t y = out.back();
        for (int made = 0, w = 0; made < n; ++w) {
            const int T = drafts ? 1 + (w * 5) % kRows : 1;
            if (T == 1) { CHECK(h.forward({y}, false, out)); live.push_back(y); all.push_back(y); y = out[0]; ++made; continue; }
            // drafts: the true continuation up to a point that moves, a wrong token there (from a copy of the model in one piece)
            std::vector<int32_t> win{y};
            Host oracle({});
            std::vector<int32_t> o2;
            CHECK(oracle.reset() && oracle.forward(live, false, o2));
            for (int k = 1; k < T; ++k) {
                CHECK(oracle.forward({win.back()}, false, o2));
                win.push_back(k == 1 + w % T ? (o2[0] + 1) % 50 : o2[0]);
            }
            CHECK(h.forward(win, true, out));
            int acc = 0;
            while (acc + 1 < T && out[(size_t) acc] == win[(size_t) acc + 1]) ++acc;
            acc = std::min(acc, n - made - 1);
            CHECK(h.commit(acc + 1));
            for (int k = 0; k <= acc; ++k) { live.push_back(win[(size_t) k]); all.push_back(win[(size_t) k]); ++made; }
            y = out[(size_t) acc];
        }
    };
    read(70, 1);
    const int64_t key = token_key(live.data(), (int64_t) live.size()), n = (int64_t) live.size();
    CHECK(h.chain.snapshot(key, n, {n}, h.err));
    const auto saved = h.toy->state;
    const auto saved_live = live;
    const auto saved_out = out;
    write(40);
    read(33, 2);
    write(20);
    CHECK(h.chain.session(SessionOp::Restore, key, n, h.err));   // back to the first prompt's end
    if (h.chain.workers()) h.ends.reader.resync(static_cast<HandoffMark*>(h.region.slot(mark_slot(h.ends.in))));
    h.toy->state = saved; h.pos = n; live = saved_live; out = saved_out;
    read(1, 3);
    write(25);
    return all;
}

void test_same_output() {
    Host one({});
    const auto want = talk(one, false);
    CHECK(want.size() == 85);
    CHECK(talk(one, true) == want);
    for (const std::vector<int>& cut : {std::vector<int>{1}, {4}, {8}, {2, 3}, {1, 1, 1}, {3, 5}}) {
        Host h(cut);
        CHECK(talk(h, false) == want);
        CHECK(talk(h, true) == want);
    }
}

void test_failures() {
    Host h({2, 3});
    std::vector<int32_t> out;
    CHECK(h.reset() && h.forward({1, 2, 3}, false, out));
    h.workers[1]->refuse_next = true;   // stage 0 has run and published, stage 1 refuses
    CHECK(!h.forward({4}, false, out) && h.err.find("stage 1: refused") == 0 && !h.chain.broken());
    CHECK(!h.forward({4}, false, out));   // without a reset the stages stand at different positions: refused, not wrong
    CHECK(h.reset() && h.forward({1, 2, 3}, false, out) && h.forward({4}, false, out));
    CHECK(h.forward({5, 6}, true, out));
    CHECK(!h.forward({7}, false, out) && h.err.find("waiting for its commit") != std::string::npos);
    CHECK(h.commit(1));
    CHECK(!h.commit(1));                // nothing open: the first worker says so
    CHECK(h.reset());
    CHECK(!h.chain.session(SessionOp::Restore, 9, 3, h.err) && !h.chain.broken());   // unknown checkpoint
}

void test_read_ahead() {
    std::vector<AheadChunk> chunks;
    std::vector<int32_t> tok;
    for (int i = 0; i < 40; ++i) {
        chunks.push_back({1 + (i * 11) % kChunk, i % 5 == 4 ? 1 : 0});
        for (int k = 0; k < chunks.back().rows; ++k) tok.push_back((int32_t) (tok.size() * 13 % 50));
    }
    auto serial = [&](Host& h, std::vector<int32_t>& out) {
        size_t at = 0;
        for (const auto& c : chunks) {
            if (!h.forward(std::vector<int32_t>(tok.begin() + (long) at, tok.begin() + (long) at + c.rows), false, out)) return false;
            at += (size_t) c.rows;
        }
        return true;
    };
    std::vector<int32_t> want, more, out;
    Host one({});
    CHECK(one.reset() && serial(one, want) && one.forward({3, 4, 5}, false, more));
    for (const std::vector<int>& cut : {std::vector<int>{4}, {2, 3}, {1, 1, 1}, {1, 2, 1, 2}})
        for (const int us : {0, 300}) {
            Host h(cut);
            for (auto& w : h.workers) w->sleep_us = us;
            ToyWorker::most = 0;
            CHECK(h.reset() && h.read_ahead(tok, chunks, out) && out == want);
            CHECK(us == 0 || cut.size() < 2 || ToyWorker::most > 1);   // the workers did work at the same time
            for (auto& w : h.workers) CHECK(w->parts.size() == 8 && w->pos == h.pos);
            CHECK(h.forward({3, 4, 5}, false, out) && out == more);     // ordinary steps go on after it
            CHECK(h.reset() && h.read_ahead(tok, chunks, out, 7) && !h.chain.broken());   // a stop
            CHECK(h.reset() && h.read_ahead(tok, chunks, out) && out == want);
            CHECK(h.chain.session(SessionOp::Reset, 0, 0, h.err));
            for (size_t s = 0; s < h.workers.size(); ++s) {             // each stage fails once
                h.workers[s]->refuse_chunk = 9;
                CHECK(h.reset() && !h.read_ahead(tok, chunks, out) && h.err == "stage " + std::to_string(s) + ": refused for the test");
                h.workers[s]->refuse_chunk = -1;
                CHECK(h.reset() && h.read_ahead(tok, chunks, out) && out == want);
            }
        }
    {   // the host goes away in the middle
        Host h({2, 3});
        for (auto& w : h.workers) w->sleep_us = 2000;
        CHECK(h.reset());
        for (int k = 0; k < 2; ++k) { *ahead_ring(h.region.slot(mark_slot(k))) = AheadRing{}; }
        CHECK(h.chain.ahead_begin(chunks, tok.data(), 0, h.err));
    }
    Host h({2, 3});
    CHECK(h.reset() && !h.chain.ahead_end(h.err) && h.err.find("no prompt is read ahead") != std::string::npos);
    CHECK(!h.chain.ahead_begin({{kChunk + 1, 0}}, tok.data(), 0, h.err) && h.err.find("bad prompt plan") != std::string::npos);
    CHECK(!h.chain.ahead_begin({{8, 0}}, tok.data(), 4090, h.err) && !h.chain.broken());
}

void test_write_ahead() {
    const std::vector<int32_t> prompt = {4, 8, 15, 16, 23, 42};
    std::vector<int32_t> truth, more, out;
    Host one({});
    CHECK(one.reset() && one.forward(prompt, false, out));
    truth.assign(1, out.back());
    for (int i = 0; i < 400; ++i) { CHECK(one.forward({truth.back()}, false, out)); truth.push_back(out.back()); }
    CHECK(one.forward({3, 4, 5}, false, more));
    for (const std::vector<int>& cut : {std::vector<int>{4}, {2, 3}, {1, 1, 1}, {1, 2, 1, 2}}) {
        Host h(cut);
        for (const int us : {0, 100})
            for (const int spoil : {0, 8, 40, 100}) {
                for (auto& w : h.workers) w->sleep_us = us;
                ToyWorker::most = 0;
                int right = 0, wrong = 0;
                CHECK(h.reset() && h.forward(prompt, false, out) && h.write_ahead(truth, (uint32_t) (us + spoil + 1), spoil, out, &right, &wrong));
                out.resize(std::min(out.size(), truth.size()));
                CHECK(out == truth);
                CHECK(spoil == 0 ? wrong == 0 && right > 20 : wrong > 5 && (spoil < 100 || right == 0));
                CHECK(us == 0 || cut.size() < 2 || spoil > 8 || ToyWorker::most > 1);
                long skipped = 0;
                for (auto& w : h.workers) { CHECK(w->pos == h.pos || out.size() != truth.size()); skipped += w->pipe.skipped; }
                CHECK(skipped <= wrong * (long) h.workers.size());
                CHECK(h.reset() && h.forward(prompt, false, out) && out.back() == truth[0]);   // ordinary steps go on after it
            }
        for (size_t s = 0; s < h.workers.size(); ++s) {
            h.workers[s]->refuse_window = 9;
            CHECK(h.reset() && h.forward(prompt, false, out) && !h.write_ahead(truth, 5, 8, out) && h.err == "stage " + std::to_string(s) + ": refused for the test");
            h.workers[s]->refuse_window = -1;
            CHECK(h.reset() && h.forward(prompt, false, out) && h.write_ahead(truth, 5, 8, out));
        }
    }
    {   // the state after it is the state of plain writing
        Host h({2, 3});
        CHECK(h.reset() && h.forward(prompt, false, out));
        std::vector<int32_t> t = truth;
        t.resize(300);
        CHECK(h.write_ahead(t, 77, 10, out) && out.size() >= t.size());
        std::vector<int32_t> a, b;
        CHECK(one.reset() && one.forward(prompt, false, a));
        for (size_t i = 0; i + 1 < out.size(); ++i) CHECK(one.forward({out[i]}, false, a));
        CHECK(h.pos == one.pos && one.forward({3, 4, 5}, false, a) && h.forward({3, 4, 5}, false, b) && a == b);
    }
    {   // the host goes away in the middle
        Host h({2, 3});
        for (auto& w : h.workers) w->sleep_us = 1000;
        void* first = h.region.slot(mark_slot(0));
        PipeSender tx;
        CHECK(h.reset());
        tx.begin(pipe_cmds(first), pipe_control(first), {pipe_hop(h.region.slot(mark_slot(0))), pipe_hop(h.region.slot(mark_slot(1)))});
        CHECK(h.chain.pipe_begin(0, h.err));
        (void) tx.run(prompt.data(), 5, 0, false);
        (void) tx.run(prompt.data(), 3, 5, true);
    }
}

void test_chats() {
    Host h({2, 3});
    std::vector<int32_t> out, want;
    int64_t bytes = 0, a = 0, r = 0;
    CHECK(h.reset() && h.forward({1, 2, 3, 4, 5}, false, out));
    CHECK(!h.chain.chat_park(7, 1, 4, {4}, bytes, h.err) && h.err == "stage 0: stands elsewhere");
    CHECK(h.chain.chat_park(7, 1, 5, {3, 5}, bytes, h.err) && bytes == 201);
    const auto state = h.toy->state;
    CHECK(h.forward({9, 8}, false, want));
    CHECK(h.reset() && h.forward({6, 6, 6}, false, out) && h.chain.chat_park(8, 1, 3, {3}, bytes, h.err));
    CHECK(h.forward({6, 7}, true, out) && !h.chain.chat_park(9, 1, 3, {3}, bytes, h.err) && h.err.find("waiting for its commit") != std::string::npos);
    CHECK(h.chain.chat_resume(7, 1, 5, h.err));    // (it also ends the open window)
    h.ends.reader.resync(static_cast<HandoffMark*>(h.region.slot(mark_slot(h.ends.in))));
    h.toy->state = state; h.pos = 5;
    CHECK(h.forward({9, 8}, false, out) && out == want);
    CHECK(h.chain.chat_keep({8}, a, r, h.err) && a == 4 && r == 11 && h.workers[0]->chats.size() == 1 && h.workers[1]->chats.size() == 1);
    CHECK(!h.chain.chat_resume(7, 1, 5, h.err) && !h.chain.chat_resume(8, 1, 0, h.err) && !h.chain.broken());
    CHECK(!h.chain.chat_keep(std::vector<int64_t>(kLinkMaxKeep + 1), a, r, h.err) && !h.chain.broken());
}

void test_layers_and_marks() {
    std::vector<StageRange> r;
    std::string err;
    CHECK(split_layers(40, {13}, r, err) && r.size() == 2 && r[0].end == 13 && r[1].begin == 13 && r[1].end == 40);
    CHECK(split_layers(40, {8, 16}, r, err) && r.size() == 3 && r[1].begin == 8 && r[1].end == 24 && r[2].size() == 16);
    CHECK(!split_layers(40, {40}, r, err) && !split_layers(40, {0}, r, err) && !split_layers(40, {}, r, err) && !split_layers(40, {20, 20}, r, err));
    const auto s = chain_slots(3, 8, 2048, 36864);
    CHECK(s.size() == 8 && s[window_slot(1)] == 294912 && s[prompt_slot(1)] == 75497472 && s[mark_slot(0)] == 4096 && s[prompt_slot_b(1)] == 75497472);
    HandoffMark m{};
    MarkReader rd;
    CHECK(!rd.take(&m, 0, 4, true, err));
    publish_mark(&m, 0, 4, true);
    CHECK(!rd.take(&m, 0, 4, false, err) && !rd.take(&m, 1, 4, true, err) && !rd.take(&m, 0, 5, true, err) && rd.take(&m, 0, 4, true, err));
    CHECK(!rd.take(&m, 0, 4, true, err));   // the same rows twice
    publish_mark(&m, 4, 1, true);
    publish_mark(&m, 5, 1, true);
    CHECK(!rd.take(&m, 5, 1, true, err));   // one step missed
    rd.resync(&m);
    publish_mark(&m, 0, 9, false);
    CHECK(rd.take(&m, 0, 9, false, err));
}

void test_identity_words() {
    LinkIdentity a;
    a.model_fingerprint = 1; a.n_layers = 40; a.layer_end = 13; a.hc = 3; a.n_embd = 3072; a.max_rows = 8; a.chunk_rows = 2048; a.max_context = 1000;
    LinkIdentity b = a;
    std::string why;
    CHECK(a == b && a.valid(why) && a.difference(b).empty());
    b.chunk_rows = 1024;
    CHECK(a != b && a.difference(b) == "chunk_rows: 2048 here, 1024 there");
    b = a; b.build_id = "x"; CHECK(a.difference(b).find("build_id") == 0);
    b = a; b.stage = 1; CHECK(!b.valid(why));                 // the last stage is the host
    b.n_stages = 3; CHECK(!b.valid(why));                     // a later worker does not start at layer 0
    b.layer_begin = 4; CHECK(b.valid(why));
    CHECK(file_fingerprint("/nonexistent") == 0);
}

void test_worker_environment() {
    std::string err;
    ::setenv("MIXED_TEST_OLD", "host", 1);
    WorkerProcess w;
    CHECK(WorkerProcess::launch("/bin/sh", {"-c", "test \"$MIXED_TEST_OLD$MIXED_TEST_NEW$HOME\" = \"worker7$0\"", ::getenv("HOME") ? ::getenv("HOME") : ""}, 5000, w, err,
                                {{"MIXED_TEST_OLD", "worker"}, {"MIXED_TEST_NEW", "7"}}));
    CHECK(w.finish(err));
}
} // namespace

/// The drafter's ring: every command in order and with its own rows, sleep and wake, a lost and a silent drafter.
void test_draft_link() {
    std::string err;
    const DraftLayout lay{16, 600};
    SharedRegion region;
    CHECK(SharedRegion::create(lay.slots(30000), region, err) && region.slot_bytes(2) == 30000);
    const DraftMemory mem(region, lay);
    int sock[2] = {-1, -1};
    CHECK(::socketpair(AF_UNIX, SOCK_STREAM, 0, sock) == 0);
    std::vector<int64_t> kept;            // the drafter's: token and row of every cell
    std::vector<uint8_t> state;
    long wrong = 0, steps = 0;
    std::atomic<bool> silent{false};
    std::thread drafter([&] {
        draft_serve(mem, sock[1], [&](DraftCmd& c) {
            const int32_t* tok = mem.tokens(c);
            const uint8_t* rows = mem.rows(c.seq, c.large);
            while (silent.load()) std::this_thread::sleep_for(std::chrono::milliseconds(1));
            switch ((DraftOp) c.op) {
                case DraftOp::Cells:
                    kept.resize((size_t) c.mpos);
                    for (int64_t i = 0; i < c.n; ++i) {
                        int64_t v = 0;
                        std::memcpy(&v, rows + i * 16, 8);
                        wrong += v != tok[i] * 7 + c.mpos + i;
                        kept.push_back(tok[i]);
                    }
                    break;
                case DraftOp::Step: ++steps; c.r_tok = (int32_t) (kept.at((size_t) c.cell) + c.kind); c.r_prob = 0.5f; break;
                case DraftOp::Save: state.assign((size_t) c.n, (uint8_t) (c.pos & 255)); std::memcpy(mem.large[c.large], state.data(), state.size()); break;
                case DraftOp::Load: state.assign(mem.large[c.large], mem.large[c.large] + c.n); break;
                default: break;
            }
        });
    });
    DraftSender tx;
    CHECK(!tx.alive());
    tx.begin(mem, sock[0], 300);
    std::vector<int32_t> all;
    uint32_t x = 7;
    auto rnd = [&](uint32_t n) { x = x * 1664525u + 1013904223u; return (x >> 8) % n; };
    for (int round = 0; round < 3000; ++round) {
        if (round % 700 == 699) std::this_thread::sleep_for(std::chrono::milliseconds(60));   // it falls asleep
        const int n = round % 10 == 0 ? 1 + (int) rnd(600) : 1 + (int) rnd(kDrafterRows);
        DraftCmd* c = tx.next(DraftOp::Cells);
        CHECK(c != nullptr);
        if (c == nullptr) break;
        if (n > kDrafterRows) CHECK(tx.take_large(*c));
        int32_t* tok = c->large < 0 ? c->tok : reinterpret_cast<int32_t*>(mem.large[c->large]);
        c->n = n;
        c->mpos = (int64_t) all.size();
        for (int i = 0; i < n; ++i) {
            tok[i] = (int32_t) rnd(100000);
            const int64_t v = tok[i] * 7 + c->mpos + i;
            std::memcpy(tx.rows(*c) + i * 16, &v, 8);
            all.push_back(tok[i]);
        }
        tx.send();
        for (int d = 0; d < (int) rnd(4); ++d) {
            c = tx.next(DraftOp::Step);
            const size_t at = rnd((uint32_t) all.size());
            c->cell = (int64_t) at;
            c->kind = d;
            tx.send();
            const DraftCmd* r = tx.finish();
            CHECK(r != nullptr && r->r_tok == all[at] + d && r->r_prob == 0.5f);
        }
        if (rnd(8) == 0) all.resize(all.size() - rnd((uint32_t) std::min<size_t>(all.size(), 50)));   // drafts that were wrong
    }
    CHECK(tx.finish() != nullptr && wrong == 0 && steps > 1000 && kept.size() >= all.size());
    DraftCmd* c = tx.next(DraftOp::Save);
    CHECK(tx.take_large(*c));
    c->n = 30000;
    c->pos = 77;
    tx.send();
    const DraftCmd* r = tx.finish();
    CHECK(r != nullptr && mem.large[r->large][0] == 77 && mem.large[r->large][29999] == 77);
    c = tx.next(DraftOp::Load);
    CHECK(tx.take_large(*c));
    std::memset(mem.large[c->large], 9, 30000);
    c->n = 30000;
    tx.send();
    CHECK(tx.finish() != nullptr && state.size() == 30000 && state[29999] == 9);
    // silent: the host gives up once, and everything after that returns at once
    silent.store(true);
    CHECK(tx.next(DraftOp::Note) != nullptr);
    tx.send();
    const double t0 = draft_ms();
    CHECK(tx.finish() == nullptr && !tx.alive() && tx.why() == "no reply in time" && draft_ms() - t0 > 250 && draft_ms() - t0 < 2000);
    CHECK(tx.next(DraftOp::Step) == nullptr && tx.finish() == nullptr);
    silent.store(false);
    // it ends when the host closes the socket, also in its sleep; and a drafter that has ended is noticed
    std::this_thread::sleep_for(std::chrono::milliseconds(60));
    (void) ::shutdown(sock[0], SHUT_RDWR);
    drafter.join();
    std::memset(region.slot(0), 0, SharedRegion::kPage);
    int two[2] = {-1, -1};
    CHECK(::socketpair(AF_UNIX, SOCK_STREAM, 0, two) == 0);
    tx.begin(mem, two[0], 60000);
    (void) ::close(two[1]);
    CHECK(tx.next(DraftOp::Note) != nullptr);
    tx.send();
    CHECK(tx.finish() == nullptr && tx.why() == "it has ended");
    for (int fd : {sock[0], sock[1], two[0]}) (void) ::close(fd);
}

int main() {
    test_layers_and_marks();
    test_identity_words();
    test_worker_environment();
    test_same_output();
    test_failures();
    test_read_ahead();
    test_chats();
    test_write_ahead();
    test_draft_link();
    std::printf("stage chain: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed ? 1 : 0;
}
