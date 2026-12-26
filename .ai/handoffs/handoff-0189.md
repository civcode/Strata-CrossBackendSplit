# Handoff 0189

**Created by Claude Fable 5.2** (as Chat AI), 2026-12-26, from a code review of `release/mixed-split-preview` at `92cd7e5`. The number assumes 0188 is the highest handoff when this one starts; renumber if not.

## Tier
1

The changes are in the engine (`generate.cpp`, `mtp.cpp`) and the link, were not written by Chat AI, and each needs both engines built and a run on the cards to judge. The design is fixed below; the code is the agent's.

## Objective
Three faults and two costs found in the review, fixed, built and measured:

1. The front stage keeps a checkpoint part exactly as long as the host keeps its checkpoint (today it guesses, and can drop one the host still holds).
2. The front stage's session book no longer hashes the whole conversation once per part at every checkpoint.
3. `--pipeline-windows 1` starts with the drafter on the front stage, or is refused in one clear line.
4. A `Drop` no longer cancels the link's record of a prompt chunk read ahead.
5. The host no longer copies the drafter's prompt rows for chunks the drafter's window can never read.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the commit that adds this handoff, on a new branch `feat/front-parts-sync` from `release/mixed-split-preview`. Not merged by the agent. Handoff 0188's published figures belong to the engines before these changes; this handoff starts after 0188 is closed, or on the Human User's word.
- **Nothing here is built or run on the cards.** Checked by Chat AI on a CPU only: `mixed_split_tests` and `mixed_split_cache_drop_test` pass, `pytest mixed_split/tests` 167, `check_off_is_vanilla.py` 13 of 13. Line numbers are those of `92cd7e5`.

### 1. Checkpoint parts (the fault)
- The host drops checkpoints from `checks` at about twenty places in `generate.cpp` (the eviction at 15205-15211, the off-path prune at 20204, the tail rule at 15176, resets, parks, restores). It tells the front stage about none of them. The front stage keeps up to `front_parts_cap` parts (32 by default) and picks its own victim (`FrontSessionBook::part_victim`, `front_session.hpp:242`): the least recently used on the live chain, never the shortest, never the newest.
- With `--prompt-cache-spread` the host keeps old checkpoints thinned out towards the root (`spread_victim`, `conv_cache.hpp:91`). Simulated with both headers at the default sizes (6 checkpoints, 4 slots): at turn 62 the host held a checkpoint at 79,650 tokens whose part the front stage had dropped. A rollback there answers "no checkpoint at N tokens is kept here" and the host ends (`generate.cpp:20288`). Pinned prefixes (`pin=N`) have the same gap. `mixed.example.json` and `mixed-native.example.json` use the spread option; setup's configs do not.
- A second effect: at a park the front stage copies every part on the live chain into its parked copy (`parts_on`), the ones the host dropped long ago included.

