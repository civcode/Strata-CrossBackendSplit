// ncx_pictures.inc - pictures encoded by a helper process, on any card or the processor (STRATA_MIXED_SPLIT).
//
// The encoder does not depend on the model or on the order of the stages: it turns a picture into rows, and the rows go
// to the first stage (NcxMixed::images).  So it can run in a process of its own, built for either GPU runtime:
//     ncx serve ... --vision PACK --vision-exe EXE --vision-gpu CARD|cpu [--vision-idle SECONDS]
// The helper (`EXE vision-worker`) starts with the first picture and ends by itself after SECONDS without one, which
// frees its card, or with `cpu` its RAM.  Below 0 it starts with the engine and stays.  When it cannot do its work (too
// little free memory, an error, no reply), this process encodes that picture on the processor and forgets the encoder
// again, so the request goes on.  The helper is never signalled.

// Included by ncx_main.cu before ncx_serve.inc, inside the anonymous namespace.

static void ncx_worker_streams();

namespace ncx_pic {

struct Frame {
    uint32_t magic = 0x4e435831;  // "NCX1"
    uint32_t failed = 0;          // a reply whose payload is the reason
    int32_t a = 0, b = 0;         // request: height, width; reply: rows and columns of the grid
    double seconds = 0;
    uint64_t bytes = 0;
};
constexpr uint64_t kMaxBytes = 256ull << 20;
enum class Io { Ok, Closed, Timeout };

static Io wait_for(int fd, short what, double until) {
    for (;;) {
        const double left = until - now_s();
        if (left <= 0) return Io::Timeout;
        pollfd p{fd, what, 0};
        const int rc = ::poll(&p, 1, (int)std::min(left * 1000.0 + 1.0, 1e9));
        if (rc > 0) return Io::Ok;
        if (rc < 0 && errno != EINTR) return Io::Closed;
    }
}
static Io write_all(int fd, const void* data, size_t n, double until) {
    for (const char* p = (const char*)data; n > 0;) {
        if (const Io w = wait_for(fd, POLLOUT, until); w != Io::Ok) return w;
        const ssize_t k = ::send(fd, p, n, MSG_NOSIGNAL | MSG_DONTWAIT);
        if (k > 0) { p += k; n -= (size_t)k; }
        else if (k == 0 || (errno != EINTR && errno != EAGAIN)) return Io::Closed;
    }
    return Io::Ok;
}
static Io read_all(int fd, void* data, size_t n, double until) {
    for (char* p = (char*)data; n > 0;) {
        if (const Io w = wait_for(fd, POLLIN, until); w != Io::Ok) return w;
        const ssize_t k = ::recv(fd, p, n, MSG_DONTWAIT);
        if (k > 0) { p += k; n -= (size_t)k; }
        else if (k == 0 || (errno != EINTR && errno != EAGAIN)) return Io::Closed;
    }
    return Io::Ok;
}
static Io put(int fd, Frame f, const void* data, uint64_t bytes, double until) {
    f.bytes = bytes;
    const Io r = write_all(fd, &f, sizeof f, until);
    return r == Io::Ok ? write_all(fd, data, bytes, until) : r;
}
static Io get(int fd, Frame& f, std::vector<char>& data, double until) {
    if (const Io r = read_all(fd, &f, sizeof f, until); r != Io::Ok) return r;
    if (f.magic != Frame().magic || f.bytes > kMaxBytes) return Io::Closed;
    data.resize(f.bytes);
    return read_all(fd, data.data(), data.size(), until);
}

/// The host's side.  One per process.
struct Helper {
    std::string exe, card, pack;
    double idle_s = 60.0;
    const char* limit = std::getenv("NCX_PICTURE_LIMIT_S");  // seconds for loading and for one picture
    int drain_ms = limit ? 500 : 10000;
    strata::mixed_split::WorkerProcess proc;
    bool stuck = false;
    std::function<bool()> stop;  // the request was stopped (the server ends, or the client has gone)
    bool stopped = false;        // ... and so this picture was given up

    bool on() const { return !exe.empty(); }
    bool on_cpu() const { return card == "cpu"; }
    std::string place() const { return on_cpu() ? "the processor" : "card " + card; }
    double until() const { return now_s() + (limit ? std::atof(limit) : on_cpu() ? 900.0 : 120.0); }  // a full page took 38 s on 16 threads

