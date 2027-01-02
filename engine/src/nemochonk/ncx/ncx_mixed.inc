// ncx_mixed.inc - the mixed split in ncx (STRATA_MIXED_SPLIT): one model over several cards, one process per card.
// Included by ncx_main.cu right after struct Engine, inside the anonymous namespace.  Design: .ai/design/mistral-split-specification.md
//
//   stage 0 .. N-2  workers (`ncx front-stage`, started by the host): the first layers, serving the front link
//   stage N-1       the host: the last layers, output head, drafter, sampling, serve loop
//
// Engine::mx is null without a split, and then every hook does nothing.  What crosses a cut is d_streams [T, 3, H] and nothing else.

namespace ms = strata::mixed_split;
static void gdp_hist_setup(Engine& e);  // ncx_spec2.inc

/// A step the split could not do.  The engine's state is void after it: reset, or end when the link is broken.
struct MixedError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

/// `pack` as a model of the entries [begin, end) of its layer list; the head stays with the last stage only.
/// `drop`: also free the converted tensors of the other layers.
static void ncx_shrink_pack(ncx::Pack& pack, ms::StageRange range, bool last, bool drop) {
    const std::vector<int> all = pack.layer_ids;
    std::vector<char> keep((size_t)(*std::max_element(all.begin(), all.end()) + 1), 0);
    for (int i = range.begin; i < range.end; ++i) keep[(size_t)all[(size_t)i]] = 1;
    auto mine = [&](int lid) { return lid >= 0 && (size_t)lid < keep.size() && keep[(size_t)lid] != 0; };

    std::vector<ncx::Expert> ex;
    std::vector<int> moe;
    uint64_t bytes = 0;
    for (size_t m = 0; m < pack.moe_ids.size(); ++m) {
        if (!mine(pack.moe_ids[m])) continue;
        moe.push_back(pack.moe_ids[m]);
        for (int e = 0; e < pack.n_experts; ++e) { ex.push_back(pack.expert((int)m, e)); bytes += ex.back().bytes; }
    }
    std::vector<ncx::Tensor> ts;
    for (ncx::Tensor& t : pack.tensors) {
        const bool layer = t.name.rfind("layers.", 0) == 0;
        const bool tail = t.name == "output.weight" || t.name == "norm.weight" || t.name.rfind("wide_residual_readout.", 0) == 0;
        if (layer ? mine(std::atoi(t.name.c_str() + 7)) : (!tail || last)) ts.push_back(std::move(t));
        else if (drop && t.synth_idx >= 0) std::vector<uint8_t>().swap(pack.synth_bufs[(size_t)t.synth_idx]);
    }
    pack.tensors.swap(ts);
    pack.index.clear();
    for (size_t i = 0; i < pack.tensors.size(); ++i) pack.index[pack.tensors[i].name] = (int)i;
    pack.layer_ids.assign(all.begin() + range.begin, all.begin() + range.end);
    pack.moe_ids.swap(moe);
    pack.experts.swap(ex);
    pack.sec_len[4] = bytes;
}

struct NcxMixed {
    static constexpr int kWindowRows = HIST_SLOTS;
    static constexpr size_t kRowBytes = (size_t)R * H * sizeof(float);
    static constexpr int kLoadTimeoutMs = 30 * 60 * 1000;  // a worker reads its layers from disk before it answers

    struct WorkerSpec {
        std::string exe, gpu;
        int layers = 0;
        std::vector<std::string> args;
    };
    std::vector<WorkerSpec> specs;       // host: one per worker, in layer order
    std::vector<ms::StageRange> ranges;  // host: all stages, once the model is open
    std::string model;
    int stage = -1, n_stages = 0;
    ms::StageRange range;                // this process's entries of the model's layer list
    int n_layers = 0, n_moe = 0;         // of the whole model
    bool need_embedding = true;          // the first stage, and the host when it drafts
    bool drafter_only = false;           // no stage: the drafter's own process, with the output head and no layers
    std::function<void()> also_print;    // the drafter's times

    std::vector<ms::WorkerProcess> procs;
    ms::StageChain chain;
    ms::SharedRegion* region = nullptr;  // never freed: it stays registered with the GPU runtime until the process ends
    ms::MarkReader reader;
    cudaEvent_t ev_in = nullptr;         // the copy out of the hand-off that is still under way
    bool in_flight = false, linked = false;

    static int timeout_ms() { return (int)ms::setting("NCX_WORKER_TIMEOUT_MS", 120000); }
    bool host() const { return stage == n_stages - 1; }
    bool first() const { return stage == 0; }
    bool last() const { return host(); }

