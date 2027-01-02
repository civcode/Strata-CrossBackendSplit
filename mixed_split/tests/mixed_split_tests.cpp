#include <cstdlib>
#include <fstream>
// CPU tests of the mixed-split seam: shared hand-off memory, the front link, and the worker process.
// Usage: mixed_split_tests <absolute path of mixed_split_mock_worker>

#include "stub_backend.hpp"
#include "strata/mixed_split/cache_budget.hpp"
#include "strata/mixed_split/keep_awake.hpp"
#include "strata/mixed_split/settings.hpp"
#include "strata/mixed_split/row_check.hpp"
#include "strata/mixed_split/front_placement.hpp"
#include "strata/mixed_split/front_runner.hpp"
#include "strata/mixed_split/worker_process.hpp"
#include "strata/mixed_split/prompt_plan.hpp"
#include "strata/mixed_split/finite_check.hpp"
#include "strata/mixed_split/swap_copy.hpp"
#include "strata/program/conv_cache.hpp"   // the host's checkpoint retention (vanilla, header only): test_session_retention

#include <atomic>
#include <chrono>
#include <functional>
#include <limits>
#include <memory>
#include <random>

#include <cstdio>
#include <cstring>
#include <sys/socket.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

using namespace strata::mixed_split;
using strata::mixed_split::test::StubBackend;
using strata::mixed_split::test::test_identity;

static int g_failed = 0;
#define CHECK(cond) \
    do { \
        if (!(cond)) { \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            ++g_failed; \
        } \
    } while (0)

namespace {

struct Pair {
    int host = -1, worker = -1;
    Pair() {
        int p[2];
        if (::socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, p) == 0) { host = p[0]; worker = p[1]; }
    }
    ~Pair() {
        if (host >= 0) ::close(host);
        if (worker >= 0) ::close(worker);
    }
    void close_host() { if (host >= 0) ::close(host); host = -1; }
    void close_worker() { if (worker >= 0) ::close(worker); worker = -1; }
};

bool make_region(SharedRegion& r) {
    std::string err;
    // slot 0: hand-off rows, slot 1: the ready word (64 bytes, as vanilla allocates it)
    return SharedRegion::create({8 * sizeof(float) * 16, 64}, r, err);
}

void test_front_placement() {
    // pipelined (report 0138): the sibling too; a host on the sibling keeps report 0093's rule
    CHECK(front_host_core(2, "", {}) == "sibling");
    CHECK(front_host_core(1, "first", {}) == "sibling");
    CHECK(front_host_core(2, "last", {}) == "sibling");
    CHECK(front_host_core(2, "sibling", {}) == "last");
    CHECK(front_host_core(2, "first", {"--host-core", "sibling"}).empty());
    CHECK(front_host_core(2, "first", {"--pool-workers", "4"}) == "sibling");
    // serial (report 0135): the first core's sibling, unless the host is there or the front stage is placed
    CHECK(front_host_core(0, "", {}) == "sibling");
    CHECK(front_host_core(-1, "first", {}) == "sibling");
    CHECK(front_host_core(0, "last", {}) == "sibling");
    CHECK(front_host_core(0, "sibling", {}).empty());
    CHECK(front_host_core(0, "", {"--host-core", "first"}).empty());
    // the pool on the host pool cores' SMT siblings, from a sysfs copy
    char tmpl[] = "/tmp/front_placement_XXXXXX";
    const std::string root = ::mkdtemp(tmpl);
    auto put = [&](int cpu, const char* list) {
        const std::string d = root + "/devices/system/cpu/cpu" + std::to_string(cpu) + "/topology";
        CHECK(std::system(("mkdir -p '" + d + "'").c_str()) == 0);
        std::ofstream(d + "/thread_siblings_list") << list << "\n";
    };
    put(1, "1,17"); put(2, "2,18"); put(3, "3,19");
    CHECK(front_pool_cores({1, 2, 3}, {}, root) == "17,18,19");
    CHECK(front_pool_cores({1, 2, 3}, {"--pool-cores", "4-6"}, root).empty());
    CHECK(front_pool_cores({}, {}, root).empty());
    put(4, "4");                                    // SMT off on that core: nowhere to move
    CHECK(front_pool_cores({1, 4}, {}, root).empty());
    put(5, "5-6"); put(6, "5-6");                   // both siblings in the host's pool: no free sibling
    CHECK(front_pool_cores({5, 6}, {}, root).empty());
    CHECK(front_pool_cores({7}, {}, root).empty());  // unreadable
    CHECK(parse_cpu_list("3,19-20") == std::vector<int>({3, 19, 20}));
    CHECK(std::system(("rm -rf '" + root + "'").c_str()) == 0);
}

void test_shared_region() {
    SharedRegion a;
    std::string err;
    CHECK(SharedRegion::create({100, 8192, 64}, a, err));
    CHECK(a.valid() && a.slots() == 3);
    CHECK(a.bytes() == 4096 + 8192 + 4096);
    CHECK((static_cast<uint8_t*>(a.slot(1)) - static_cast<uint8_t*>(a.slot(0))) == 4096);
    CHECK((static_cast<uint8_t*>(a.slot(2)) - static_cast<uint8_t*>(a.slot(0))) == 4096 + 8192);
    CHECK(static_cast<uint8_t*>(a.slot(0))[0] == 0);
    std::memcpy(a.slot(2), "ready", 5);

    SharedRegion b;   // a second mapping of the same memory, as the other process has
    CHECK(SharedRegion::adopt(::dup(a.descriptor()), {100, 8192, 64}, b, err));
    CHECK(std::memcmp(b.slot(2), "ready", 5) == 0);
    static_cast<uint8_t*>(b.slot(0))[7] = 42;
    CHECK(static_cast<uint8_t*>(a.slot(0))[7] == 42);

    SharedRegion c;   // a slot table that does not match the descriptor is refused
    CHECK(!SharedRegion::adopt(::dup(a.descriptor()), {100, 8192}, c, err));
    CHECK(!c.valid());
    CHECK(!SharedRegion::create({}, c, err));
    CHECK(!SharedRegion::create({0}, c, err));
    CHECK(!SharedRegion::adopt(-1, {64}, c, err));
}

void test_link_round_trip() {
    Pair s;
    StubBackend backend;
    backend.check_identity = true;
    backend.expect = test_identity();
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });

    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    const int32_t toks[3] = {11, 22, 33};
    CHECK(!front.run(3, toks, 0, err));   // before the hello
    CHECK(front.hello(test_identity(), region, err));
    CHECK(!front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    const int32_t prompt[5] = {1, 2, 3, 4, 5};
    CHECK(front.prefill(prompt, 5, 0, true, err));
    CHECK(front.run(3, toks, 5, err));
    // the rows and the ready word the front stage wrote are visible through the host's own mapping
    uint32_t ready = 0;
    std::memcpy(&ready, region.slot(1), sizeof ready);
    CHECK(ready == 3);
    CHECK(static_cast<float*>(region.slot(0))[2] == 33.5f);
    CHECK(front.commit(2, err));
    CHECK(front.session(SessionOp::Snapshot, 7, 7, err));
    CHECK(front.shutdown(err));
    CHECK(front.broken());
    CHECK(!front.run(3, toks, 7, err));
    worker.join();
    CHECK(rc == 0);
    const std::vector<std::string> want = {"attach", "session 1 0 0", "prefill 5 0 last 5", "run 3 5 33", "commit 2",
                                           "session 3 7 7"};
    CHECK(backend.calls == want);
}

// The two-step accept the engine's worker uses: the region is mapped before the backend exists, a refused identity
// reaches the host as a failed hello, and an abandoned window lets the next one run.
void test_two_step_accept() {
    {
        Pair s;
        StubBackend backend;
        int rc = -1;
        std::string serr;
        std::thread worker([&] {
            LinkIdentity id;
            SharedRegion region;
            uint64_t seq = 0;
            if (front_accept(s.worker, id, region, seq, serr) != Recv::Ok) return;
            const bool same = id == test_identity() && region.valid() && region.slots() == 2;
            backend.region = std::move(region);
            if (!front_accept_reply(s.worker, seq, same, "identity mismatch", serr) || !same) return;
            rc = serve_front_greeted(s.worker, backend, id, serr);
        });
        SharedRegion region;
        CHECK(make_region(region));
        RemoteFrontStage front(s.host, 5000);
        std::string err;
        CHECK(front.hello(test_identity(), region, err));
        const int32_t toks[2] = {5, 6};
        CHECK(front.run(2, toks, 0, err));
        CHECK(!front.run(2, toks, 0, err));                        // the first window was neither committed nor dropped
        CHECK(front.session(SessionOp::Abandon, 0, 0, err));
        CHECK(front.run(2, toks, 0, err));
        CHECK(front.commit(2, err));
        CHECK(!front.session((SessionOp) ((int32_t) kLastSessionOp + 1), 0, 0, err));   // past the last operation
        CHECK(front.shutdown(err));
        worker.join();
        CHECK(rc == 0);
        const std::vector<std::string> want = {"run 2 0 6", "session 6 0 0", "run 2 0 6", "commit 2"};
        CHECK(backend.calls == want);
    }
    {
        Pair s;
        std::string serr;
        bool refused = false;
        std::thread worker([&] {
            LinkIdentity id;
            SharedRegion region;
            uint64_t seq = 0;
            if (front_accept(s.worker, id, region, seq, serr) != Recv::Ok) return;
            refused = front_accept_reply(s.worker, seq, false, "another model", serr);
        });
        SharedRegion region;
        CHECK(make_region(region));
        RemoteFrontStage front(s.host, 5000);
        std::string err;
        CHECK(!front.hello(test_identity(), region, err));
        CHECK(err.find("another model") != std::string::npos);
        CHECK(front.broken());
        worker.join();
        CHECK(refused);
    }
}

void test_fingerprint() {
    const std::string dir = "/tmp/strata-mixed-split-fp-" + std::to_string((long) ::getpid());
    CHECK(::mkdir(dir.c_str(), 0700) == 0);
    auto write = [&](const std::string& name, const std::string& text) {
        std::FILE* f = std::fopen((dir + "/" + name).c_str(), "wb");
        CHECK(f != nullptr);
        if (f) { std::fwrite(text.data(), 1, text.size(), f); std::fclose(f); }
    };
    write("index.txt", "blk.0.a 1\n");
    write("m.gguf", "12345");
    const uint64_t a = model_fingerprint(dir, {dir + "/m.gguf"});
    CHECK(a != 0 && a == model_fingerprint(dir, {dir + "/m.gguf"}));
    write("m.gguf", "123456");
    CHECK(a != model_fingerprint(dir, {dir + "/m.gguf"}));     // another model file
    write("m.gguf", "12345");
    write("index.txt", "blk.0.a 2\n");
    CHECK(a != model_fingerprint(dir, {dir + "/m.gguf"}));     // another pack
    CHECK(model_fingerprint(dir, {}) != model_fingerprint(dir, {dir + "/missing"}));
    (void) ::unlink((dir + "/index.txt").c_str());
    (void) ::unlink((dir + "/m.gguf").c_str());
    (void) ::rmdir(dir.c_str());
}