**Design (fixed):** the host tells the front stage which checkpoints of the live chain it holds, and the front stage drops every other part on its live chain.
- One helper on the host, called after `checks` changed and before the next front call that could need a part. It sends the token counts of `checks` (at most `--prompt-cache` numbers). Whether this is a session operation of its own or rides in the payload of `Snapshot` (the Session frame's payload is empty today) is the agent's choice. It must not end a window or a chunk read ahead, as `Drop` does not.
- A list that is one change behind is acceptable (the front stage then holds one part more). A part the host holds must never be missing.
- Parts not on the live chain (another branch, a parked conversation's) stay under today's rule. `front_parts_cap` and `part_victim` stay as the backstop.
- The link protocol goes to 8.

### 2. The hashing (the cost)
- Once the store is full, `put_part` calls `part_victim`, which computes a full token hash (`state_key` over `e.n` tokens) for every part. `check`, `parts_on` and `on_live_chain` do the same.
- Measured with the header alone on a 2.1 GHz Xeon, 32 parts, one checkpoint per agent turn: 19 ms per checkpoint at 152K tokens, 36 ms at 242K; `parts_on` at a park 44 and 81 ms. There is at least one checkpoint per request.

**Design (fixed):** `FrontSessionBook` keeps the running FNV state after every token of `hist_` (8 bytes a token), kept in step wherever `hist_` changes (`on_prefill`, `on_commit`, `on_pl_commit`, `on_pl_undo`, `set_history`, `on_reset`). The key of a prefix is then a constant-time finish (the two `n` words, `steer_key`, `image_key`). It must give exactly `state_key`'s value: the keys on the wire do not change. In `parts_on`, the second test `key_of_part(e.v) == e.key` hashes each part's own tokens again; drop it only if the tests show it never decides anything, and say so.

### 3. `--pipeline-windows 1`
The front stage loads the drafter with `kVerifyNarrowT` rows whenever the host's windows are above 0 (`front_pipe`, `generate.cpp:8713`); the host expects `min(spec, 8)` unless they are 2 (`:8621`). With setup's `STRATA_MIXED_FRONT_DRAFTER=1` the start ends with "the front stage's drafter has 8 rows, this engine's windows 4". The front stage should use the host's rule (it knows the value before line 5308 clears it). If the start then fails elsewhere, do not chase it: refuse `--pipeline-windows 1` beside a front drafter at start in one line, and report.

### 4. `Drop` and a chunk read ahead
`front_link.cpp:332` clears `pf_pending` for every operation but PfStart, PfWait and the drafter's. For `Drop` the backend does not wait for the chunk, so a PfWait after it is refused. No `Drop` falls between the two today. Fix: operations that do not end a window (`ends_window`) leave `pf_pending` alone; the new operation of item 1 too.

### 5. The drafter's prompt rows
- With the drafter on the front stage, the host's `MtpDrafter` is remote: `load` does nothing, so `window_` is 0 and `first_needed()` is only the cell floor. `MixedSplitDrafter::prefill` (`generate.cpp:2122`) copies every chunk's final rows off the last host card (40 KiB a token: 320 MiB per 8K chunk, 640 MiB per 16K chunk), waits for the copy, and makes a link call.
- The front stage then does nothing for a chunk below `prompt_len - window - 64` (`Prefill::draft_kv`, `prefill.cpp:2931`; `MtpDrafter::prefill`'s group skip).
- For a 128K prompt on 1+2 (`--mtp-window 16384`) that is 13 of 16 chunks. Estimate: 2 to 5% of the reading time from 64K on. Report 0161's gain of the front drafter shrinks with length (+15.4% at 4K, +4.1% at 128K), which fits.

**Design (fixed):** the front stage reports its drafter's window (`mtp.window()`) with its drafter status; the host skips a chunk whose last cell is below `prompt_len - window - 64` (no copy, no call). Whole chunks only: a chunk that reaches into the window goes as today. `STRATA_MIXED_DRAFT_ROWS_ALL=1` sends every chunk, for the comparison.

## Tasks
1. **CPU first.** Items 1, 2 and 4 in the seam library, with tests in `mixed_split_tests`:
   - the retention test: the host's policy (`eviction_victim`, and `spread_victim`, with and without a pinned item) against the book over 120 turns of 1,500 to 3,500 tokens, one checkpoint a turn, the host's list sent as designed; every checkpoint the host holds is found on the front stage at every turn. It must fail on `92cd7e5` with the spread policy and pass after. (It includes `strata/program/conv_cache.hpp`, as `cache_drop_test` includes the top-level headers.)
   - prefix keys equal `state_key` for random histories, lengths, both steer values and pictures, after appends, an undo and a restore;
   - PfStart, `Drop`, PfWait with the mock worker: the PfWait succeeds.
2. **The host's side** of item 1 in `generate.cpp`, items 3 and 5, all inside `STRATA_MIXED_SPLIT`. Build both engines in `out/handoff-0189/`; `check_off_is_vanilla.py`; `pytest mixed_split/tests`.
3. **Runs (fixed plan, no run added because of a result).** Configs as handoff 0188's `12` and `11-32`; old engines are those of `out/handoff-0176/clone`.
   - **a. Item 3:** one start of 1+1 with `--pipeline-windows 1` and setup's env: ready and one answered request, or the refusal line.
   - **b. Item 1 on the cards:** `12` with `--prompt-cache-spread` added, one replay of `session-0156b` late (`--start 110 --limit 73 --as-live --length own --sampling recorded`): no "no checkpoint ... is kept here", and the front stage's log of the parts it holds (add a count to its Snapshot handling under `STRATA_SPLIT_TIMING`) never exceeds the host's count by more than one.
   - **c. Item 2:** the same slice on `12` and `11-32`, old, new, old engines, untraced (6 replays). Then one traced replay each (`STRATA_SPLIT_TIMING=1`), old and new, on `12` only, for the "other session" link time per call; traced runs are compared only with each other.
   - **d. Item 5:** quick bench `--think --long 64k,128k` on `12`, new engine, skip on and `STRATA_MIXED_DRAFT_ROWS_ALL=1`, three fresh starts each, alternating; one start each on `11-32`. One further start on `12` with the skip off and a counter on the front stage (under `STRATA_SPLIT_TIMING`) of the prompt-row calls for which it built no cell: it must equal the calls the host omits with the skip on.

## Constraints
- Every engine change inside `#if defined(STRATA_MIXED_SPLIT)`; `check_off_is_vanilla.py` passes after each build.
- No change to what a key is, to vanilla's eviction policies, or to the session operations' meaning for the session and an open window.
- Design decisions inside the "fixed" paragraphs above are the agent's; a change to one of them is reported, not made.
- Setup, the defaults and the documentation are not changed here.

## Hardware Test Budget
120 minutes (above the default; agreed with the Human User before the start). Expected: a 5, b 8, c 60, d 45.

## Completion Criteria
- The three CPU tests are in the tree and pass; the retention test fails on the starting commit.
- Both engines build; the checks pass.
- Runs a to d done, or stopped with the reason.

## Reporting
- **Item 1:** the mechanism chosen (own operation or Snapshot's payload) and every place the helper is called from; run b's part counts.
- **Item 2:** the "other session" time per call, old against new (traced); "Prompts, average of all, tok/s" with the reading seconds, old, new, old (untraced), per setup; whether `parts_on`'s second test was dropped and why.
- **Item 3:** fixed or refused, and the line.
- **Item 5:** prompt tok/s at 64K and 128K, median and spread, skip on against off; the two counters of run d; drafts accepted in both.
- Thinking and tool calls in tok/s for run c (they should not move); never one overall decode value.
- Failed requests, non-finite events, link errors, pauses, after-run checks.
- Numbers only; no home paths, host or user names.
