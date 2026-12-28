// ncx_mixed_worker.inc - `ncx front-stage`: a worker of the mixed split, serving the front link on descriptor 3 instead of stdin.
// Included by ncx_main.cu after ncx_serve.inc, inside the anonymous namespace.

struct NcxFrontWorker final : ms::FrontBackend {
    struct Part {};
    Engine& e;
    NcxMixed& mx;
    ms::FrontSessionBook<Part, int> book{1, 0};  // the tokens this stage's state stands for
    NcxFrontWorker(Engine& e_, NcxMixed& m_) : e(e_), mx(m_) {}

    bool one_token_windows_commit() const override { return true; }
    bool attach(const ms::LinkIdentity&, ms::SharedRegion&&, std::string& err) override { err = "already attached"; return false; }

    bool forward(const int32_t* tok, int T, std::string& err) {
        try {
            e.forward(tok, T);
            return true;
        } catch (const MixedError& x) {
            err = x.what();
            return false;
        }
    }
    bool run(int T, const int32_t* tok, int64_t pos0, std::string& err) override {
        if (T != 1) { err = "draft windows are not part of this build"; return false; }
        if (!book.on_run(tok, T, pos0, err)) return false;
        const bool ok = forward(tok, T, err);
        if (ok) book.on_commit(1);
        return ok;
    }
    bool commit(int, std::string& err) override { err = "no window to commit"; return false; }
    bool prefill(const int32_t* tok, int64_t n, int64_t pos0, bool, std::string& err) override {
        if (n > e.Tmax) { err = "a prompt chunk of " + std::to_string(n) + " tokens, at most " + std::to_string(e.Tmax); return false; }
        return book.on_prefill(tok, n, pos0, err) && forward(tok, (int)n, err);
    }
    bool session(ms::SessionOp op, int64_t, int64_t, std::string& err) override {
        switch (op) {
            case ms::SessionOp::Reset:
                e.reset();
                book.on_reset();
                return true;
            default:
                err = "session operation " + std::to_string((int)op) + " is not supported by ncx yet";
                return false;
        }
    }
    bool images(ms::FrontImages&, std::string& err) override { err = "images are not supported in a split yet"; return false; }
    bool pl_run(int, int, const int32_t*, int64_t, std::string& err) override { err = "pipelined windows are not supported yet"; return false; }
    bool pl_commit(int, int, std::string& err) override { err = "pipelined windows are not supported yet"; return false; }
    bool pl_undo(int, std::string& err) override { err = "pipelined windows are not supported yet"; return false; }
};

/// Ctrl-C and SIGTERM close the link: the running step ends, then the worker does.  (A GPU process must not be cut off in a step.)
static void ncx_worker_signal(int) { (void)::shutdown(ms::kWorkerSocketFd, SHUT_RDWR); }
static void ncx_worker_streams() {
    const int nul = ::open("/dev/null", O_RDONLY);
    if (nul >= 0) { (void)::dup2(nul, 0); ::close(nul); }
    (void)::dup2(2, 1);  // the host's stdout is the server's: nothing of a worker may land there
    struct sigaction sa {};
    sa.sa_handler = ncx_worker_signal;
    (void)::sigaction(SIGINT, &sa, nullptr);
    (void)::sigaction(SIGTERM, &sa, nullptr);
}

static int run_front_stage(Engine& e, NcxMixed& mx) {
    std::string err;
    ms::LinkIdentity theirs;
    ms::SharedRegion region;
    uint64_t seq = 0;
    const ms::Recv r = ms::front_accept(ms::kWorkerSocketFd, theirs, region, seq, err);
    if (r == ms::Recv::Eof) return 0;  // the host has gone
    if (r != ms::Recv::Ok) { std::fprintf(stderr, "[ncx] stage %d: %s\n", mx.stage, err.c_str()); return 1; }
    const ms::LinkIdentity mine = mx.identity(e, mx.stage);
    std::string why = mine.difference(theirs);
    const bool ok = why.empty() && mx.map_region(std::move(region), why);
    if (!ms::front_accept_reply(ms::kWorkerSocketFd, seq, ok, why, err)) { std::fprintf(stderr, "[ncx] stage %d: %s\n", mx.stage, err.c_str()); return 1; }
    if (!ok) { std::fprintf(stderr, "[ncx] stage %d refuses the host: %s\n", mx.stage, why.c_str()); return 1; }
    mx.linked = true;
    std::fprintf(stderr, "[ncx] stage %d/%d ready\n", mx.stage, mx.n_stages);
    NcxFrontWorker w(e, mx);
    w.book.on_reset();
    const int rc = ms::serve_front_greeted(ms::kWorkerSocketFd, w, theirs, err);
    if (rc != 0) std::fprintf(stderr, "[ncx] stage %d: %s\n", mx.stage, err.c_str());
    CK(cudaDeviceSynchronize());
    return rc;
}

/// The split's options.  On the host, `--front-exe` starts a new worker and the options after it belong to that one.
struct MixedArgs {
    std::vector<NcxMixed::WorkerSpec> workers;
    int stage = -1, n_stages = 0, begin = -1, end = -1;
    std::string bad;

    template <class Next>
    bool option(const std::string& a, Next nx) {
        auto worker = [&]() -> NcxMixed::WorkerSpec& {
            if (workers.empty()) { bad = a + " comes before --front-exe"; workers.emplace_back(); }
            return workers.back();
        };
        if (a == "--front-exe") { workers.emplace_back(); workers.back().exe = nx(); }
        else if (a == "--front-layers") worker().layers = std::atoi(nx().c_str());
        else if (a == "--front-gpu") worker().gpu = nx();
        else if (a == "--front-arg") worker().args.push_back(nx());
        else if (a == "--stage") { if (std::sscanf(nx().c_str(), "%d/%d", &stage, &n_stages) != 2) bad = "--stage needs S/N"; }
        else if (a == "--stage-layers") { if (std::sscanf(nx().c_str(), "%d:%d", &begin, &end) != 2) bad = "--stage-layers needs BEGIN:END"; }
        else return false;
        return true;
    }
    bool split(const std::string& cmd) const { return !workers.empty() || cmd == "front-stage"; }
    void apply(NcxMixed& mx, const std::string& cmd, const std::string& model, int ctx, int tmax, NcKvType kv, std::string& err) {
        err = bad;
        mx.model = model;
        if (!err.empty()) return;
        if (cmd == "front-stage") {
            if (!workers.empty()) err = "a worker cannot have workers";
            else if (stage < 0 || n_stages < 2 || stage >= n_stages - 1 || begin < 0 || end <= begin) err = "front-stage needs --stage S/N and --stage-layers BEGIN:END (the host starts it)";
            else if (::fcntl(ms::kWorkerSocketFd, F_GETFD) < 0) err = "front-stage is started by the host, not by hand";
            mx.stage = stage;
            mx.n_stages = n_stages;
            mx.range = {begin, end};
            if (err.empty()) ncx_worker_streams();
            return;
        }
        if (cmd != "golden" && cmd != "gen" && cmd != "run" && cmd != "dumptaps") { err = "`" + cmd + "` does not work with a split in this build"; return; }
        mx.specs = workers;
        (void)mx.start_workers(ctx, tmax, kv, err);
    }
};