void test_link_rules() {
    Pair s;
    StubBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    const int32_t toks[9] = {1, 2, 3, 4, 5, 6, 7, 8, 9};
    CHECK(front.hello(test_identity(), region, err));
    CHECK(!front.commit(1, err));                 // no window
    CHECK(err == "no window to commit");
    CHECK(!front.broken());                       // a refused operation does not close the link
    CHECK(!front.run(9, toks, 0, err));           // more rows than the hand-off holds
    CHECK(!front.run(2, toks, 262143, err));      // past the context
    CHECK(front.run(2, toks, 0, err));
    CHECK(!front.run(2, toks, 2, err));           // the first window was not committed
    CHECK(!front.prefill(toks, 3, 2, false, err));
    CHECK(!front.commit(3, err));                 // more than the window
    CHECK(front.run(2, toks, 0, err) == false);   // the bad commit above did not clear the window
    CHECK(front.commit(2, err));
    backend.fail_next_run = true;                 // a backend failure reaches the host with its message
    CHECK(!front.run(1, toks, 2, err));
    CHECK(err == "stub run failure");
    CHECK(!front.broken());
    CHECK(front.run(1, toks, 2, err));
    CHECK(front.session(SessionOp::Rollback, 2, 0, err));   // a session operation drops the open window
    CHECK(front.run(1, toks, 2, err));
    CHECK(front.commit(1, err));
    CHECK(!front.session((SessionOp) 99, 0, 0, err));
    s.close_host();                               // the host goes away: the worker's loop ends cleanly
    worker.join();
    CHECK(rc == 0);
}

void test_identity_refused() {
    Pair s;
    StubBackend backend;
    backend.check_identity = true;
    backend.expect = test_identity();
    backend.expect.front_end = 16;   // the worker loaded another split
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    CHECK(!front.hello(test_identity(), region, err));
    CHECK(front.broken());
    CHECK(err.find("identity mismatch") != std::string::npos);
    const int32_t t = 1;
    CHECK(!front.run(1, &t, 0, err));
    worker.join();
    CHECK(rc == 1);

    LinkIdentity bad = test_identity();   // refused on the host before anything is sent
    bad.front_end = 48;
    Pair s2;
    RemoteFrontStage front2(s2.host, 100);
    CHECK(!front2.hello(bad, region, err));
    CHECK(!front2.broken());
}

void test_protocol_errors() {
    {   // an operation before the hello ends the worker's loop with an error
        Pair s;
        StubBackend backend;
        int rc = -1;
        std::string serr, err;
        std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
        Frame f;
        f.op = Op::Commit;
        f.seq = 1;
        f.a = 1;
        CHECK(send_frame(s.host, f, -1, 1000, err));
        Frame rep;
        CHECK(recv_frame(s.host, rep, nullptr, 1000, err) == Recv::Ok);
        CHECK(rep.op == Op::Reply && rep.seq == 1 && rep.a == 1);
        worker.join();
        CHECK(rc == 1);
    }
    {   // bytes that are not a frame
        Pair s;
        StubBackend backend;
        int rc = -1;
        std::string serr;
        std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
        const char junk[48] = "this is not a front link frame at all, really.";
        CHECK(::send(s.host, junk, sizeof junk, MSG_NOSIGNAL) == (ssize_t) sizeof junk);
        worker.join();
        CHECK(rc == 1);
    }
    {   // the socket closes inside a frame
        Pair s;
        StubBackend backend;
        int rc = -1;
        std::string serr;
        std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
        const char part[10] = "SFL1";
        CHECK(::send(s.host, part, sizeof part, MSG_NOSIGNAL) == (ssize_t) sizeof part);
        s.close_host();
        worker.join();
        CHECK(rc == 1);
    }
}

void test_worker_lost_and_timeout() {
    {   // the worker goes away between two calls
        Pair s;
        StubBackend backend;
        SharedRegion region;
        CHECK(make_region(region));
        std::string serr, err;
        std::thread worker([&] {
            Frame f;
            int got = -1;
            (void) recv_frame(s.worker, f, &got, 2000, serr);   // takes the hello, answers, and dies
            if (got >= 0) ::close(got);
            Frame r;
            r.op = Op::Reply;
            r.seq = f.seq;
            (void) send_frame(s.worker, r, -1, 2000, serr);
            s.close_worker();
        });
        RemoteFrontStage front(s.host, 2000);
        CHECK(front.hello(test_identity(), region, err));
        worker.join();
        const int32_t t = 1;
        CHECK(!front.run(1, &t, 0, err));
        CHECK(front.broken());
        CHECK(!front.commit(1, err));
    }
    {   // a reply that does not come in time closes the link
        Pair s;
        StubBackend backend;
        backend.commit_sleep_ms = 400;
        int rc = -1;
        std::string serr, err;
        std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
        SharedRegion region;
        CHECK(make_region(region));
        RemoteFrontStage front(s.host, 60);
        CHECK(front.hello(test_identity(), region, err));
        const int32_t t = 1;
        CHECK(front.run(1, &t, 0, err));
        CHECK(!front.commit(1, err));
        CHECK(err.find("timed out") != std::string::npos);
        CHECK(front.broken());
        s.close_host();
        worker.join();
    }
}

void test_worker_process(const std::string& mock) {
    std::string err;
    {   // a served request and a clean end
        WorkerProcess w;
        CHECK(WorkerProcess::launch(mock, {"serve"}, 5000, w, err));
        CHECK(w.started() && !w.ended());
        SharedRegion region;
        CHECK(make_region(region));
        RemoteFrontStage front(w.socket(), 5000);
        CHECK(front.hello(test_identity(), region, err));
        const int32_t toks[2] = {7, 9};
        CHECK(front.run(2, toks, 0, err));
        CHECK(static_cast<float*>(region.slot(0))[1] == 9.5f);   // written by the other process
        CHECK(front.commit(2, err));
        CHECK(w.finish(err));
        int code = -1;
        CHECK(w.ended(&code) && code == 0);
    }
    {   // the worker refuses another model
        WorkerProcess w;
        CHECK(WorkerProcess::launch(mock, {"serve"}, 5000, w, err));
        SharedRegion region;
        CHECK(make_region(region));
        RemoteFrontStage front(w.socket(), 5000);
        LinkIdentity other = test_identity();
        other.model_fingerprint ^= 1;
        CHECK(!front.hello(other, region, err));
        CHECK(!w.finish(err));
        CHECK(err.find("exit code 1") != std::string::npos);
    }
    {   // a worker that ends with a failure
        WorkerProcess w;
        CHECK(WorkerProcess::launch(mock, {"exit3"}, 5000, w, err));
        CHECK(!w.finish(err));
        CHECK(err.find("exit code 3") != std::string::npos);
    }
    {   // a worker that drains slowly is reported and left alone, and can be waited for again
        WorkerProcess w;
        CHECK(WorkerProcess::launch(mock, {"slow-exit"}, 50, w, err));
        const pid_t pid = w.pid();
        CHECK(!w.finish(err));
        CHECK(err.find("not signalled") != std::string::npos);
        CHECK(err.find(std::to_string((long) pid)) != std::string::npos);
        bool done = false;
        for (int i = 0; i < 100 && !done; ++i) done = w.finish(err);
        CHECK(done);
    }
    {
        WorkerProcess w;
        CHECK(!WorkerProcess::launch("relative/path", {}, 100, w, err));
        CHECK(!WorkerProcess::launch("/nonexistent/strata-mixed-split-worker", {}, 100, w, err));
        CHECK(!w.started());
    }
}

// token_key: the host's int64 prompt tokens and int32 checkpoint ids give the same key; length and order count.
void test_token_key() {
    const int64_t a64[4] = {248045, 846, 198, 7};
    const int32_t a32[4] = {248045, 846, 198, 7};
    const int32_t b32[4] = {248045, 846, 7, 198};
    CHECK(token_key(a64, 4) == token_key(a32, 4));
    CHECK(token_key(a32, 4) != token_key(b32, 4));
    CHECK(token_key(a32, 3) != token_key(a32, 4));
    CHECK(token_key(a32, 0) > 0);
}

