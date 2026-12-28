# Report m0005

**Status: Complete.** Tier 2, 2026-12-28. **A CUDA and a HIP process run Nano together: correct by the checks below, identical between two
sessions, and nothing abnormal.** This holds for the 4070 with one R9700 (`pair`) and with both (`triple`). Of the four layouts,
`two` (two R9700s) and `triple` run the R9700s much cooler than `one`; `pair` does not. No engine file or tool was changed, so the
stand-in tests were not repeated. About 29 of the 90 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. Configs, scripts, logs
and samples are in `out/handoff-m0005/`.

Task 1: split off is upstream, `test_ncx_tools` (7) and `test_system_probe` (13) pass, both split builds say `0.1.96-c156e49c413d`.

Cuts: `pair` 13+27 (planner's default), `triple` 15+15+10, `two` 21+19 (m0003). The 4070 is always the first stage.

## 1. Correctness

**Golden files** (IQ2_XS, against one R9700 of m0002, 7,689 positions, `pair` with `--front-layers 14`):

| | Same first choice | \|dlogp\| median | 99% | max |
| --- | --- | --- | --- | --- |
| 4070 alone | 94.23% | 0.063 | 0.417 | 2.51 |
| `pair` | 94.26% | 0.060 | 0.412 | 2.54 |

As expected: the pair is no further from the R9700 than the 4070 alone is.

| Check | `pair` | `triple` |
| --- | --- | --- |
| `ident2` (IQ2_XS, DMTP5) | 49 windows, 191 rows, 0 differ | 49 windows, 191 rows, 0 differ |
| Two 14-turn sessions | both complete, identical, no `is lost` | both complete, identical, no `is lost` |
| Tokens kept | all turns but 0 and 11 | all turns but 0 and 11 (checked in run a) |
| 125,000-token prompt | complete at cuts 10 and 15 (39.5 and 38.0 s reading) | complete at 15+15 (43.6 s) |

`triple` has no golden-file run (not asked).

**Lost worker** (`triple`, SIGTERM to the middle stage during an answer): the request failed with `mixed split: stage 1: front link:
send: Broken pipe`, all three engine processes ended, a new start answered a request.

## 2. Memory

GiB. `PLAN` and `READY` ("GPU used") are from the engine log; VRAM left is the card total less the highest sample of the load run.

| Layout | Stage, card, layers | PLAN | READY | VRAM left | Lowest available RAM |
| --- | --- | --- | --- | --- | --- |
| `one` | R9700, 40 (experts in pool, pinned RAM) | 31.14 | 30.41 | 0.04 | 22.6 |
| `two` | R9700, 21 | 19.09 | 17.46 | 12.3 | 50.7 |
| | R9700 host, 19 | 19.85 | 19.28 | 13.0 | |
| `pair` | 4070, 13 | 11.45 | 13.19 | 2.8 | 50.4 |
| | R9700 host, 27 | 27.70 | 26.17 | 4.3 | |
| `triple` | 4070, 15 | 13.97 | 13.73 | 2.2 | 49.5 |
| | R9700, 15 | 16.27 | 15.67 | 15.9 | |
| | R9700 host, 10 | 10.76 | 9.01 | 21.5 | |

The 4070 at 13 layers uses 1.7 GiB more than planned: its R4 cache (evictable, 2.0 GiB). Swap did not grow after `READY` in any run.
About 62 GiB of RAM in the machine; `one` uses about 28 GiB more than the splits (RAM used, load run: 38.1 against 9.8 to 10.9).

## 3. Speed

Server, temperature 0, drafting on, 131,072 context, one run each. Prompts: 47, 21,240 and about 21,900 tokens (18 new in the
follow-up).

| Layout | Request | Answer tokens | Write tok/s | Read tok/s | Drafts accepted |
| --- | --- | --- | --- | --- | --- |
| `one` | code | 2917 | 149.7 | - | 1283/2153 |
| | document | 579 | 131.1 | 2753 | 254/524 |
| | follow-up | 422 | 140.6 | - | 208/379 |
| `two` | code | 2917 | 161.6 | - | 1263/2017 |
| | document | 579 | 126.5 | 3324 | 257/486 |
| | follow-up | 422 | 134.5 | - | 202/351 |
| `pair` | code | 3373 | 191.1 | - | 1273/2179 |
| | document | 664 | 145.3 | 3071 | 281/562 |
| | follow-up | 507 | 148.2 | - | 237/446 |
| `triple` | code | 3405 | 166.8 | - | 1543/2529 |
| | document | 874 | 135.6 | 2823 | 382/732 |
| | follow-up | 570 | 144.2 | - | 251/460 |

The mixed layouts write other answers (CUDA rounds differently), so their tok/s are not a like-for-like comparison. No answer was
judged for quality.

## 4. Load

40 turns, prompt 20,000 to about 64,000 tokens, 600 tokens per answer, drafting on, one run each. **Averages without the first
minute** (about 1.5 to 2 minutes remain). **No sound level: the meter was not connected.** A = the R9700 that `one` and `pair` use,
B = the other one.

| Layout | Card | W | Busy % | Junction C avg / peak | Fan % | Fan RPM |
| --- | --- | --- | --- | --- | --- | --- |
| idle | A | 12 | 1 | 49 / 52 | 25 | 1187 |
| | B | 13 | 1 | 42 / 44 | 25 | 1109 |
| | 4070 | 6 | 0 | - | 0 | - |
| `one` | A | 291 | 97 | 92 / 96 | 60 | 3016 |
| | B (not used) | 13 | 1 | 36 / 38 | 25 | 1106 |
| | 4070 (not used) | 7 | 0 | - | 0 | - |
| `two` | A | 149 | 52 | 72 / 92 | 39 | 1897 |
| | B | 138 | 55 | 66 / 94 | 43 | 1973 |
| | 4070 (not used) | 7 | 0 | - | 0 | - |
| `pair` | A | 246 | 76 | 88 / 96 | 53 | 2652 |
| | B (not used) | 13 | 1 | 41 / 43 | 25 | 1109 |
| | 4070 | 105 | 29 | - | 30 | - |
| `triple` | A | 116 | 40 | 70 / 87 | 29 | 1434 |
| | B | 94 | 36 | 57 / 73 | 30 | 1364 |
| | 4070 | 113 | 31 | - | 30 | - |

The 4070 reports no junction temperature and no fan RPM; its fan was at 30% when used.

| Layout | Cards W | CPU package W | Total W | Written tokens | Session tok/s | Writing tok/s | GPU + CPU kJ, whole run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `one` | 311 | 23 | 334 | 24,000 | 161 | 258 | 54 |
| `two` | 294 | 41 | 335 | 24,000 | 155 | 227 | 55 |
| `pair` | 364 | 41 | 405 | 24,000 | 165 | 257 | 62 |
| `triple` | 323 | 43 | 366 | 24,000 | 151 | 237 | 61 |

- Session tok/s is 24,000 over the time of the 40 turns, reading included. Writing tok/s is over the engine's writing time only; it is
  higher than in section 3 because the prompts are generated text and draft differently.
- The load is short. Temperatures and fans may not have settled, so longer work could end higher.
- CPU package power is about 18 W higher in the splits than on one card (idle: 15 W).
- Fans were back at idle speed before each load; temperatures were not fully equal (junction of A: 47 to 57 C at the start).

## 5. Where the time goes

Per drafting window in the load runs (4.7 to 5.6 rows), stages one after the other:

| Layout | First stage | Middle stage | Host (with head and drafting) |
| --- | --- | --- | --- |
| `two` | R9700: 10.6 ms | | R9700: 12.2 ms |
| `pair` | 4070: 3.8 ms | | R9700: 14.5 ms |
| `triple` | 4070: 4.5 ms | R9700: 7.5 ms | R9700: 7.4 ms |

A prompt chunk of about 1,470 rows: `two` 278 / 181 ms, `pair` 188 / 297 ms, `triple` 228 / 205 / 103 ms.

**The cut for equal time.** From the `pair` speed run (code, 4.0 rows): 4070 3.35 ms for 13 layers = 0.26 ms per layer; R9700
(12.3 ms less about 2 ms for head and drafter) / 27 = about 0.38, taken as 0.40. Equal times would give the 4070 about 20 layers, but
about 15 fit (the planner refuses 16). With 15 fixed, the other 25 split equally at 0.4 K2 = 0.4 K3 + 2, so K2 = 15 and K3 = 10:
expected 3.9 / 6.0 / 6.0 ms, measured 3.6 / 6.1 / 6.5 ms (same request). The 4070 stays the fastest stage.

**The planner's default is not this cut.** For three cards it picks 3+18+19 (most memory left), which gives the 4070 no expert layer
at all. It balances memory, not time. `triple` above was set with `--layers 15,15`.

## 6. Abnormal-state check and corrections

`normal` after every GPU run; no kernel line from amdgpu, kfd, nvidia, PCIe or NVMe; no process left. The only signals sent were
SIGINT to the server and the lost-worker SIGTERM. No code corrections. One error of my own: a helper script gave the first `pair`
speed run a wrong engine log path, so its log check failed and the run was repeated (about 5 GPU minutes, counted above).

## 7. Recommendation

For the goal, `two`: cards at 66 to 72 C instead of 92, fans near 1,900 to 2,000 RPM instead of 3,000, 4% slower session, same total W.
`triple` is cooler on the R9700s (57 to 70 C, about 1,400 RPM) but adds the 4070's fan and about 30 W; only the meter or your ear can decide.
Do not use `pair`: one R9700 stays hot and it draws the most (405 W).
The planner should offer `two` by itself; `triple` only once it balances time within memory instead of memory alone.
