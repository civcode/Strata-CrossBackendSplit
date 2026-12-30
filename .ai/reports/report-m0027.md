# Report m0027

**Yes, it was the key search: with `NCX_IDX_WIN=0`, and with the correction, drafting no longer changes an answer. `v47` may not become the daily build yet: `NCX_W2_COLSKIP=0` against the default gives other answers, and m0025 orders a stop at any difference in its task 3.** The second difference is not one between drafting on and off. As I read the code, it is a matter of rounding (section 4).

**Status: stopped on an answer difference in task 4, not a safety stop.** Tasks 1 to 3 are complete and clean. Not run: `--overlap-mtp`, `--drafter 4070`, picture, two chats, Ctrl+C, the speed runs, the replay and J/tok. GPU time: 10.5 of 70 minutes in twelve runs, all with `HSA_ENABLE_SDMA=0`. No calculation code was changed by me. Outputs: `out/handoff-m0027/`.

## 1. The proof (task 1), with the `v47` of m0026

| Run with `NCX_IDX_WIN=0` | Result | Without the switch (m0025, m0026) |
| --- | --- | --- |
| a) `ident`, `triple-256k`, R4 cache on (67 experts) | 0 of 270 rows differ | 70 of 355 |
| b) `ident`, one R9700, IQ2_XS | 0 of 270 | 24 of 302 |
| c) 14 turns, drafting on against off | identical | different from turn 2, token 3 |

The drafting-off run of c) is identical to the stored one of m0025, so single steps wrote the same text as before, and the runs met the same tokens. **The R4 cache was on and is cleared.** For b) this handoff used the first R9700, m0026 the second.

## 2. The corrected build (task 2)

- HIP and CUDA: both `0.1.99-9116ac30b002`, protocol 12. No other build.
- `check_off_is_upstream.py`: off is the base. `test_nano`, `test_ncx_tools`, `test_after_run`: 47 passed. Stand-in suite: 384 ok, all passed.

## 3. All pairs

| Task | Pair | Result | First token that differs |
| --- | --- | --- | --- |
| 1c | 14 turns, `NCX_IDX_WIN=0`, drafting on / off | identical | - |
| 3a | `ident`, 1,500 tokens, `triple-256k` | 0 of 1,487 rows differ | - |
| 3a | the same, first R9700, IQ2_XS | 0 of 1,487 | - |
| 3b | 14 turns, drafting on / off | identical | - |
| 3c | coding request, on / off | identical, 3,408 tokens | - |
| 3c | German text, on / off | identical, 3,881 tokens | - |
| 3c | added: print a file of 2,000 tokens again with one name changed, on / off | identical, 2,186 tokens | - |
| 4 | `NCX_SPEC_WIDE_T=8` / default, coding and file | identical, both | - |
| **4** | **`NCX_W2_COLSKIP=0` / default, coding** | **not identical** | **131 of the thinking: `.` against `,` with the default** |
| **4** | **`NCX_W2_COLSKIP=0` / default, file** | **not identical** | **17 of the thinking: ` print` against ` carefully`** |

Tokens are counted from 0, from the thinking text encoded again. The file request makes the most of wide windows: 73 in one answer.

## 4. The difference with `NCX_W2_COLSKIP`

**Read in the code, not measured:** the two settings use different kernels for the experts' second matrix, and these add the same products in another order.

- **Default** (`k_expert_colw2_hip`, `ncx_hip_colw2.cuh:454`): each of 8 groups of threads adds up two of the 16 blocks of a row, 32 whole-number products at a time; then the 8 sums are added.
- **`NCX_W2_COLSKIP=0`** (`k_expert_iq_w2_hip`, `ncx_hip_iq.cuh:1373`): each of 32 threads adds up its 8 products of all 16 blocks; then the 32 sums are added.

The weights are the same, so upstream's "lossless" holds for them, but not for the last bits of the result. Reading the code, I expect no bit-identical answers from this pair on any request.

