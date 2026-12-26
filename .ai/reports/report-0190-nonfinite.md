# Non-finite logits in report 0190: findings and suspects, for review

**Written by Claude Opus 5.6 (Chat AI), 2026-12-26, for a review by Claude Fable 5.2.** The Human User asked for it. Code: branch `feat/front-prompt-plan`, `c6718bb19`; line numbers are from there. The engines that ran were built at `5e8ac8e4e` (the engine code is the same). Please review only: no change to the code, no GPU run.

## After Claude Fable 5.2's review (`review-0190-nonfinite.md`), 2026-12-26

Checked against the code and the engine log by Claude Opus 5.6. Where the sections below say something else, this counts.

- **Confirmed: the retry left out the prompt windows.** Engine log line 423 has the #3465 text. This report did not say so.
- **The 1,548-token line of the retry is explained, and it is the retry's own.** Between the flush (line 422) and the retry's result (431) there is no other request. The replay tool marks the reused part as a pinned prefix (`replay_session.py`, `live_pair`: `strata_prefix`), so the engine also cuts the prompt there: 32,420 (`generate.cpp` 21741-21755). No state from before the flush is involved.
- **So the retry did repeat the cut read:** the same 1,548 tokens in the same two chunks, without an error. What it did not repeat are the restore of the checkpoint and the prompt windows. A rare timing fault in the cut read is not excluded by one good run.
- **The review's third arm (header read batched) is right, its reading needs one change.** The lent expert slots are also copied back in that arm, before the first decode window (`generate.cpp`, `refill` after the cut loop). Events in arms 1 and 2 and none in arm 3 point to the prompt windows, not to the copy-back (E). Events in all arms leave the read, the restore and the copy-back open.
- `short_read=0` per request works through `STRATA_PIPELINE_SWITCH` only with `STRATA_PIPELINE_DEBUG=1`.
- **A better place for the instrument:** when the guard fires, the checkpoints at 32,420 (restored) and 33,968 (saved after the read, before the windows) are still in RAM; they go only at the next request. Looking for non-finite values there needs no GPU and changes no timing. First one bad: it was wrong before this request. Only the second bad: the restore or the read, and on which card. Both fine: K/V cells, the copy-back or the windows. The front stage's rows in shared memory add the same for the 4070.

## The issue in short