    // ---- start: the workers load while the host loads
    bool start_workers(int ctx, int tmax, NcKvType kv, int max_ckpts, std::string& err) {
        n_stages = (int)specs.size() + 1;
        stage = n_stages - 1;
        ncx::ValueCheck::get().who = std::to_string(stage);
        if (n_stages > ms::kMaxStages) { err = "too many workers"; return false; }
        int at = 0;
        for (size_t s = 0; s < specs.size(); ++s) {
            const WorkerSpec& w = specs[s];
            if (w.layers < 1) { err = "worker " + std::to_string(s) + " has no --front-layers"; return false; }
            if (w.gpu.empty()) { err = "worker " + std::to_string(s) + " has no --front-gpu"; return false; }
            std::vector<std::string> a = {"front-stage", "--model", model, "--ctx", std::to_string(ctx), "--tmax", std::to_string(tmax), "--kv",
                                          nc_kv_type_name(kv), "--stage", std::to_string(s) + "/" + std::to_string(n_stages), "--stage-layers",
                                          std::to_string(at) + ":" + std::to_string(at + w.layers), "--max-ckpts", std::to_string(max_ckpts)};
            a.insert(a.end(), w.args.begin(), w.args.end());
            at += w.layers;
            ms::WorkerProcess p;
            // each process sees one card; which of the two variables counts depends on the worker's build
            if (!ms::WorkerProcess::launch(w.exe, a, 60000, p, err, {{"CUDA_VISIBLE_DEVICES", w.gpu}, {"HIP_VISIBLE_DEVICES", w.gpu}})) return false;
            std::fprintf(stderr, "[ncx] mixed split: stage %zu/%d started (PID %ld, card %s, %d layers)\n", s, n_stages, (long)p.pid(), w.gpu.c_str(), w.layers);
            chain.add(p.socket(), timeout_ms());
            procs.push_back(std::move(p));
        }
        range.begin = at;
        return true;
    }

    // ---- loading: the model shrinks to this stage's layers, so the rest of ncx loads and plans a smaller model
    bool narrow(ncx::Pack& pack, std::string& err) {
        if (!pack.is_gguf) { err = "a split needs a GSQ-RCO GGUF; Strata packs (.strata) are not supported yet"; return false; }
        n_layers = (int)pack.layer_ids.size();
        n_moe = (int)pack.moe_ids.size();
        if (drafter_only) { ncx_shrink_pack(pack, {0, 0}, true, true); return true; }
        if (host()) {
            std::vector<int> k;
            for (const auto& w : specs) k.push_back(w.layers);
            if (!ms::split_layers(n_layers, k, ranges, err)) return false;
            range = ranges.back();
        } else if (range.begin < 0 || range.size() < 1 || range.end >= n_layers) {
            err = "layers " + std::to_string(range.begin) + ":" + std::to_string(range.end) + " do not fit a model with " + std::to_string(n_layers);
            return false;
        }
        ncx_shrink_pack(pack, range, last(), true);
        std::fprintf(stderr, "[ncx] mixed split: stage %d/%d holds layers %d:%d of %d, %zu of %d expert layers (%.2f GiB of experts)\n", stage, n_stages,
                     range.begin, range.end, n_layers, pack.moe_ids.size(), n_moe, pack.sec_len[4] / 1073741824.0);
        return true;
    }
    /// Version 1 keeps every expert of a stage in its card's memory.
    void no_fit(double missing_gib) const {
        if (drafter_only) { std::fprintf(stderr, "[ncx] drafter: it does not fit its card: %.2f GiB are missing\n", std::max(0.01, missing_gib)); return; }
        std::fprintf(stderr, "[ncx] mixed split: stage %d does not fit its card: %.2f GiB are missing for layers %d:%d. Move layers to another stage "
                             "(--front-layers), or use a smaller context or model.\n", stage, std::max(0.01, missing_gib), range.begin, range.end);
    }

    // ---- the link
    ms::LinkIdentity identity(const Engine& e, int s) const;
    bool map_region(ms::SharedRegion&& r, std::string& err) {
        region = new ms::SharedRegion(std::move(r));
        if (cudaHostRegister(region->base(), region->bytes(), cudaHostRegisterMapped | cudaHostRegisterPortable) != cudaSuccess) {
            err = std::string("registering the shared hand-off memory failed: ") + cudaGetErrorString(cudaGetLastError());
            return false;
        }
        CK(cudaEventCreateWithFlags(&ev_in, cudaEventDisableTiming));
        return true;
    }
    bool connect(Engine& e, std::string& err);
    void finish() {
        if (in_flight) { (void)cudaEventSynchronize(ev_in); in_flight = false; }
        if (linked && !ahead.empty()) ms::ahead_stop(ahead_ctl());
        if (linked && pipe.on) ms::pipe_store(&pipe_ctl()->stop, 1u);
        linked = false;
        chain.shutdown();
        for (auto& p : procs) { std::string err; if (!p.finish(err) && !err.empty()) std::fprintf(stderr, "[ncx] mixed split: %s\n", err.c_str()); }
        procs.clear();
    }
    [[noreturn]] void fail(const std::string& err) const { throw MixedError("mixed split: " + err); }

