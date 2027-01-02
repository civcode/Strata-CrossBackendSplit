// ncx_mixed_worker.inc - `ncx front-stage`: a worker of the mixed split, serving the front link on descriptor 3 instead of stdin.
// Included by ncx_main.cu after ncx_serve.inc, inside the anonymous namespace.

struct NcxFrontWorker final : ms::FrontBackend, ms::PipeStage {
    Engine& e;
    NcxMixed& mx;
    ms::FrontSessionBook<NcxCkpt, int> book;  // the tokens this stage's state stands for, and its parts of the host's checkpoints
    int win_pos = 0;                          // where the open window started
    int guessed = 0;                          // (for the trace: the step under way was started on a guess)
    std::mutex book_mu;                       // while a prompt is read ahead, its thread and the link's both use the book
    std::vector<int64_t> ahead_saves;         // where the last plan keeps checkpoints
    std::map<int64_t, NcxParkedConv> chats;   // this stage's parts of the conversations the host keeps
    // windows started ahead: the last window, the one it was started upon, and a copy of the recurrent state from before both
    struct Win { int pos0 = 0, rows = 0, parity = 0; bool open = false; } cur, before;
    ncx::BlockCopy *d_keep = nullptr, *d_back = nullptr;
    int n_copy = 0;
    ms::PipeRunner pipe;
    ms::AheadRunner ahead;                    // (last: the threads end before the rest goes)
    // the host names the parts to keep with every checkpoint; the spare places only cover parts of a branch it has left
    NcxFrontWorker(Engine& e_, NcxMixed& m_, int max_ckpts) : e(e_), mx(m_), book((size_t)std::max(1, max_ckpts) + 12, 0) {}  // (a plan is some checkpoints ahead of the host)

    bool one_token_windows_commit() const override { return true; }
    bool attach(const ms::LinkIdentity&, ms::SharedRegion&&, std::string& err) override { err = "already attached"; return false; }