- **Drafting is not affected, as far as tested:** on this path one row and windows (in slices of 8) use the same kernel, and with the default setting all comparisons of drafting on and off passed.
- **The setting belongs to the same class as the layers, the cards and `NCX_R4_EXPERTS`:** compare answers only with the same setting. The number of layers with the copy depends on free memory at the start, so it has to be the same, too (`hip-colw2: 11/11` and `8/8` here).
- Drafting on against off with `NCX_W2_COLSKIP=0` was not run, and which answer is better cannot be said.

**Decision for Chat AI:** accept this pair as "not comparable" and take it out of the identity checks. If so, the rest of m0025 can go on with the present build, with 59 minutes of the budget left.

## 5. Memory and first speeds

Memory per card when ready, `./nano triple-256k`, used / free MiB. `draft` is from m0025.

| Card | `draft` | `v47` | `v47`, `NCX_W2_COLSKIP=0` |
| --- | --- | --- | --- |
| 4070 | 13,509 / 2,435 | 13,523 / 2,421 | 13,523 / 2,421 |
| First R9700 | 15,690 / 16,933 | 24,664 / 7,959 (`hip-colw2` 11/11, +8.78 GiB) | 15,664 / 16,959 |
| Second R9700 | 13,045 / 19,578 | 19,617 / 13,006 (`hip-colw2` 8/8, +6.42 GiB) | 13,041 / 19,582 |

**By-products of the identity checks, one run each, short prompts, temperature 0. They do not replace m0025's task 4.** tok/s writing:

| Request | Drafting off | Default | `NCX_SPEC_WIDE_T=8` | `NCX_W2_COLSKIP=0` (other text) |
| --- | ---: | ---: | ---: | ---: |
| Coding | 84.5 | 173.3 | 166.3 | 168.1 |
| German text | 88.5 | 164.8 | not run | not run |
| File with one name changed | 94.4 | 333.3 | 295.2 | 320.7 |

Wide windows gave 4% (coding) and 13% (file) for identical text. In the long part of the coding answer a window took 16.5 ms with the spare-memory copy and 16.6 without it (total time by cycles), so **no clear gain for its 15.2 GiB in this one run.** There is no `draft` run of these requests here.

## 6. Abnormal-state check

`normal` after all twelve GPU jobs. **One allowed kernel message** during the drafting-off run of 1c, at 19:13:35: `workqueue: delayed_fput hogged CPU for >10000us 19 times`. Nothing from amdgpu or NVRM. No process is left; each server got one SIGINT and needed no other signal. Highest hotspot 92 C (first R9700, alone) and 88 C (second), 4070 at most 72 C. Lowest available RAM 47.8 GiB; swap constant at 838 MiB.

## Appendix: all `IDENT_WIDE` lines

**1a: `triple-256k`, `NCX_IDX_WIN=0`**

```text
IDENT_WIDE  1 rows:   2 windows,    2 rows checked,    0 differ
IDENT_WIDE  2 rows:   2 windows,    4 rows checked,    0 differ
IDENT_WIDE  3 rows:   2 windows,    6 rows checked,    0 differ
IDENT_WIDE  4 rows:   2 windows,    6 rows checked,    0 differ
IDENT_WIDE  5 rows:   3 windows,   12 rows checked,    0 differ
IDENT_WIDE  6 rows:   2 windows,    7 rows checked,    0 differ
IDENT_WIDE  8 rows:   2 windows,    9 rows checked,    0 differ
IDENT_WIDE  9 rows:   2 windows,   12 rows checked,    0 differ
IDENT_WIDE 12 rows:   2 windows,   24 rows checked,    0 differ
IDENT_WIDE 16 rows:   5 windows,   70 rows checked,    0 differ
IDENT_WIDE 20 rows:   2 windows,   40 rows checked,    0 differ
IDENT_WIDE 24 rows:   2 windows,   29 rows checked,    0 differ
IDENT_WIDE 32 rows:   2 windows,   49 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:14): 0 windows
IDENT_WIDE differences that begin on stage 1 (layers 14:28): 0 windows
IDENT_WIDE differences that begin on stage 2 (layers 28:40): 0 windows
IDENT_WIDE 30 windows, 270 rows checked against single steps, 0 rows differ (bit for bit)
```

**1b: first R9700, IQ2_XS, `NCX_IDX_WIN=0`**