    // ---- where the time goes (NCX_STAGE_TIMES=1): the host's view per request, each worker's own when it is reset
    struct StepTimes { long steps = 0, rows = 0; double wait_ms[ms::kMaxStages] = {}, own_ms = 0; } t_window, t_chunk, *t_open = nullptr;
    double t_commit_ms = 0, t_mark = 0;
    const bool time_on = ms::setting_on("NCX_STAGE_TIMES");
    /// What passed since the last step's rows arrived belongs to the host: its layers, the head, sampling, drafting.
    void close_step() { if (t_open) t_open->own_ms += 1e3 * (now_s() - t_mark); t_open = nullptr; }
    void print_times() {
        close_step();
        for (const StepTimes* k : {&t_chunk, &t_window}) {
            if (!time_on || !k->steps) continue;
            const double n = (double)k->steps;
            std::string w;
            char buf[64];
            if (host()) for (int s = 0; s < stage; ++s) { std::snprintf(buf, sizeof buf, "stage %d %.3f ms, ", s, k->wait_ms[s] / n); w += buf; }
            std::fprintf(stderr, "[split] stage %d: %ld %s of %.1f rows, each: %s%s %.3f ms\n", stage, k->steps, k == &t_window ? "windows" : "prompt chunks",
                         (double)k->rows / n, w.c_str(), host() ? "host with drafting" : "busy", k->own_ms / n);
        }
        if (time_on && host() && t_window.steps) std::fprintf(stderr, "[split] commits: %.3f ms per window, inside the host's share\n", t_commit_ms / (double)t_window.steps);
        if (time_on && ahead_chunks)
            std::fprintf(stderr, "[split] stage %d: %ld prompt chunks read ahead, %.1f rows each: one every %.3f ms, %.3f ms of it waiting for stage %d\n", stage,
                         ahead_chunks, (double)ahead_rows / ahead_chunks, ahead_ms / ahead_chunks, ahead_wait_ms / ahead_chunks, stage - 1);
        if (time_on && pipe.windows)
            std::fprintf(stderr, "[split] stage %d: %ld windows, one every %.3f ms, %.3f ms of it waiting for stage %d; %ld started ahead, %ld of them right\n", stage,
                         pipe.windows, pipe.ms / pipe.windows, pipe.wait_ms / pipe.windows, stage - 1, pipe.ahead, pipe.right);
        if (time_on && awake_kernels) std::fprintf(stderr, "[split] stage %d: %ld empty kernels to stay awake\n", stage, awake_kernels);
        awake_kernels = 0;
        if (time_on && also_print) also_print();
        pipe.windows = pipe.ahead = pipe.right = 0;
        pipe.ms = pipe.wait_ms = 0;
        ahead_chunks = ahead_rows = 0;
        ahead_ms = ahead_wait_ms = 0;
        t_window = t_chunk = StepTimes();
        t_commit_ms = 0;
    }
    // ---- a prompt read ahead (prompt_ahead.hpp): the workers read all its chunks by themselves, every stage at another one
    const bool ahead_wanted = ms::setting_on("NCX_OVERLAP_PREFILL", true);
    std::vector<ms::AheadChunk> ahead;   // host: the plan under way (empty: none)
    int64_t ahead_i = -1;                // the chunk that forward() is reading, on every stage; -1: an ordinary step
    long ahead_chunks = 0, ahead_rows = 0;
    double ahead_t0 = 0, ahead_ms = 0, ahead_wait_ms = 0;
    ms::AheadRing* ring(int hop) { return ms::ahead_ring(region->slot(ms::mark_slot(hop))); }
    ms::AheadControl* ahead_ctl() { return ms::ahead_control(region->slot(ms::mark_slot(0))); }
    void* ahead_slot(int hop) { return region->slot(ahead_i % 2 ? ms::prompt_slot_b(hop) : ms::prompt_slot(hop)); }
    /// The host, before the first of `chunks`.  Without it every chunk is a step of its own, stage after stage.
    void ahead_begin(const Engine& e, const int* ids, const std::vector<ms::AheadChunk>& chunks);
    /// The host, after the last chunk, or at a stop.
    void ahead_finish(bool stop) {
        if (ahead.empty()) return;
        ahead_ms += 1e3 * (now_s() - ahead_t0);
        ahead.clear();
        ahead_i = -1;
        if (stop) ms::ahead_stop(ahead_ctl());
        std::string err;
        if (!chain.ahead_end(err)) fail(err);
    }