// The session operations the host sends for vanilla's checkpoints and conversation cache (Snapshot, Restore, Park,
// Unpark), through the link to the front stage's bookkeeping: the keys travel, a state is restored only for the tokens
// it was saved at, and anything out of step is refused with a message.
void test_session_ops() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    CHECK(front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    // turn 1: a prompt of 5, a window of 3 that keeps 2 -> the session holds 7 tokens
    std::vector<int32_t> conv = {1, 2, 3, 4, 5};
    CHECK(front.prefill(conv.data(), 5, 0, true, err));
    CHECK(front.session(SessionOp::Snapshot, token_key(conv.data(), 5), 5, err));          // Snapshot (mid-prompt)
    const int32_t win[3] = {6, 7, 99};
    CHECK(!front.run(3, win, 4, err));                                                     // not where the session is
    CHECK(err.find("out of step") != std::string::npos);
    CHECK(front.run(3, win, 5, err));
    CHECK(front.commit(2, err));
    conv.push_back(6);
    conv.push_back(7);
    CHECK(!front.session(SessionOp::Snapshot, token_key(conv.data(), 6), 6, err));         // wrong length
    std::vector<int32_t> other = conv;
    other[2] = 33;
    CHECK(!front.session(SessionOp::Snapshot, token_key(other.data(), 7), 7, err));        // other tokens
    CHECK(err.find("other tokens") != std::string::npos);
    CHECK(front.session(SessionOp::Snapshot, token_key(conv.data(), 7), 7, err));          // Snapshot (turn)
    CHECK(backend.book.parts() == 2);
    // Park the conversation (with its two checkpoints), start another one, Unpark the first: it is back at 7 tokens
    CHECK(!front.session(SessionOp::Park, token_key(conv.data(), 5), 5, err));             // not what it holds
    CHECK(front.session(SessionOp::Park, token_key(conv.data(), 7), 7, err));
    CHECK(backend.book.images() == 1);
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    const int32_t p2[4] = {40, 41, 42, 43};
    CHECK(front.prefill(p2, 4, 0, true, err));
    CHECK(front.session(SessionOp::Snapshot, token_key(p2, 4), 4, err));
    CHECK(front.session(SessionOp::Snapshot, token_key(p2, 2), 2, err) == false);          // (the session holds 4)
    CHECK(!front.session(SessionOp::Unpark, token_key(conv.data(), 6), 6, err));           // no such copy
    CHECK(front.session(SessionOp::Unpark, token_key(conv.data(), 7), 7, err));            // Unpark
    CHECK(backend.book.history() == conv);
    CHECK(backend.state == test::BookBackend::text(conv));
    CHECK(backend.book.images() == 0);                                                     // taken, as the host takes it
    CHECK(!front.session(SessionOp::Unpark, token_key(conv.data(), 7), 7, err));
    // Restore the mid-prompt checkpoint (it came back with the image even after the parts store moved on)
    CHECK(front.session(SessionOp::Restore, token_key(conv.data(), 5), 5, err));           // Restore
    CHECK(backend.book.history() == std::vector<int32_t>(conv.begin(), conv.begin() + 5));
    CHECK(backend.state == "1,2,3,4,5,");
    const int32_t nxt[1] = {8};
    CHECK(front.prefill(nxt, 1, 5, true, err));                                            // continues from 5
    CHECK(!front.session(SessionOp::Restore, token_key(conv.data(), 6), 6, err));          // never saved
    // the parts store keeps the 3 most recently used
    for (int k = 1; k <= 4; ++k) {
        CHECK(front.session(SessionOp::Reset, 0, 0, err));
        const int32_t t[1] = {100 + k};
        CHECK(front.prefill(t, 1, 0, true, err));
        CHECK(front.session(SessionOp::Snapshot, token_key(t, 1), 1, err));
    }
    CHECK(backend.book.parts() == 3);
    CHECK(!front.session(SessionOp::Restore, token_key(conv.data(), 5), 5, err));          // evicted: refused
    CHECK(!front.session(SessionOp::Rollback, 0, 0, err));                                 // no call site: refused
    CHECK(!front.session(SessionOp::Truncate, 0, 0, err));
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// The book's constant-time key of a prefix (key_at, from the state kept after every token) is state_key of that prefix,
// whatever changed the history: prompt chunks, windows, pipelined windows and their undo, a restore, a reset; with both
// control-vector switches and with pictures.  The keys on the wire are state_key's, so they must be the same bits.
void test_prefix_keys() {
    std::mt19937 rng(20261226);
    struct P { int a; };
    FrontSessionBook<P, P> book(4, 2);
    std::string err;
    auto same = [&](const char* what) {
        const std::vector<int32_t>& h = book.history();
        bool ok = true;
        for (int64_t n = 0; n <= (int64_t) h.size(); n += 1 + (int64_t) (rng() % 7))
            ok = ok && book.key_at(n) == state_key(h.data(), n, book.steer(), book.images_held());
        ok = ok && book.key_at((int64_t) h.size()) == state_key(h.data(), (int64_t) h.size(), book.steer(), book.images_held());
        if (!ok) std::fprintf(stderr, "  prefix keys differ after %s (%zu tokens)\n", what, h.size());
        CHECK(ok);
    };
    auto toks = [&](int n) {
        std::vector<int32_t> v((size_t) n);
        for (int32_t& t : v) t = (int32_t) (rng() % 250000) - 3;   // (a few negative ids too: the key takes their 32 bits)
        return v;
    };
    same("nothing");
    for (int round = 0; round < 3; ++round) {
        std::vector<int32_t> c = toks(1 + (int) (rng() % 900));
        CHECK(book.on_prefill(c.data(), (int64_t) c.size(), (int64_t) book.history().size(), err));
        same("a prompt chunk");
        c = toks(5);
        CHECK(book.on_run(c.data(), 5, (int64_t) book.history().size(), err));
        book.on_commit(3);
        same("a window");
        c = toks(4);
        CHECK(book.on_pl_run(0, c.data(), 4, (int64_t) book.history().size(), err));
        CHECK(book.on_pl_commit(0, 4, err));
        same("a pipelined commit");
        CHECK(book.on_pl_undo(0, err));
        same("an undo");
        CHECK(book.on_pl_commit(0, 2, err));
        same("the commit replayed");
        book.set_steer(round % 2 == 0);
        same("the control-vector switch");
    }
    const std::vector<int32_t> full = book.history();
    book.set_history(std::vector<int32_t>(full.begin(), full.begin() + (std::ptrdiff_t) (full.size() / 2)));
    same("a restore");
    CHECK(book.key_at((int64_t) book.history().size()) != state_key(full.data(), (int64_t) full.size(), book.steer(), book.images_held()));
    // pictures: the keys below the first picture are the text's, the ones past it carry it
    book.on_reset();
    same("a reset");
    book.set_request_images({ImageKey{10, 0xabcdefULL}, ImageKey{40, 0x1234ULL}});
    std::vector<int32_t> c = toks(60);
    CHECK(book.on_prefill(c.data(), 60, 0, err));
    CHECK(book.images_held().size() == 2);
    same("a prompt with pictures");
    CHECK(book.key_at(10) == token_key(c.data(), 10));
    CHECK(book.key_at(11) != token_key(c.data(), 11));
    CHECK(book.check(state_key(c.data(), 60, true, book.images_held()), 60, "a checkpoint", err));
}

// The host decides which checkpoints of a conversation stay (program/conv_cache.hpp: least recently used, or
// --prompt-cache-spread's thinning towards the root, never a pinned prefix), and the front stage must hold a part for
// each of them: a restore the front stage cannot follow ends the engine ("no checkpoint at N tokens is kept here").
// Its own rule (part_victim: least recently used, never the root or the newest) follows the first policy only: with the
// spread policy and the default sizes it let a part go that the host still held (found 2026-12-26; `listed` false
// shows it).  With the host's chain sent with each Snapshot (FrontStage::snapshot, keep_parts) it follows all of them.
// Returns the turn at which the front stage lacked a part the host held (0: never).
int retention_run(bool spread, bool pin, bool listed, size_t& most_parts) {
    const int P = 6, S = 4;                                     // --prompt-cache 6, --conversation-cache-slots 4 (the defaults)
    struct Part { std::vector<int32_t> ids; };
    FrontSessionBook<Part, Part> book((size_t) P * (S + 1) + 2, (size_t) S + 1);   // generate.cpp: front_parts_cap
    struct Ck { int64_t n; uint64_t used; bool pinned; };
    std::vector<Ck> checks;                                     // the host's chain, shortest first
    uint64_t clock = 0;
    std::mt19937 rng(7);
    std::string err;
    int64_t pos = 0;
    most_parts = 0;
    for (int turn = 1; turn <= 120; ++turn) {
        std::vector<int32_t> add((size_t) (1500 + rng() % 2000));   // a tool result
        for (int32_t& t : add) t = (int32_t) (rng() % 150000);
        if (!book.on_prefill(add.data(), (int64_t) add.size(), pos, err)) return -1;
        pos += (int64_t) add.size();
        // the host's checkpoint_at: the save, the front stage's part with it, then the eviction down to P
        std::vector<int64_t> keep;
        for (const Ck& c : checks) keep.push_back(c.n);
        keep.push_back(pos);
        const int64_t key = state_key(book.history().data(), pos, true, std::vector<ImageKey>{});
        if (!book.check(key, pos, "a checkpoint", err)) return -1;
        book.put_part(key, pos, Part{book.history()});
        if (listed) book.keep_parts(keep.data(), keep.size());
        checks.push_back(Ck{pos, ++clock, pin && turn == 3});   // (a pin=N prefix early in the conversation)
        while ((int) checks.size() > P) {
            std::vector<int64_t> lens;
            std::vector<uint64_t> stamps;
            std::unique_ptr<bool[]> pinned(new bool[checks.size()]);
            for (size_t i = 0; i < checks.size(); ++i) { lens.push_back(checks[i].n); stamps.push_back(checks[i].used); pinned[i] = checks[i].pinned; }
            using namespace strata::program::conv_cache;
            const size_t v = spread ? spread_victim(lens.data(), stamps.data(), stamps.size(), P, nullptr, pinned.get())
                                    : eviction_victim(stamps.data(), stamps.size(), P, nullptr, pinned.get());
            checks.erase(checks.begin() + (std::ptrdiff_t) v);
        }
        most_parts = std::max(most_parts, book.parts());
        for (const Ck& c : checks) {                            // a restore of each checkpoint the host holds would find its part
            FrontSessionBook<Part, Part> probe = book;          // (find_part moves it up in the use order: ask a copy)
            if (probe.find_part(book.key_at(c.n), c.n) == nullptr) return turn;
        }
    }
    return 0;
}

void test_session_retention() {
    size_t most = 0;
    CHECK(retention_run(false, false, false, most) == 0);       // least recently used: the front stage's own rule follows it
    CHECK(retention_run(true, false, false, most) > 0);         // the spread policy: its own rule loses a part the host holds
    for (int spread = 0; spread < 2; ++spread)
        for (int pin = 0; pin < 2; ++pin) {
            const int lost = retention_run(spread != 0, pin != 0, true, most);
            if (lost != 0) std::fprintf(stderr, "  retention (spread %d, pin %d): a part the host holds is gone at turn %d\n", spread, pin, lost);
            CHECK(lost == 0);
            CHECK(most <= 7);                                   // the host's 6 and the one it evicts next
        }
}

// Several host cards: the first card asks for the front part of a prompt checkpoint while the last one has yet to store the
// checkpoints before it (it runs `lag` checkpoints behind) and evicts on its own thread.  The list each Snapshot carries
// (HostCheckpoints) must still name every checkpoint the host ends up holding.  `naive`: the list a host would send that
// reads only what it has stored.  Returns the number of checkpoints stored without a front part.
int pipelined_retention(int lag, bool naive) {
    struct Part {};
    FrontSessionBook<Part, Part> book(32, 1);
    HostCheckpoints list;
    std::vector<int64_t> checks, on_the_way;
    std::string err;
    int bad = 0;
    int64_t pos = 0;
    list.hold(checks);
    auto store = [&]() {                                        // the last card: checkpoint_at for the oldest one on its way
        const int64_t n = on_the_way.front();
        on_the_way.erase(on_the_way.begin());
        checks.push_back(n);
        if (checks.size() > 6) checks.erase(checks.begin() + 1);
        list.hold(checks, n);
        bad += book.first_missing(checks.data(), checks.size()) >= 0;
    };
    for (int k = 0; k < 40; ++k) {
        const std::vector<int32_t> add(100, k);
        if (!book.on_prefill(add.data(), 100, pos, err)) return -1;
        pos += 100;
        book.put_part(book.key_at(pos), pos, Part{});           // the first card at this checkpoint
        std::vector<int64_t> keep = checks;
        keep.push_back(pos);
        if (!naive) keep = list.ask(pos);
        book.keep_parts(keep.data(), keep.size());
        on_the_way.push_back(pos);
        if ((int) on_the_way.size() > lag) store();
    }
    while (!on_the_way.empty()) store();
    if (!naive && book.live_parts() > checks.size() + (size_t) lag + 1) return -2;
    return bad;
}

void test_host_checkpoints() {
    HostCheckpoints l;
    CHECK(l.ask(10) == std::vector<int64_t>({10}));
    l.hold({4, 10}, 10);
    CHECK(l.ask(30) == std::vector<int64_t>({4, 10, 30}));
    CHECK(l.ask(20) == std::vector<int64_t>({4, 10, 20, 30}));
    l.hold({4, 20}, 20);                                        // 10 evicted, 20 stored, 30 still on its way
    CHECK(l.ask(40) == std::vector<int64_t>({4, 20, 30, 40}));
    l.hold({4});                                                // a new prompt: nothing on its way
    CHECK(l.ask(8) == std::vector<int64_t>({4, 8}));
    CHECK(pipelined_retention(0, false) == 0);
    CHECK(pipelined_retention(1, false) == 0);
    CHECK(pipelined_retention(3, false) == 0);
    CHECK(pipelined_retention(1, true) > 0);                    // (what the list of stored checkpoints alone would lose)
    // two threads, as the cards' are: one asks, one stores
    HostCheckpoints two;
    std::atomic<int64_t> asked{0};
    std::atomic<bool> bad{false};
    std::thread last([&] {
        for (int64_t n = 1; n <= 20000; ++n) {
            while (asked.load() < n) std::this_thread::yield();
            two.hold({n - 1, n}, n);
        }
    });
    for (int64_t n = 1; n <= 20000; ++n) {
        const std::vector<int64_t> v = two.ask(n);
        if (v.empty() || v.back() != n) bad = true;
        asked.store(n);
    }
    last.join();
    CHECK(!bad);
}

// STRATA_MIXED_PREFILL_CHUNK_COST (handoff 0190): its value, and when the lent buffers can take the smaller chunks.
void test_finite_check() {
    float v[6] = {0.0f, -1.5f, 3.4e38f, 1e-45f, 65504.0f, -0.0f};
    auto r = count_nonfinite(v, sizeof v);
    CHECK(r.values == 6 && r.bad == 0);
    v[3] = std::numeric_limits<float>::quiet_NaN();
    v[5] = -std::numeric_limits<float>::infinity();
    r = count_nonfinite(v, sizeof v);
    CHECK(r.bad == 2 && r.first == 3);
    CHECK(count_nonfinite((const char*) v + 1, 0).values == 0 && count_nonfinite(v, 15).bad == 0);   // (a rest below a float is left out)
}

// The copy of a parked conversation back to an AMD card (report 0203).  A queued copy reads its source only at the synchronize, as the card may: a buffer
// filled again too early, or released while a copy may still read it, shows.
struct FakeCard {
    using Error = int;
    using Stream = int;
    struct Seen { int allocs = 0, releases = 0, submits = 0, syncs = 0, fail_alloc = 0, fail_submit = 0, fail_sync = 0; bool lost = false; std::vector<std::unique_ptr<uint8_t[]>> memory; } *seen = nullptr;
    struct Copy { void* dst; const void* src; size_t n; };
    std::vector<Copy> queued;
    static bool ok(Error e) { return e == 0; }
    Error allocate(void** p, size_t n) { if (++seen->allocs == seen->fail_alloc) return 2; seen->memory.emplace_back(new uint8_t[n]); *p = seen->memory.back().get(); return 0; }
    void release(void*) { CHECK(queued.empty()); ++seen->releases; }
    Error submit(void* d, const void* s, size_t n, Stream) { queued.push_back({d, s, n}); return ++seen->submits == seen->fail_submit ? 3 : 0; }
    Error synchronize(Stream) {
        if (++seen->syncs == seen->fail_sync) { seen->lost = true; return 4; }
        for (const Copy& c : queued) std::memcpy(c.dst, c.src, c.n);
        queued.clear();
        return 0;
    }
    void progress() {}
};

void test_pinned_upload() {
    const size_t piece = PinnedUpload<FakeCard>::piece_bytes;
    for (size_t n : {(size_t) 0, (size_t) 1, piece - 1, piece, piece + 1, 3 * piece + 17}) {
        std::vector<uint8_t> src(n), card(n + 2, 0xa5);
        for (size_t i = 0; i < n; ++i) src[i] = (uint8_t) (i * 37 + (i >> 11));
        FakeCard::Seen seen;
        {
            PinnedUpload<FakeCard> up;
            up.ops.seen = &seen;
            for (int again = 0; again < 2; ++again) {
                CHECK(up.copy(card.data() + 1, src.data(), n, 0) == 0 && up.ops.queued.empty());
                CHECK(std::equal(src.begin(), src.end(), card.begin() + 1) && card.front() == 0xa5 && card.back() == 0xa5);
            }
            CHECK(seen.allocs == (n ? 2 : 0) && (size_t) seen.submits == 2 * ((n + piece - 1) / piece));
        }
        CHECK(seen.releases == seen.allocs);
    }
    std::vector<uint8_t> src(3 * piece, 7), card(3 * piece);
    for (int at = 1; at <= 2; ++at) {           // no page-locked memory: an error, nothing copied directly
        FakeCard::Seen seen;
        seen.fail_alloc = at;
        PinnedUpload<FakeCard> up;
        up.ops.seen = &seen;
        CHECK(up.copy(card.data(), src.data(), src.size(), 0) == 2 && seen.submits == 0);
    }
    for (int at = 1; at <= 3; ++at) {           // a failed submission: waited for, then an error; usable again
        FakeCard::Seen seen;
        seen.fail_submit = at;
        PinnedUpload<FakeCard> up;
        up.ops.seen = &seen;
        CHECK(up.copy(card.data(), src.data(), src.size(), 0) == 3 && up.ops.queued.empty());
        CHECK(up.copy(card.data(), src.data(), src.size(), 0) == 0);
    }
    for (int at = 1; at <= 4; ++at) {           // the card did not answer: an error, and the buffers are not released
        FakeCard::Seen seen;
        seen.fail_sync = at;
        {
            PinnedUpload<FakeCard> up;
            up.ops.seen = &seen;
            CHECK(up.copy(card.data(), src.data(), src.size(), 0) == 4);
            up.ops.queued.clear();
        }
        CHECK(seen.lost && seen.releases == 0);
    }
}

void test_kv_diff() {
    std::vector<uint8_t> host(64, 1), card = host;      // 4 pages of 16 bytes, 8 tokens each
    KvDiff d;
    kv_diff_piece(d, 0, 0, 0, card.data(), host.data(), 64, 16, 8);
    CHECK(d.compared == 64 && d.differ == 0 && d.first_layer == -1 && d.not_finite == 0);
    card[33] = card[50] = 9;
    kv_diff_piece(d, 2, 1, 0, card.data(), host.data(), 64, 16, 8);
    CHECK(d.differ == 2 && d.first_layer == 2 && d.first_part == 1 && d.first_token == 16 && d.last_token == 31);
    kv_diff_piece(d, 3, 1, 0, card.data(), host.data(), 64, 16, 8);      // a later layer counts, the place stays the first
    CHECK(d.differ == 4 && d.first_layer == 2 && d.compared == 192);
    const uint16_t half[8] = {0x3c00, 0x7bff, 0x7c00, 0x7e01, 0xfc00, 0xfbff, 0, 1};     // the third to fifth are not finite
    KvDiff h;
    kv_diff_piece(h, 1, 2, 16, (const uint8_t*) half, nullptr, 16, 16, 8);
    CHECK(h.not_finite == 3 && h.compared == 0 && h.bad_layer == 1 && h.bad_part == 2 && h.bad_first_token == 8 && h.bad_last_token == 15);
    const float f[4] = {1.0f, std::numeric_limits<float>::infinity(), 2.0f, std::numeric_limits<float>::quiet_NaN()};
    KvDiff g;
    kv_diff_piece(g, 0, 4, 0, (const uint8_t*) f, (const uint8_t*) f, 16, 8, 4);
    CHECK(g.not_finite == 2 && g.differ == 0 && g.bad_first_token == 0 && g.bad_last_token == 7);
    kv_diff_piece(g, 0, 0, 0, (const uint8_t*) f, nullptr, 16, 8, 4);    // whole numbers: nothing to look for
    CHECK(g.not_finite == 2);
}

void test_prompt_plan() {
    CHECK(prompt_plan_ratio(nullptr) == 0.0);
    CHECK(prompt_plan_ratio("") == 0.0 && prompt_plan_ratio("0") == 0.0 && prompt_plan_ratio("1") == 0.0 && prompt_plan_ratio("nan") == 0.0);
    CHECK(prompt_plan_ratio("700") == 700.0);
    CHECK(prompt_plan_ratio("@/nonexistent/file") == 0.0);
    char name[] = "/tmp/strata-plan-XXXXXX";
    const int fd = mkstemp(name);
    CHECK(fd >= 0 && write(fd, "2000\n", 5) == 5);
    CHECK(prompt_plan_ratio((std::string("@") + name).c_str()) == 2000.0);
    CHECK(ftruncate(fd, 0) == 0 && prompt_plan_ratio((std::string("@") + name).c_str()) == 0.0);
    close(fd);
    unlink(name);
    const int64_t any = INT64_MAX, floor = 3072;
    CHECK(layout_reads_in(5000, 1280, 1280, any, floor));           // lent for that chunk: no fused layout
    CHECK(layout_reads_in(5000, 1280, 8192, floor - 1, floor));     // a fused layout with today's tail
    CHECK(!layout_reads_in(5000, 1280, 8192, 0, floor));            // one without a tail: run_impl would end the request
    CHECK(!layout_reads_in(5000, 1280, 1024, any, floor));          // smaller buffers than the chunk
    CHECK(layout_reads_in(12288, 4096, 16384, 0, floor));           // full chunks at or above the floor
    CHECK(!layout_reads_in(12289, 4096, 16384, 0, floor));          // ... but a last one of 1 token
    CHECK(layout_reads_in(12289, 4096, 16384, 256, floor));
}

// The list across the link: a Snapshot carries the host's chain, the front stage saves its part and lets the parts of
// that chain the host no longer holds go; a part of another conversation stays; a list on another operation is refused.
void test_snapshot_keep_link() {
    Pair s;
    test::BookBackend backend;   // (its own rule keeps 3 parts)
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    CHECK(front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    const int32_t other[2] = {90, 91};                                                // another conversation's checkpoint
    CHECK(front.prefill(other, 2, 0, true, err));
    CHECK(front.session(SessionOp::Snapshot, token_key(other, 2), 2, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    std::vector<int32_t> a;
    auto grow = [&](int32_t t) {
        CHECK(front.prefill(&t, 1, (int64_t) a.size(), true, err));
        a.push_back(t);
    };
    grow(1);
    const int64_t k1[1] = {1};
    CHECK(front.snapshot(token_key(a.data(), 1), 1, k1, 1, err));                     // the host holds {1}
    grow(2);
    const int64_t k2[2] = {1, 2};
    CHECK(front.snapshot(token_key(a.data(), 2), 2, k2, 2, err));                     // {1, 2}
    CHECK(backend.book.parts() == 3 && backend.kept_dropped == 0);                    // (the other conversation's is not the list's)
    grow(3);
    const int64_t k3[2] = {1, 3};                                                     // the host let 2 go (not the oldest)
    CHECK(front.snapshot(token_key(a.data(), 3), 3, k3, 2, err));
    CHECK(backend.kept_dropped == 1);
    CHECK(!front.session(SessionOp::Restore, token_key(a.data(), 2), 2, err));        // gone here as on the host
    CHECK(front.session(SessionOp::Restore, token_key(a.data(), 1), 1, err));         // kept as on the host
    CHECK(front.session(SessionOp::Restore, token_key(a.data(), 3), 3, err));
    const int64_t wrong[1] = {1};
    CHECK(!front.snapshot(token_key(a.data(), 2), 2, wrong, 1, err));                 // a Snapshot the session does not hold:
    CHECK(backend.kept_dropped == 1);                                                 // refused, and its list is not applied
    CHECK(front.session(SessionOp::Snapshot, token_key(a.data(), 3), 3, err));        // without a list: nothing goes
    CHECK(backend.kept_dropped == 1);
    {   // a list on any other operation is refused (raw frames)
        Pair r;
        StubBackend sb;
        int rc2 = -1;
        std::string e2;
        std::thread w2([&] { rc2 = serve_front(r.worker, sb, e2); });
        RemoteFrontStage f2(r.host, 5000);
        CHECK(f2.hello(test_identity(), region, err));
        Frame f;
        f.op = Op::Session;
        f.seq = 77;
        f.a = (int64_t) SessionOp::Restore;
        f.payload.resize(8);
        CHECK(send_frame(r.host, f, -1, 5000, err));
        Frame rep;
        CHECK(recv_frame(r.host, rep, nullptr, 5000, err) == Recv::Ok);
        CHECK(rep.a != 0 && std::string(rep.payload.begin(), rep.payload.end()) == "bad session operation");
        f.a = (int64_t) SessionOp::Snapshot;
        f.payload.resize(12);                                                         // not whole token counts
        CHECK(send_frame(r.host, f, -1, 5000, err));
        CHECK(recv_frame(r.host, rep, nullptr, 5000, err) == Recv::Ok);
        CHECK(rep.a != 0);
        r.close_host();
        w2.join();
        CHECK(rc2 == 0);
    }
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// A Drop beside a prompt chunk read ahead: the host's conversation cache may let a parked copy go at any time, and the
// front stage does not wait for the chunk then.  The PfWait that follows still finds its chunk (until 2026-12-26 the
// link forgot it at every session operation: "no prompt chunk in flight in that buffer").
void test_drop_beside_chunk() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    std::string err;
    CHECK(SharedRegion::create({8 * sizeof(float) * 16, 64, 4096, 8 * sizeof(float) * 16, 64, 4096}, region, err));
    RemoteFrontStage front(s.host, 5000);
    CHECK(front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    const int32_t p[2] = {70, 71};
    CHECK(front.prefill(p, 2, 0, true, err));
    CHECK(front.session(SessionOp::Park, token_key(p, 2), 2, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    const int32_t c0[3] = {1, 2, 3};
    CHECK(front.prefill_start(c0, 3, 0, 0, err));
    CHECK(front.session(SessionOp::Drop, token_key(p, 2), 2, err));                    // the cache lets the parked copy go
    CHECK(backend.book.images() == 0);
    CHECK(front.prefill_wait(0, err));                                                 // the chunk is still the link's
    CHECK(front.prefill_start(c0, 3, 3, 1, err));
    CHECK(front.session(SessionOp::Abandon, 0, 0, err));                               // an operation that ends a window ends it
    CHECK(!front.prefill_wait(1, err));
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// Report 0090: the host pins its checkpoint chain's root (program/conv_cache.hpp) and keeps it however many newer
// checkpoints come; the front stage must keep its part too.  A parked conversation's parts may go (its image has them).
void test_session_root_kept() {
    Pair s;
    test::BookBackend backend;   // keeps 3 parts
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    CHECK(front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    std::vector<int32_t> a = {1, 2};                                                  // the system prompt: the root at 2
    CHECK(front.prefill(a.data(), 2, 0, true, err));
    CHECK(front.session(SessionOp::Snapshot, token_key(a.data(), 2), 2, err));
    for (int32_t t = 3; t <= 8; ++t) {                                                // six more checkpoints of the same chain
        CHECK(front.prefill(&t, 1, (int64_t) a.size(), true, err));
        a.push_back(t);
        CHECK(front.session(SessionOp::Snapshot, token_key(a.data(), (int64_t) a.size()), (int64_t) a.size(), err));
    }
    CHECK(backend.book.parts() == 3);
    CHECK(front.session(SessionOp::Restore, token_key(a.data(), 2), 2, err));         // the root is still there
    CHECK(backend.book.history() == std::vector<int32_t>(a.begin(), a.begin() + 2));
    CHECK(!front.session(SessionOp::Restore, token_key(a.data(), 4), 4, err));        // a middle one went
    CHECK(front.session(SessionOp::Restore, token_key(a.data(), 8), 8, err));         // the newest stayed
    // park it, fill the store from another conversation: the parked chain's parts go first, and come back with Unpark
    CHECK(front.session(SessionOp::Park, token_key(a.data(), 8), 8, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    std::vector<int32_t> b;
    for (int32_t t = 50; t <= 52; ++t) {
        CHECK(front.prefill(&t, 1, (int64_t) b.size(), true, err));
        b.push_back(t);
        CHECK(front.session(SessionOp::Snapshot, token_key(b.data(), (int64_t) b.size()), (int64_t) b.size(), err));
    }
    CHECK(!front.session(SessionOp::Restore, token_key(a.data(), 2), 2, err));        // gone from the store ...
    CHECK(front.session(SessionOp::Unpark, token_key(a.data(), 8), 8, err));          // ... back with the image
    CHECK(front.session(SessionOp::Restore, token_key(a.data(), 2), 2, err));
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// Drop: the host's conversation cache let a parked copy go (evicted, superseded, cleared or refused).  The front stage
// drops its copy, and an open window survives it: the cache can drop entries while the host runs a window.
void test_session_drop() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    CHECK(front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    std::vector<int32_t> a = {1, 2, 3};
    CHECK(front.prefill(a.data(), 3, 0, true, err));
    CHECK(front.session(SessionOp::Park, token_key(a.data(), 3), 3, err));
    CHECK(backend.book.images() == 1);
    const int32_t win[2] = {4, 5};
    CHECK(front.run(2, win, 3, err));                                                      // a window is open ...
    CHECK(front.session(SessionOp::Drop, token_key(a.data(), 3), 3, err));                // ... when the host drops A
    CHECK(backend.book.images() == 0);
    CHECK(front.commit(2, err));                                                           // the window still commits
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2, 3, 4, 5}));
    CHECK(front.session(SessionOp::Drop, token_key(a.data(), 3), 3, err));                // no copy: not an error
    CHECK(!front.session(SessionOp::Unpark, token_key(a.data(), 3), 3, err));             // gone
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// Steer: the control-vector switch.  A state saved with the vector off has another key than the same tokens with it
// on, so a parked copy or checkpoint is never restored under the wrong switch.
void test_session_steer() {
    CHECK(steer_key(12345, true) == 12345);
    CHECK(steer_key(12345, false) != 12345 && steer_key(12345, false) > 0);
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    CHECK(front.hello(test_identity(), region, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    std::vector<int32_t> a = {1, 2, 3};
    CHECK(front.session(SessionOp::Steer, 0, 0, err));                                     // a request with cvec=0
    CHECK(!backend.book.steer());
    CHECK(front.prefill(a.data(), 3, 0, true, err));
    const int64_t on = token_key(a.data(), 3), off = steer_key(on, false);
    CHECK(!front.session(SessionOp::Snapshot, on, 3, err));                                // the host's key says "on"
    CHECK(front.session(SessionOp::Snapshot, off, 3, err));
    CHECK(front.session(SessionOp::Park, off, 3, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    CHECK(front.session(SessionOp::Steer, 1, 0, err));                                     // next request: cvec=1
    CHECK(!front.session(SessionOp::Unpark, on, 3, err));                                  // no copy computed with it on
    CHECK(!front.session(SessionOp::Restore, on, 3, err));
    CHECK(front.session(SessionOp::Unpark, off, 3, err));                                  // the off copy, asked for as such
    CHECK(!backend.book.steer());                                                          // the state's own switch
    CHECK(backend.book.history() == a);
    CHECK(front.session(SessionOp::Restore, off, 3, err));                                 // its checkpoint came back with it
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}


// image_key / state_key: the pictures below a prefix's length are part of its key; text keys are unchanged.
void test_image_key() {
    const int32_t ids[6] = {1, 248056, 248056, 248056, 2, 3};
    const std::vector<ImageKey> none, a = {{1, 0xaaaa}}, b = {{1, 0xbbbb}}, late = {{5, 0xaaaa}};
    const int64_t t = token_key(ids, 6);
    CHECK(image_key(t, none, 6) == t);
    CHECK(state_key(ids, 6, true, none) == t);
    CHECK(state_key(ids, 6, false, none) == steer_key(t, false));
    CHECK(state_key(ids, 6, true, a) != t);
    CHECK(state_key(ids, 6, true, a) != state_key(ids, 6, true, b));               // same tokens, other picture
    CHECK(state_key(ids, 6, true, a) != state_key(ids, 6, false, a));
    CHECK(state_key(ids, 5, true, late) == token_key(ids, 5));                       // a picture at or past n is not below it
    CHECK(state_key(ids, 1, true, a) == token_key(ids, 1));
    const std::vector<strata::mixed_split::ImageSpan> spans = {{1, 0xaaaa, 3}};
    CHECK(state_key(ids, 6, true, spans) == state_key(ids, 6, true, a));             // any type with start and hash
    CHECK(images_below(a, 1).empty() && images_below(a, 2) == a);
}

FrontImages picture(int64_t n, int64_t start, int64_t rows, uint64_t hash, int n_embd, float mark) {
    FrontImages im;
    im.n = n;
    im.images.push_back({start, hash, rows});
    im.mrope.assign(3 * 64, 0);
    for (size_t i = 0; i < im.mrope.size(); ++i) im.mrope[i] = (int32_t) (i / 3);
    im.rows.resize((size_t) rows * (size_t) n_embd);
    for (size_t i = 0; i < im.rows.size(); ++i) im.rows[i] = mark + (float) (i % 977);
    return im;
}

// Images over the link: the whole input arrives (in pieces past kLinkMaxPayload), a bad layout is refused without
// breaking the link, and a text request (no images, no table) passes.
void test_images_link() {
    Pair s;
    StubBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 10000);
    std::string err;
    const LinkIdentity id = test_identity();
    CHECK(front.hello(id, region, err));
    // 2,000 rows of 2,560 floats: about 20 MB, two pieces
    FrontImages big = picture(3000, 10, 2000, 0x1234, id.n_embd, 0.25f);
    const FrontImages sent = big;
    CHECK(encode_images(sent).size() > kLinkMaxPayload);
    CHECK(front.images(big, err));
    CHECK(backend.last_images.n == 3000 && backend.last_images.images.size() == 1);
    CHECK(backend.last_images.images[0].start == 10 && backend.last_images.images[0].rows == 2000 &&
          backend.last_images.images[0].hash == 0x1234);
    CHECK(backend.last_images.mrope == sent.mrope);
    CHECK(backend.last_images.rows == sent.rows);
    // two pictures
    FrontImages two = picture(100, 2, 4, 7, id.n_embd, 1.0f);
    two.images.push_back({20, 8, 3});
    two.rows.resize((size_t) 7 * (size_t) id.n_embd, 2.0f);
    CHECK(front.images(two, err));
    CHECK(backend.last_images.images.size() == 2 && backend.last_images.rows.size() == (size_t) 7 * id.n_embd);
    // refused layouts (the link stays up)
    FrontImages past = picture(12, 10, 4, 1, id.n_embd, 0.0f);   // rows past the prompt
    CHECK(!front.images(past, err));
    CHECK(err.find("outside the prompt") != std::string::npos);
    FrontImages overlap = picture(100, 2, 4, 7, id.n_embd, 0.0f);
    overlap.images.push_back({4, 8, 3});
    overlap.rows.resize((size_t) 7 * (size_t) id.n_embd);
    CHECK(!front.images(overlap, err));
    FrontImages short_rows = picture(100, 2, 4, 7, id.n_embd, 0.0f);
    short_rows.rows.pop_back();
    CHECK(!front.images(short_rows, err));
    FrontImages table_only;
    table_only.n = 5;
    table_only.mrope.assign(30, 0);
    CHECK(!front.images(table_only, err));
    CHECK(!front.broken());
    FrontImages text;   // a text request
    text.n = 5;
    CHECK(front.images(text, err));
    CHECK(backend.last_images.images.empty() && backend.last_images.mrope.empty());
    // a window open: the host drops it first (MixedSplitHost); the link refuses images over it
    const int32_t win[2] = {1, 2};
    CHECK(front.run(2, win, 0, err));
    CHECK(!front.images(text, err));
    CHECK(front.commit(2, err));
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// Pictures in the front stage's keys: two requests with the same tokens and different pictures never share a state,
// and a session holding one picture is not continued by a request with another.
void test_session_images() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    CHECK(make_region(region));
    RemoteFrontStage front(s.host, 5000);
    std::string err;
    const LinkIdentity id = test_identity();
    CHECK(front.hello(id, region, err));
    const std::vector<int32_t> p = {1, 248056, 248056, 248056, 2, 3, 4};   // a picture of three rows at 1
    FrontImages a = picture(8, 1, 3, 0xaaaa, id.n_embd, 0.0f), b = picture(8, 1, 3, 0xbbbb, id.n_embd, 0.0f);
    const std::vector<ImageKey> ka = {{1, 0xaaaa}}, kb = {{1, 0xbbbb}};
    // request A: read, checkpoint, park
    CHECK(front.images(a, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    CHECK(front.prefill(p.data(), 7, 0, true, err));
    CHECK(backend.book.images_held() == ka);
    CHECK(!front.session(SessionOp::Snapshot, token_key(p.data(), 7), 7, err));                 // the key without the picture
    CHECK(!front.session(SessionOp::Snapshot, state_key(p.data(), 7, true, kb), 7, err));      // another picture
    CHECK(front.session(SessionOp::Snapshot, state_key(p.data(), 7, true, ka), 7, err));
    CHECK(front.session(SessionOp::Park, state_key(p.data(), 7, true, ka), 7, err));
    // request B, the same tokens: A's state is neither restored nor continued
    CHECK(front.images(b, err));
    const int32_t more[1] = {5};
    CHECK(!front.prefill(more, 1, 7, true, err));                                                // the session holds A's picture
    CHECK(err.find("other pictures") != std::string::npos);
    CHECK(!front.session(SessionOp::Unpark, state_key(p.data(), 7, true, kb), 7, err));
    CHECK(!front.session(SessionOp::Restore, state_key(p.data(), 7, true, kb), 7, err));
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    CHECK(front.prefill(p.data(), 7, 0, true, err));
    CHECK(backend.book.images_held() == kb);
    CHECK(front.session(SessionOp::Snapshot, state_key(p.data(), 7, true, kb), 7, err));
    // request A again (a second turn): its parked copy comes back with its picture and its checkpoint
    CHECK(front.images(a, err));
    CHECK(front.session(SessionOp::Unpark, state_key(p.data(), 7, true, ka), 7, err));
    CHECK(backend.book.images_held() == ka);
    CHECK(front.prefill(more, 1, 7, true, err));                                                 // continues A
    CHECK(backend.book.images_held() == ka);
    CHECK(front.session(SessionOp::Restore, state_key(p.data(), 7, true, ka), 7, err));
    CHECK(backend.book.images_held() == ka);
    // a text request after it: the session is reset, the keys are the plain token keys again
    FrontImages text;
    text.n = 3;
    CHECK(front.images(text, err));
    CHECK(!front.prefill(more, 1, 7, true, err));                                                // A's picture is below 7
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    const int32_t t3[3] = {7, 8, 9};
    CHECK(front.prefill(t3, 3, 0, true, err));
    CHECK(backend.book.images_held().empty());
    CHECK(front.session(SessionOp::Snapshot, token_key(t3, 3), 3, err));
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// Pipelined windows over the link: a window per parity with its own hand-off and ready word, the asynchronous commit,
// the undo and the replayed commit, and the rules the worker enforces.
void test_pipelined_link() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;   // the engine's layout: hand-off 0, ready word 0, prompt rows, hand-off 1, ready word 1
    std::string err;
    CHECK(SharedRegion::create({8 * sizeof(float) * 16, 64, 4096, 8 * sizeof(float) * 16, 64}, region, err));
    RemoteFrontStage front(s.host, 5000);
    CHECK(front.hello(test_identity(), region, err));
    const int32_t prompt[4] = {1, 2, 3, 4};
    CHECK(front.prefill(prompt, 4, 0, true, err));
    const int32_t a[3] = {5, 6, 7}, b[2] = {8, 9}, a2[2] = {6, 70};
    CHECK(!front.pl_commit(0, 1, err));                     // nothing launched on parity 0
    CHECK(err == "no pipelined window of that parity to commit");
    CHECK(!front.pl_undo(1, err));
    CHECK(!front.pl_run(2, 3, a, 4, err));                  // no such parity (refused on the host)
    CHECK(!front.pl_run(0, 3, a, 3, err));                  // not where the session is
    CHECK(err.find("out of step") != std::string::npos);
    CHECK(front.pl_run(0, 3, a, 4, err));                   // A (parity 0)
    uint32_t ready = 0;
    std::memcpy(&ready, region.slot(1), sizeof ready);
    CHECK(ready == 103 && static_cast<float*>(region.slot(0))[2] == 7.25f);
    CHECK(!front.pl_commit(0, 4, err));                     // more than the window
    CHECK(front.pl_commit(0, 3, err));                      // A committed whole, speculatively
    CHECK(front.pl_run(1, 2, b, 7, err));                   // B (parity 1) behind it, through hand-off 1
    std::memcpy(&ready, region.slot(4), sizeof ready);
    CHECK(ready == 102 && static_cast<float*>(region.slot(3))[1] == 9.25f);
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2, 3, 4, 5, 6, 7}));
    // A's verdict kept 1 draft (a = 1): B was a wrong guess.  Undo A's commit, replay it with its real count (2)
    CHECK(front.pl_undo(0, err));
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2, 3, 4}));
    CHECK(front.pl_commit(0, 2, err));
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2, 3, 4, 5, 6}));
    CHECK(!front.pl_commit(0, 2, err));                     // a second replay does not continue the session
    CHECK(!front.pl_run(1, 2, a2, 7, err));                 // the next window starts where the real commit ended
    CHECK(front.pl_run(0, 2, a2, 6, err));
    CHECK(front.pl_commit(0, 2, err));
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2, 3, 4, 5, 6, 6, 70}));
    // a serial window or a session operation ends the pipelined windows: nothing is left to commit or undo
    CHECK(front.session(SessionOp::Abandon, 0, 0, err));
    CHECK(!front.pl_commit(0, 1, err));
    CHECK(!front.pl_undo(0, err));
    const int32_t w[1] = {11};
    CHECK(front.run(1, w, 8, err));
    CHECK(!front.pl_run(0, 1, w, 8, err));                  // the serial window waits for its commit
    CHECK(front.commit(1, err));
    backend.fail_next_run = true;                           // a failed launch leaves no window to commit
    CHECK(!front.pl_run(1, 1, w, 9, err));
    CHECK(err == "stub run failure");
    CHECK(!front.pl_commit(1, 1, err));
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
    const std::vector<std::string> want = {"attach", "prefill 4 0 last 4", "pl_run 0 3 4 7", "pl_commit 0 3", "pl_run 1 2 7 9",
                                           "pl_undo 0", "pl_commit 0 2", "pl_run 0 2 6 70", "pl_commit 0 2",
                                           "session 6 0", "run 1 8 11", "commit 1"};
    CHECK(backend.calls == want);
}

// The front stage's window in flight: the call returns at the launch, the next call waits for the window's end and
// gets an error it ended with.
void test_window_runner() {
    WindowRunner r;
    std::string err;
    CHECK(r.settle(err));                                   // nothing ran yet
    std::atomic<int> stage{0};
    std::atomic<bool> go{false};
    CHECK(r.start([&](const std::function<void()>& launched, std::string&) {
        stage = 1;
        launched();
        launched();                                         // (a second call does nothing)
        while (!go.load()) std::this_thread::yield();
        stage = 2;
        return true;
    }, err));
    CHECK(stage.load() == 1);                               // returned at the launch, the window still runs
    CHECK(r.busy());
    go = true;
    CHECK(r.settle(err));
    CHECK(stage.load() == 2 && !r.busy());
    // a failure before the launch is the start's
    err.clear();
    CHECK(!r.start([](const std::function<void()>&, std::string& e) { e = "no launch"; return false; }, err));
    CHECK(err == "no launch");
    CHECK(r.settle(err));                                   // reported once
    // a failure after the launch is the next call's
    err.clear();
    CHECK(r.start([](const std::function<void()>& launched, std::string& e) {
        launched();
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
        e = "layer 3 never rang";
        return false;
    }, err));
    CHECK(!r.settle(err));
    CHECK(err == "layer 3 never rang");
    CHECK(r.settle(err));
    // a job that ends without calling launched() and without an error
    CHECK(r.start([](const std::function<void()>&, std::string&) { return true; }, err));
    // start() settles the job before: its error reaches the start
    err.clear();
    CHECK(r.start([](const std::function<void()>& launched, std::string& e) {
        launched();
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
        e = "late";
        return false;
    }, err));
    bool ran = false;
    CHECK(!r.start([&](const std::function<void()>& launched, std::string&) { ran = true; launched(); return true; }, err));
    CHECK(err == "late" && !ran);
}

} // namespace

/// PfStart / PfWait: a prompt chunk read ahead into one of two row buffers (link protocol 4).
void test_prefill_ahead() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;   // the engine's layout with the second prompt row buffer (slot 5)
    std::string err;
    CHECK(SharedRegion::create({8 * sizeof(float) * 16, 64, 4096, 8 * sizeof(float) * 16, 64, 4096}, region, err));
    RemoteFrontStage front(s.host, 5000);
    CHECK(front.hello(test_identity(), region, err));
    const int32_t c0[3] = {1, 2, 3}, c1[2] = {4, 5}, c2[2] = {6, 7};
    CHECK(!front.prefill_wait(0, err));                     // nothing in flight
    CHECK(err == "no prompt chunk in flight in that buffer");
    CHECK(!front.prefill_start(c0, 3, 0, 2, err));          // no such buffer (refused on the host)
    CHECK(front.prefill_start(c0, 3, 0, 0, err));           // chunk 0 into buffer 0
    CHECK(!front.prefill_start(c1, 2, 3, 1, err));          // one chunk in flight at a time
    CHECK(err == "a prompt chunk is still in flight");
    CHECK(!front.prefill_wait(1, err));                     // not the buffer in flight: that also ends it
    CHECK(front.prefill_start(c1, 2, 3, 1, err));           // chunk 1 into buffer 1, ahead
    CHECK(static_cast<float*>(region.slot(5))[0] == 5.75f && static_cast<float*>(region.slot(2))[0] == 3.75f);
    CHECK(front.prefill_wait(1, err));
    CHECK(!front.prefill_start(c2, 2, 4, 0, err));          // not where the session is
    CHECK(err.find("out of step") != std::string::npos);
    backend.fail_next_pf = true;                            // a failed read is reported by its wait
    CHECK(front.prefill_start(c2, 2, 5, 0, err));
    CHECK(!front.prefill_wait(0, err));
    CHECK(err == "stub prompt failure");
    CHECK(front.session(SessionOp::Reset, 0, 0, err));
    CHECK(front.prefill_start(c0, 3, 0, 0, err));           // a chunk nobody waits for: the next operation ends it
    CHECK(front.session(SessionOp::Abandon, 0, 0, err));
    CHECK(!front.prefill_wait(0, err));
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2, 3}));
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
    const std::vector<std::string> want = {"attach", "pf_start 3 0 0 3", "pf_start 2 3 1 5", "pf_wait 1", "pf_start 2 5 0 7",
                                           "pf_wait 0", "session 1 0", "pf_start 3 0 0 3", "session 6 0"};
    CHECK(backend.calls == want);
    if (backend.calls != want) for (const std::string& c : backend.calls) std::fprintf(stderr, "  call: %s\n", c.c_str());
}

