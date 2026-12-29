// The stage chain without a GPU (stage_chain.hpp): a toy model whose layers carry state, run once in one piece and once
// cut into two and three stages that talk over real sockets and shared memory.  Every token must come out the same.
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

struct ToyWorker : FrontBackend {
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

int main() {
    test_layers_and_marks();
    test_identity_words();
    test_worker_environment();
    test_same_output();
    test_failures();
    test_read_ahead();
    test_chats();
    std::printf("stage chain: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed ? 1 : 0;
}