```text
IDENT_WIDE  1 rows:   2 windows,    2 rows checked,    0 differ
IDENT_WIDE  2 rows:   2 windows,    4 rows checked,    0 differ
IDENT_WIDE  3 rows:   2 windows,    6 rows checked,    0 differ
IDENT_WIDE  4 rows:   2 windows,    6 rows checked,    0 differ
IDENT_WIDE  5 rows:   3 windows,   12 rows checked,    0 differ
IDENT_WIDE  6 rows:   2 windows,    7 rows checked,    0 differ
IDENT_WIDE  8 rows:   2 windows,    9 rows checked,    0 differ
IDENT_WIDE  9 rows:   2 windows,   12 rows checked,    0 differ
IDENT_WIDE 12 rows:   2 windows,   24 rows checked,    0 differ
IDENT_WIDE 16 rows:   5 windows,   70 rows checked,    0 differ
IDENT_WIDE 20 rows:   2 windows,   40 rows checked,    0 differ
IDENT_WIDE 24 rows:   2 windows,   29 rows checked,    0 differ
IDENT_WIDE 32 rows:   2 windows,   49 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:40): 0 windows
IDENT_WIDE 30 windows, 270 rows checked against single steps, 0 rows differ (bit for bit)
```

**3a: corrected build, `triple-256k`, `--gen 1500`**

```text
IDENT_WIDE  1 rows:  11 windows,   11 rows checked,    0 differ
IDENT_WIDE  2 rows:  11 windows,   22 rows checked,    0 differ
IDENT_WIDE  3 rows:  11 windows,   30 rows checked,    0 differ
IDENT_WIDE  4 rows:  11 windows,   36 rows checked,    0 differ
IDENT_WIDE  5 rows:  12 windows,   52 rows checked,    0 differ
IDENT_WIDE  6 rows:  11 windows,   53 rows checked,    0 differ
IDENT_WIDE  8 rows:  11 windows,   60 rows checked,    0 differ
IDENT_WIDE  9 rows:  11 windows,   79 rows checked,    0 differ
IDENT_WIDE 12 rows:  11 windows,  118 rows checked,    0 differ
IDENT_WIDE 16 rows:  23 windows,  307 rows checked,    0 differ
IDENT_WIDE 20 rows:  11 windows,  181 rows checked,    0 differ
IDENT_WIDE 24 rows:  11 windows,  210 rows checked,    0 differ
IDENT_WIDE 32 rows:  12 windows,  328 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:14): 0 windows
IDENT_WIDE differences that begin on stage 1 (layers 14:28): 0 windows
IDENT_WIDE differences that begin on stage 2 (layers 28:40): 0 windows
IDENT_WIDE 157 windows, 1487 rows checked against single steps, 0 rows differ (bit for bit)
```

**3a: corrected build, first R9700, IQ2_XS, `--gen 1500`**

```text
IDENT_WIDE  1 rows:  11 windows,   11 rows checked,    0 differ
IDENT_WIDE  2 rows:  11 windows,   22 rows checked,    0 differ
IDENT_WIDE  3 rows:  11 windows,   30 rows checked,    0 differ
IDENT_WIDE  4 rows:  11 windows,   36 rows checked,    0 differ
IDENT_WIDE  5 rows:  12 windows,   52 rows checked,    0 differ
IDENT_WIDE  6 rows:  11 windows,   53 rows checked,    0 differ
IDENT_WIDE  8 rows:  11 windows,   60 rows checked,    0 differ
IDENT_WIDE  9 rows:  11 windows,   79 rows checked,    0 differ
IDENT_WIDE 12 rows:  11 windows,  118 rows checked,    0 differ
IDENT_WIDE 16 rows:  23 windows,  307 rows checked,    0 differ
IDENT_WIDE 20 rows:  11 windows,  181 rows checked,    0 differ
IDENT_WIDE 24 rows:  11 windows,  210 rows checked,    0 differ
IDENT_WIDE 32 rows:  12 windows,  328 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:40): 0 windows
IDENT_WIDE 157 windows, 1487 rows checked against single steps, 0 rows differ (bit for bit)
```