    // ---- windows started ahead (window_ahead.hpp, ncx_pipe.inc): while the server writes, the host puts every window into shared
    // memory, and the next one, on a guess, while this one is still on its way through the stages
    struct Pipe {
        bool on = false;
        ms::PipeSender tx;
        std::vector<int> cur, next;       // the window to check now; the one started on the guess that all of `cur` is right
        uint64_t w_cur = 0, w_next = 0;
        bool ready = false;               // `cur` was started ahead, and the guess was right
        bool was_ahead = false;           // the same for the window that has just been checked
        int before = 0;                   // the rows of the window before `cur`
        int src = -1, bin = 0;            // where the drafts of `cur` (ready) or `next` come from, as in Spec2
        double p = 1;                     // and how likely all of them are right
        long windows = 0, ahead = 0, right = 0;
        double t0 = 0, ms = 0, wait_ms = 0;
    } pipe;
    bool pipe_wanted = ms::setting_on("NCX_OVERLAP_MTP");
    /// "A" or "A,B": A while the model thinks, B for the rest.
    struct ByPhase {
        double think, rest;
        ByPhase(const char* name, double both) : think(both), rest(both) {
            const char* v = ms::setting(name);
            if (!v) return;
            think = rest = std::atof(v);
            if (const char* comma = std::strchr(v, ',')) rest = std::atof(comma + 1);
        }
        double now() const { return g_trace.phase == 1 ? think : rest; }
    };
    /// A window is started ahead when its guess is at least this likely.
    const ByPhase pipe_min{"NCX_OVERLAP_MTP_MIN_CHANCE", 0.15};
    /// With windows started ahead: the drafter's guesses in one window, at most.  Copied text is not limited.  (A window started ahead counts
    /// only when everything in the one before was right.)  One, started from a chance of 15%, was the fastest (reports m0031, m0032).
    const ByPhase pipe_drafts{"NCX_OVERLAP_MTP_DRAFTS", 1};
    int drafts_now() const { return std::max(1, (int)pipe_drafts.now()); }
    uint64_t pipe_w = 0;                  // the window that forward() is running on a worker; 0: an ordinary step
    ms::PipeHop* pipe_hop(int hop) { return ms::pipe_hop(region->slot(ms::mark_slot(hop))); }
    ms::PipeControl* pipe_ctl() { return ms::pipe_control(region->slot(ms::mark_slot(0))); }
    void* pipe_slot(int hop, uint64_t w) { return region->slot(w % 2 ? ms::prompt_slot(hop) : ms::window_slot(hop)); }
    void pipe_begin(const Engine& e);
    void pipe_start(const std::vector<int>& window, int64_t pos) {
        pipe.cur = window;
        pipe.ready = false;
        pipe.w_cur = pipe.tx.run(window.data(), (int)window.size(), pos, false);
    }
    void pipe_take(Engine& e, int T);
    /// NCX_KEEP_GPU_AWAKE_EVERY_MS (0 = off): during an answer a card that waits for its next window gets an empty kernel that often.  After 2 ms of
    /// rest an R9700 starts its next kernel 0.3 ms late, after 5 ms 0.45; a 4070 needs no help (reports m0036, m0037: 4 to 6% shorter windows).
#if defined(STRATA_USE_HIP)
    const double awake_default_ms = 1;
#else
    const double awake_default_ms = 0;
#endif
    const double keep_awake_s = 1e-3 * ms::setting("NCX_KEEP_GPU_AWAKE_EVERY_MS", awake_default_ms);
    double kept_awake = 0;
    long awake_kernels = 0;
    void keep_awake(Engine& e) {
        if (keep_awake_s <= 0) return;
        const double t = now_s();
        if (t - kept_awake < keep_awake_s) return;
        kept_awake = t;
        ++awake_kernels;
        ncx::empty_kernel(e.st);
    }
    /// The same without overlap, where a card waits for a frame of the link: a worker for its next window (`until`: not long after the last one, or the
    /// cards would never rest between two requests), the host for the workers' windows.
    struct Awake final : ms::WhileWaiting {
        NcxMixed& mx;
        Engine* e = nullptr;
        double until = 0;
        explicit Awake(NcxMixed& m) : mx(m) {}
        int due_us() override {
            const double t = now_s();
            if (!e || mx.keep_awake_s <= 0 || t >= until) return 0;
            return std::max(1, (int)(1e6 * (mx.kept_awake + mx.keep_awake_s - t)));
        }
        void work() override { mx.keep_awake(*e); }
    } awake{*this};
    /// The window is checked: `keep` of its rows stay, `y` is the next token.  `more`: the answer goes on.
    void pipe_settle(int keep, int y, bool more) {
        const int hop = stage - 1, T = (int)pipe.cur.size();
        ms::pipe_taken(pipe_hop(hop), pipe.w_cur);  // (the card has read the rows: the tokens came after that)
        pipe.was_ahead = pipe.ready;
        pipe.ready = false;
        ++pipe.windows;
        if (pipe.w_next == 0) {
            if (T > 1) pipe.tx.commit(keep);
            return;
        }
        if (more && keep == T && pipe.next[0] == y) {
            ++pipe.right;
            pipe.before = T;
            pipe.cur.swap(pipe.next);
            pipe.w_cur = pipe.w_next;
            pipe.ready = true;
        } else {
            pipe.tx.undo(keep);
            ms::pipe_taken(pipe_hop(hop), pipe.w_next);
        }
        pipe.w_next = 0;
    }
    /// No more windows: every worker stands where the host does.
    void pipe_end() {
        if (!pipe.on) return;
        if (pipe.ready) pipe.tx.undo(pipe.before);
        pipe.tx.end();
        pipe.ms += 1e3 * (now_s() - pipe.t0);
        pipe.on = pipe.ready = false;
        std::string err;
        if (!chain.pipe_end(err)) fail(err);
    }