    void drop(bool quiet = false) {  // the socket is closed, so the helper ends; one that does not is left alone, and its card is not used again
        std::string err;
        if (!proc.started()) return;
        if (!proc.finish(err) && !err.empty() && !quiet) std::fprintf(stderr, "[ncx] pictures: helper: %s\n", err.c_str());
        stuck = !proc.ended();
        if (!stuck) proc = strata::mixed_split::WorkerProcess();
    }
    bool start(std::string& err) {
        if (stuck) {
            if (!proc.ended()) { err = "the last helper is still running"; return false; }
            stuck = false;
            proc = strata::mixed_split::WorkerProcess();
        }
        if (proc.started()) return true;
        char idle[32];
        std::snprintf(idle, sizeof idle, "%g", idle_s);
        const std::string see = on_cpu() ? "-1" : card;  // -1: no card at all
        if (!strata::mixed_split::WorkerProcess::launch(exe, {"vision-worker", "--vision", pack, "--vision-mode", on_cpu() ? "cpu" : "gpu", "--vision-idle", idle}, drain_ms, proc, err,
                                                        {{"CUDA_VISIBLE_DEVICES", see}, {"HIP_VISIBLE_DEVICES", see}})) return false;
        Frame f;
        std::vector<char> why;
        const Io r = get(proc.socket(), f, why, until());
        if (r == Io::Ok && !f.failed) {
            std::fprintf(stderr, "[ncx] pictures: helper started on %s (PID %ld, %.1f s)\n", place().c_str(), (long)proc.pid(), f.seconds);
            return true;
        }
        err = r == Io::Ok ? std::string(why.begin(), why.end()) : r == Io::Timeout ? "it did not start in time" : "it ended while starting";
        drop(true);  // the caller names the reason
        return false;
    }
    bool ask(const float* chw, int h, int w, std::vector<uint16_t>& out, int& gh, int& gw, std::string& err) {
        for (int turn = 0;; ++turn) {
            const bool was_running = proc.started() && !stuck;
            if (!start(err)) return false;
            Frame f;
            f.a = h; f.b = w;
            std::vector<char> data;
            const double end = until();
            Io r = put(proc.socket(), f, chw, (uint64_t)3 * h * w * sizeof(float), end);
            // a page takes about 40 s on the processor: a stop does not wait for it (a card's work is never cut off)
            while (r == Io::Ok && on_cpu() && wait_for(proc.socket(), POLLIN, std::min(end, now_s() + 0.1)) == Io::Timeout && now_s() < end)
                if (stop && stop()) {
                    stopped = true;
                    err = "stopped";
                    drop(true);
                    return false;
                }
            if (r == Io::Ok) r = get(proc.socket(), f, data, end);
            if (r == Io::Ok && !f.failed) {
                gh = f.a; gw = f.b;
                if (gh == h / 28 && gw == w / 28 && data.size() == (size_t)gh * gw * 3072 * 2) {
                    out.resize(data.size() / 2);
                    std::memcpy(out.data(), data.data(), data.size());
                    return true;
                }
                err = "its reply does not fit the picture";
            } else {
                err = r == Io::Ok ? std::string(data.begin(), data.end()) : r == Io::Timeout ? "no reply in time" : "it ended";
            }
            drop();
            // a helper that was waiting may have ended for want of work just now: once more with a new one
            if (!(was_running && turn == 0 && r == Io::Closed)) return false;
            std::fprintf(stderr, "[ncx] pictures: the helper had ended; a new one starts\n");
        }
    }
    /// In place of NcxVision::encode.  `local` is this process's own encoder, used when there is no helper.
    bool encode(NcxVision& local, const float* chw, int h, int w, std::vector<uint16_t>& out, int& gh, int& gw, std::string& err) {
        const double t0 = now_s();
        std::string where = local.on_gpu() ? "this stage's card" : "the processor";
        bool ok = false;
        stopped = false;
        if (on()) {
            where = place();
            ok = ask(chw, h, w, out, gh, gw, err);
            if (stopped) {
                std::fprintf(stderr, "[ncx] picture %dx%d: stopped after %.2f s on %s\n", w, h, now_s() - t0, where.c_str());
                return false;
            }
            if (!ok) {
                std::fprintf(stderr, "[ncx] pictures: %s: %s; %s encodes this one\n", place().c_str(), err.c_str(), on_cpu() ? "the engine itself" : "the processor");
                where = "the processor";
                err.clear();
                NcxVision once;  // about 1.8 GiB of RAM, given back after this picture
                if (!once.load(pack, false, err)) return false;
                ok = once.encode(chw, h, w, out, gh, gw, err);
            }
        } else {
            ok = local.encode(chw, h, w, out, gh, gw, err);
        }
        if (ok) std::fprintf(stderr, "[ncx] picture %dx%d: %d rows in %.2f s on %s\n", w, h, gh * gw, now_s() - t0, where.c_str());
        return ok;
    }
};

/// `ncx vision-worker`: load, say so, then one reply per picture until the host is gone or nothing came for idle_s.
static int worker(const std::string& pack, bool gpu, double idle_s) {
    const int fd = strata::mixed_split::kWorkerSocketFd;
    if (::fcntl(fd, F_GETFD) < 0) { std::fprintf(stderr, "[ncx] vision-worker is started by the host, not by hand\n"); return 2; }
    ncx_worker_streams();
    const double t0 = now_s(), never = 1e18;
    Frame f;
    std::string err;
    NcxVision enc;
    if (gpu) {
        const char* need = std::getenv("NCX_PICTURE_GIB");
        const double want = need ? std::atof(need) : 4.0;  // 2.2 GiB at rest, 4.0 at the peak with a full-size picture (report m0007)
        size_t free_b = 0, total_b = 0;
        if (cudaSetDevice(0) != cudaSuccess || cudaMemGetInfo(&free_b, &total_b) != cudaSuccess) err = "the card is not available";
        else if (free_b / 1073741824.0 < want) {  // asked first: an AMD card would push out other programs' memory instead of refusing
            char b[96];
            std::snprintf(b, sizeof b, "only %.1f GiB free, %.1f needed", free_b / 1073741824.0, want);
            err = b;
        }
    }
    if (!gpu)  // nothing on a card can be cut off here, so it ends with its engine at once, not after the picture
        std::thread([fd]() {
            for (;;) {
                pollfd p{fd, POLLRDHUP, 0};
                if (::poll(&p, 1, -1) > 0 && (p.revents & (POLLRDHUP | POLLHUP | POLLERR | POLLNVAL))) ::_exit(0);
            }
        }).detach();
    if (err.empty()) (void)enc.load(pack, gpu, err);
    f.failed = !err.empty();
    f.seconds = now_s() - t0;
    if (put(fd, f, err.data(), err.size(), now_s() + 30) != Io::Ok || f.failed) return f.failed ? 1 : 0;
    std::vector<char> in;
    for (;;) {
        const Io w = wait_for(fd, POLLIN, idle_s < 0 ? never : now_s() + idle_s);
        if (w == Io::Timeout) return 0;
        if (w != Io::Ok || get(fd, f, in, now_s() + 30) != Io::Ok) return 0;
        Frame r;
        std::vector<uint16_t> rows;
        err.clear();
        const double t = now_s();
        if (f.a <= 0 || f.b <= 0 || in.size() != (size_t)3 * f.a * f.b * sizeof(float)) err = "the picture's size is wrong";
        else {
            std::vector<float> chw(in.size() / sizeof(float));
            std::memcpy(chw.data(), in.data(), in.size());
            try {
                int gh = 0, gw = 0;
                if (enc.encode(chw.data(), f.a, f.b, rows, gh, gw, err)) { r.a = gh; r.b = gw; err.clear(); }
                else if (err.empty()) err = "the encoder failed";
            } catch (const std::exception& ex) { err = ex.what(); }
        }
        r.failed = !err.empty();
        r.seconds = now_s() - t;
        const Io s = r.failed ? put(fd, r, err.data(), err.size(), now_s() + 30) : put(fd, r, rows.data(), rows.size() * 2, now_s() + 30);
        if (s != Io::Ok || r.failed) return r.failed ? 1 : 0;  // after an error the card's state is unknown: a new helper starts fresh
    }
}

}  // namespace ncx_pic

static ncx_pic::Helper& g_pictures = *new ncx_pic::Helper();  // never destroyed: main ends it by hand
