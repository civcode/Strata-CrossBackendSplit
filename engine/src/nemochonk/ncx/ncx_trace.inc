// ncx_trace.inc - when does each card work, and what does it wait for?  (STRATA_MIXED_SPLIT, NCX_TRACE_DIR=DIRECTORY)
//
// Every process of a split (host, workers, drafter) writes DIRECTORY/ROLE-PID.csv: one line per window, prompt chunk, draft and
// request, with times of the machine's monotonic clock, which all processes share.  mixed_split/tools/ncx_profile.py reads them.
// The lines hold times and sizes, never tokens.  Without the variable nothing is recorded.
//
//   kind,pos,rows,a,b,c,t0..t5 (microseconds)
//   cycle    host: a = drafts accepted, b = their source (-1 none, 0 prediction, 1 copied, 2 drafter),
//            c = 1 this window had been started ahead + 2 the next one was + 16 x (0 answer, 1 thinking, 2 tool call)
//            t0 begin, t1 drafts there, t2 rows of the stage before there, t3 tokens known, t4 commit sent, t5 end
//   request  host: pos = tokens at the end, rows = tokens generated, a = tokens kept, b = prompt; t0 begin, t1 first token, t2 end
//   window, chunk, undo   worker: a = started on a guess; t0 begin, t1 rows handed on
//   step     drafter in a process of its own: t0 begin, t1 token known

struct SplitTrace {
    struct Line { const char* kind; int pos, rows, a, b, c; double t[6]; };
    const char* dir = strata::mixed_split::setting("NCX_TRACE_DIR");
    const bool on = dir != nullptr;
    std::string role = "host";
    std::vector<Line> lines;
    std::mutex mu;
    FILE* f = nullptr;
    double t_rows = 0;  // host: when the rows of the stage before were there
    int phase = 0;

    void add(const Line& x) {
        if (!on) return;
        std::lock_guard<std::mutex> lk(mu);
        lines.push_back(x);
        if (lines.size() >= 4096) write();
    }
    void flush() {
        if (!on) return;
        std::lock_guard<std::mutex> lk(mu);
        write();
        if (f) std::fflush(f);
    }
    /// Thinking and tool calls apart, by the model's own marks.
    void note(int tok) {
        if (tok == 34) phase = 1;       // [THINK]
        else if (tok == 35) phase = 0;  // [/THINK]
        else if (tok == 9) phase = 2;   // [TOOL_CALLS]
    }
    void begin_answer(const std::vector<int>& text, int first) {
        phase = 0;
        for (size_t i = text.size(), n = 0; i-- > 0 && n < 64; ++n)
            if (text[i] == 34 || text[i] == 35) { phase = text[i] == 34; break; }
        note(first);
    }

private:
    void write() {
        if (!f) {
            f = std::fopen((std::string(dir) + "/" + role + "-" + std::to_string((long)::getpid()) + ".csv").c_str(), "w");
            if (!f) { std::fprintf(stderr, "[split] no trace: %s cannot be written\n", dir); lines.clear(); return; }
            timespec m{}, b{}, r{};  // the profilers of the cards use other clocks
            ::clock_gettime(CLOCK_MONOTONIC, &m);
            ::clock_gettime(CLOCK_BOOTTIME, &b);
            ::clock_gettime(CLOCK_REALTIME, &r);
            auto us = [](const timespec& t) { return (double)t.tv_sec * 1e6 + (double)t.tv_nsec * 1e-3; };
            std::fprintf(f, "# role=%s monotonic_us=%.3f boottime_us=%.3f realtime_us=%.3f\nkind,pos,rows,a,b,c,t0,t1,t2,t3,t4,t5\n", role.c_str(), us(m), us(b), us(r));
        }
        for (const Line& x : lines) {
            std::fprintf(f, "%s,%d,%d,%d,%d,%d", x.kind, x.pos, x.rows, x.a, x.b, x.c);
            for (double t : x.t) std::fprintf(f, ",%.1f", t * 1e6);
            std::fputc('\n', f);
        }
        lines.clear();
    }
};
static SplitTrace& g_trace = *new SplitTrace();  // never destroyed: the process ends with _exit