/// STRATA_MIXED_LOG_CHECKSUMS's checksum: every byte counts, at every length, and rows written over while they are read are seen.
void test_cache_budget() {   // the conversation cache's automatic size (reports 0172, 0175)
    using strata::mixed_split::auto_cache_mib;
    const auto GiB = [](uint64_t n) { return std::optional<uint64_t>(n << 30); };
    CHECK(auto_cache_mib(0, GiB(4), 2560, 0, 48) == 0);             // off stays off
    CHECK(auto_cache_mib(0, {}, 2560, 14, 48) == 0);
    CHECK(auto_cache_mib(2048, GiB(8), 2560, 15, 48) == 2048);      // little RAM: vanilla's size, with a front stage or without
    CHECK(auto_cache_mib(2048, GiB(8), 2560, 0, 48) == 2048);
    CHECK(auto_cache_mib(8192, GiB(30), 2560, 0, 48) == 11264);     // AMD cards alone: 40% of 27.5 GiB
    CHECK(auto_cache_mib(8192, GiB(45), 2560, 0, 48) == 16384);     // the maximum
    CHECK(auto_cache_mib(8192, GiB(45), 2560, 14, 48) == 11520);    // the host's 34 of 48 layers' share of it
    CHECK(auto_cache_mib(8192, GiB(25), 2560, 14, 48) == 8192);     // never under vanilla's
    CHECK(auto_cache_mib(8192, GiB(1000), 0, 0, 48) == 16384);
}

