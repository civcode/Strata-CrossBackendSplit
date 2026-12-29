# Report m0013

**Status: Complete.** Tier 2, 2026-12-29. **Tasks 1 to 6 done. Recommendation: keep `triple-256k`.** The even cut reads 4% faster and
writes at the same speed, but the weaker-cooled R9700 gets much hotter and its fan faster, with no sound gain beyond the scatter.
About 21 of the 25 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. No build and no code change. Scripts, logs, answers and
samples are in `out/handoff-m0013/`.

A is `triple-256k` (14+15+11), B is `triple-256k-even` (14+12+14). "First R9700" is stage 1, "second R9700" is the host (`07:00.0`).

**How it was run:** read-ahead on, drafting on, temperature 0. Reading load in the order A, B, B, A, one server start each. The other
prompts and the coding requests ran in the first A and B start, after the reading load (cards warm). Work load: `ncx_session.py`, 40
turns, 600 tokens per answer, as in m0005, with the layout's config without the picture arguments. Before each load: hotspots below 50 C
and a quiet meter.

## 1. Same answers

**Identical** between A and B: 4,533, 21,249 and 102,850 tokens, the coding request (2,321 tokens written), and all 40 turns of the four
work loads. `--dry-run` and the real starts of B were right (14 and 12 layers, the rest on the host).

## 2. Speed and memory

Medians. The 102,850-token prompt has ten runs per layout (two starts), the others three or five from one start.

| | A | B |
| --- | --- | --- |
| Read 4,533 tokens: tok/s, first token | 4119, 1.14 s | 4084, 1.15 s |
| Read 21,249 tokens | 6240, 3.46 s | 6321, 3.41 s |
| Read 102,850 tokens | 6479, 15.99 s | 6715, 15.43 s |
| Coding request, five values tok/s | 169.4, 168.0, 171.2, 170.5, 171.0 (**170.5**) | 169.6, 170.5, 170.8, 170.8, 170.7 (**170.7**) |
| Work load, writing tok/s, two runs | 236.1, 236.8 | 237.0, 238.7 |
| Time per chunk (2,017 rows): 4070 / first R9700 / host | 287 / 299 / about 118 ms | 287 / 241 / about 147 ms |
| Chunk period (host's line) | 310 ms | 300 ms |
| Coding, ms per window: 4070 / first R9700 / host with drafting | 3.43 / 6.21 / 7.06 | 3.44 / 5.10 / 8.22 |
| Free after `READY`: 4070 / first / second R9700, GiB | 2.8 / 15.3 / 20.3 | 2.8 / 18.2 / 17.5 |

- Writing is the same: the windows add up to 16.7 ms in both.
- Reading gains 4% at 102,850 tokens, not the expected 7%: the period is 13 ms above the 4070's 287 ms.
- The 168 tok/s of m0011: within one start the coding request spread from 168.0 to 171.2 here. 176 tok/s was not reached in ten runs,
  so that gap is not shown to be scatter; it is not a difference between these two layouts.

## 3. Heat and sound

Values are run 1 / run 2 of each layout.

**Reading** (102,850 tokens five times in a row):

| | A | B |
| --- | --- | --- |
| Time, s | 93.3 / 93.7 | 90.8 / 90.8 |
| First R9700: hotspot max, avg C | 92 / 93, 82 / 86 | 95 / 93, 82 / 80 |
| First R9700: W avg, max | 261 / 262, 381 / 395 | 230 / 227, 357 / 333 |
| First R9700: fan RPM avg, max | 2201 / 2479, 2797 / 2985 | 2096 / 2013, 2560 / 2498 |
| Second R9700: hotspot max, avg C | 86 / 88, 68 / 71 | **98 / 101, 84 / 82** |
| Second R9700: W avg, max | 175 / 172, 316 / 316 | 236 / 236, 386 / 365 |
| Second R9700: fan RPM avg, max | 1707 / 1730, 2112 / 2117 | **2436 / 2311, 3141 / 3110** |
| 4070: hotspot (GPU temp) max, avg C | 76 / 75, 69 / 69 | 75 / 75, 69 / 69 |
| 4070: W avg, max; fan % avg, max | 214 / 213, 263 / 261; 37 / 36, 52 / 45 | 218 / 218, 262 / 260; 35 / 37, 42 / 46 |
| Meter dBA: median | 48.2 / 51.3 | 51.8 / 51.3 |
| Meter dBA: L90, max | 37.5 / 38.1, 68.7 / 58.5 | 37.8 / 41.8, 58.1 / 59.7 |
| Energy, three cards, kJ | 60.8 / 60.5 | 62.0 / 61.7 |

**Work** (40 turns):

| | A | B |
| --- | --- | --- |
| Time, s | 136.4 / 136.2 | 136.3 / 135.6 |
| First R9700: hotspot max, avg C | 94 / 96, 69 / 69 | 90 / 90, 65 / 66 |
| First R9700: W avg, max | 136 / 138, 324 / 351 | 118 / 118, 320 / 321 |
| First R9700: fan RPM avg, max | 1648 / 1587, 2095 / 2049 | 1474 / 1497, 1729 / 1694 |
| Second R9700: hotspot max, avg C | 87 / 86, 64 / 64 | **97 / 96**, 67 / 67 |
| Second R9700: W avg, max | 115 / 114, 301 / 315 | 133 / 133, 307 / 329 |
| Second R9700: fan RPM avg, max | 1388 / 1400, 1523 / 1562 | 1517 / 1546, 1817 / 1856 |
| 4070: hotspot max, avg C; W avg | 71 / 71, 54 / 54; 120 / 120 | 71 / 71, 54 / 53; 119 / 118 |
| 4070: W max; fan % avg, max | 260 / 263; 32 / 32, 35 / 35 | 263 / 259; 32 / 32, 35 / 35 |
| Meter dBA: median | 39.1 / 39.6 | 39.4 / 39.3 |
| Meter dBA: L90, max | 36.9 / 37.0, 48.8 / 46.3 | 38.1 / 36.9, 58.2 / 53.0 |
| Energy, three cards, kJ | 50.5 / 50.5 | 50.4 / 50.1 |

- **Sound: no difference.** Reading: A's two runs are 3.1 dB apart, more than A is from B. Work: all four medians within 0.5 dB.
- Room noise: the quarter minute before the second B reading run read 44 dBA (others 35 to 37). Single maxima may be the room.

## 4. Abnormal-state check

`normal` after all eight starts, kernel logs empty, no process left, swap 0, available RAM never below 48 GiB, temperature watchdog
silent. Highest hotspot 101 C (second R9700, B reading), limit 110 C.

## 5. Recommendation

**Keep `triple-256k` for daily work.** B shares the watts more evenly, but the second R9700 cools worse: at equal layers it reaches 96 to
101 C where A stays at 86 to 88 C, and its fan runs up to 1,000 RPM faster while reading. The meter shows no gain for it, and the 4%
faster reading is small. B's one advantage is a calmer first R9700 during work (90 instead of 94 to 96 C). The layout can be removed from
`nano` if nothing else needs it.
