// ncx_idx_ladder.inc - mixed split: where does the key search of a decode window lose its time on this card?  No model.
//
//   ncx idxladder [KEYS]        KEYS: tokens of conversation, default 182000
//
// Rung by rung: an empty kernel, reading the keys in several ways, the matrix steps without reading, the whole kernels, the choice of the best keys.
// Each three times:
//   again    the same keys over and over: they may stay in the card's caches (what `idxbench` does, and too good for a card with a big cache)
//   other    six sets of keys in turn, as the six or more layers with a search do: from the card's memory
//   rested   one launch after 15 ms without work, with other keys: as in a window whose turn it is (clocks, wake-up).  Includes the way to
//            the card and back, see the empty kernel
#include <functional>

static int cmd_idxladder(int keys) {
    constexpr int ROWS = 4, H = 4, D = 128, TOP = 2048, SETS = 6;
    if (keys < 4 * 4096 || keys > 400000) { std::fprintf(stderr, "idxladder: 16384 to 400000 keys\n"); return 1; }
    const int n_all = keys + ROWS, sm = nc_device_sm_version(0);
    std::mt19937 rnd(11);
    std::normal_distribution<float> n01;
    auto fill = [&](size_t n) {
        std::vector<uint16_t> v(n);
        for (auto& x : v) { const float f = n01(rnd); uint32_t u; std::memcpy(&u, &f, 4); x = (uint16_t)(u >> 16); }
        return v;
    };
    const auto hk = fill((size_t)n_all * D), hq = fill((size_t)ROWS * H * D), hw = fill((size_t)ROWS * H);
    bf16 *k[SETS], *q, *w;
    float* s;
    int32_t* top;
    uint32_t *scratch, *out;
    const size_t scratch_words = (size_t)ROWS * 4096;
    for (auto& x : k) { CK(cudaMalloc(&x, hk.size() * 2)); CK(cudaMemcpy(x, hk.data(), hk.size() * 2, cudaMemcpyHostToDevice)); }
    CK(cudaMalloc(&q, hq.size() * 2)); CK(cudaMalloc(&w, hw.size() * 2)); CK(cudaMalloc(&s, (size_t)ROWS * n_all * 4));
    CK(cudaMalloc(&top, (size_t)ROWS * TOP * 4)); CK(cudaMalloc(&scratch, scratch_words * 4)); CK(cudaMalloc(&out, 1024 * 4));
    CK(cudaMemcpy(q, hq.data(), hq.size() * 2, cudaMemcpyHostToDevice));
    CK(cudaMemcpy(w, hw.data(), hw.size() * 2, cudaMemcpyHostToDevice));
    cudaStream_t st;
    CK(cudaStreamCreate(&st));
    using clk = std::chrono::steady_clock;
    auto since = [](clk::time_point a) { return std::chrono::duration<double, std::micro>(clk::now() - a).count(); };
    auto line = [&](const std::string& name, size_t bytes, const std::function<void(const bf16*)>& go) {
        double us[3];
        for (int other = 0; other < 2; ++other) {
            std::vector<double> runs;
            const auto begin = clk::now();
            for (int run = 0; run < 5 || since(begin) < 0.7e6; ++run) {
                const auto a = clk::now();
                for (int i = 0; i < 96; ++i) go(k[other ? i % SETS : 0]);
                CK(cudaStreamSynchronize(st));
                runs.push_back(since(a) / 96);
            }
            runs.erase(runs.begin());
            std::sort(runs.begin(), runs.end());
            us[other] = runs[runs.size() / 2];
        }
        std::vector<double> runs;
        for (int run = 0; run < 24; ++run) {
            std::this_thread::sleep_for(std::chrono::milliseconds(15));
            const auto a = clk::now();
            go(k[run % SETS]);
            CK(cudaStreamSynchronize(st));
            runs.push_back(since(a));
        }
        std::sort(runs.begin(), runs.end());
        us[2] = runs[runs.size() / 2];
        std::printf("| %s |", name.c_str());
        for (double x : us) {
            if (bytes) std::printf(" %.0f | %.0f |", x, bytes / x * 1e-3);
            else std::printf(" %.1f | |", x);
        }
        std::printf("\n");
        std::fflush(stdout);
        return us[1];
    };
    std::printf("%d keys, %.1f MB\n\n| | again, us | GB/s | other, us | GB/s | rested, us | GB/s |\n| --- | ---: | ---: | ---: | ---: | ---: | ---: |\n", keys, keys * 256e-6);
    for (int r = 0;; ++r) {
        size_t bytes = 0;
        const char* name = ncx::idx_ladder(r, k[0], keys, out, &bytes, st);
        if (!name) break;
        line(name, bytes, [&](const bf16* set) { size_t b; ncx::idx_ladder(r, set, keys, out, &b, st); });
    }
    const int ways = ncx::idx_window_mma(0);
    for (int T : {1, 2, 4})
        for (int way = 0; way <= ways; ++way) {
            ncx::idx_window_mma(way);
            const std::string name = (way ? "new " + std::to_string(way) : std::string("old")) + " kernel, " + std::to_string(T) + (T > 1 ? " rows" : " row");
            auto search = [&](const bf16* set) { ncx::launch_dsa_indexer_scores_fast(q, w, set, s, keys, T, H, D, sm, st); };
            line(name, (size_t)keys * 256, search);
            line(name + ", then the choice", 0, [&](const bf16* set) {
                search(set);
                ncx::launch_topk_par(s, keys + T, top, keys, T, TOP, scratch, scratch_words, st);
            });
        }
    for (int T : {1, 2, 4})
        line("the choice alone, " + std::to_string(T) + (T > 1 ? " rows" : " row"), 0, [&](const bf16*) { ncx::launch_topk_par(s, keys + T, top, keys, T, TOP, scratch, scratch_words, st); });
    return 0;
}
