// A stand-in for the DMTP-5 drafter, put in front of ncx_dmtp.inc by build.sh.  `--dmtp5 toy` turns it on.
//
// It drafts from the right answer (the file FAKE_TRUTH: prompt and answer as token ids), is wrong about one time in five, and
// says how sure it is.  Above all it checks the bookkeeping.  Cell i stands for token i + 1 and the trunk's hidden row i: every
// step must come at the right cell, continue the row of the step before it, and find the tokens of the text in the cells
// behind it.  The cells lie in the ring in card memory, so they are saved and restored with a kept conversation.
// Everything wrong is a line "[toy drafter] ..." on stderr.
namespace toy_dmtp {
static bool on = false;
static std::vector<int> truth;
// (card memory is ordinary memory here)
static int& cell(Engine& e, int at) { return *(int*)(e.mtp.kc_i8 + (size_t)(at % e.mtp.W_mtp) * ATT_HD); }
static uint64_t& hidden(Engine& e, int at) { return *(uint64_t*)(e.mtp.vc_i8 + (size_t)(at % e.mtp.W_mtp) * ATT_HD); }
static long steps = 0;
static void bad(const char* what, long a, long b) { std::fprintf(stderr, "[toy drafter] step %ld: %s (%ld, not %ld)\n", steps, what, a, b); }
static uint64_t first8(Engine& e, const bf16* p) { uint64_t v = 0; CK(cudaStreamSynchronize(e.st)); CK(cudaMemcpy(&v, p, 8, cudaMemcpyDeviceToHost)); return v; }
static void put8(Engine& e, bf16* p, uint64_t v) { CK(cudaStreamSynchronize(e.st)); CK(cudaMemcpy(p, &v, 8, cudaMemcpyHostToDevice)); }
static void write(Engine& e, int at, int tok, uint64_t h, bool again) {
    if (at < 0) { bad("a cell before the text", at, 0); return; }
    if (again && cell(e, at) != tok) bad("the same cell again with another token", tok, cell(e, at));
    if (again && hidden(e, at) != h) bad("the same cell again with another hidden row", 0, 1);
    if (at > 0 && hidden(e, at - 1) == h) bad("two cells with the same hidden row", at - 1, at);  // (no two rows are alike)
    cell(e, at) = tok;
    hidden(e, at) = h;
}
static bool load(Engine& e, const std::string& path) {
    if (path != "toy") return false;
    Engine::Mtp& m = e.mtp;
    m.scratch_rows = 128;
    m.u1 = e.dalloc<bf16>((size_t)128 * H);
    for (bf16** p : {&m.h_prev, &m.out, &m.out_b, &m.u0_anchor, &m.x_attn_anchor}) *p = e.dalloc<bf16>(H);
    m.kc_i8 = e.dalloc<int8_t>((size_t)m.W_mtp * ATT_HD);
    m.vc_i8 = e.dalloc<int8_t>((size_t)m.W_mtp * ATT_HD);
    m.ks_f32 = e.dalloc<float>((size_t)m.W_mtp);
    m.vs_f32 = e.dalloc<float>((size_t)m.W_mtp);
    CK(cudaMemset(m.kc_i8, 0xff, (size_t)m.W_mtp * ATT_HD));
    m.in_sub.assign((size_t)VOCAB, 1);  // every token is in the draft vocabulary
    m.ctx_ids.assign((size_t)Engine::Mtp::PROXY_CTX, -1);
    gdp_hist_setup(e);
    m.dcut = e.acfg.dcut;
    m.loaded = on = true;
    return true;
}
static void begin() {
    truth.clear();
    if (const char* f = std::getenv("FAKE_TRUTH"))
        if (FILE* t = std::fopen(f, "r")) { int v; while (std::fscanf(t, "%d", &v) == 1) truth.push_back(v); std::fclose(t); }
}
static ncx::MtpProxyResult step(Engine& e, const int* tok, int at, int kind) {
    Engine::Mtp& m = e.mtp;
    ++steps;
    const int k = std::max(0, kind - 1);  // how many drafts deep
    if (at != e.pos - 1 + k) bad("a step at the wrong cell", at, e.pos - 1 + k);
    if (kind > 7) bad("too deep", kind, 7);
    const bool odd = kind >= 2 && (kind & 1) == 0;  // writes out_b
    if (kind == 1) {
        if (first8(e, m.u0_anchor) != hidden(e, at) || at != m.mpos - 1) bad("no anchor for this cell", at, m.mpos - 1);
    } else {
        const uint64_t h = first8(e, kind == 0 ? m.h_prev : odd ? m.out : m.out_b);
        if (kind >= 2 && h != 1000000u + (uint64_t)at - 1) bad("a step that does not continue the one before", (long)h, 1000000 + at - 1);
        write(e, at, *tok, h, kind == 0 && at < m.mpos);
        m.mpos_lo = std::max(m.mpos_lo, at + 1 - m.W_mtp);
        m.ring_max_written = std::max(m.ring_max_written, at + 1);
    }
    if (kind < 2)
        for (int i = std::max(0, at - 60); i <= at && i + 1 < (int)truth.size(); ++i)
            if (cell(e, i) != truth[(size_t)i + 1]) { bad("a cell holds another token than the text", cell(e, i), truth[(size_t)i + 1]); break; }
    put8(e, odd ? m.out_b : m.out, 1000000u + (uint64_t)at);
    ncx::MtpProxyResult r{};
    const uint32_t luck = ((uint32_t)at * 2654435761u >> 7) % 100;
    const bool right = luck >= 20 && at + 2 < (int)truth.size();
    r.tok = right ? truth[(size_t)at + 2] : 1500 + (int)luck;
    r.prob = right ? 0.80f + 0.002f * (float)(luck - 20) : 0.30f + 0.02f * (float)luck;
    return r;
}
static void cells(Engine& e, const int* tok, const bf16* h, int N, bool save_last_anchor) {
    Engine::Mtp& m = e.mtp;
    for (int i = 0; i < N; ++i) write(e, m.mpos + i, tok[i], first8(e, h + (size_t)i * H), false);
    m.mpos += N;
    m.mpos_lo = std::max(m.mpos_lo, m.mpos - m.W_mtp);
    m.ring_max_written = std::max(m.ring_max_written, m.mpos);
    if (save_last_anchor) put8(e, m.u0_anchor, hidden(e, m.mpos - 1));
    m.anchor_ready = save_last_anchor;
}
}  // namespace toy_dmtp
