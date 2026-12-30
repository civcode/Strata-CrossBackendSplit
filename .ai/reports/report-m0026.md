# Report m0026

**No window size is to blame: with `v47` on `triple-256k`, windows of 2, 3, 4, 5, 7, 16, 24 and 32 rows differ from single steps, always beginning on the 4070 and always at the same two tokens; with the 4070's R4 cache off (`NCX_R4_EXPERTS=0`) nothing differs. `draft` passes the 14-turn session, drafting on against off, but it has the same cache and wrote other text, so that does not clear it.** One R9700 alone (IQ2_XS) has a second, separate difference, at one token, cause unknown.

**Status: stopped as task 4 orders.** 2b differs, and 3a is not identical. The open parts of m0025 (rest of its task 3, speed, replay, J/tok) were not started. GPU time: 7.4 of 70 minutes in ten runs, all with `HSA_ENABLE_SDMA=0`. No calculation code was changed. Outputs: `out/handoff-m0026/`.

## 1. Without a card (task 1): passed

- `v47` built again, HIP and CUDA: both `0.1.99-af040a159085`, protocol 12. No other build.
- `check_off_is_upstream.py`: off is the base. `test_nano`, `test_ncx_tools`, `test_after_run`: 47 passed (three of `test_nano` failed first, because the Human User's server was running; passed once it was off).
- Stand-in suite: 384 ok, all passed, with both corrected checks and `ident_wide`.

## 2. `ident` (task 2)

| Run | Rows that differ | Begins on |
| --- | --- | --- |
| 2a: all sizes | 70 of 355 | 4070, 6 windows |
| 2b: sizes 1 to 8 | 14 of 281 | 4070, 4 windows |
| 2c: 2a, `NCX_IDENT_GRAPHS=0` | 70 of 355, the same windows | 4070, 6 windows |
| **2c: 2a, `NCX_R4_EXPERTS=0`** | **0 of 270** | - |
| **2c: 2b, `NCX_R4_EXPERTS=0`** | **0 of 269** | - |
| 2d: one R9700, IQ2_XS | 24 of 302 | R9700, 1 window |
| 2d again (added, to see whether it repeats) | 24 of 302, the same window | R9700, 1 window |

`NCX_W2_COLSKIP=0` was not run: no difference on `triple-256k` begins on an R9700, and the IQ2_XS log has no `hip-colw2` line.

### It depends on the token, not on the window

I followed the walk of `ident_wide` again from its rules (start, size and planted token of each window); it gives the reported positions and row counts.

- **4070:** all 10 windows of 2a and 2b that check token 208 or 251 differ. All 104 others are clean. The first wrong row is always that token, as row 0, 1, 2 or 8 of its window.
- **"0 differ" for sizes 6, 8, 9, 12 and 20 therefore proves nothing:** no window of these sizes checked one of the two tokens. The same holds for size 1.
- **R9700:** the only difference is at token 162, row 0 of a 24-row window after a 3-row one. Only that window checked token 162, so size 24 is not shown to be the cause either. There is no R4 cache in that run.

### What is known about the cause, and what is not

- **The difference on the 4070 goes away with the R4 cache off,** in both size lists. The cache holds 67 of the 4,608 experts there in a repacked form. One limit: switching it off can also change the text, so these runs may not have met the same two tokens.
- **How it does it is not known.** As I read the code, one row and up to 8 rows go through the same expert kernels (`ncx_iq_experts.cuh:1233`), and wider windows in slices of 8 (`ncx_main.cu:7717`). No log has an eviction of the cache.
- **Not excluded: the first pass differs from the second, whatever the window.** The reference is always the first pass of a process, and no 1-row window checked a bad token. So "windows against single steps" is not proven either. The differences repeat exactly in separate processes.
- Which side is right is not known.

## 3. The 14-turn session (task 3)

| Pair | Result | First token that differs |
| --- | --- | --- |
| 3a: `v47` on, `NCX_SPEC_WIDE_T=8`, against the stored `v47` off | **not identical** | turn 2, token 3 (both from 0), as in m0025 |
| `v47` on with 8, against the stored `v47` on (stored data) | identical, 14 turns | - |
| 3b: `draft` on against off | identical, 14 turns | - |
| `draft` against `v47`, both off (stored data) | not identical, as expected | turn 0, token 16 |

- **Wide windows are ruled out as the cause in this session,** and `NCX_SPEC_WIDE_T=8` is no remedy.
- **3b is weak evidence for `draft`.** It has a cache of 84 experts, and its text leaves that of `v47` in turn 0, so it never met the same tokens. `ident_wide` does not exist in `draft`. A rare difference would not have to show in 14 turns.
- The session was not run with `NCX_R4_EXPERTS=0`. That this also makes drafting on and off identical is likely, not shown.

## 4. Suggested next runs (each about 1 minute, no build)

1. `v47`, 14 turns, `NCX_R4_EXPERTS=0`, drafting on against off.
2. `ident` with `NCX_IDENT_SIZES=1` on `triple-256k`: tokens 208 and 251 in single steps twice. If they differ, windows have nothing to do with it.
3. `ident` on one R9700 with IQ2_XS and `NCX_IDENT_SIZES=1`, then `2`: the same question for token 162. **This one matters before `v47` becomes the daily build,** because switching the cache off does not touch it.
4. `ident` on `triple-256k` with `NCX_R4_EXPERTS=0` over more tokens (`--gen 1500`): 300 tokens showed only two bad ones, so a clean run of 300 is a small sample.

If 1 to 4 are clean, `NCX_R4_EXPERTS=0` for the 4070 would be a stopgap for `v47`. Its cost in speed was not measured.

## 5. Abnormal-state check

`normal` after all ten GPU jobs; the kernel log had no line in any of them, so no `hogged CPU` message. No limit was reached, no process is left, and none needed a signal. Highest hotspot 105 C (second R9700, IQ2_XS alone on it; 95 C or less with three cards), 4070 at most 73 C. Lowest available RAM 47.7 GiB; swap rose from 747 to 838 MiB during the first run and stayed there.

## Appendix: all `IDENT_WIDE` lines

**2a: `NCX_IDENT_GRAPHS=1`, all sizes**

```text
IDENT_WIDE window 22 of 16 rows at token 207 (after a window of 8 rows, 8 kept): 7 of 8 rows differ, first on stage 0 (layers 0:14) in row 1
IDENT_WIDE window 23 of 2 rows at token 208 (after single steps): 2 of 2 rows differ, first on stage 0 (layers 0:14) in row 0
IDENT_WIDE window 28 of 16 rows at token 243 (after a window of 4 rows, 4 kept): 6 of 14 rows differ, first on stage 0 (layers 0:14) in row 8
IDENT_WIDE window 30 of 32 rows at token 249 (after a window of 5 rows, 5 kept): 30 of 32 rows differ, first on stage 0 (layers 0:14) in row 2
IDENT_WIDE window 31 of 3 rows at token 250 (after single steps): 1 of 2 rows differ, first on stage 0 (layers 0:14) in row 1
IDENT_WIDE window 32 of 24 rows at token 251 (after single steps): 24 of 24 rows differ, first on stage 0 (layers 0:14) in row 0
IDENT_WIDE  1 rows:   3 windows,    3 rows checked,    0 differ
IDENT_WIDE  2 rows:   2 windows,    4 rows checked,    2 differ
IDENT_WIDE  3 rows:   3 windows,    8 rows checked,    1 differ
IDENT_WIDE  4 rows:   2 windows,    6 rows checked,    0 differ
IDENT_WIDE  5 rows:   3 windows,   12 rows checked,    0 differ
IDENT_WIDE  6 rows:   2 windows,    7 rows checked,    0 differ
IDENT_WIDE  8 rows:   3 windows,   17 rows checked,    0 differ
IDENT_WIDE  9 rows:   2 windows,   12 rows checked,    0 differ
IDENT_WIDE 12 rows:   3 windows,   26 rows checked,    0 differ
IDENT_WIDE 16 rows:   6 windows,   86 rows checked,   13 differ
IDENT_WIDE 20 rows:   2 windows,   40 rows checked,    0 differ
IDENT_WIDE 24 rows:   3 windows,   53 rows checked,   24 differ
IDENT_WIDE 32 rows:   3 windows,   81 rows checked,   30 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:14): 6 windows
IDENT_WIDE differences that begin on stage 1 (layers 14:28): 0 windows
IDENT_WIDE differences that begin on stage 2 (layers 28:40): 0 windows
IDENT_WIDE 37 windows, 355 rows checked against single steps, 70 rows differ (bit for bit)
```

**2b: `NCX_IDENT_GRAPHS=1 NCX_IDENT_SIZES=2,5,3,8,1,4,6,7`**

```text
IDENT_WIDE window 57 of 5 rows at token 207 (after a window of 2 rows, 2 kept): 4 of 5 rows differ, first on stage 0 (layers 0:14) in row 1
IDENT_WIDE window 58 of 3 rows at token 208 (after single steps): 1 of 1 rows differ, first on stage 0 (layers 0:14) in row 0
IDENT_WIDE window 69 of 4 rows at token 249 (after a window of 1 rows, 1 kept): 2 of 4 rows differ, first on stage 0 (layers 0:14) in row 2
IDENT_WIDE window 71 of 7 rows at token 251 (after a window of 6 rows, 1 kept): 7 of 7 rows differ, first on stage 0 (layers 0:14) in row 0
IDENT_WIDE  1 rows:  10 windows,   10 rows checked,    0 differ
IDENT_WIDE  2 rows:  10 windows,   20 rows checked,    0 differ
IDENT_WIDE  3 rows:  10 windows,   24 rows checked,    1 differ
IDENT_WIDE  4 rows:   9 windows,   30 rows checked,    2 differ
IDENT_WIDE  5 rows:  10 windows,   38 rows checked,    4 differ
IDENT_WIDE  6 rows:   9 windows,   42 rows checked,    0 differ
IDENT_WIDE  7 rows:   9 windows,   48 rows checked,    7 differ
IDENT_WIDE  8 rows:  10 windows,   69 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:14): 4 windows
IDENT_WIDE differences that begin on stage 1 (layers 14:28): 0 windows
IDENT_WIDE differences that begin on stage 2 (layers 28:40): 0 windows
IDENT_WIDE 77 windows, 281 rows checked against single steps, 14 rows differ (bit for bit)
```

**2c: 2a with `NCX_IDENT_GRAPHS=0`**

```text
IDENT_WIDE window 22 of 16 rows at token 207 (after a window of 8 rows, 8 kept): 7 of 8 rows differ, first on stage 0 (layers 0:14) in row 1
IDENT_WIDE window 23 of 2 rows at token 208 (after single steps): 2 of 2 rows differ, first on stage 0 (layers 0:14) in row 0
IDENT_WIDE window 28 of 16 rows at token 243 (after a window of 4 rows, 4 kept): 6 of 14 rows differ, first on stage 0 (layers 0:14) in row 8
IDENT_WIDE window 30 of 32 rows at token 249 (after a window of 5 rows, 5 kept): 30 of 32 rows differ, first on stage 0 (layers 0:14) in row 2
IDENT_WIDE window 31 of 3 rows at token 250 (after single steps): 1 of 2 rows differ, first on stage 0 (layers 0:14) in row 1
IDENT_WIDE window 32 of 24 rows at token 251 (after single steps): 24 of 24 rows differ, first on stage 0 (layers 0:14) in row 0
IDENT_WIDE  1 rows:   3 windows,    3 rows checked,    0 differ
IDENT_WIDE  2 rows:   2 windows,    4 rows checked,    2 differ
IDENT_WIDE  3 rows:   3 windows,    8 rows checked,    1 differ
IDENT_WIDE  4 rows:   2 windows,    6 rows checked,    0 differ
IDENT_WIDE  5 rows:   3 windows,   12 rows checked,    0 differ
IDENT_WIDE  6 rows:   2 windows,    7 rows checked,    0 differ
IDENT_WIDE  8 rows:   3 windows,   17 rows checked,    0 differ
IDENT_WIDE  9 rows:   2 windows,   12 rows checked,    0 differ
IDENT_WIDE 12 rows:   3 windows,   26 rows checked,    0 differ
IDENT_WIDE 16 rows:   6 windows,   86 rows checked,   13 differ
IDENT_WIDE 20 rows:   2 windows,   40 rows checked,    0 differ
IDENT_WIDE 24 rows:   3 windows,   53 rows checked,   24 differ
IDENT_WIDE 32 rows:   3 windows,   81 rows checked,   30 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:14): 6 windows
IDENT_WIDE differences that begin on stage 1 (layers 14:28): 0 windows
IDENT_WIDE differences that begin on stage 2 (layers 28:40): 0 windows
IDENT_WIDE 37 windows, 355 rows checked against single steps, 70 rows differ (bit for bit)
```

**2c: 2a with `NCX_R4_EXPERTS=0`**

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

**2c: 2b with `NCX_R4_EXPERTS=0`**

```text
IDENT_WIDE  1 rows:   9 windows,    9 rows checked,    0 differ
IDENT_WIDE  2 rows:  10 windows,   20 rows checked,    0 differ
IDENT_WIDE  3 rows:   9 windows,   21 rows checked,    0 differ
IDENT_WIDE  4 rows:   9 windows,   30 rows checked,    0 differ
IDENT_WIDE  5 rows:  10 windows,   38 rows checked,    0 differ
IDENT_WIDE  6 rows:   9 windows,   42 rows checked,    0 differ
IDENT_WIDE  7 rows:   9 windows,   48 rows checked,    0 differ
IDENT_WIDE  8 rows:   9 windows,   61 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:14): 0 windows
IDENT_WIDE differences that begin on stage 1 (layers 14:28): 0 windows
IDENT_WIDE differences that begin on stage 2 (layers 28:40): 0 windows
IDENT_WIDE 74 windows, 269 rows checked against single steps, 0 rows differ (bit for bit)
```

**2d: one R9700, IQ2_XS, `NCX_IDENT_GRAPHS=1`, all sizes**

```text
IDENT_WIDE window 18 of 24 rows at token 162 (after a window of 3 rows, 3 kept): 24 of 24 rows differ, first on stage 0 (layers 0:40) in row 0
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
IDENT_WIDE 24 rows:   2 windows,   29 rows checked,   24 differ
IDENT_WIDE 32 rows:   3 windows,   81 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:40): 1 windows
IDENT_WIDE 31 windows, 302 rows checked against single steps, 24 rows differ (bit for bit)
```

**2d again, unchanged (added)**

```text
IDENT_WIDE window 18 of 24 rows at token 162 (after a window of 3 rows, 3 kept): 24 of 24 rows differ, first on stage 0 (layers 0:40) in row 0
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
IDENT_WIDE 24 rows:   2 windows,   29 rows checked,   24 differ
IDENT_WIDE 32 rows:   3 windows,   81 rows checked,    0 differ
IDENT_WIDE differences that begin on stage 0 (layers 0:40): 1 windows
IDENT_WIDE 31 windows, 302 rows checked against single steps, 24 rows differ (bit for bit)
```
