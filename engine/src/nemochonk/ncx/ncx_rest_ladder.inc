// ncx_rest_ladder.inc - mixed split: what does the first kernel after a rest cost on this card?  No model.
//
//   ncx restladder [spin|block]        how the processor waits for the card (default spin, as the engine does on AMD)
//
// In a split every card rests about 10 ms in each decode window.  Report m0034: an empty kernel takes 2 us among others, but 480 us after 15 ms of
// rest on an R9700 (55 on a 4070); the profile of m0029 has 0.5 ms per window and R9700 before the first and after the last kernel (4070: 0.02).
//   ran       until the kernel's mark is in the PC's memory: the card's own delay
//   returned  until the wait for the card returns: and the way the processor learns of it
// 1. by the length of the rest   2. a rest of 12 ms, with an empty kernel sent some time before the end of it   3. one every few ms during the rest
static int cmd_restladder(bool spin) {
#if defined(STRATA_USE_HIP)
    if (spin) (void)hipSetDeviceFlags(hipDeviceScheduleSpin);
#else
    if (spin) (void)cudaSetDeviceFlags(cudaDeviceScheduleSpin);
#endif
    uint32_t* mark = nullptr;
#if defined(STRATA_USE_HIP)
    CK(hipHostMalloc(reinterpret_cast<void**>(&mark), 64, hipHostMallocCoherent));
#else
    CK(cudaMallocHost(&mark, 64));
#endif
    std::memset(mark, 0, 64);
    cudaStream_t st;
    CK(cudaStreamCreate(&st));
    using clk = std::chrono::steady_clock;
    auto since = [](clk::time_point a) { return std::chrono::duration<double, std::micro>(clk::now() - a).count(); };
    uint32_t value = 0;
    int late = 0;
    auto kernel = [&] { ncx::rest_ladder_kernel(mark, ++value, st); };
    auto rest = [&](double us) { const auto a = clk::now(); while (since(a) < us) {} };  // (a worker looks for its next window all the time, too)
    struct Took { double ran, returned; };
    auto measure = [&](const std::function<void()>& before) {
        std::vector<double> ran, returned;
        for (int i = 0; i < 40; ++i) {
            CK(cudaStreamSynchronize(st));
            before();
            const auto a = clk::now();
            kernel();
            const uint32_t want = value;
            while (*(volatile uint32_t*)mark != want && since(a) < 1e5) {}
            late += since(a) >= 1e5;
            ran.push_back(since(a));
            CK(cudaStreamSynchronize(st));
            returned.push_back(since(a));
        }
        std::sort(ran.begin(), ran.end());
        std::sort(returned.begin(), returned.end());
        return Took{ran[20], returned[20]};
    };
    for (int i = 0; i < 2000; ++i) kernel();
    CK(cudaStreamSynchronize(st));
    std::printf("the processor waits by %s\n\n| rest, ms | ran, us | returned, us |\n| ---: | ---: | ---: |\n", spin ? "looking all the time" : "the driver's own way");
    for (double ms : {0.0, 0.1, 0.2, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 12.0, 20.0, 50.0}) {
        const Took t = measure([&] { rest(ms * 1e3); });
        std::printf("| %.1f | %.0f | %.0f |\n", ms, t.ran, t.returned);
    }
    std::printf("\n| 12 ms of rest, an empty kernel sent before its end, ms | ran, us | returned, us |\n| ---: | ---: | ---: |\n");
    for (double ms : {0.2, 0.4, 0.6, 1.0, 2.0, 4.0, 6.0}) {
        const Took t = measure([&] { rest((12 - ms) * 1e3); kernel(); rest(ms * 1e3); });
        std::printf("| %.1f | %.0f | %.0f |\n", ms, t.ran, t.returned);
    }
    std::printf("\n| 12 ms of rest, an empty kernel every, ms | ran, us | returned, us |\n| ---: | ---: | ---: |\n");
    for (double ms : {0.25, 0.5, 1.0, 2.0, 4.0}) {
        const Took t = measure([&] { for (double at = 0; at + ms < 12; at += ms) { kernel(); rest(ms * 1e3); } });
        std::printf("| %.2f | %.0f | %.0f |\n", ms, t.ran, t.returned);
    }
    if (late) std::printf("\n**The mark was not seen %d times: the column `ran` is worth nothing.**\n", late);
    return late ? 1 : 0;
}
