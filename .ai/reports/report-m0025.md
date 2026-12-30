# Report m0025

**No, `v47` may not become the daily build yet: on `triple-256k` at temperature 0, drafting on and drafting off give different answers.** The first difference is turn 2 (counted from 0) of the 14-turn session, output token 3 (from 0): 2319 with drafting, 1833 without. As ordered, everything after it was left out: the rest of task 3, tasks 4 and 5. The cause is not known.

**Status: stopped on an answer difference, not a safety stop.** Task 1 is done but for one stand-in check whose limit is out of date, task 2 passed, task 3 is partly done. About 4.5 of the 75 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. Start commit `cf0eda93b5c6`. No source, test or older build was changed; `nano`'s default is still `draft`. Outputs: `out/handoff-m0025/`.

## 1. Builds and checks without a card

- `build-ncx-hip-v47` and `build-ncx-cuda-v47`: both `0.1.99-cf0eda93b5c6`, protocol 12, no corrections. The HIP kernels compile to machine code.
- `check_off_is_upstream.py`: off is the base. `test_nano`, `test_ncx_tools`, `test_after_run`: 47 passed. `ctest`: 3 of 3.
- **Stand-in suite: 373 ok, 2 failed.**
  - `the stages work at the same time` (`test_write_ahead`) **fails every time** (4 of 4). The answers are right; the time limit no longer fits. The side without write-ahead now checks its given text in windows of up to 32 rows: 0.87 s, against 0.99 s with write-ahead, which stays at 8. With `NCX_SPEC_WIDE_T=8` it is 1.70 against 0.99 s, inside the limit. Suggestion: set that variable in this check. It also means that **write-ahead can be slower than the default on copied text**; on the cards this was not measured.
  - `a prompt longer than its cells, read ahead 1` failed once (9 drafts, more than 10 wanted; no wrong cell reported) and passed in three repeats.

## 2. The old engines with the new server: passed

`draft`, `triple-256k`: short answer right (`42.`), tool call `get_weather` made, picture read right (`KeyError: 'amount'`, `build_report.py`, line 87). Ctrl+C while it wrote: all ended after 0.60 s, nothing left. On Ctrl+C the server also prints a misleading text about too little RAM and "Reloading the engine now"; it did not reload.

## 3. Memory at readiness

| Card | `draft`, used / free MiB (`nano`) | `v47`, engine's `READY` line, GiB used | `hip-colw2` |
| --- | --- | --- | --- |
| 4070 (14 layers) | 13,509 / 2,435 | 13.19 of 15.57 | - |
| First R9700 (14) | 15,690 / 16,933 | 23.94 of 31.86 | 11/11 MoE layers, +8.78 GiB |
| Second R9700 (12, host) | 13,045 / 19,578 | 17.94 of 31.86, before the drafter (1.09) | 8/8 MoE layers, +6.42 GiB |

The columns come from different meters. `v47` was started through `ncx_session.py` without the picture options, not through `nano`. No log says `streamed DSA KV ON`.

## 4. Correctness

| Pair | Result |
| --- | --- |
| `ident2`, IQ2_XS, one R9700 / two (20+20) | 0 of 191 rows differ / 0 of 191 |
| `spec2`, same | 4 of 4 identical to plain writing / 4 of 4 |
| Added: `ncx_session.py`, 6 turns, IQ2_XS, one R9700 against two (22+18), drafting on | identical, with windows of up to 32 rows on both sides |
| **`triple-256k`, IQ3_XXS, 14 turns, drafting on against off** | **NOT identical, from turn 2, token 3** |
| Wide windows 8, `NCX_W2_COLSKIP=0`, `--overlap-mtp`, `--drafter 4070`, picture, two chats, Ctrl+C with `v47` | not run |

`ident2` and `spec2` compare a run with itself, so the added session is the direct check of one process against the split. It covers the R9700s only.

### What the difference looks like

- Turns 0 and 1 are identical (200 tokens each). Turn 2 has the same 23,400-token prompt and the same 21,899 tokens kept on both sides:
  - on: `240862 174608 5348 | 2319 1299 1461 2319 ...`
  - off: `240862 174608 5348 | 1833 153293 86769 2273 ...`
- Later prompts contain this answer, so the later turns say nothing.
- **Turn 2 is also the first turn with a wide window** (one, 16 rows); turns 0 and 1 had none. That makes the wide windows the first suspect, but one coincidence is no proof, and the log does not say at which token that window stood.

### What is not known

- **Whether `draft` passes this pair.** I found no earlier report with it: the older sessions had the same drafting setting on both sides. So this may be older than 0.2.47.
- **Which card.** The R9700s alone passed, but with IQ2_XS and with drafting on both sides. The 4070, IQ3_XXS and three stages are all new in the failing pair.
- **The 4070's R4 cache** was on (67 of 4,608 experts). It is known to change answers against a run without it (m0022); here both sides had the same 67. Not excluded.
- Read in the code only: the FP64 sum for more than 8 rows (`ncx_kernels.cu:1143`) does not look like the cause, because wide windows call the experts in slices of at most 8 rows.

### Suggested next runs (about 1 minute each, same session, no build)

1. `v47`, drafting on, `NCX_SPEC_WIDE_T=8`, against the stored drafting-off run (`trip-off.json`). Identical: the wide windows are the cause.
2. If not: `draft`, drafting on against off. Different there too: not a fault of 0.2.47.
3. Then `v47` with `NCX_R4_EXPERTS=0`, and with `NCX_W2_COLSKIP=0`, on and off each.

If run 1 is identical, `NCX_SPEC_WIDE_T=8` in `nano`'s config would be a stopgap, after the rest of task 3 has passed with it.

## 5. Tasks 4 and 5

Not run. There are no speed numbers for `v47` in this report, and none on what the spare memory and the wide windows bring.

## 6. Abnormal-state check

`normal` after all nine GPU jobs. The kernel log had no line in any of them, so no `hogged CPU` message either. No process left, no signal beyond one SIGINT, swap unchanged at 696 MiB, lowest available RAM 48.8 GiB. Highest hotspot 100 C (second R9700, IQ2_XS alone on it).
