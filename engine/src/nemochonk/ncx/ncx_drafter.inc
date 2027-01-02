// ncx_drafter.inc - the MTP drafter in a process of its own, on any card (STRATA_MIXED_SPLIT).
//
//     ncx serve ... --dmtp5 PACK --draft-exe EXE --draft-gpu CARD
//
// Without these options the drafter lives in the process with the last layers, as upstream has it.  With them `EXE
// draft-worker`, built for either GPU runtime, holds the draft block, its cells and the draft head.  Every decision stays
// here: Spec2, mtp_chain and pipe_ahead are the same, and so is the bookkeeping of the cells (Mtp::mpos ...).  Only the work
// on the drafter's card goes through FarDrafter, at five places: mtp_begin_request, mtp_note_tokens, mtp_draft_step,
// mtp_kv_only, and the cells of a kept conversation.  The trunk's hidden rows, which the drafter starts from, travel in
// shared memory (draft_link.hpp); this process keeps its own copy of the last one (Mtp::h_prev) for the checkpoints.
//
// The drafts are checked like all others, so the answers do not depend on where they come from.
// Included by ncx_main.cu right after ncx_mixed.inc, inside the anonymous namespace.

static void ncx_worker_streams();

struct FarDrafter {
    std::string exe, card, model, path;
    ms::WorkerProcess proc;
    ms::SharedRegion* region = nullptr;  // never freed: it stays registered with the GPU runtime until the process ends
    ms::DraftSender tx;
    size_t state_bytes = 0;              // of all cells
    int beside = -1;                     // the worker on the same card
    long steps = 0;
    double step_ms = 0, wait_ms = 0;

    bool on() const { return !exe.empty(); }
    static ms::DraftLayout layout(int tmax) { return {(size_t)H * 2, std::max(tmax, 1024) + 1}; }

    bool start(Engine& e, std::string& err) {
        const double t0 = now_s();
        const ms::DraftLayout lay = layout(e.Tmax);
        ms::SharedRegion r;
        // a large buffer also takes all cells (32,768 at most) or a whole prompt
        if (!ms::SharedRegion::create(lay.slots(std::max((size_t)32768 * ((size_t)ATT_HD * 2 + 8), (size_t)e.max_ctx * 4)), r, err)) return false;
        region = new ms::SharedRegion(std::move(r));
        if (cudaHostRegister(region->base(), region->bytes(), cudaHostRegisterMapped | cudaHostRegisterPortable) != cudaSuccess) {
            err = std::string("registering its shared memory failed: ") + cudaGetErrorString(cudaGetLastError());
            return false;
        }
        if (!ms::WorkerProcess::launch(exe, {"draft-worker", "--model", model, "--dmtp5", path}, 60000, proc, err,
                                       {{"CUDA_VISIBLE_DEVICES", card}, {"HIP_VISIBLE_DEVICES", card}})) return false;
        ms::RemoteFrontStage hello(proc.socket(), NcxMixed::timeout_ms());
        if (!hello.hello(identity(model, e.Tmax), *region, err, NcxMixed::kLoadTimeoutMs)) {
            int code = 0;
            if (proc.ended(&code)) err = "it ended with code " + std::to_string(code) + "; its own message is above";
            return false;
        }
        const ms::DraftMemory mem(*region, lay);
        state_bytes = (size_t)mem.control->state_bytes;
        tx.begin(mem, proc.socket(), ms::setting("NCX_DRAFTER_TIMEOUT_MS", 30000.0));
        // what of Engine::Mtp this process still needs
        Engine::Mtp& m = e.mtp;
        m.W_mtp = mem.control->window;
        m.scratch_rows = 128;
        m.u1 = e.dalloc<bf16>((size_t)m.scratch_rows * H);
        m.h_prev = e.dalloc<bf16>(H);
        m.dcut = e.acfg.dcut;
        gdp_hist_setup(e);
        m.far = this;
        m.loaded = true;
        if (e.mx) e.mx->also_print = [this] { print_times(); };
        if (e.mx)
            for (size_t s = 0; s < e.mx->specs.size(); ++s)
                if (e.mx->specs[s].exe == exe && e.mx->specs[s].gpu == card) beside = (int)s;
        const std::string where = beside < 0 ? "" : ", beside stage " + std::to_string(beside);
        std::fprintf(stderr, "[ncx] drafter: a process of its own on card %s%s (PID %ld, %d cells, %.1f s)\n", card.c_str(), where.c_str(), (long)proc.pid(), m.W_mtp, now_s() - t0);
        return true;
    }
    static ms::LinkIdentity identity(const std::string& model, int tmax) {
        ms::LinkIdentity id;
        id.model_fingerprint = ms::file_fingerprint(model);
        id.n_layers = 2;  // (the greeting is the workers'; a drafter has no layers of the model)
        id.layer_end = 1;
        id.hc = 1;
        id.n_embd = H;
        id.max_rows = ms::kDrafterRows;
        id.chunk_rows = tmax;
        id.max_context = 1;
        id.build_id = NCX_VERSION "-" NCX_MIXED_BUILD_ID;
        return id;
    }
    void drop() {
        std::string err;
        if (proc.started() && !proc.finish(err) && !err.empty()) std::fprintf(stderr, "[ncx] drafter: %s\n", err.c_str());
    }
    /// It cannot go on: from now on without drafts of its own.  (Copied text and predicted output are still drafted.)
    void lost(Engine& e) {
        if (!e.mtp.loaded) return;
        e.mtp.loaded = false;
        std::fprintf(stderr, "[ncx] drafter: %s; answers are written without it from now on\n", tx.why().c_str());
    }
    ms::DraftCmd* next(Engine& e, ms::DraftOp op, int64_t n) {
        ms::DraftCmd* c = e.mtp.loaded ? tx.next(op) : nullptr;
        if (!c) { lost(e); return nullptr; }
        c->pos = e.pos;
        c->mpos = e.mtp.mpos;
        c->mpos_lo = e.mtp.mpos_lo;
        c->written = e.mtp.ring_max_written;
        c->n = n;
        return c;
    }
    bool large(Engine& e, ms::DraftCmd& c) {
        if (tx.take_large(c)) return true;
        lost(e);
        return false;
    }

