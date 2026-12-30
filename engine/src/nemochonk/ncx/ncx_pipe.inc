// ncx_pipe.inc - the mixed split writes ahead (STRATA_MIXED_SPLIT, NCX_SPLIT_WRITE_AHEAD=1).  Included after ncx_spec2.inc.
//
// spec2_cycle checks one window after the other: [y, d1 .. dk] goes through all stages, and only the last card can say how much
// of it was right.  With this the next window starts as soon as the first card is free, on the guess that all k drafts are
// right.  Its first token is what the drafter expects after dk, the rest are drafts behind that.  The host drafts it while the
// workers still compute, when its own card has nothing to do.
//
//   right   the next cycle finds its window under way (Pipe::ready) and only has to check it
//   wrong   the workers go back (PipeOp::Undo), and the next cycle starts as without this
//
// Every row that counts has been through the same kernels as without this, so the tokens are the same; only the time differs.

/// Before the check of `window` (its last cycle's token and drafts): start it if it is not under way, then the one after it.
/// `cell_open`: the drafter's cell for window[0] is not written yet.  `measuring`: Spec2 wants the plain cost of this window.
static void pipe_ahead(Spec2& S, const std::vector<int>& window, int src, int bin, int budget, bool cell_open, bool measuring) {
    Engine& e = S.e;
    NcxMixed& mx = *e.mx;
    NcxMixed::Pipe& P = mx.pipe;
    Engine::Mtp& m = e.mtp;
    const int EOS = 2;
    const int K = (int)window.size() - 1;
    const bool have_mtp = m.loaded && S.cfg.use_mtp;
    double p = 1;  // how likely the guess is right
    const double start_at = mx.pipe_min.now();
    const int drafts = mx.drafts_now();
    if (P.ready && window.size() != P.cur.size()) {  // cut short by the budget after it was started: begin again
        P.tx.undo(P.before);
        ms::pipe_taken(mx.pipe_hop(mx.stage - 1), P.w_cur);
        P.ready = false;
    }
    if (P.ready) {
        p = P.p;
    } else {
        mx.pipe_start(window, e.pos);
        for (int i = 0; i < K; ++i)
            p *= src == 0 ? Spec2::bin_q(S.pb[bin], 0.8) : src == 1 ? Spec2::bin_q(S.lb[bin], Spec2::look_prior(bin), 4.0)
                 : i < S.last_mtp_len ? S.mp_q(i, S.last_b[i]) : 0.8;
    }
    P.w_next = 0;

    // the drafter's first step for window[0]; it always runs once per cycle, because it also writes that token's cell
    bool stepped = false;
    ncx::MtpProxyResult r{};
    auto first_step = [&] {
        if (cell_open && m.anchor_ready) {
            r = e.mtp_draft_step(nullptr, m.mpos - 1, 1);
            m.anchor_ready = false;
        } else if (cell_open) {
            r = e.mtp_draft_step(&window[0], m.mpos, 0);
            ++m.mpos;
        } else {
            r = e.mtp_draft_step(&window[0], m.mpos - 1, 0);  // written before: the same cell again
        }
        cell_open = false;
        stepped = true;
    };

    const int room = std::min({ms::kPipeRows, S.cfg.max_t, budget - (K + 1) - 1, e.max_ctx - (e.pos + K + 1) - 1});
    bool go = !measuring && room > 0 && p >= start_at;
    for (int i = 1; i <= K; ++i) go = go && window[(size_t)i] != EOS;
    std::vector<int> next;
    double p_next = 1;  // how likely all drafts of the next window are right, once its first token is
    int src_next = -1, bin_next = 0;
    if (go) {
        // copied text goes on being copied: the cheapest and the safest guess
        int ext[8], L = 0, n = 0;
        double q = 0;
        if (S.pcur >= 0 && (src == 0 || K == 0) && S.prun >= 3 && S.pcur + K < (int)S.P.size()) {
            n = std::min(room, (int)S.P.size() - S.pcur - K);
            std::copy_n(S.P.begin() + S.pcur + K, n, ext);
            src_next = 0;
            bin_next = S.pred_bin();
            q = Spec2::bin_q(S.pb[bin_next], 0.8);
        } else if (S.cfg.use_look) {
            n = S.look.propose_after(S.H, window.data() + 1, K, room, ext, L);
            if (L < (have_mtp ? 8 : 5)) n = 0;
            src_next = 1;
            bin_next = Spec2::look_bin(L);
            q = Spec2::bin_q(S.lb[bin_next], Spec2::look_prior(bin_next), 4.0);
        }
        if (n > 0 && p * q >= start_at) {
            p *= q;
            for (int i = 0; i < n; ++i) {
                if (i > 0 && p_next * q < 0.35) break;
                if (i > 0) p_next *= q;
                next.push_back(ext[i]);
            }
        } else if (have_mtp && K + 1 <= 6) {  // the chain has 7 steps: one per row of `window`, then the drafts of the next one
            first_step();
            for (int i = 0; i < K; ++i) r = e.mtp_draft_step(&window[(size_t)i + 1], m.mpos + i, i + 2);
            const double q1 = S.mp_q(K == 0 ? 0 : 1, Spec2::prob_bin(r.prob));
            if (p * q1 >= start_at) {
                p *= q1;
                next.push_back(r.tok);
                src_next = 2;
                bin_next = 0;
                while ((int)next.size() < room && (int)next.size() <= drafts && K + (int)next.size() <= 6 && next.back() != EOS && r.prob >= m.dcut) {
                    const int i = K + (int)next.size() - 1;
                    r = e.mtp_draft_step(&next.back(), m.mpos + i, i + 2);
                    const double q2 = S.mp_q(1, Spec2::prob_bin(r.prob));
                    if (p_next * q2 < 0.35) break;
                    p_next *= q2;
                    next.push_back(r.tok);
                }
            }
        }
    }
    if (cell_open && !stepped) {  // as spec2_cycle does it in a cycle without drafts
        if (m.anchor_ready) m.anchor_ready = false;
        else mtp_kv_only(e, &window[0], m.h_prev, 1, false);
    }
    if (next.empty() || next[0] == EOS) return;
    static const int spoil = std::getenv("NCX_SPLIT_TEST_GUESS") ? std::atoi(std::getenv("NCX_SPLIT_TEST_GUESS")) : 0;  // tests: every N-th guess is wrong
    static long guesses = 0;
    if (spoil > 0 && ++guesses % spoil == 0) next[0] = next[0] == 1234 ? 1235 : 1234;
    ++P.ahead;
    P.next = next;
    P.src = next.size() > 1 ? src_next : -1;
    P.bin = bin_next;
    P.p = p_next;
    P.w_next = P.tx.run(next.data(), (int)next.size(), e.pos + K + 1, true);
}
