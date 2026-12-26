# Review of report 0190-nonfinite

**Created by Claude Fable 5.2.** Reading only: branch `feat/front-prompt-plan` at `ddfae0e`. No GPU, no engine build, no engine log (the files under `out/handoff-0190` are not in the repository). No code was changed.

## Result

- **I did not find the cause, so there is no fix.** Nothing below is a proof that the switch is innocent or guilty.
- The switch's own code is consistent with how vanilla reads a prompt in several chunks. I found no fault in it.
- Two facts in the report need a correction, and both change how the event should be read (next section).
- One existing vanilla rule (#3465) describes this exact kind of event. It also means the retry did not repeat the path that failed.

## Two corrections to the report

**1. The bad window is a prompt window at the turn cut.**
`generate.cpp` 21695-21698 looks for the last turn token before the prompt's end. That is position 33,968 here: the new assistant header. So the request was read like this:

| Part | Tokens | How |
|---|---|---|
| restored checkpoint | 0 to 32,420 | restore |
| new history | 32,420 to 33,968 (1,548) | batched, cut into 1,024 + 524 |
| checkpoint | at 33,968 | host cards and front stage |
| lent expert slots | | copied back (`refill`) |
| header | 33,968 to 33,972 | **prompt windows: the first one was non-finite** |

32,420 is not a cut of this request. It is where the restored checkpoint ended.

**2. The retry did not take the same path (#3465).**
`generate.cpp` 14458-14461, 15026, 19695-19697 and 20447-20452: when the non-finite window is a *prompt* window, the next request reads its whole prompt batched and none of it through the prompt windows. The comment says why: one user's prompts failed in these windows every time and passed with `--short-read 0`.
- So "the retry worked" says nothing about the restore, the cut read or the prompt windows. The retry used none of them.
- The engine log should show this line for the retry: `after non-finite logits in a prompt window (#3465)`. Please check.

## Answers to the five questions

**1. Can the restore leave something of the longer live session behind?**
Not found. The restore waits for the card before and after (`conversation_state.cpp` 395-432). Not checked to the end: the pooled index rows past the restored block stay as the longer session left them, and I did not prove that no selection reads one before the next read rewrites it.

**2. State shared by two stages on two threads?**
Not found.
- The rows go from one R9700 to the other with one copy that is waited for. The piece-wise hand-over (`STRATA_HANDOFF_PIPE`) is opt-in and off.
- The process-wide scratch pointers in `prefill.cpp` (3757, 5171, 5238) belong to debug switches or to `STRATA_HC_REQ8`, which is off with several cards (`generate.cpp` 6504-6507).
- A chunk too large for the tail below the stream floor ends with a clear error on every stage (`prefill.cpp` 4199), not with wrong numbers.
- I did not check every kernel file for per-process state.

**3. Front stage order with calls from two host threads?**
Looks right. The link's lock puts `PfStart`, `PfWait` and `MtpPrefill` in one order; the front stage waits for the chunk in flight before the drafter's pass and before a snapshot. The drafter's pass can only change drafts, never the main model's logits.

**4. Where does the retry's 1,548-token line come from?**
From the code, a read from token 0 cannot log it: the switch only cuts a segment that fits one chunk, and from 0 the segments are "start to first turn" and "first turn to 33,968". So that line belongs to a request that again continued at 32,420. Most likely the replay sent its priming request again and then the timed one. The `RESUME` line just before it in the engine log decides this. No state from before the flush is needed to explain it.

**5. What to check before a stress test?**
- The two log lines above (`#3465`, `RESUME` of the retry).
- A third arm for the test, see below.

## What separates the suspects

The failing sequence has three steps that differ in kind: the batched read, the copy-back of the lent slots, and the prompt windows. The proposed test (400 as today, 400 cut) cannot tell the last two from the first. A third arm can, with no build:

| Arm | Switch | Header read through |
|---|---|---|
| 1 | off | prompt windows (today) |
| 2 | on | prompt windows |
| 3 | on | batched (`--short-read 0`, or `short_read=0` per request if `STRATA_PIPELINE_SWITCH` works on this build) |

- Events in arm 2 only: the cut read (C or D).
- Events in arms 2 and 3: the batched read left bad state; the windows only detect it.
- Events in arms 1 and 2, none in 3: the prompt windows after a batched read, the #3465 kind (E or the windows themselves).
- No events at all in 400 cut reads: the true rate is below about 1 in 130, and the one event stays unexplained.

## A cheap instrument (needs a build; not written)

When the guard fires in a prompt window, look before the state is dropped. This costs nothing until an event happens and changes no timing before it:
- the front stage's last two chunks of rows are still in shared memory on 1+2 (the drafter's rows use their own slot): are they finite?
- per host card: last residual row, PLE history, GDN state (the checks `STRATA_DBG_NAN` runs at the prompt's end, `prefill.cpp` 7381-7396).

One event then names the card where it began. I can write this as a handoff.

## What I could not do

Reproduce the event, build the engine, or read the engine log. Everything here is from the source.