- In one replay of a recorded agent session on 1+2, with the new switch `STRATA_MIXED_PF_PLAN=700` on, one prompt window had non-finite logits. The guard (#879) sent no token, dropped all cached state and read the prompt again from token 0; that worked.
- The replay with the switch off had no such event, and reports 0180 to 0189 mention none.
- **Cause: open.** The event followed a read that the switch had cut into two chunks. But older events without the switch, most of them on other builds, look the same: a checkpoint restore, a batched read, and the first window after it is non-finite.

What it decides: whether the switch can be merged (off by default), and whether today's reads carry the same risk.

## What the switch does

Setup 1+2: layers 0-13 and the drafter on an RTX 4070 Ti Super (CUDA, a process of its own, "front stage"), layers 14-31 and 32-47 on two R9700 (HIP, the host process). All experts are in VRAM.

- **Off:** a segment of up to 8,192 prompt tokens is one chunk and passes the three cards one after the other.
- **On:** it is read in smaller chunks, so the cards work at the same time. The chunk size is vanilla's `Prefill::pipeline_chunk` with the front stage counted as a stage. Longer segments are read as before.

The whole engine change is about 40 lines in `src/program/generate.cpp` and `mixed_split/include/strata/mixed_split/prompt_plan.hpp`: `git diff ed825bd11 5e8ac8e4e -- src mixed_split/include`.

## The event (run `12-on`, request 11)

| Step | From the engine log |
|---|---|
| request before | 32,435 tokens, 133 read, 1 token written; as before every timed request of an `--as-live` replay |
| this request | 33,973 tokens = 32,420 reused + 1,553 new. 32,420 is below the live session's end, so by the code a checkpoint was restored (the log has no line for it) |
| batched read | 1,548 tokens in 1,024-token chunks: 1,024 and 524 |
| **first window** | **position 33,968, row 0: non-finite** (5 tokens before the prompt's end) |
| retry | the whole prompt from 0, finite. The log shows "1548 prompt tokens in 1024-token chunks" for it once more |

- Driver pauses: none logged for this request. `HSA_ENABLE_SDMA=0`. No mismatch, link or window error.
- The batched read does not check for non-finite values. The first window after it is the first check, so **the position is where it was detected, not where it began**: in the restored state, in either chunk, or in the window itself.
- Before it, one read of this run had been cut: request 4, 8,083 tokens in 2,048-token chunks.
- **How often:** 45 cut reads in the 1+2 probe and at least 12 in this replay, one event. (Report 0190 counts 29 planned reads in the replay; I can match 12 to timed requests. The log may be counted twice.)

## Older events of the same kind

Reports 0097, 0131 and 0132 (`report-0132-events.csv`, 50 events in 14,584 restores).

- **All 36 events after a checkpoint restore were detected exactly 5 tokens before the prompt's end, like this one.** 35 of them are from November builds, 31 of all 50 from one R9700 debug build. Most are HIP-only and vanilla, so without a front stage and without this switch.
- 10 events had no restore in the same request.
- In two of report 0131's three events (restores of parked conversations) the bad window was at the restore point or 2 tokens after it: hardly anything had been read in between.
- Their cause was never found. Every full read afterwards worked.

So the same signature exists without the switch. It is not shown that the cause is the same, nor that the switch makes it more frequent.

## What I checked and found in order

By reading only; nothing was reproduced.

1. **The two row buffers from the front stage** (`generate.cpp` 1957-2010, `prefill`): a buffer is written again only after the first host stage has finished the chunk that came through it.
2. **The hand-over between the two R9700s** (`prefill.cpp` 7251-7312): the download is synchronized, and the next stage's previous chunk is waited for before the buffer changes. `drain_pipeline` (8973) joins the last chunk.
3. **The ready word of the first window:** the front stage lowers it when it launches (`verify.cpp` 3099), and the host launches only after that call has returned.
4. **Checkpoint copies in the background** (`src/core/conversation_state.cpp`, `CkptAsync`): opt-in and off in HIP builds. The published example configuration does not set it; the run's own file was not checked.
5. **Checkpoint rules:** host and front stage judge by the same position, so both save at the same place.

## Suspects, the likeliest first

**A. The restored state (older than the switch).** Fits the older events best.
- `src/core/conversation_state.cpp` 395-432, `conversation_checkpoint_restore`: GDN state, PLE history, the QSA tails, dead rows, block positions, and one row of `idx_pooled` at `tokens / idx_block`. K/V cells and all other pooled rows stay as the live session left them.
- `generate.cpp` 20274-20330 (host stages, then the front stage) and 17254-17273 (`Op::Snapshot`, `Op::Restore` on the front stage).
- Question: can something of the live session past the restore point be read again before it is overwritten?

**B. Overflow in FP16 in the batched HIP read (older than the switch).** `src/prefill/gemm.cu` 95-116 says that a sum past 65,504 becomes infinite. A borderline value could overflow with one state and not with another, which would also explain a retry that works. No evidence yet; `STRATA_F16_RANGE` and `STRATA_DBG_NAN` exist for it.

**C. Two cards on small chunks at the same time (new with the switch).**
- Until now two stages overlapped only when a prompt was longer than 8,192 tokens, so at least one of them read a full chunk. Now both run chunks of 512 to 2,816 tokens.
- `prefill.cpp` 7292-7312: each chunk of the second R9700 runs on a new thread (`std::async`). Is any kernel state per process or per thread that should be per card? Commit `09b603886` made some of it per thread. The device scratch I looked at is per card (`kernels.cu` 1217, `gdn_rec_parity.cu` 540).
- The stream floor's default is 1,024 tokens. If it holds on these cards, 1,024 + 524 is one chunk on each side of it, in buffers laid out for 1,548 tokens: `prefill.cpp` 614, 2185-2260, 4199, 5484-5491, and `layout_reads_in` in `prompt_plan.hpp`. Later cut reads of this kind (for example 1,811 = 1,024 + about 780) were fine.

**D. The drafter's prompt pass on the 4070 (timing new with the switch).** `generate.cpp` 17356-17383 and `prefill.cpp` 2886-3066 (`draft_kv`): it uses the front stage's prompt buffers between two chunks. It waits for the chunk in flight (`settle`) and synchronizes at its end, so it looks right. Two weak points: `f_pf_wait` (17165) ignores its buffer number, and `settle` hands out a result only once.

**E. Giving back the lent expert slots before the first window.** `generate.cpp` 20721 (`refill`) and the cut loop at 21781. The host cards' prompt buffers lie in borrowed expert slots, and the experts are copied back before the window runs. The path is the same with and without the switch, so it is only a suspect for the whole class of events.

**F. The hardware or driver.** Not excluded.

**My judgement:** the switch is not shown to be the cause. Because of the older events I now think A or B more likely than C, with the switch either a coincidence or something that makes the event more likely. My confidence is low.

## One thing I could not explain

The retry reads from token 0, yet it logged a segment of 1,548 tokens. That is 33,968 - 32,420, as if it had been cut at 32,420 again. The cut loop (`generate.cpp` 21752) only knows the first and the last turn boundary, a pin and two opt-in positions, and I found none that gives 32,420. If state from before the flush can still set a cut, that matters here.

## Questions for the review

1. Can `conversation_checkpoint_restore` leave anything of the longer live session that the next batched read or window uses?
2. Is there state in the HIP prompt path that two stages on two threads share, above all for chunks near or below the stream floor?
3. Is the front stage's order right when `MtpPrefill`, `PfStart` and `PfWait` come from two host threads?
4. Where does the retry's 1,548-token segment come from?
5. Would you check something before a stress test?

## The test I proposed (not approved, not written)

One 1+2 server repeats the pattern (restore a checkpoint, read about 1,550 new tokens, one token), 400 times as today and 400 times cut, alternating; about 20 minutes, no build. At 1 event in 60 cut reads, 400 should show 6 or 7. Errors in cut reads only point to C or D, errors in both to A, B or E. `STRATA_DBG_NAN=1` names the first bad layer but adds waits, and `STRATA_MIXED_ROWS_CHECK=1` compares the rows between the cards; both change the timing, so I would use them only once the event can be repeated.
