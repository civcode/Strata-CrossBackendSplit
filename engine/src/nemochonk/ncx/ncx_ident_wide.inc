// ncx_ident_wide.inc - mixed split: do windows of every size give the bits of single steps, and if not, on which card does it begin?
// (upstream's `ident2` stops at 8 rows and sees the last card only)
// Plain greedy decode keeps what every stage hands on and the final hidden rows. Then the same tokens run in windows, some with a wrong
// token, with the commit after each. Every row must equal the plain run's row bit for bit, on every stage.
//   ncx ident_wide --model PACK --prompts P.json --first-prompt N --gen N_TOKENS [--front-stage ...]
//   NCX_IDENT_SIZES=16,5,...   the window sizes in turn (1..32)
//   NCX_IDENT_GRAPHS=1         the host uses its captured graphs as the server does (a worker always does)

static int cmd_ident_wide(Engine& e, const std::string& prompts, int first, int ntok) {
    std::ifstream f(prompts, std::ios::binary);
    std::stringstream ss;
    ss << f.rdbuf();
    const std::string txt = ss.str();
    ncx::Json j;
    std::string err;
    if (!ncx::json_parse(txt.data(), txt.size(), j, err)) { std::fprintf(stderr, "prompts: %s\n", err.c_str()); return 1; }
    if (first < 0 || (size_t)first >= j.arr.size()) { std::fprintf(stderr, "ident_wide: no prompt %d\n", first); return 1; }
    std::vector<int> ids, sizes;
    for (auto& v : j.arr[(size_t)first].get("ids")->arr) ids.push_back((int)v.i64());
    const char* list = std::getenv("NCX_IDENT_SIZES");
    std::stringstream words(list ? list : "16,5,32,3,24,1,12,8,16,2,9,6,20,4");
    for (std::string w; std::getline(words, w, ',');) sizes.push_back(std::atoi(w.c_str()));
    for (int T : sizes) if (T < 1 || T > HIST_SLOTS) { std::fprintf(stderr, "ident_wide: a window has 1 to %d rows\n", HIST_SLOTS); return 1; }
    if (sizes.empty() || (int)ids.size() + ntok + HIST_SLOTS + 1 > e.max_ctx) { std::fprintf(stderr, "ident_wide: no window sizes, or --ctx is too small\n"); return 1; }
    const char* graphs = std::getenv("NCX_IDENT_GRAPHS");
    if (!graphs || std::atoi(graphs) == 0) e.use_graph = false;
    e.cpu_experts_on = false;
    gdp_hist_setup(e);

    const int hops = e.mx ? e.mx->stage : 0;  // this process is the last stage
    const size_t row_bytes[2] = {NcxMixed::kRowBytes, (size_t)H * 2};
    auto stage_name = [&](int s) {
        const ms::StageRange r = e.mx ? e.mx->ranges.at((size_t)s) : ms::StageRange{0, (int)e.L.size()};
        return "stage " + std::to_string(s) + " (layers " + std::to_string(r.begin) + ":" + std::to_string(r.end) + ")";
    };
    // the T rows of the step just done: per stage, one behind the other
    auto rows_of = [&](int T) {
        std::vector<std::vector<uint8_t>> v((size_t)hops + 1);
        for (int s = 0; s <= hops; ++s) v[(size_t)s].resize((size_t)T * row_bytes[s == hops]);
        CK(cudaMemcpy(v[(size_t)hops].data(), e.d_final_h, v[(size_t)hops].size(), cudaMemcpyDeviceToHost));  // (and every stage is done)
        for (int s = 0; s < hops; ++s) std::memcpy(v[(size_t)s].data(), e.mx->region->slot(ms::window_slot(s)), v[(size_t)s].size());
        return v;
    };
    auto prefill = [&]() {
        e.reset();
        for (int o = 0; o < (int)ids.size(); o += e.Tmax) e.forward(ids.data() + o, std::min(e.Tmax, (int)ids.size() - o));
    };
    int am[HIST_SLOTS];
    prefill();
    e.logits_argmax(((int)ids.size() - 1) % e.Tmax, 1, am);
    std::vector<int> y{am[0]};  // y[i] = the token after the prompt and i more
    std::vector<std::vector<std::vector<uint8_t>>> want;
    for (int i = 0; i < ntok; ++i) {
        e.forward(&y[(size_t)i], 1);
        want.push_back(rows_of(1));
        e.logits_argmax(0, 1, am);
        y.push_back(am[0]);
    }
    prefill();
    struct Count { int windows = 0, rows = 0, bad = 0; };
    std::map<int, Count> by_size;
    std::vector<int> begins((size_t)hops + 1, 0);
    int i = 0, w = 0, bad_windows = 0, checked = 0, bad_rows = 0;
    std::string before = "the prompt";
    while (i + HIST_SLOTS < ntok) {
        const int T = sizes[(size_t)w % sizes.size()];
        std::vector<int> vt(y.begin() + i, y.begin() + i + T);
        const int plant = T >= 3 && w % 3 == 1 ? 1 + w % (T - 1) : -1;  // this row gets a wrong token
        if (plant > 0) vt[(size_t)plant] = y[(size_t)(i + plant)] == 1500 ? 1501 : 1500;
        e.record_hist = T > 1;
        e.forward(vt.data(), T);
        e.record_hist = false;
        const auto got = rows_of(T);
        e.logits_argmax(0, T, am);
        const int valid = plant < 0 ? T : plant;
        int bad_s = -1, bad_k = -1, bad = 0;
        for (int k = 0; k < valid; ++k) {
            for (int s = 0; s <= hops; ++s) {
                const size_t n = row_bytes[s == hops];
                if (std::memcmp(got[(size_t)s].data() + (size_t)k * n, want[(size_t)(i + k)][(size_t)s].data(), n) == 0) continue;
                ++bad;
                if (bad_s < 0 || s < bad_s) { bad_s = s; bad_k = k; }  // the first stage counts: the later ones only take its rows over
                break;
            }
        }
        Count& c = by_size[T];
        ++c.windows;
        c.rows += valid;
        c.bad += bad;
        checked += valid;
        bad_rows += bad;
        int n_acc = 0;
        while (n_acc < T - 1 && am[n_acc] == vt[(size_t)n_acc + 1]) ++n_acc;
        if (T > 1) {
            ncx::launch_gdp_commit(e.mtp.d_gdp_commit, e.mtp.n_gdp_commit, n_acc + 1, GDP_HEADS, -1e30f, e.st);
            if (e.mx) e.mx->commit(n_acc + 1);
        }
        e.pos -= T - 1 - n_acc;
        ++w;
        if (bad) {
            ++begins[(size_t)bad_s];
            std::printf("IDENT_WIDE window %d of %d rows at token %d (after %s): %d of %d rows differ, first on %s in row %d\n",
                        w - 1, T, i, before.c_str(), bad, valid, stage_name(bad_s).c_str(), bad_k);
            if (++bad_windows == 8) { std::printf("IDENT_WIDE stopped after %d windows with differences\n", bad_windows); break; }
            prefill();  // go on from a clean state, so that one fault is not counted again and again
            for (int k = 0; k <= i; ++k) e.forward(&y[(size_t)k], 1);
            ++i;
            before = "single steps";
            continue;
        }
        i += n_acc + 1;
        before = "a window of " + std::to_string(T) + " rows, " + std::to_string(n_acc + 1) + " kept";
    }
    for (const auto& [T, c] : by_size) std::printf("IDENT_WIDE %2d rows: %3d windows, %4d rows checked, %4d differ\n", T, c.windows, c.rows, c.bad);
    for (int s = 0; s <= hops; ++s) std::printf("IDENT_WIDE differences that begin on %s: %d windows\n", stage_name(s).c_str(), begins[(size_t)s]);
    std::printf("IDENT_WIDE %d windows, %d rows checked against single steps, %d rows differ (bit for bit)\n", w, checked, bad_rows);
    return bad_rows == 0 ? 0 : 3;
}