void test_unknown_settings() {
    using strata::mixed_split::unknown_settings;
    const char* env[] = {"PATH=/bin", "STRATA_MIXED_FRONT_DRAFTER=1", "STRATA_MIXED_C3=1", "STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS=1", "STRATA_PF_GEMM=1",
                         "STRATA_MIXED_ADRAFT_GATE", "STRATA_MIXED_DRAFT_GATES=1", nullptr};
    const auto u = unknown_settings(env);
    CHECK(u.size() == 3 && u[0] == "STRATA_MIXED_ADRAFT_GATE" && u[1] == "STRATA_MIXED_C3" && u[2] == "STRATA_MIXED_DRAFT_GATES");
    const char* none[] = {nullptr};
    CHECK(unknown_settings(none).empty() && unknown_settings(nullptr).empty());
}

void test_keep_awake() {   // STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS
    using strata::mixed_split::KeepAwake;
    CHECK(KeepAwake::interval(0.0) == 0.0 && KeepAwake::interval(-1.0) == 0.0 && KeepAwake::interval(1.0) == 1.0);
    CHECK(KeepAwake::interval(0.001) == 0.1);
    KeepAwake off(0.0);
    for (double t = 0; t < 50; t += 0.5) CHECK(!off.due(t));
    off.window_starts(3.0);                       // the first window of an answer has no window before it
    CHECK(off.rests() == 0);
    off.window_done(10.0); off.window_starts(11.0);
    off.window_done(20.0); off.window_starts(23.0);
    off.window_done(30.0); off.window_starts(36.0);
    CHECK(off.rests() == 3 && off.over2() == 2 && off.over5() == 1 && off.kernels() == 0);   // counted with the option off, too
    CHECK(off.report().find("3.33 ms on average") != std::string::npos);
    CHECK(off.report().find("keep awake: off") != std::string::npos);

    KeepAwake on(1.0);
    on.window_done(100.0);
    int n = 0;
    for (int i = 0; i < 450; ++i) n += on.due(100.0 + 0.01 * i);   // 4.5 ms of polling
    CHECK(n == 4 && on.kernels() == 4);
    on.window_starts(104.5);
    on.window_done(110.0);
    CHECK(!on.due(110.5) && on.due(111.0) && !on.due(111.5));
    CHECK(on.due(1109.0) && !on.due(1111.0) && !on.due(5000.0));     // a wait of more than a second: no more kernels
    on.window_done(6000.0);
    CHECK(on.due(6001.0));
}