    std::string layer_words() const {
        std::string w;
        for (const auto& r : ranges) w += (w.empty() ? "" : ",") + std::to_string(r.begin) + ":" + std::to_string(r.end);
        return w;
    }

    // ---- one step (Engine::forward)
    ms::HandoffMark* mark(int hop) { return static_cast<ms::HandoffMark*>(region->slot(ms::mark_slot(hop))); }
    static bool window_of(const Engine& e, int T) { return T == 1 || e.record_hist; }
    /// Before this stage's layers, on every stage but the first: the earlier stages run (host), then their rows go to d_streams.
    void take_rows(Engine& e, const int* ids, int T);
    /// With launch_gdp_commit on the host: every worker keeps the first n rows of the open window, too.
    void commit(int n) {
        if (!host() || !linked) return;
        std::string err;
        const double t0 = now_s();
        if (!chain.commit(n, err)) fail(err);
        t_commit_ms += 1e3 * (now_s() - t0);
    }
    /// After this stage's layers, on every stage but the last.
    void give_rows(Engine& e, int T);
    /// The checkpoint of `toks` on every worker.  `keep`: the lengths of all checkpoints the host holds, this one among them;
    /// the workers drop every other one of this conversation.  False: a worker could not, so the host drops its own.
    bool snapshot(const std::vector<int>& toks, const std::vector<int64_t>& keep) {
        std::string err;
        const int64_t n = (int64_t)toks.size();
        if (chain.snapshot(ms::token_key(toks.data(), n), n, keep, err)) return true;
        if (chain.broken()) fail(err);
        std::fprintf(stderr, "[ncx] mixed split: no checkpoint at %lld tokens: %s\n", (long long)n, err.c_str());
        return false;
    }
    /// Every worker goes back to the checkpoint of `toks`; the host restores its own part only after that.  False: a worker does
    /// not have it, and nothing may go on before a reset.
    bool restore(const std::vector<int>& toks) {
        ahead_finish(true);
        if (in_flight) { CK(cudaEventSynchronize(ev_in)); in_flight = false; }
        std::string err;
        const int64_t n = (int64_t)toks.size();
        const bool ok = chain.session(ms::SessionOp::Restore, ms::token_key(toks.data(), n), n, err);
        if (!ok && chain.broken()) fail(err);
        if (!ok) std::fprintf(stderr, "[ncx] mixed split: the checkpoint at %lld tokens is lost, reading the prompt again: %s\n", (long long)n, err.c_str());
        reader.resync(mark(stage - 1));
        return ok;
    }
    // ---- whole conversations in RAM: the host decides, every stage keeps its part (--conversation-cache-mib, the sum of all)
    bool own_reset = false;                       // host: the engine's reset is for this stage alone, the workers have their state
    int64_t chat_attention = 0, chat_recurrent = 0;  // the workers' layers of both kinds
    std::vector<int64_t> chats_kept = {-1};       // the last list sent
    /// The workers drop every conversation but these.
    void chat_keep(const std::vector<int64_t>& ids) {
        if (ids == chats_kept) return;
        std::string err;
        if (!chain.chat_keep(ids, chat_attention, chat_recurrent, err)) fail(err);
        chats_kept = ids;
    }
    /// All workers keep the conversation, or (false) none does once the next list is sent.
    bool chat_park(int64_t id, const std::vector<int>& toks, const std::vector<int64_t>& lens, size_t& bytes) {
        std::string err;
        int64_t b = 0;
        const int64_t n = (int64_t)toks.size();
        chats_kept.push_back(id);
        const bool ok = chain.chat_park(id, ms::token_key(toks.data(), n), n, lens, b, err);
        if (!ok && chain.broken()) fail(err);
        if (!ok) std::fprintf(stderr, "[ncx] mixed split: the conversation of %lld tokens is not kept: %s\n", (long long)n, err.c_str());
        bytes = (size_t)b;
        return ok;
    }
    /// Every worker goes on with conversation `id` at the checkpoint of `toks`.  False: as with `restore`.
    bool chat_resume(int64_t id, const std::vector<int>& toks) {
        if (in_flight) { CK(cudaEventSynchronize(ev_in)); in_flight = false; }
        std::string err;
        const int64_t n = (int64_t)toks.size();
        const bool ok = chain.chat_resume(id, ms::token_key(toks.data(), n), n, err);
        if (!ok && chain.broken()) fail(err);
        if (!ok) std::fprintf(stderr, "[ncx] mixed split: the kept conversation of %lld tokens is lost, reading the prompt again: %s\n", (long long)n, err.c_str());
        return ok;
    }
    /// With Engine::reset: a new conversation on every stage.
    /// The encoder's rows for the new pictures of the prompt `ids` (its tail from `from` on), to the first stage.  After the
    /// restore or reset that starts a request: both drop what was left of the last one.  `imgs`: every picture of the prompt.
    template <class Img> void images(const std::vector<uint16_t>& bf16_rows, const std::vector<int>& ids, int from, const std::vector<Img>& imgs) {
        ms::FrontImages im;
        im.n = (int64_t)ids.size();
        im.mrope.assign(3, 0);  // the message wants a position table; this model has no positions
        im.rows.resize(bf16_rows.size());
        for (size_t i = 0; i < bf16_rows.size(); ++i) { const uint32_t u = (uint32_t)bf16_rows[i] << 16; std::memcpy(&im.rows[i], &u, 4); }
        int64_t left = (int64_t)(bf16_rows.size() / H);
        size_t k = imgs.size();
        for (int64_t n = left; n > 0 && k > 0;) n -= imgs[--k].n_tokens;  // the new ones are the last ones
        int64_t open = 0;
        for (size_t i = (size_t)from; i < ids.size() && left > 0; ++i) {
            if (ids[i] != 10) continue;
            if (open == 0) {
                if (k >= imgs.size()) break;
                im.images.push_back({(int64_t)i, (uint64_t)imgs[k].hash, (int64_t)imgs[k].n_tokens});
                open = imgs[k++].n_tokens;
            }
            --open;
            --left;
        }
        std::string err;
        if (left != 0 || open != 0) fail("the pictures and their places in the prompt do not match");
        if (!chain.worker(0).images(im, err)) fail("stage 0: " + err);
    }
    void reset() {
        if (!linked) return;
        if (in_flight) { CK(cudaEventSynchronize(ev_in)); in_flight = false; }
        std::string err;
        if (!ahead.empty()) {  // after a failure: only a broken link matters now
            ahead.clear();
            ahead_i = -1;
            ms::ahead_stop(ahead_ctl());
            if (!chain.ahead_end(err) && chain.broken()) fail(err);
        }
        if (host() && pipe.on) {
            pipe.on = pipe.ready = false;
            pipe.w_next = 0;
            ms::pipe_store(&pipe_ctl()->stop, 1u);
            if (!chain.pipe_end(err) && chain.broken()) fail(err);
        }
        if (own_reset) { reader.resync(mark(stage - 1)); return; }
        if (!host()) print_times();
        if (host() && !chain.session(ms::SessionOp::Reset, 0, 0, err)) fail(err);
        if (!first()) reader.resync(mark(stage - 1));
    }
};