    void begin_request(Engine& e, const int* prompt, int n) {
        ms::DraftCmd* c = next(e, ms::DraftOp::Begin, n);
        if (!c || !large(e, *c)) return;
        std::memcpy(tx.memory().large[c->large], prompt, (size_t)n * 4);
        tx.send();
    }
    void note(Engine& e, const int* tok, int n) {
        for (int at = 0; at < n; at += ms::kDrafterRows) {
            const int k = std::min(n - at, ms::kDrafterRows);
            ms::DraftCmd* c = next(e, ms::DraftOp::Note, k);
            if (!c) return;
            std::memcpy(c->tok, tok + at, (size_t)k * 4);
            tx.send();
        }
    }
    /// mtp_kv_only
    void cells(Engine& e, const int* tok, const bf16* hidden, int N, bool save_last_anchor) {
        Engine::Mtp& m = e.mtp;
        const int cap = (int)tx.memory().lay.rows;
        for (int at = 0; at < N; at += cap) {
            const int n = std::min(cap, N - at);
            ms::DraftCmd* c = next(e, ms::DraftOp::Cells, n);
            if (!c || (n > ms::kDrafterRows && !large(e, *c))) return;
            std::memcpy(c->large < 0 ? (void*)c->tok : (void*)tx.memory().large[c->large], tok + at, (size_t)n * 4);
            CK(cudaMemcpyAsync(tx.rows(*c), hidden + (size_t)at * H, (size_t)n * H * 2, cudaMemcpyDeviceToHost, e.st));
            CK(cudaStreamSynchronize(e.st));
            c->flag = save_last_anchor && at + n == N;
            tx.send();
            m.mpos += n;
            m.mpos_lo = std::max(m.mpos_lo, m.mpos - m.W_mtp);
            m.ring_max_written = std::max(m.ring_max_written, m.mpos);
        }
        m.anchor_ready = save_last_anchor;
    }
    /// mtp_draft_step
    ncx::MtpProxyResult step(Engine& e, const int* tok, int cell, int kind) {
        Engine::Mtp& m = e.mtp;
        ncx::MtpProxyResult r{};
        const double t0 = now_s();
        wait_for_card(e);
        const double t1 = now_s();
        ms::DraftCmd* c = next(e, ms::DraftOp::Step, 1);
        if (!c) return r;
        c->cell = cell;
        c->kind = kind;
        if (tok) c->tok[0] = *tok;
        if (kind == 0) {
            CK(cudaMemcpyAsync(tx.rows(*c), m.h_prev, (size_t)H * 2, cudaMemcpyDeviceToHost, e.st));
            CK(cudaStreamSynchronize(e.st));
            c->flag = 1;
        }
        tx.send();
        if (kind != 1) {
            m.mpos_lo = std::max(m.mpos_lo, cell + 1 - m.W_mtp);
            m.ring_max_written = std::max(m.ring_max_written, cell + 1);
        }
        const ms::DraftCmd* a = tx.finish();
        if (!a) { lost(e); return r; }
        r.tok = a->r_tok;
        r.prob = a->r_prob;
        ++steps;
        wait_ms += 1e3 * (t1 - t0);
        step_ms += 1e3 * (now_s() - t1);
        return r;
    }
    /// All cells to or from RAM.  False: they are gone, and so is the drafter.
    bool save_cells(Engine& e, uint8_t* dst) {
        ms::DraftCmd* c = next(e, ms::DraftOp::Save, (int64_t)state_bytes);
        if (!c || !large(e, *c)) return false;
        const int b = c->large;
        tx.send();
        if (!tx.finish()) { lost(e); return false; }
        std::memcpy(dst, tx.memory().large[b], state_bytes);
        return true;
    }
    bool load_cells(Engine& e, const uint8_t* src) {
        ms::DraftCmd* c = next(e, ms::DraftOp::Load, (int64_t)state_bytes);
        if (!c || !large(e, *c)) return false;
        std::memcpy(tx.memory().large[c->large], src, state_bytes);
        tx.send();
        return true;
    }
    /// Windows started ahead: a drafter that shares its card with an early stage waits until that stage has done its part of
    /// the window.  The card is idle after that, and the stage is on the longest path while the drafter is not.
    void wait_for_card(Engine& e) {
        if (!e.mx || !e.mx->pipe.on || beside < 0 || beside >= e.mx->stage - 1) return;
        const ms::PipeHop* h = e.mx->pipe_hop(beside);
        const uint64_t w = e.mx->pipe.w_cur;
        const double until = now_s() + 0.05;
        (void)ms::pipe_wait([&] { return ms::pipe_load(&h->b[w % 2].win) >= w; }, [&] { return ms::pipe_load(&e.mx->pipe_ctl()->stop) != 0 || now_s() > until; });
    }
    void print_times() {
        if (steps) std::fprintf(stderr, "[split] drafter: %ld steps, each %.3f ms, and %.3f ms waiting for its card\n", steps, step_ms / steps, wait_ms / steps);
        steps = 0;
        step_ms = wait_ms = 0;
    }
};
static FarDrafter& g_drafter = *new FarDrafter();  // never destroyed: main ends it by hand