void test_row_check() {
    std::vector<unsigned char> a(1000);
    for (size_t i = 0; i < a.size(); ++i) a[i] = (unsigned char) (i * 7);
    for (size_t n : {(size_t) 0, (size_t) 1, (size_t) 31, (size_t) 32, (size_t) 33, (size_t) 1000}) {
        const uint64_t h = row_hash(a.data(), n);
        CHECK(h == row_hash(a.data(), n));
        for (size_t i = 0; i < n; ++i) {
            a[i] ^= 1;
            CHECK(row_hash(a.data(), n) != h);
            a[i] ^= 1;
        }
        if (n > 0) CHECK(row_hash(a.data(), n - 1) != h);
    }
    std::vector<unsigned char> swapped = a;                // two pieces in the other order
    for (size_t i = 0; i < 32; ++i) std::swap(swapped[i], swapped[i + 32]);
    CHECK(row_hash(swapped.data(), 64) != row_hash(a.data(), 64));
    RowCheck c;
    uint64_t now = 0;
    CHECK(c.still_the_same(now));                          // no chunk yet
    c.arrive(a.data(), a.size(), 0, 10);
    CHECK(c.still_the_same(now));
    c.arrive(a.data(), a.size(), 10, 10);
    a[500] ^= 4;
    CHECK(!c.still_the_same(now) && now != c.at_arrival);
    CHECK(c.still_the_same(now));                          // once per chunk
}