ms::LinkIdentity NcxMixed::identity(const Engine& e, int s) const {
    ms::LinkIdentity id;
    id.model_fingerprint = ms::file_fingerprint(model);
    id.n_layers = n_layers;
    const ms::StageRange r = s == stage ? range : ranges.at((size_t)s);
    id.layer_begin = r.begin;
    id.layer_end = r.end;
    id.stage = s;
    id.n_stages = n_stages;
    id.hc = R;
    id.n_embd = H;
    id.max_rows = kWindowRows;
    id.chunk_rows = e.Tmax;
    id.kv_type = (int)e.kv_type;
    id.max_context = e.max_ctx;
    id.build_id = NCX_VERSION "-" NCX_MIXED_BUILD_ID;
    return id;
}

bool NcxMixed::connect(Engine& e, std::string& err) {
    ms::SharedRegion r;
    if (!ms::SharedRegion::create(ms::chain_slots(n_stages, kWindowRows, e.Tmax, kRowBytes), r, err) || !map_region(std::move(r), err)) return false;
    for (int s = 0; s < stage; ++s) {
        if (!chain.worker((size_t)s).hello(identity(e, s), *region, err, kLoadTimeoutMs)) {
            int code = 0;
            if (procs[(size_t)s].ended(&code)) err += " (the worker ended with code " + std::to_string(code) + "; its own message is above)";
            err = "stage " + std::to_string(s) + ": " + err;
            return false;
        }
    }
    linked = true;
    e.reset();
    std::fprintf(stderr, "[ncx] mixed split: %d stages linked, %.0f MiB of shared memory\n", n_stages, region->bytes() / 1048576.0);
    return true;
}

