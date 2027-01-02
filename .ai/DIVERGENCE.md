# How the Mistral branches differ from upstream

Reference: upstream Strata 0.2.47 (tag `v0.2.47`); before M9 (2026-12-30) it was 0.2.44 (`464a7bde8`). `mistral/m9-pinned-0.2.47` is the release plus the carried fix alone. Kept current by Chat AI.

## Carried fix (always on)

| File | What it changes | Why |
| --- | --- | --- |
| `engine/src/nemochonk/ncx/ncx_state_copy.hpp` (new), used in `ncx_serve.inc` and `ncx_main.cu` | On AMD, saved conversation state goes between card and RAM through a pinned 4 MiB buffer, and each piece is waited for. On NVIDIA the call is upstream's own. | ROCm otherwise pins ordinary RAM on the fly, the path suspected in the host crash of 19 November. The Qwen branch has the same fix (`conversation_readback.hpp`). |

It covers the 30 copies of checkpoints, parked conversations and the drafter's state. The copies that read answers and
logits are upstream's.

## With `STRATA_MIXED_SPLIT` off (the default): the base above

Every change in an upstream file sits inside `#if defined(STRATA_MIXED_SPLIT)`, or behind the option at the end of the two
`CMakeLists.txt`. Checked with `python3 mixed_split/tools/check_off_is_upstream.py` (no GPU, no build).

## With `STRATA_MIXED_SPLIT` on