/// Report 0170: the front stage's part of a checkpoint is saved between a chunk's wait and the next chunk's start, so the
/// next chunk can be read ahead; asked for while that chunk is in flight (when the first host stage gets there) is too late.
void test_checkpoint_ahead() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;
    std::string err;
    CHECK(SharedRegion::create({8 * sizeof(float) * 16, 64, 4096, 8 * sizeof(float) * 16, 64, 4096}, region, err));
    RemoteFrontStage front(s.host, 5000);
    CHECK(front.hello(test_identity(), region, err));
    const std::vector<int32_t> ids = {1, 2, 3, 4, 5, 6};
    CHECK(front.prefill_start(ids.data(), 2, 0, 0, err));
    CHECK(front.prefill_wait(0, err));
    CHECK(front.session(SessionOp::Snapshot, token_key(ids.data(), 2), 2, err));       // saved ahead, at the chunk's end
    CHECK(front.prefill_start(ids.data() + 2, 2, 2, 1, err));                          // the next chunk goes on at once
    CHECK(front.prefill_wait(1, err));                                                 // no call in between: it is still there
    CHECK(front.prefill_start(ids.data() + 4, 2, 4, 0, err));
    CHECK(!front.session(SessionOp::Snapshot, token_key(ids.data(), 4), 4, err));      // too late: the session holds 6
    CHECK(!front.prefill_wait(0, err));                                                // and it ended the chunk's wait
    // a request stopped here goes on from the checkpoint
    CHECK(front.session(SessionOp::Restore, token_key(ids.data(), 2), 2, err));
    CHECK(backend.book.history() == std::vector<int32_t>({1, 2}));
    CHECK(backend.state == "1,2,");
    CHECK(front.prefill_start(ids.data() + 2, 2, 2, 0, err));
    CHECK(front.prefill_wait(0, err));
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
}