void NcxMixed::ahead_begin(const Engine& e, const int* ids, const std::vector<ms::AheadChunk>& chunks) {
    if (!linked || !ahead_wanted || chunks.size() < 2) return;
    for (const auto& c : chunks) if (c.rows > e.Tmax) return;
    if (in_flight) { CK(cudaEventSynchronize(ev_in)); in_flight = false; }
    close_step();
    for (int h = 0; h < stage; ++h) *ring(h) = ms::AheadRing{};  // no worker looks at them between two plans
    *ahead_ctl() = ms::AheadControl{};
    ahead = chunks;
    ahead_i = 0;
    ahead_t0 = now_s();
    std::string err;
    if (!chain.ahead_begin(chunks, ids, e.pos, err)) fail(err);  // (the reset that follows ends what has begun)
}

void NcxMixed::take_rows(Engine& e, const int* ids, int T) {
    if (!linked) fail("a step before the stages are linked");
    if (pipe.on || pipe_w) { pipe_take(e, T); return; }
    if (host() && !ahead.empty() && ahead_i == (int64_t)ahead.size()) ahead_finish(false);
    if (ahead_i >= 0) {
        ms::AheadRing* r = ring(stage - 1);
        const uint64_t i = (uint64_t)ahead_i;
        if (host()) {
            const double t0 = now_s(), until = t0 + timeout_ms() * 1e-3;
            double look = t0 + 0.01;
            const char* why = nullptr;
            const bool there = ms::ahead_wait([&] { return ms::ahead_ready(r, i); }, [&] {
                if (ms::ahead_stopped(ahead_ctl())) return true;
                const double t = now_s();
                if (t < look) return false;
                look = t + 0.01;
                if (chain.hung_up()) why = "a worker has ended while it read the prompt";
                else if (t > until) why = "timed out waiting for the rows of a prompt chunk";
                return why != nullptr;
            });
            ahead_wait_ms += 1e3 * (now_s() - t0);
            if (!there) {
                ahead.clear();
                ahead_i = -1;
                ms::ahead_stop(ahead_ctl());
                std::string err;
                if (chain.ahead_end(err) || err.empty()) err = why ? why : "the workers stopped reading";
                fail(err);
            }
            ++ahead_chunks;
            ahead_rows += T;
        }
        if (!ms::ahead_is(r, i, e.pos, T)) fail("prompt chunk " + std::to_string(i) + " is not the one expected");
        CK(cudaMemcpyAsync(e.d_streams, ahead_slot(stage - 1), (size_t)T * kRowBytes, cudaMemcpyHostToDevice, e.st));
        CK(cudaEventRecord(ev_in, e.st));
        CK(cudaEventSynchronize(ev_in));  // the buffer is free early: the stage before may go on while this one computes
        ms::ahead_taken(r, i);
        if (host()) ++ahead_i;
        return;
    }
    const bool window = window_of(e, T);
    if (window ? T > kWindowRows : T > e.Tmax) fail("a step of " + std::to_string(T) + " rows does not fit the hand-off");
    std::string err;
    if (host()) {
        // the workers write into the slots again: the copy out of them must have ended
        if (in_flight) { CK(cudaEventSynchronize(ev_in)); in_flight = false; }
        close_step();
        if (window && keep_awake_s > 0) { awake.e = &e; awake.until = 1e18; ms::while_waiting(&awake); }
        const bool stepped = chain.step(ids, T, e.pos, e.record_hist && T > 1, err);
        ms::while_waiting(nullptr);
        if (!stepped) fail(err);
        t_open = window ? &t_window : &t_chunk;
        ++t_open->steps;
        t_open->rows += T;
        for (int s = 0; s < stage; ++s) t_open->wait_ms[s] += chain.take_ms((size_t)s);
        t_mark = now_s();
    }
    const int hop = stage - 1;
    if (!reader.take(mark(hop), e.pos, T, window, err)) fail(err);
    if (g_trace.on && host()) g_trace.t_rows = now_s();
    CK(cudaMemcpyAsync(e.d_streams, region->slot(window ? ms::window_slot(hop) : ms::prompt_slot(hop)), (size_t)T * kRowBytes, cudaMemcpyHostToDevice, e.st));
    CK(cudaEventRecord(ev_in, e.st));
    in_flight = true;
}

