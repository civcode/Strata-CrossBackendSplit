// ncx_mixed_worker.inc - `ncx front-stage`: a worker of the mixed split, serving the front link on descriptor 3 instead of stdin.
// Included by ncx_main.cu after ncx_serve.inc, inside the anonymous namespace.

struct NcxFrontWorker final : ms::FrontBackend {
    Engine& e;
    NcxMixed& mx;
    ms::FrontSessionBook<NcxCkpt, int> book;  // the tokens this stage's state stands for, and its parts of the host's checkpoints
    int win_pos = 0;                          // where the open window started
    // the host names the parts to keep with every checkpoint; the spare places only cover parts of a branch it has left
    NcxFrontWorker(Engine& e_, NcxMixed& m_, int max_ckpts) : e(e_), mx(m_), book((size_t)std::max(1, max_ckpts) + 4, 0) {}

    bool one_token_windows_commit() const override { return true; }
    bool attach(const ms::LinkIdentity&, ms::SharedRegion&&, std::string& err) override { err = "already attached"; return false; }

    bool forward(const int32_t* tok, int T, std::string& err) {
        // NCX_SPLIT_TEST_REFUSE=N (tests): the first worker refuses its N-th step
        static int refuse_in = std::getenv("NCX_SPLIT_TEST_REFUSE") ? std::atoi(std::getenv("NCX_SPLIT_TEST_REFUSE")) : 0;
        if (refuse_in > 0 && mx.first() && --refuse_in == 0) { err = "refused for a test"; return false; }
        const double t0 = now_s();
        NcxMixed::StepTimes& k = NcxMixed::window_of(e, T) ? mx.t_window : mx.t_chunk;
        bool ok = true;
        try {
            e.forward(tok, T);
        } catch (const MixedError& x) {
            err = x.what();
            ok = false;
        }
        ++k.steps;
        k.rows += T;
        k.own_ms += 1e3 * (now_s() - t0);
        return ok;
    }
    /// One token changes the state at once.  More are a check window: the state waits for the commit (ncx_spec2.inc).
    bool run(int T, const int32_t* tok, int64_t pos0, std::string& err) override {
        if (!book.on_run(tok, T, pos0, err)) return false;
        win_pos = (int)pos0;
        e.record_hist = T > 1;
        const bool ok = forward(tok, T, err);
        e.record_hist = false;
        if (ok && T == 1) book.on_commit(1);
        return ok;
    }
    bool commit(int n, std::string&) override {
        ncx::launch_gdp_commit(e.mtp.d_gdp_commit, e.mtp.n_gdp_commit, n, GDP_HEADS, -1e30f, e.st);
        e.pos = win_pos + n;
        book.on_commit(n);
        return true;
    }
    bool prefill(const int32_t* tok, int64_t n, int64_t pos0, bool, std::string& err) override {
        if (n > e.Tmax) { err = "a prompt chunk of " + std::to_string(n) + " tokens, at most " + std::to_string(e.Tmax); return false; }
        return book.on_prefill(tok, n, pos0, err) && forward(tok, (int)n, err);
    }
    bool keep_parts(const std::vector<int64_t>& lens, std::string&) override {
        (void)book.keep_parts(lens.data(), lens.size());
        return true;
    }
    bool session(ms::SessionOp op, int64_t key, int64_t n, std::string& err) override {
        if (op == ms::SessionOp::Reset || op == ms::SessionOp::Restore) e.img_active = false;
        switch (op) {
            case ms::SessionOp::Reset:
                e.reset();
                book.on_reset();
                book.clear_stores();  // the K/V rows below the old checkpoints are overwritten from now on
                return true;
            case ms::SessionOp::Snapshot: {
                static const bool lose = std::getenv("NCX_SPLIT_TEST_LOSE") != nullptr;  // tests: a part that is not kept
                if (!book.check(key, n, "a checkpoint", err)) return false;
                NcxCkpt c;
                c.toks.assign(book.history().begin(), book.history().end());
                ncx_ckpt_save(e, c);
                if (!lose || !mx.first()) book.put_part(key, n, std::move(c));
                return true;
            }
            case ms::SessionOp::Restore: {
                if (n < 0 || n > (int64_t)book.history().size() || book.key_at(n) != key) {
                    err = "the checkpoint at " + std::to_string(n) + " tokens is not of this conversation";
                    return false;
                }
                const NcxCkpt* c = book.find_part(key, n);
                if (!c) { err = "no checkpoint at " + std::to_string(n) + " tokens is kept here"; return false; }
                ncx_ckpt_restore(e, *c);
                if (!mx.first()) mx.reader.resync(mx.mark(mx.stage - 1));
                book.set_history(std::vector<int32_t>(c->toks.begin(), c->toks.end()));
                return true;
            }
            case ms::SessionOp::Abandon:  // the window is dropped: nothing was committed
                e.pos = (int)book.history().size();
                book.on_abandon();
                return true;
            default:
                err = "session operation " + std::to_string((int)op) + " is not supported by ncx yet";
                return false;
        }
    }
    /// The rows of the pictures in the prompt chunks that follow, until the next Reset or Restore.
    bool images(ms::FrontImages& im, std::string& err) override {
        if (!mx.first()) { err = "pictures go to the first stage"; return false; }
        e.img_emb.resize(im.rows.size());
        for (size_t i = 0; i < im.rows.size(); ++i) { uint32_t u; std::memcpy(&u, &im.rows[i], 4); e.img_emb[i] = (uint16_t)(u >> 16); }
        e.img_count = im.rows.size() / H;
        e.img_next = 0;
        e.img_active = e.img_count > 0;
        return true;
    }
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

static int run_front_stage(Engine& e, NcxMixed& mx, int max_ckpts) {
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
    gdp_hist_setup(e);  // every stage commits its own recurrent layers
    NcxFrontWorker w(e, mx, max_ckpts);
    w.book.on_reset();
    const int rc = ms::serve_front_greeted(ms::kWorkerSocketFd, w, theirs, err);
    if (rc != 0) std::fprintf(stderr, "[ncx] stage %d: %s\n", mx.stage, err.c_str());
    CK(cudaDeviceSynchronize());
    return rc;
}

/// `ncx plan-stages`: what every possible stage would need on this card, as JSON.  Reads the model's header and the card's free
/// memory, loads nothing.  A range that ends with the last layer is a host (head, drafter when --dmtp5 is given), any other a worker.
static int cmd_plan_stages(const std::string& model, int ctx, int tmax, NcKvType kv, bool drafter, double cap_gib) {
    Engine pe;
    std::string err;
    if (!pe.pack.open(model, err)) { std::fprintf(stderr, "%s\n", err.c_str()); return 1; }
    if (!pe.pack.is_gguf) { std::fprintf(stderr, "a split needs a GSQ-RCO GGUF\n"); return 1; }
    size_t fb = 0, tb = 0;
    CK(cudaSetDevice(0));
    ncx_mem_info(&fb, &tb);
    if (!ncx::detect_arch(0, pe.arch)) { std::fprintf(stderr, "no card\n"); return 1; }
    pe.acfg = ncx::arch_table(pe.arch.cls);
    ncx::arch_vram_rules(pe.acfg, pe.arch, cap_gib);
    ncx::arch_apply_env(pe.acfg);
    if (g_vram_reserve_mib >= 0 && cap_gib <= 0) pe.acfg.reserve_gib = g_vram_reserve_mib / 1024.0;
    pe.arch_ready = true;
    pe.max_ctx = ctx;
    pe.Tmax = tmax;
    pe.kv_type = kv;
    pe.want_hist = true;
    constexpr double GIB = 1073741824.0;
    const double base = std::min((double)tb, (double)fb + 0.78 * GIB) / GIB;  // as Engine::load
    const double budget = cap_gib > 0 ? std::min(base, cap_gib) : base;
    const int hot = default_mtp_hot_experts(budget);
    const double mtp = !drafter ? 0 : (hot > 0 && hot < NEXP) ? 0.36 : 1.07;   // as main() before Engine::load
    const auto tensors = pe.pack.tensors;
    const auto layers = pe.pack.layer_ids, moe = pe.pack.moe_ids;
    const auto experts = pe.pack.experts;
    const int n = (int)layers.size();
    std::printf("{\"layers\":%d,\"expert_layers\":%zu,\"card_gib\":%.3f,\"budget_gib\":%.3f,\"ranges\":[", n, moe.size(), tb / GIB, budget);
    bool comma = false;
    for (int b = 0; b < n; ++b)
        for (int e = b + 1; e <= n; ++e) {
            pe.pack.tensors = tensors;
            pe.pack.layer_ids = layers;
            pe.pack.moe_ids = moe;
            pe.pack.experts = experts;
            ncx_shrink_pack(pe.pack, {b, e}, e == n, false);
            pe.mtp_gib_plan = e == n ? mtp : 0;
            const Engine::Plan p = pe.plan(base, cap_gib);
            const double x = pe.pack.sec_len[4] / GIB;
            // free after loading, beyond the reserve; below zero: that much is missing
            std::printf("%s[%d,%d,%zu,%.3f,%.3f]", comma ? "," : "", b, e, pe.pack.moe_ids.size(), x, p.budget - (p.total - p.experts) - pe.acfg.reserve_gib - x - 0.0625);
            comma = true;
        }
    std::printf("]}\n");
    return 0;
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
        else if (a == "--vision-exe") g_pictures.exe = nx();
        else if (a == "--vision-gpu") g_pictures.card = nx();
        else if (a == "--vision-idle") g_pictures.idle_s = std::atof(nx().c_str());
        else if (a == "--stage") { if (std::sscanf(nx().c_str(), "%d/%d", &stage, &n_stages) != 2) bad = "--stage needs S/N"; }
        else if (a == "--stage-layers") { if (std::sscanf(nx().c_str(), "%d:%d", &begin, &end) != 2) bad = "--stage-layers needs BEGIN:END"; }
        else return false;
        return true;
    }
    bool split(const std::string& cmd) const { return !workers.empty() || cmd == "front-stage"; }
    void apply(NcxMixed& mx, const std::string& cmd, const std::string& model, int ctx, int tmax, NcKvType kv, int max_ckpts, std::string& err) {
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
        static const char* const known[] = {"serve", "golden", "gen", "run", "dumptaps", "spec", "spec2", "ident2", "bench"};
        if (std::none_of(std::begin(known), std::end(known), [&](const char* k) { return cmd == k; })) { err = "`" + cmd + "` does not work with a split in this build"; return; }
        mx.specs = workers;
        (void)mx.start_workers(ctx, tmax, kv, max_ckpts, err);
    }
};
