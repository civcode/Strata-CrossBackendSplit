// ncx_idx_bench.inc - mixed split: the key search of a decode window alone, on this card, without a model: is it right, and how long does it take?
//
//   ncx idxbench [KEYS]        KEYS: tokens of conversation, default 182000
//
// 1. the bits of a score must not depend on the window (1 to 8 rows, any place in it): drafting would change the answers
// 2. the error against a sum in double precision, for the kernel of before and for ncx_idx_window.cuh
// 3. microseconds per search of both, the scores alone and with the choice of the best 2,048 keys
// Keys, questions and weights are random numbers of the size a layer norm gives.  Exit code 1 when 1 fails or an error is large.
#include <random>

static int cmd_idxbench(int keys) {
    constexpr int ROWS = 8, H = 4, D = 128, TOP = 2048;
    if (keys < 4 * 4096 || keys > 1000000) { std::fprintf(stderr, "idxbench: 16384 to 1000000 keys\n"); return 1; }
    const int n_all = keys + ROWS, sm = nc_device_sm_version(0);
    auto to_bf = [](float f) { uint32_t u; std::memcpy(&u, &f, 4); return (uint16_t)((u + 0x7FFFu + ((u >> 16) & 1u)) >> 16); };
    auto to_f = [](uint16_t b) { const uint32_t u = (uint32_t)b << 16; float f; std::memcpy(&f, &u, 4); return f; };
    std::mt19937 rnd(11);
    std::normal_distribution<float> n01;
    auto fill = [&](size_t n) { std::vector<uint16_t> v(n); for (auto& x : v) x = to_bf(n01(rnd)); return v; };
    const auto hk = fill((size_t)n_all * D), hq = fill((size_t)ROWS * H * D), hw = fill((size_t)ROWS * H);
    bf16 *k, *q, *w;
    float* s;
    int32_t* top;
    uint32_t* scratch;
    const size_t scratch_words = (size_t)ROWS * 4096;
    CK(cudaMalloc(&k, hk.size() * 2)); CK(cudaMalloc(&q, hq.size() * 2)); CK(cudaMalloc(&w, hw.size() * 2));
    CK(cudaMalloc(&s, (size_t)ROWS * n_all * 4)); CK(cudaMalloc(&top, (size_t)ROWS * TOP * 4)); CK(cudaMalloc(&scratch, scratch_words * 4));
    CK(cudaMemcpy(k, hk.data(), hk.size() * 2, cudaMemcpyHostToDevice));
    CK(cudaMemcpy(q, hq.data(), hq.size() * 2, cudaMemcpyHostToDevice));
    CK(cudaMemcpy(w, hw.data(), hw.size() * 2, cudaMemcpyHostToDevice));
    cudaStream_t st;
    CK(cudaStreamCreate(&st));
    // rows [first, first + T); the row r of all stands at the key keys + r
    auto search = [&](int first, int T) {
        if (!ncx::launch_dsa_indexer_scores_fast(q + (size_t)first * H * D, w + (size_t)first * H, k, s, keys + first, T, H, D, sm, st)) {
            std::fprintf(stderr, "idxbench: no kernel for %d rows\n", T);
            std::exit(1);
        }
    };
    auto scores = [&](int first, int T) {
        std::vector<float> v((size_t)T * (keys + first + T));
        search(first, T);
        CK(cudaStreamSynchronize(st));
        CK(cudaMemcpy(v.data(), s, v.size() * 4, cudaMemcpyDeviceToHost));
        return v;
    };
    const int ways = ncx::idx_window_mma(1);
    bool good = true;
    std::vector<std::vector<float>> before, first_new;
    std::printf("%d keys, %s\n", keys, ways ? "this card has the new kernel" : "**this card does not have the new kernel**");
    for (int which = 0; which <= ways; ++which) {
        ncx::idx_window_mma(which);
        std::vector<std::vector<float>> one;
        for (int r = 0; r < ROWS; ++r) one.push_back(scores(r, 1));
        size_t windows = 0, other = 0;
        for (int T = 2; T <= ROWS; ++T)
            for (int first = 0; first + T <= ROWS; ++first, ++windows) {
                const auto v = scores(first, T);
                for (int t = 0; t < T; ++t) other += std::memcmp(v.data() + (size_t)t * (keys + first + T), one[first + t].data(), (size_t)(keys + first + t + 1) * 4) != 0;
            }
        double worst = 0, sum = 0;
        size_t n = 0;
        for (int r = 0; r < ROWS; ++r)
            for (int j = r; j < keys; j += 97, ++n) {
                double x = 0;
                for (int h = 0; h < H; ++h) {
                    double d = 0;
                    for (int i = 0; i < D; ++i) d += (double)to_f(hq[(size_t)(r * H + h) * D + i]) * to_f(hk[(size_t)j * D + i]);
                    x += (double)to_f(hw[(size_t)r * H + h]) / std::sqrt((double)(H * D)) * std::max(0.0, d);
                }
                const double e = std::fabs(x - one[r][j]);
                worst = std::max(worst, e);
                sum += e;
            }
        const bool ok = other == 0 && worst < 1e-3;
        good &= ok || which == 0;
        std::printf("%s kernel: %zu windows, rows with other bits than alone: %zu; error against double precision: mean %.2e, largest %.2e  %s\n", which ? ("new " + std::to_string(which)).c_str() : "old", windows, other, sum / n, worst, ok ? "ok" : "NOT OK");
        if (which == 0) before = one;
        else if (which == 1) first_new = one;
        else {
            bool same = true;
            for (int r = 0; r < ROWS; ++r) same &= std::memcmp(one[r].data(), first_new[r].data(), one[r].size() * 4) == 0;
            std::printf("the same bits as new 1: %s\n", same ? "yes" : "NO");
            good &= same;
        }
        if (which == 1) {  // would another key be chosen?
            size_t gone = 0;
            for (int r = 0; r < ROWS; ++r) {
                auto best = [&](const std::vector<float>& v) {
                    std::vector<int> i(v.size());
                    for (size_t x = 0; x < i.size(); ++x) i[x] = (int)x;
                    std::nth_element(i.begin(), i.begin() + TOP, i.end(), [&](int a, int b) { return v[a] != v[b] ? v[a] > v[b] : a < b; });
                    i.resize(TOP);
                    std::sort(i.begin(), i.end());
                    return i;
                };
                const auto a = best(before[r]), b = best(one[r]);
                std::vector<int> both;
                std::set_intersection(a.begin(), a.end(), b.begin(), b.end(), std::back_inserter(both));
                gone += TOP - both.size();
            }
            std::printf("of the best %d keys of %d rows, chosen otherwise than before: %zu\n", TOP, ROWS, gone);
        }
    }
    std::printf("\nMicroseconds: the scores alone; with the choice of the best keys\n\n| rows | old |");
    for (int which = 1; which <= ways; ++which) std::printf(" new %d |", which);
    std::printf("\n| ---: | ---: |");
    for (int which = 1; which <= ways; ++which) std::printf(" ---: |");
    for (int T : {1, 2, 3, 4, 5, 8}) {
        std::printf("\n| %d |", T);
        for (int which = 0; which <= ways; ++which) {
            double us[2] = {};
            for (int choice = 0; choice < 2; ++choice) {
                ncx::idx_window_mma(which);
                std::vector<double> runs;
                for (int run = 0; run < 7; ++run) {
                    const auto a = std::chrono::steady_clock::now();
                    for (int i = 0; i < 100; ++i) {
                        search(0, T);
                        if (choice) ncx::launch_topk_par(s, keys + T, top, keys, T, TOP, scratch, scratch_words, st);
                    }
                    CK(cudaStreamSynchronize(st));
                    if (run) runs.push_back(std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - a).count() / 100);
                }
                std::sort(runs.begin(), runs.end());
                us[choice] = runs[runs.size() / 2];
            }
            std::printf(" %.0f; %.0f |", us[0], us[1]);
        }
    }
    std::printf("\n");
    std::printf("\nidxbench: %s\n", !ways ? "old kernel only" : good ? "ok" : "FAILED");
    return good && ways ? 0 : 1;
}