void NcxMixed::pipe_begin(const Engine& e) {
    if (!pipe_wanted || !linked || pipe.on || e.Tmax < ms::kPipeRows) return;
    if (in_flight) { CK(cudaEventSynchronize(ev_in)); in_flight = false; }
    close_step();
    std::vector<ms::PipeHop*> hops;
    for (int h = 0; h < stage; ++h) hops.push_back(pipe_hop(h));
    pipe.tx.begin(ms::pipe_cmds(region->slot(ms::mark_slot(0))), pipe_ctl(), hops);
    std::string err;
    if (!chain.pipe_begin(e.pos, err)) {
        std::string ignored;
        pipe.tx.end();
        (void)chain.pipe_end(ignored);  // those that had begun
        if (chain.broken()) fail(err);
        std::fprintf(stderr, "[ncx] mixed split: windows are not started ahead: %s\n", err.c_str());
        pipe_wanted = false;
        return;
    }
    ms::pipe_quick_timer();
    pipe.on = true;
    pipe.ready = pipe.was_ahead = false;
    pipe.w_cur = pipe.w_next = 0;
    pipe.t0 = now_s();
}

void NcxMixed::pipe_take(Engine& e, int T) {
    const int hop = stage - 1;
    const uint64_t w = host() ? pipe.w_cur : pipe_w;
    if (host()) {
        if (T != (int)pipe.cur.size()) fail("a window of " + std::to_string(T) + " rows that was not started");
        const double t0 = now_s(), until = t0 + timeout_ms() * 1e-3;
        double look = t0 + 0.01;
        const char* why = nullptr;
        const bool there = ms::pipe_wait([&] { return ms::pipe_ready(pipe_hop(hop), w); }, [&] {
            keep_awake(e);
            if (ms::pipe_load(&pipe_ctl()->stop) != 0) return true;
            const double t = now_s();
            if (t < look) return false;
            look = t + 0.01;
            if (chain.hung_up()) why = "a worker has ended while it ran a window";
            else if (t > until) why = "timed out waiting for the rows of a window";
            return why != nullptr;
        });
        pipe.wait_ms += 1e3 * (now_s() - t0);
        g_trace.t_rows = g_trace.on ? now_s() : 0;
        const ms::PipeHop::Buffer& b = pipe_hop(hop)->b[w % 2];
        if (!there || b.pos0 != e.pos || b.rows != T) {
            pipe.on = pipe.ready = false;
            ms::pipe_store(&pipe_ctl()->stop, 1u);
            std::string err;
            if (chain.pipe_end(err) || err.empty()) err = there ? "window " + std::to_string(w) + " is not the one expected" : why ? why : "the workers stopped";
            fail(err);
        }
    }
    CK(cudaMemcpyAsync(e.d_streams, pipe_slot(hop, w), (size_t)T * kRowBytes, cudaMemcpyHostToDevice, e.st));
}

void NcxMixed::give_rows(Engine& e, int T) {
    const auto look = [&](void* rows) { if (ncx::ValueCheck& c = ncx::ValueCheck::get(); c.on) c.look(rows, (size_t)R * H, true, T, e.pos); };
    if (pipe_w) {
        CK(cudaMemcpyAsync(pipe_slot(stage, pipe_w), e.d_streams, (size_t)T * kRowBytes, cudaMemcpyDeviceToHost, e.st));
        CK(cudaStreamSynchronize(e.st));
        look(pipe_slot(stage, pipe_w));
        return;
    }
    if (ahead_i >= 0) {
        CK(cudaMemcpyAsync(ahead_slot(stage), e.d_streams, (size_t)T * kRowBytes, cudaMemcpyDeviceToHost, e.st));
        CK(cudaStreamSynchronize(e.st));
        look(ahead_slot(stage));
        ms::ahead_publish(ring(stage), (uint64_t)ahead_i, e.pos, T);
        return;
    }
    const bool window = window_of(e, T);
    CK(cudaMemcpyAsync(region->slot(window ? ms::window_slot(stage) : ms::prompt_slot(stage)), e.d_streams, (size_t)T * kRowBytes, cudaMemcpyDeviceToHost, e.st));
    CK(cudaStreamSynchronize(e.st));
    look(region->slot(window ? ms::window_slot(stage) : ms::prompt_slot(stage)));
    in_flight = false;  // (the copy in came earlier on the same stream)
    ms::publish_mark(mark(stage), e.pos, T, window);
}
