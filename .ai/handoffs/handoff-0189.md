# Handoff 0189

**Created by Claude Fable 5.2** (as Chat AI), 2026-12-26, from a code review of `release/mixed-split-preview` at `92cd7e5`. The number assumes 0188 is the highest handoff when this one starts; renumber if not.

## Tier
1

The seam library's part is written and tested on a CPU by Chat AI (branch `fable/front-parts-sync`). What is left is in the engine (`generate.cpp`, `mtp.cpp`), was not written by Chat AI, and needs both engines built and a run on the cards to judge. The design is fixed below; that code is the agent's.

## Objective
Four faults and two costs found in the review, fixed, built and measured:

1. The front stage keeps a checkpoint part exactly as long as the host keeps its checkpoint (today it guesses, and can drop one the host still holds).
2. The front stage's session book no longer hashes the whole conversation once per part at every checkpoint.
3. `--pipeline-windows 1` starts with the drafter on the front stage, or is refused in one clear line.
4. A `Drop` no longer cancels the link's record of a prompt chunk read ahead.
5. The host no longer copies the drafter's prompt rows for chunks the drafter's window can never read.
6. Beside a front stage the host no longer borrows a prefix from a parked conversation (found while writing the seam library's part; see below).

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `fable/front-parts-sync` (from `release/mixed-split-preview` at `5f5bac0`); work goes on there. Not merged by the agent. Handoff 0188's published figures belong to the engines before these changes; this handoff starts on the Human User's word.
- **Done by Chat AI on that branch, seam library only (CPU-tested; no engine was built):**
  - `FrontSessionBook` keeps the key state after every token (`key_at`): `check`, `part_victim` and `parts_on` no longer read the tokens again. Timed with the header alone at 242K tokens and 32 parts: 36 ms per checkpoint before, 0.1 ms after.
  - **The host's chain rides with the Snapshot** (this settles the open choice of item 1): `FrontStage::snapshot(key, n, keep, count)` sends the token counts of the host's checkpoints as the Session frame's payload; after the part is saved the worker calls `FrontBackend::keep_parts`, and `FrontSessionBook::keep_parts` lets every other part of the live chain go. A Snapshot's key has just shown that both processes hold the same conversation, which is why the list travels with it and not as a call of its own. Link protocol 8.
  - A `Drop` leaves a chunk read ahead alone (item 4, done).
  - Tests in `mixed_split_tests`: `test_prefix_keys`, `test_session_retention` (the host's three policies against the book; it also shows the fault without the list), `test_snapshot_keep_link`, `test_drop_beside_chunk`.
  - `mixed_split_tests`, `mixed_split_cache_drop_test` and `pytest mixed_split/tests` (167) pass. `check_off_is_vanilla.py` was 13 of 13 at `92cd7e5`; no engine file was touched since.
- **Not done, and without it nothing changes on the cards for item 1:** the engine neither sends a list (`MixedSplitHost::at` still calls `session`) nor acts on one (`MixedSplitFrontBackend` has no `keep_parts`). Line numbers below are those of `92cd7e5`.

### 1. Checkpoint parts (the fault)
- The host drops checkpoints from `checks` at about twenty places in `generate.cpp` (the eviction at 15205-15211, the off-path prune at 20204, the tail rule at 15176, resets, parks, restores). It tells the front stage about none of them. The front stage keeps up to `front_parts_cap` parts (32 by default) and picks its own victim (`FrontSessionBook::part_victim`, `front_session.hpp:242`): the least recently used on the live chain, never the shortest, never the newest.
- With `--prompt-cache-spread` the host keeps old checkpoints thinned out towards the root (`spread_victim`, `conv_cache.hpp:91`). Simulated with both headers at the default sizes (6 checkpoints, 4 slots): at turn 62 the host held a checkpoint at 79,650 tokens whose part the front stage had dropped. A rollback there answers "no checkpoint at N tokens is kept here" and the host ends (`generate.cpp:20288`). Pinned prefixes (`pin=N`) have the same gap. `mixed.example.json` and `mixed-native.example.json` use the spread option; setup's configs do not.
- A second effect: at a park the front stage copies every part on the live chain into its parked copy (`parts_on`), the ones the host dropped long ago included.

**Design (fixed):** with every Snapshot the host sends the token counts of the checkpoints it holds on that chain, and the front stage drops every other part on its live chain.
- **Host (to do):** every Snapshot `MixedSplitHost::at` sends (from `checkpoint_at`, `on_stage_chunk` for stage 0, `pf_snapshot`) goes through `link->snapshot` with the lengths of `checks` plus the one being saved. `checks` is the main session's chain at all three places; with several host cards `on_stage_chunk` runs before `checkpoint_at` has stored the checkpoint, which the "one behind" rule covers.
- **Front stage (to do):** `MixedSplitFrontBackend::keep_parts` calls `book.keep_parts`.
- A list that is one change behind is acceptable (the front stage then holds one part more). A checkpoint the host holds must never be missing from it: if a place is found where the host could still hold a checkpoint that a list left out, send no list from there and report it.
- Parts not on the live chain (another branch, a parked conversation's) stay under today's rule. `front_parts_cap` and `part_victim` stay as the backstop.

### 2. The hashing (the cost)
- Once the store is full, `put_part` calls `part_victim`, which computes a full token hash (`state_key` over `e.n` tokens) for every part. `check`, `parts_on` and `on_live_chain` do the same.
- Measured with the header alone on a 2.1 GHz Xeon, 32 parts, one checkpoint per agent turn: 19 ms per checkpoint at 152K tokens, 36 ms at 242K; `parts_on` at a park 44 and 81 ms. There is at least one checkpoint per request.

**Done in the seam library** (`key_at`, see above). Left for the agent, both optional and only if a traced run shows they matter:
- the host still hashes the whole history for every session operation (`state_key` in `MixedSplitHost::at`, about 1 ms at 240K);
- in `parts_on`, the second test `key_of_part(e.v) == e.key` hashes each part's own tokens again (45 ms at a park with 32 parts; with the list there are at most seven). Drop it only if the tests show it never decides anything, and say so.

### 3. `--pipeline-windows 1`
The front stage loads the drafter with `kVerifyNarrowT` rows whenever the host's windows are above 0 (`front_pipe`, `generate.cpp:8713`); the host expects `min(spec, 8)` unless they are 2 (`:8621`). With setup's `STRATA_MIXED_FRONT_DRAFTER=1` the start ends with "the front stage's drafter has 8 rows, this engine's windows 4". The front stage should use the host's rule (it knows the value before line 5308 clears it). If the start then fails elsewhere, do not chase it: refuse `--pipeline-windows 1` beside a front drafter at start in one line, and report.

### 4. `Drop` and a chunk read ahead
**Done in the seam library.** The link cleared `pf_pending` for every operation but PfStart, PfWait and the drafter's; for `Drop` the backend does not wait for the chunk, so a PfWait after it was refused. Session operations that do not end a window now leave it alone (`test_drop_beside_chunk`).

### 5. The drafter's prompt rows
- With the drafter on the front stage, the host's `MtpDrafter` is remote: `load` does nothing, so `window_` is 0 and `first_needed()` is only the cell floor. `MixedSplitDrafter::prefill` (`generate.cpp:2122`) copies every chunk's final rows off the last host card (40 KiB a token: 320 MiB per 8K chunk, 640 MiB per 16K chunk), waits for the copy, and makes a link call.
- The front stage then does nothing for a chunk below `prompt_len - window - 64` (`Prefill::draft_kv`, `prefill.cpp:2931`; `MtpDrafter::prefill`'s group skip).
- For a 128K prompt on 1+2 (`--mtp-window 16384`) that is 13 of 16 chunks. Estimate: 2 to 5% of the reading time from 64K on. Report 0161's gain of the front drafter shrinks with length (+15.4% at 4K, +4.1% at 128K), which fits.

**Design (fixed):** the front stage reports its drafter's window (`mtp.window()`) with its drafter status (the status frame's payload or a spare field; protocol 8 is not yet in any build, so no further bump is needed); the host skips a chunk whose last cell is below `prompt_len - window - 64` (no copy, no call). Whole chunks only: a chunk that reaches into the window goes as today. `STRATA_MIXED_DRAFT_ROWS_ALL=1` sends every chunk, for the comparison.

### 6. A borrowed prefix (one AMD card)
- With one local stage (`stages.empty()`, so 1+1) vanilla can start a request from a checkpoint inside a parked conversation and leave that conversation parked (`selected_prefix`, `generate.cpp:19799`; `conversation_snapshot_restore_prefix` at `:20063`). The host restores its K/V cells below that checkpoint from the parked copy.
- The front stage is told nothing of it: no call lies between line 20058 and the checkpoint's `Restore` (`:20288`). Its K/V cells below the checkpoint are then those of the conversation that was live before, which by the borrow's own condition shares less with the request than the donor does. Its layers would read another conversation's cells, with no error. If its part of that checkpoint has left the store (a parked conversation's parts go first), the `Restore` fails instead and the host ends.
- **This is Chat AI's reading of the code, not observed.** When it can happen: several conversations in turn on 1+1 where a request starts with a checkpoint inside a parked one that is not its deepest (a branch, a sub-agent, a history pruned in the middle after another conversation ran).

**Design (fixed):** beside a front stage the host does not borrow (`selected_prefix` false when `mixed_host.on()`), so the parked conversation is taken whole, which the front stage follows with `Unpark`. First confirm the reading: say whether the path is reachable as described. A borrow on the front stage's side (a prefix restored from its parked copy, which stays) is a later change, not this handoff's.

## Tasks
1. **Confirm the seam library's part:** build `mixed_split` on its own and run its tests (`cmake -S mixed_split -B out/handoff-0189/ms && cmake --build ... && ctest`); `pytest mixed_split/tests`. Read the four new tests; a fault found there is fixed and reported.
2. **The engine's side** of item 1 (the host's list, the front stage's `keep_parts`), items 3, 5 and 6, all inside `STRATA_MIXED_SPLIT`. Build both engines in `out/handoff-0189/`; `check_off_is_vanilla.py`.
3. **Runs (fixed plan, no run added because of a result).** Configs as handoff 0188's `12` and `11-32`; old engines are those of `out/handoff-0176/clone`.
   - **a. Item 3:** one start of 1+1 with `--pipeline-windows 1` and setup's env: ready and one answered request, or the refusal line.
   - **e. Item 6:** on `11-32`, old and new engine, one start each: conversation A (a prompt of about 40K tokens, so it has checkpoints, and a short answer), conversation B (another prompt of about 20K), then a request that is A's first 20K to 30K tokens (ending inside A, past a checkpoint) with a new ending, 64 tokens, greedy, top-5 logprobs; the same request on a fresh server. Old: does the log say "borrowed N tokens from a parked conversation", and is the answer the fresh server's (RC's near-tie rule)? New: no borrow line, and the fresh server's answer.
   - **b. Item 1 on the cards:** `12` with `--prompt-cache-spread` added, one replay of `session-0156b` late (`--start 110 --limit 73 --as-live --length own --sampling recorded`): no "no checkpoint ... is kept here", and the front stage's log of the parts it holds (add a count to its Snapshot handling under `STRATA_SPLIT_TIMING`) never exceeds the host's count by more than one.
   - **c. Item 2:** the same slice on `12` and `11-32`, old, new, old engines, untraced (6 replays). Then one traced replay each (`STRATA_SPLIT_TIMING=1`), old and new, on `12` only, for the "other session" link time per call; traced runs are compared only with each other.
   - **d. Item 5:** quick bench `--think --long 64k,128k` on `12`, new engine, skip on and `STRATA_MIXED_DRAFT_ROWS_ALL=1`, three fresh starts each, alternating; one start each on `11-32`. One further start on `12` with the skip off and a counter on the front stage (under `STRATA_SPLIT_TIMING`) of the prompt-row calls for which it built no cell: it must equal the calls the host omits with the skip on.

## Constraints
- Every engine change inside `#if defined(STRATA_MIXED_SPLIT)`; `check_off_is_vanilla.py` passes after each build.
- No change to what a key is, to vanilla's eviction policies, or to the session operations' meaning for the session and an open window.
- Design decisions inside the "fixed" paragraphs above are the agent's; a change to one of them is reported, not made.
- Setup, the defaults and the documentation are not changed here.

## Hardware Test Budget
130 minutes (above the default; agreed with the Human User before the start). Expected: a 5, b 8, c 60, d 45, e 10.

## Completion Criteria
- The seam library's tests pass on the test machine; both engines build; the checks pass.
- Runs a to d done, or stopped with the reason.

## Reporting
- **Item 1:** every place a list is sent from, and any place left without one; run b's part counts.
- **Item 2:** the "other session" time per call, old against new (traced); "Prompts, average of all, tok/s" with the reading seconds, old, new, old (untraced), per setup; whether `parts_on`'s second test was dropped and why.
- **Item 3:** fixed or refused, and the line.
- **Item 6:** whether the borrow is reachable beside a front stage as read, what the old engine answered in run e, and the new one.
- **Item 5:** prompt tok/s at 64K and 128K, median and spread, skip on against off; the two counters of run d; drafts accepted in both.
- Thinking and tool calls in tok/s for run c (they should not move); never one overall decode value.
- Failed requests, non-finite events, link errors, pauses, after-run checks.
- Numbers only; no home paths, host or user names.