| File | What it adds |
| --- | --- |
| `ncx_mixed.inc` (new) | `NcxMixed`: a stage's layer range, shrinking the model to it, starting the workers, the link, rows in and out |
| `ncx_mixed_worker.inc` (new) | `ncx front-stage` (the worker's loop), the split's options, `NCX_TEST_WORKER_REFUSE_STEP` and `NCX_TEST_LOSE_CHECKPOINT` for tests |
| `ncx_main.cu`, `Engine::load` | Shrinks the model after opening it; skips head, final norm and readout unless last; refuses to start when a stage does not fit |
| `ncx_main.cu`, `Engine::forward` | Start: later stages take rows instead of embedding tokens. End: all but the last hand their rows on. Never leaves a write pending |
| `ncx_main.cu`, `Engine::reset` | Resets every stage |
| `ncx_spec2.inc`, `ncx_dmtp.inc`, `ncx_fastmtp_ident2.inc` | The commit of a draft window goes to every stage. `ident2` also runs without a drafter |
| `ncx_ident_wide.inc` (new), `ncx_main.cu` | `ncx ident_wide`: windows of 1 to 32 rows against single steps, bit for bit, on every stage; only in the split build |
| `ncx_idx_window.cuh`, `ncx_idx_bench.inc` (new), hooks in `ncx_dsa_prefill.cuh`, `ncx_kernels.*`, `ncx_main.cu` | The key search of a decode window (1 to 8 rows, 4 heads) with the matrix units of both makes, instead of `k_dsa_indexer_scores_window`. The bits of a score do not depend on the window, but differ from the kernel of before: answers are only compared at the same `NCX_KEY_SEARCH`. `NCX_KEY_SEARCH=old`: the kernel of before, `new` as without it. On AMD `idxbench` compares three ways to read the keys, with the same bits; the engine uses way 2. `ncx idxladder` and `ncx restladder` (`ncx_idx_ladder.*`, `ncx_rest_ladder.inc`) time the steps of the search and the first kernel after a rest. `ncx idxbench [KEYS]` checks and times both on a card without a model; `mixed_split/tests/idx_window_test.cpp` checks them without a card |
| `ncx_trace.inc` (new), hooks in `ncx_main.cu`, `ncx_mixed.inc`, `ncx_mixed_worker.inc`, `ncx_drafter.inc`, `ncx_spec2.inc`, `ncx_serve.inc` | `NCX_TRACE_DIR=DIR`: every process writes when it works and waits (times and sizes, no tokens), for `ncx_profile.py`. `NCX_PROFILER_EXIT=1`: the engine ends with `exit` instead of `_exit`, so that profilers can write their files. `split-info` says `trace`. Without the variables nothing changes |
| `ncx_dsa_prefill.cuh` | One row uses the key-score kernel of the windows, so that drafting does not change an answer. Upstream 0.2.47 has two that round differently |
| `ncx_serve.inc`, checkpoints | A checkpoint counts only when every worker saved its part; the host's list of checkpoints goes with it. Before a restore every worker goes back first; if one cannot, all stages read the prompt again |
| `ncx_serve.inc`, requests | A failed stage ends the request with `ERR` and resets all stages; a broken link ends the program. The `INFO` line names stages and layers |
| `ncx_pictures.inc` (new) | `--vision-exe EXE --vision-gpu CARD|cpu --vision-idle S`: the encoder in a process of its own (`ncx vision-worker`) on any card or the processor, there only while it is needed; on the processor a STOP or the end of the host ends it at once; if it fails, the host encodes on the processor. Works with and without a split. `NCX_VISION_MIN_FREE_GIB` (free memory it asks for, 4.0), `NCX_VISION_TIMEOUT_S` (120, on the processor 900) |
| `ncx_serve.inc`, `ncx_mixed.inc`, `ncx_mixed_worker.inc`, pictures | The host encodes them (on the processor unless `--vision-mode gpu`) and sends the rows to the first stage, which puts them in place of the [IMG] tokens. The restore of a checkpoint comes before the encoding, so that a lost part makes every picture new again |
| `ncx_main.cu`, `main` | Reads the options and links the stages; a failed step ends the program with its message. `ncx split-info` prints protocol, build, backend, `images`, `picture_helper`, `picture_helper_cpu`, `chat_cache` and `write_ahead`; `ncx plan-stages` prints what every range of layers would need on this card |
| `ncx_serve.inc`, `ncx_mixed.inc`, `ncx_mixed_worker.inc`, prompts | Prompts of two chunks and more are read ahead on every stage (`mixed_split/.../prompt_ahead.hpp`). `NCX_OVERLAP_PREFILL=0`: stage after stage as before. `NCX_TEST_SLOW_PREFILL_MS` for tests |
| `ncx_serve.inc`, `ncx_mixed.inc`, `ncx_mixed_worker.inc`, conversations | Upstream's conversation cache (`--conversation-cache-mib`) works in a split: every stage keeps its part, the budget is the sum of all processes, only the host decides what goes. Off unless asked for: upstream's automatic size looks at one process. A request parks the live conversation before the workers go back or change. `NCX_TEST_LOSE_CONVERSATION` for tests |
| `ncx_pipe.inc` (new), `ncx_spec2.inc`, `ncx_mixed.inc`, `ncx_mixed_worker.inc`, `ncx_serve.inc`, windows | `NCX_OVERLAP_MTP=1`: the next check window starts on the guess that this one is right (`mixed_split/.../window_ahead.hpp`). Hooks in `spec2_cycle`: a window under way instead of new drafts, `pipe_ahead` before the check, the verdict after it, no cost measurement from a window started ahead. `NCX_OVERLAP_MTP_MIN_CHANCE` (0.15): how likely a guess must be. `NCX_OVERLAP_MTP_DRAFTS` (1): the drafter's guesses per window while windows overlap, also in those started ahead; copied text is not limited. Both take one number, or two: while thinking, for the rest (`1,3`). `NCX_KEEP_GPU_AWAKE_EVERY_MS` (1 on AMD, 0 = off on NVIDIA): an empty kernel that often on a card that waits for its next window, on a worker for 0.25 s after the last one (`WhileWaiting` in `front_link.hpp`). After 5 ms of rest an R9700 starts 0.45 ms late (report m0036). `NCX_TEST_WRONG_GUESS_EVERY`, `NCX_TEST_SLOW_WINDOW_MS`, `NCX_TEST_NO_ROOM_ON_STAGE` for tests |
| `ncx_drafter.inc` (new), `ncx_dmtp.inc`, `ncx_spec2.inc`, `ncx_serve.inc`, `ncx_main.cu` | `--draft-exe EXE --draft-gpu CARD`: the MTP drafter in a process of its own on any card (`ncx draft-worker`, `mixed_split/.../draft_link.hpp`). Hooks at five places: the start of a request, written tokens, a draft step, the cells of written tokens, the cells of a kept conversation. Works without a split, too. Without the options nothing changes. |
| `ncx_serve.inc`, a stopped picture | The `DONE` line in the server's order; upstream 0.2.47 has `stopped` two fields too late, so its server does not see the stop |
| `ncx_main.cu`, `Engine::load`; `ncx_spec2.inc` | A stage keeps its whole attention cache on its card, allocated at the start (since M1); now also against upstream's new cache in RAM for long contexts. Windows of up to 32 rows for copied text (new in 0.2.47) work in a split; with windows started ahead they stay at 8 |
| `ncx_kernels.cu`, `ncx_kernels.hpp` | `launch_block_copy`: the copy of the recurrent state for the way back |
| `ncx_value_check.hpp` (new), `ncx_state_copy.hpp`, `ncx_serve.inc`, `ncx_main.cu`, `ncx_mixed.inc`, `ncx_drafter.inc` | `NCX_CHECK_VALUES=1` (diagnosis, off by default; 2027-01-02, not yet run on a card): every copy of saved state is read back and compared with RAM, a stored conversation must not change while it waits, and the rows of every stage must be finite. `NCX_TEST_DAMAGE` for tests |
| `engine/src/nemochonk/CMakeLists.txt`, `hip/CMakeLists.txt` | The option |

`mixed_split/` differs from the Qwen branch in: protocol 12 (windows started ahead, conversations in RAM, prompts read ahead, layer range, place in the chain, chunk rows, cache format, build
name), environment variables for a worker, `stage_chain.hpp`, `cmake/`, `tests/fake_gpu/`, and the include path of upstream's
headers. `cache_drop_test` is gone: it tests a hook in the Qwen engine.

Tools for `ncx` in `mixed_split/tools/`: `ncx_mixed_setup.py` (cuts and run config), `ncx_check_launch.py`, `ncx_session.py`,
`ncx_golden_diff.py`, `ncx_prompts.py`, `ncx_profile_run.py` and `ncx_profile.py` (where the time goes, on every card), `check_off_is_upstream.py`. The other tools there belong to the Qwen engine.

Names: `mixed_split/tools/ncx_settings.py` has every setting with its former name (renamed on 2026-12-31). The engine reads today's names only (`setting.hpp`; an empty value counts as not set), `./mistral5-nano` translates for the shell and for older builds. Upstream's own names are not changed.

`README.md` follows the one on `main`; upstream's is `README.upstream.md`, unchanged: on an upstream update, its `README.md` goes there. From `main`, unchanged: `docs/media/cross-backend-*.svg`, `docs/media/status-*.svg`. `mixed_info.py` is `main`'s with upstream's new folders; `amd_cards.py` holds the two functions that `main` has in `tools/strata_bench.py`.

Switches: `NCX_STAGE_TIMES=1` prints the time per stage after every request, `NCX_WORKER_TIMEOUT_MS` bounds one reply
(default 120,000), loading may take 30 minutes.