    bool forward(const int32_t* tok, int T, std::string& err) {
        // NCX_TEST_WORKER_REFUSE_STEP=N (tests): the first worker refuses its N-th step
        static int refuse_in = (int)ms::setting("NCX_TEST_WORKER_REFUSE_STEP", 0);
        if (refuse_in > 0 && mx.first() && --refuse_in == 0) { err = "refused for a test"; return false; }
        // NCX_TEST_SLOW_PREFILL_MS=MS (tests): a prompt chunk takes that much longer on every worker
        static const int slow_ms = (int)ms::setting("NCX_TEST_SLOW_PREFILL_MS", 0);
        static const int slow_win_ms = (int)ms::setting("NCX_TEST_SLOW_WINDOW_MS", 0);  // the same for a window
        const double t0 = now_s();
        if (const int ms = NcxMixed::window_of(e, T) ? slow_win_ms : slow_ms; ms > 0) ::usleep((useconds_t)ms * 1000);
        NcxMixed::StepTimes& k = NcxMixed::window_of(e, T) ? mx.t_window : mx.t_chunk;
        bool ok = true;
        try {
            e.forward(tok, T);
        } catch (const MixedError& x) {
            err = x.what();
            ok = false;
        }
        const double t1 = now_s();
        ++k.steps;
        k.rows += T;
        k.own_ms += 1e3 * (t1 - t0);
        g_trace.add({NcxMixed::window_of(e, T) ? "window" : "chunk", e.pos - T, T, guessed, 0, 0, {t0, t1}});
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
        mx.awake.until = now_s() + 0.25;  // the next window comes within milliseconds, or the answer has ended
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
        std::lock_guard<std::mutex> lk(book_mu);
        std::vector<int64_t> keep = lens;  // the host has not come to the later checkpoints of the plan yet
        const int64_t upto = lens.empty() ? 0 : *std::max_element(lens.begin(), lens.end());
        for (const int64_t n : ahead_saves) if (n > upto) keep.push_back(n);
        (void)book.keep_parts(keep.data(), keep.size());
        return true;
    }
    /// The state now, as this stage's part of the host's checkpoint at `n` tokens.
    void save_part(int64_t key, int64_t n) {
        static const bool lose = ms::setting_on("NCX_TEST_LOSE_CHECKPOINT");  // tests: a part that is not kept
        NcxCkpt c;
        c.toks.assign(book.history().begin(), book.history().end());
        ncx_ckpt_save(e, c);
        std::lock_guard<std::mutex> lk(book_mu);
        if (!lose || !mx.first()) book.put_part(key, n, std::move(c));
    }
    bool ahead_begin(const std::vector<ms::AheadChunk>& chunks, const int32_t* tok, int64_t pos0, std::string& err) override {
        if (ahead.active()) { err = "a prompt is already read ahead"; return false; }
        int64_t n = pos0;
        ahead_saves.clear();
        for (const auto& c : chunks) { n += c.rows; if (c.save) ahead_saves.push_back(n); }
        mx.awake.until = 0;  // (as below)
        ahead.start(chunks, std::vector<int32_t>(tok, tok + (n - pos0)), pos0, mx.first() ? nullptr : mx.ring(mx.stage - 1), mx.ring(mx.stage), mx.ahead_ctl(),
                    [this](uint64_t i, const int32_t* t, const ms::AheadChunk& c, int64_t at, std::string& why) {
                        { std::lock_guard<std::mutex> lk(book_mu); if (!book.on_prefill(t, c.rows, at, why)) return false; }
                        mx.ahead_i = (int64_t)i;
                        const bool ok = forward(t, c.rows, why);
                        mx.ahead_i = -1;
                        if (ok && c.save) save_part(book.key_at(at + c.rows), at + c.rows);
                        return ok;
                    });
        return true;
    }
    bool ahead_end(std::string& err) override { return ahead.end(err); }
    /// Room for one copy of what `launch_gdp_commit` changes and reads.
    bool pipe_room(std::string& err) {
        if (d_keep) return true;
        if (const char* v = ms::setting("NCX_TEST_NO_ROOM_ON_STAGE"); v && std::atoi(v) == mx.stage) { err = "no room on the card for a copy of the state (test)"; return false; }
        std::vector<ncx::BlockCopy> there, back;
        size_t words = 0;
        auto add = [&](void* live, size_t bytes) {
            for (size_t at = 0; at < bytes / 4; at += ncx::BLOCK_COPY_WORDS) {
                const uint32_t n = (uint32_t)std::min<size_t>(ncx::BLOCK_COPY_WORDS, bytes / 4 - at);
                there.push_back({(uint32_t*)(words * 4), (const uint32_t*)live + at, n, 0});
                words += n;
            }
        };
        for (auto& l : e.L) {
            if (l.mixer != 1) continue;
            add(l.gdp.q_conv, (size_t)DQ * 6);
            add(l.gdp.k_conv, (size_t)DK * 6);
            add(l.gdp.v_conv, (size_t)DV * 6);
            add(l.gdp.ssm, (size_t)GDP_HEADS * GDP_V * GDP_QK * 4);
            add(l.gdp.ver_fused, (size_t)HIST_SLOTS * GDP_FUSED * 2);
        }
        uint32_t* room = nullptr;
        ncx::BlockCopy* tables = nullptr;
        const size_t n = there.size();
        if (n == 0) { d_keep = d_back = (ncx::BlockCopy*)8; return true; }  // no recurrent layer here: nothing to copy
        if (cudaMalloc((void**)&room, words * 4) != cudaSuccess || cudaMalloc((void**)&tables, 2 * n * sizeof(ncx::BlockCopy)) != cudaSuccess) {
            (void)cudaGetLastError();
            if (room) (void)cudaFree(room);
            err = "no room on the card for a copy of the state (" + std::to_string(words * 4 / 1048576) + " MiB)";
            return false;
        }
        for (auto& c : there) {
            c.dst = room + (size_t)c.dst / 4;
            back.push_back({(uint32_t*)c.src, c.dst, c.words, 0});
        }
        CK(cudaMemcpy(tables, there.data(), n * sizeof(ncx::BlockCopy), cudaMemcpyHostToDevice));
        CK(cudaMemcpy(tables + n, back.data(), n * sizeof(ncx::BlockCopy), cudaMemcpyHostToDevice));
        d_keep = tables;
        d_back = tables + n;
        n_copy = (int)n;
        return true;
    }
    bool pipe_begin(int64_t pos0, std::string& err) override {
        if (ahead.active() || pipe.active()) { err = "a prompt or an answer is still under way"; return false; }
        if (e.pos != pos0 || (int64_t)book.history().size() != pos0) { err = "windows at " + std::to_string(pos0) + " tokens, but this stage holds " + std::to_string(e.pos); return false; }
        if (!pipe_room(err)) return false;
        cur = before = Win{};
        void* first = mx.region->slot(ms::mark_slot(0));
        mx.awake.until = 0;  // (the card belongs to the other thread now)
        pipe.start(*this, ms::pipe_cmds(first), ms::pipe_control(first), mx.first() ? nullptr : mx.pipe_hop(mx.stage - 1), mx.pipe_hop(mx.stage));
        return true;
    }
    bool pipe_end(std::string& err) override { return pipe.end(err); }
    void pipe_idle() override { mx.keep_awake(e); }
    bool pipe_run(uint64_t w, const int32_t* tok, int T, int64_t pos0, bool on_guess, std::string& err) override {
        if (on_guess) {
            ncx::launch_block_copy(d_keep, n_copy, e.st);
            if (cur.open && !pipe_commit(cur.rows, err)) return false;
        } else if (cur.open) {
            err = "the window before is still open";
            return false;
        }
        const int parity = (int)(w % 2);
        if (!book.on_pl_run(parity, tok, T, pos0, err)) return false;
        before = cur;
        cur = {(int)pos0, T, parity, T > 1};
        mx.pipe_w = w;
        e.record_hist = T > 1;
        guessed = on_guess;
        const bool ok = forward(tok, T, err);
        guessed = 0;
        e.record_hist = false;
        mx.pipe_w = 0;
        return ok && (T > 1 || book.on_pl_commit(parity, 1, err));
    }
    bool pipe_commit(int n, std::string& err) override {
        if (!cur.open) { err = "no open window"; return cur.rows == 1 && n == 1; }
        ncx::launch_gdp_commit(e.mtp.d_gdp_commit, e.mtp.n_gdp_commit, n, GDP_HEADS, -1e30f, e.st);
        e.pos = cur.pos0 + n;
        cur.open = false;
        return book.on_pl_commit(cur.parity, n, err);
    }
    bool pipe_undo(int n, std::string& err) override {
        if (g_trace.on) { const double t = now_s(); g_trace.add({"undo", cur.pos0, cur.rows, 1, 0, 0, {t, t}}); }
        ncx::launch_block_copy(d_back, n_copy, e.st);
        if (!book.on_pl_undo(cur.parity, err)) return false;
        cur = before;
        e.pos = cur.pos0 + n;
        if (cur.rows < 2) return true;  // a window of one row had changed the state before the copy was made
        cur.open = true;
        return book.on_pl_undo(cur.parity, err) && pipe_commit(n, err);
    }
    bool chat_park(int64_t id, int64_t key, int64_t n, const std::vector<int64_t>& lens, int64_t& bytes, std::string& err) override {
        if (ahead.active()) { err = "a prompt is still read ahead"; return false; }
        if (!book.check(key, n, "a conversation to keep", err)) return false;
        if (e.pos != n) { err = "the state stands at " + std::to_string(e.pos) + " tokens, not at " + std::to_string(n); return false; }
        try {
            std::vector<NcxCkpt> cks;
            for (const int64_t len : lens) {
                const NcxCkpt* c = len >= 0 && len <= n ? book.find_part(book.key_at(len), len) : nullptr;
                if (c) cks.push_back(*c);
                else if (len != n) { err = "no checkpoint at " + std::to_string(len) + " tokens is kept here"; return false; }
            }
            NcxParkedConv p;
            ncx_park_save(e, p, std::vector<int>(book.history().begin(), book.history().end()), {}, cks);  // (the one at the end is made here if need be)
            bytes = (int64_t)p.total_bytes();
            static const bool lose = ms::setting_on("NCX_TEST_LOSE_CONVERSATION");  // tests: a part that is not kept
            if (!lose || !mx.first()) chats[id] = std::move(p);
            size_t all = 0;
            for (const auto& [k, c] : chats) all += c.total_bytes();
            std::fprintf(stderr, "[ncx] stage %d: conversations kept: %zu, %.1f MiB here\n", mx.stage, chats.size(), all / 1048576.0);
        } catch (const std::bad_alloc&) {
            err = "not enough RAM";
            return false;
        }
        return true;
    }
    bool chat_resume(int64_t id, int64_t key, int64_t n, std::string& err) override {
        if (ahead.active()) { err = "a prompt is still read ahead"; return false; }
        const auto it = chats.find(id);
        if (it == chats.end()) { err = "conversation " + std::to_string(id) + " is not kept here"; return false; }
        const NcxCkpt* c = nullptr;
        for (const auto& x : it->second.ckpts) if ((int64_t)x.toks.size() == n) c = &x;
        if (!c || ms::token_key(c->toks.data(), n) != key) { err = "conversation " + std::to_string(id) + " has no such checkpoint at " + std::to_string(n) + " tokens here"; return false; }
        e.img_active = false;
        size_t moved = 0;
        if (!ncx_park_restore(e, it->second, *c, moved)) { err = "no room for the attention cache"; return false; }
        book.clear_stores();  // the live conversation's: its K/V rows are gone
        book.set_history(std::vector<int32_t>(c->toks.begin(), c->toks.end()));
        for (const auto& x : it->second.ckpts) {
            const int64_t len = (int64_t)x.toks.size();
            if (len <= n && std::equal(x.toks.begin(), x.toks.end(), c->toks.begin())) book.put_part(book.key_at(len), len, NcxCkpt(x));
        }
        return true;
    }
    bool chat_keep(const std::vector<int64_t>& ids, int64_t& attention, int64_t& recurrent, std::string&) override {
        for (auto it = chats.begin(); it != chats.end();) it = std::find(ids.begin(), ids.end(), it->first) == ids.end() ? chats.erase(it) : std::next(it);
        for (const auto& l : e.L) { attention += l.mixer == 2; recurrent += l.mixer == 1; }
        return true;
    }
    bool session(ms::SessionOp op, int64_t key, int64_t n, std::string& err) override {
        if (ahead.active()) {
            if (op == ms::SessionOp::Snapshot) {  // saved in passing, or about to be
                ahead.reach(n);
                std::lock_guard<std::mutex> lk(book_mu);
                if (book.find_part(key, n)) return true;
                err = "no checkpoint at " + std::to_string(n) + " tokens was kept while the prompt is read ahead";
                return false;
            }
            err = "a prompt is still read ahead";
            return false;
        }
        if (op == ms::SessionOp::Reset || op == ms::SessionOp::Restore) e.img_active = false;
        switch (op) {
            case ms::SessionOp::Reset:
                e.reset();
                book.on_reset();
                book.clear_stores();  // the K/V rows below the old checkpoints are overwritten from now on
                return true;
            case ms::SessionOp::Snapshot: {
                if (!book.check(key, n, "a checkpoint", err)) return false;
                save_part(key, n);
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
    g_trace.role = "stage-" + std::to_string(mx.stage);
    ncx::ValueCheck::get().who = std::to_string(mx.stage);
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
    mx.awake.e = &e;
    ms::while_waiting(&mx.awake);
    const int rc = ms::serve_front_greeted(ms::kWorkerSocketFd, w, theirs, err);
    if (rc != 0) std::fprintf(stderr, "[ncx] stage %d: %s\n", mx.stage, err.c_str());
    w.ahead.cancel();
    w.pipe.cancel();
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
    const double mtp = !drafter ? 0 : mtp_plan_gib(budget, "");   // as main() before Engine::load
    pe.kv_resident_arg = pe.kv_grow_arg = 0;                      // as a stage has it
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
        else if (a == "--draft-exe") g_drafter.exe = nx();
        else if (a == "--draft-gpu") g_drafter.card = nx();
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
        static const char* const known[] = {"serve", "golden", "gen", "run", "dumptaps", "spec", "spec2", "ident2", "ident_wide", "bench"};
        if (std::none_of(std::begin(known), std::end(known), [&](const char* k) { return cmd == k; })) { err = "`" + cmd + "` does not work with a split in this build"; return; }
        mx.specs = workers;
        (void)mx.start_workers(ctx, tmax, kv, max_ckpts, err);
    }
};