// Report 0153: with several host cards the last stage sends the drafter's prompt rows (source 3, slot 8) from its own
// thread while the first stage reads the next chunks over the same link.  Every call must get its own reply.
void test_link_two_threads() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;   // nine slots: slot 8 the drafter's prompt rows of its own
    std::string err;
    CHECK(SharedRegion::create({8 * sizeof(float) * 16, 64, 4096, 8 * sizeof(float) * 16, 64, 4096, 4096, sizeof(DraftChainSlot),
                                4096}, region, err));
    RemoteFrontStage front(s.host, 5000);
    CHECK(front.hello(test_identity(), region, err));
    constexpr int kChunks = 400;
    std::atomic<int> bad_a{0}, bad_b{0};
    std::thread last_stage([&] {   // the drafter's rows, chunk by chunk
        const int32_t nx[3] = {2, 3, 4};
        std::string e;
        for (int i = 0; i < kChunks; ++i)
            if (!front.mtp_prefill(3, 3, 3 * i, 3 * kChunks, nx, e)) bad_b++;
    });
    {   // the first stage: the next chunks, read ahead and waited for
        const int32_t c[3] = {1, 2, 3};
        std::string e;
        for (int i = 0; i < kChunks; ++i) {
            if (!front.prefill_start(c, 3, 3 * i, i & 1, e)) bad_a++;
            if (!front.prefill_wait(i & 1, e)) bad_a++;
        }
    }
    last_stage.join();
    CHECK(bad_a.load() == 0 && bad_b.load() == 0);
    CHECK(!front.broken());
    if (front.broken() || bad_a.load() || bad_b.load()) std::fprintf(stderr, "  two threads: %d / %d failed calls\n", bad_a.load(), bad_b.load());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
    int n_pf = 0, n_mtp = 0;
    for (const std::string& c : backend.calls) {
        if (c.rfind("pf_start", 0) == 0) n_pf++;
        if (c.rfind("mtp_prefill 3 ", 0) == 0) n_mtp++;
    }
    CHECK(n_pf == kChunks && n_mtp == kChunks);
}

// The drafter on the front stage (handoff 0144): its calls beside a prompt chunk in flight, the draft's reply, the
// chain's outputs in the shared slot, the status before the hello, the floor after session operations.
void test_drafter_link() {
    Pair s;
    test::BookBackend backend;
    int rc = -1;
    std::string serr;
    std::thread worker([&] { rc = serve_front(s.worker, backend, serr); });
    SharedRegion region;   // the engine's eight slots: ..., the drafter's rows (6) and the chain's outputs (7)
    std::string err;
    CHECK(SharedRegion::create({8 * sizeof(float) * 16, 64, 4096, 8 * sizeof(float) * 16, 64, 4096, 4096, sizeof(DraftChainSlot)},
                               region, err));
    RemoteFrontStage front(s.host, 5000);
    CHECK(front.hello(test_identity(), region, err));
    const int32_t c0[3] = {1, 2, 3}, c1[2] = {4, 5}, nx[3] = {2, 3, 4};
    CHECK(front.prefill_start(c0, 3, 0, 0, err));
    CHECK(front.prefill_wait(0, err));
    CHECK(front.prefill_start(c1, 2, 3, 1, err));          // chunk 1 ahead, while chunk 0's final rows go to the drafter
    CHECK(front.mtp_prefill(1, 3, 0, 5, nx, err));         // ... from buffer 0: the chunk in flight stays
    CHECK(front.prefill_wait(1, err));
    CHECK(!front.mtp_prefill(4, 3, 0, 5, nx, err));        // no such source (refused on the host)
    CHECK(!front.mtp_prefill(0, kDraftRows + 1, 0, 5, nx, err));
    DraftCall d;
    d.T = 3;
    d.p = 5;
    d.a = 1;
    d.tokens = {7, 8, 9};
    d.max_drafts = 3;
    DraftOut out;
    CHECK(front.mtp_draft(d, out, err));
    CHECK(out.n_drafts == 2 && out.drafts == std::vector<int32_t>({107, 108}) && out.probs.size() == 2 && out.probs[1] == 0.5f);
    d.a = 3;                                               // past the window (refused on the host)
    CHECK(!front.mtp_draft(d, out, err));
    DraftCall c;
    c.T = 2;
    c.p = 7;
    c.a = 1;
    c.tokens = {10, 11};
    c.force = {40};
    c.n_out = 3;
    c.n_early = 3;
    c.seq = 9;
    CHECK(front.mtp_chain(c, err));
    const auto* slot = static_cast<const DraftChainSlot*>(region.slot(7));
    int32_t tok[kDraftMaxOut] = {};
    float prob[kDraftMaxOut] = {};
    int landed = 0;
    bool done = false;
    CHECK(chain_read(slot, 9, 0, tok, prob, landed, done));
    CHECK(landed == 3 && done && tok[0] == 40 && tok[1] == 211 && tok[2] == 212 && prob[2] == 0.25f);
    CHECK(!chain_read(slot, 8, 0, tok, prob, landed, done));   // another chain's number
    CHECK(front.mtp_chain_extend(9, 5, err));               // the guess gate: the same chain drafts on, its outputs kept
    CHECK(chain_read(slot, 9, 0, tok, prob, landed, done));
    CHECK(landed == 5 && done && tok[0] == 40 && tok[2] == 212 && tok[3] == 303 && tok[4] == 304 && prob[4] == 0.75f);
    CHECK(!front.mtp_chain_extend(9, kDraftMaxOut + 1, err));   // refused on the host
    CHECK(front.mtp_kv_restore(5, err));
    CHECK(!front.broken());
    CHECK(front.shutdown(err));
    worker.join();
    CHECK(rc == 0);
    const std::vector<std::string> want = {"attach", "pf_start 3 0 0 3", "pf_wait 0", "pf_start 2 3 1 5", "mtp_prefill 1 3 0 5 4",
                                           "pf_wait 1", "mtp_draft 3 5 1 3", "mtp_chain 2 3 1 9", "mtp_chain_extend 9 5",
                                           "mtp_kv_restore 5"};
    CHECK(backend.calls == want);
    if (backend.calls != want) for (const std::string& x : backend.calls) std::fprintf(stderr, "  call: %s\n", x.c_str());

    {   // the drafter's status, the one frame the worker sends first
        Pair t;
        bool loaded = false;
        int max_t = 0;
        std::string why;
        CHECK(send_drafter_status(t.worker, true, 8, "", err));
        CHECK(recv_drafter_status(t.host, 1000, loaded, max_t, why, err) && loaded && max_t == 8);
        CHECK(send_drafter_status(t.worker, false, 0, "short of VRAM", err));
        CHECK(recv_drafter_status(t.host, 1000, loaded, max_t, why, err) && !loaded && why == "short of VRAM");
        Frame f;   // anything else first is refused
        f.op = Op::Reply;
        CHECK(send_frame(t.worker, f, -1, 1000, err));
        CHECK(!recv_drafter_status(t.host, 1000, loaded, max_t, why, err));
        CHECK(!recv_drafter_status(t.host, 50, loaded, max_t, why, err));   // nothing sent: a timeout
    }
    bool cleared = false;   // the floor: fresh after an unpark, from 0 on a new sequence, kept otherwise
    CHECK(drafter_floor_after(SessionOp::Unpark, 900, 0, cleared) == 900 && cleared);
    CHECK(drafter_floor_after(SessionOp::Restore, 300, 0, cleared) == 0 && !cleared);     // a checkpoint of the live conversation: its cells stay
    CHECK(drafter_floor_after(SessionOp::Restore, 900, 300, cleared) == 300 && !cleared);
    CHECK(drafter_floor_after(SessionOp::Restore, 300, 900, cleared) == 300 && !cleared);   // below the floor: nothing real under it
    CHECK(drafter_floor_after(SessionOp::Reset, 0, 300, cleared) == 0 && !cleared);
    CHECK(drafter_floor_after(SessionOp::Snapshot, 500, 300, cleared) == 300 && !cleared);
    CHECK(drafter_floor_after(SessionOp::Park, 500, 300, cleared) == 300 && !cleared);
}

int main(int argc, char** argv) {
    test_front_placement();
    test_drafter_link();
    test_link_two_threads();
    test_token_key();
    test_pipelined_link();
    test_prefill_ahead();
    test_checkpoint_ahead();
    test_row_check();
    test_cache_budget();
    test_keep_awake();
    test_unknown_settings();
    test_window_runner();
    test_session_ops();

    test_session_root_kept();
    test_session_drop();
    test_prefix_keys();
    test_session_retention();
    test_host_checkpoints();
    test_prompt_plan();
    test_finite_check();
    test_pinned_upload();
    test_kv_diff();
    test_snapshot_keep_link();
    test_drop_beside_chunk();
    test_session_steer();
    test_image_key();
    test_images_link();
    test_session_images();
    test_shared_region();
    test_link_round_trip();
    test_link_rules();
    test_two_step_accept();
    test_fingerprint();
    test_identity_refused();
    test_protocol_errors();
    test_worker_lost_and_timeout();
    if (argc > 1) test_worker_process(argv[1]);
    else std::fprintf(stderr, "note: no mock worker path given; the process tests were skipped\n");
    if (g_failed) {
        std::fprintf(stderr, "%d check(s) failed\n", g_failed);
        return 1;
    }
    std::printf("mixed split tests passed\n");
    return 0;
}