static void mtp_kv_only(Engine& e, const int* tok, const bf16* hidden, int N, bool save_last_anchor);

/// `ncx draft-worker`: the drafter and the output head, nothing else of the model.
static int draft_worker(const std::string& model, const std::string& path) {
    const int fd = ms::kWorkerSocketFd;
    if (::fcntl(fd, F_GETFD) < 0) { std::fprintf(stderr, "[ncx] draft-worker is started by the host, not by hand\n"); return 2; }
    ncx_worker_streams();
    // upstream takes 64 of the 512 experts on a card below 22 GiB, to leave room for the model; here only the free memory counts
    (void)::setenv("NCX_MTP_HOT_EXPERTS", "512", 0);
    (void)::setenv("NCX_ELASTIC_KV", "0", 1);
    size_t free_b = 0, total_b = 0;
    if (cudaSetDevice(0) != cudaSuccess || cudaMemGetInfo(&free_b, &total_b) != cudaSuccess) { std::fprintf(stderr, "[ncx] drafter: the card is not available\n"); return 1; }
    const double want = ms::setting("NCX_DRAFTER_MIN_FREE_GIB", default_mtp_hot_experts(0, file_is_gguf(path)) < NEXP ? 1.5 : file_is_gguf(path) ? 2.9 : 2.2);
    if (free_b / 1073741824.0 < want) {  // asked first: an AMD card would push out other programs' memory instead of refusing
        std::fprintf(stderr, "[ncx] drafter: only %.1f GiB free on its card, %.1f needed. Take another card, or move layers away from this one\n", free_b / 1073741824.0, want);
        return 1;
    }
    g_trace.role = "drafter";
    ncx::ValueCheck::get().who = "drafter";
    NcxMixed mx;
    mx.model = model;
    mx.stage = 0;
    mx.n_stages = 1;
    mx.drafter_only = true;
    Engine& e = *new Engine();  // (the process ends with _exit)
    e.mx = &mx;
    e.tmax_explicit = true;
    // Batches of 9 rows and more unpack a whole matrix into d_wscratch.  load() makes it as large as the largest matrix of the
    // model's layers, and there are none here (report m0020: an illegal access on the card).
    e.wscratch_elems = (size_t)IDIM * H;
    if (!e.load(model, 2048, 128) || !e.load_dmtp(path)) { std::fprintf(stderr, "[ncx] drafter: it could not be loaded\n"); return 1; }

    std::string err, why;
    ms::LinkIdentity theirs;
    ms::SharedRegion region;
    uint64_t seq = 0;
    const ms::Recv got = ms::front_accept(fd, theirs, region, seq, err);
    if (got == ms::Recv::Eof) return 0;  // the host has gone
    if (got != ms::Recv::Ok) { std::fprintf(stderr, "[ncx] drafter: %s\n", err.c_str()); return 1; }
    why = FarDrafter::identity(model, theirs.chunk_rows).difference(theirs);
    if (why.empty() && cudaHostRegister(region.base(), region.bytes(), cudaHostRegisterMapped | cudaHostRegisterPortable) != cudaSuccess) why = "registering the shared memory failed";
    Engine::Mtp& m = e.mtp;
    const ms::DraftMemory mem(region, FarDrafter::layout(theirs.chunk_rows));
    const size_t kb = (size_t)m.W_mtp * ATT_HD, sb = (size_t)m.W_mtp * sizeof(float);
    mem.control->window = m.W_mtp;
    mem.control->state_bytes = m.kc_i8 ? 2 * (kb + sb) : 0;
    if (!ms::front_accept_reply(fd, seq, why.empty(), why, err) || !why.empty()) { std::fprintf(stderr, "[ncx] drafter: %s\n", (why.empty() ? err : why).c_str()); return 1; }

    // NCX_TEST_DRAFTER_DIE=N, NCX_TEST_DRAFTER_HANG=N (tests): it ends, or stops answering, at its N-th draft
    const int die = (int)ms::setting("NCX_TEST_DRAFTER_DIE", 0);
    const int hang = (int)ms::setting("NCX_TEST_DRAFTER_HANG", 0);
    int steps = 0;
    cudaEvent_t taken = nullptr;
    CK(cudaEventCreateWithFlags(&taken, cudaEventDisableTiming));
    ms::draft_serve(mem, fd, [&](ms::DraftCmd& c) {
        const int32_t* tok = mem.tokens(c);
        const uint8_t* rows = mem.rows(c.seq, c.large);
        e.pos = (int)c.pos;
        m.mpos = (int)c.mpos;
        m.mpos_lo = (int)c.mpos_lo;
        m.ring_max_written = (int)c.written;
        switch ((ms::DraftOp)c.op) {
            case ms::DraftOp::Begin: e.mtp_begin_request(tok, (int)c.n); break;
            case ms::DraftOp::Note: e.mtp_note_tokens(tok, (int)c.n); break;
            case ms::DraftOp::Cells: {
                const int N = (int)c.n, cap = m.scratch_rows;
                for (int at = 0; at < N; at += cap) {
                    const int n = std::min(cap, N - at);
                    CK(cudaMemcpyAsync(m.u1, rows + (size_t)at * H * 2, (size_t)n * H * 2, cudaMemcpyHostToDevice, e.st));
                    if (at + n == N) CK(cudaEventRecord(taken, e.st));
                    mtp_kv_only(e, tok + at, m.u1, n, c.flag != 0 && at + n == N);
                }
                CK(cudaEventSynchronize(taken));  // the buffer is free; the cells follow in the stream's order
                break;
            }
            case ms::DraftOp::Step: {
                ++steps;
                if (die > 0 && steps == die) ::_exit(1);
                if (hang > 0 && steps == hang) ::sleep(3);
                if (c.flag) CK(cudaMemcpyAsync(m.h_prev, rows, (size_t)H * 2, cudaMemcpyHostToDevice, e.st));
                const double t0 = g_trace.on ? now_s() : 0;
                const ncx::MtpProxyResult r = e.mtp_draft_step(c.kind == 1 ? nullptr : tok, (int)c.cell, c.kind);
                if (g_trace.on) g_trace.add({"step", (int)c.cell, 1, 0, 0, 0, {t0, now_s()}});
                c.r_tok = r.tok;
                c.r_prob = r.prob;
                break;
            }
            case ms::DraftOp::Save:
            case ms::DraftOp::Load: {
                uint8_t* at = mem.large[c.large];
                const std::pair<void*, size_t> parts[] = {{m.kc_i8, kb}, {m.vc_i8, kb}, {m.ks_f32, sb}, {m.vs_f32, sb}};
                for (const auto& [card, n] : parts) {
                    CK(c.op == (int)ms::DraftOp::Save ? ncx::state_to_host(at, card, n, e.st) : ncx::state_to_card(card, at, n, e.st));
                    at += n;
                }
                CK(cudaStreamSynchronize(e.st));
                if (ncx::ValueCheck& v = ncx::ValueCheck::get(); v.on) v.totals(c.op == (int)ms::DraftOp::Save ? "stored the cells of" : "restored the cells of", c.cell);
                break;
            }
        }
    });
    CK(cudaDeviceSynchronize());
    g_trace.flush();
    return 0;
}
