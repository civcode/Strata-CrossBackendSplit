# Report m0014

**Status: Complete.** Tier 2, 2026-12-29. **Recommendation: `14+14+12` (`--layers 14,14,12`).** It keeps the fan rule in every run and
loads the two R9700s more evenly than today's `14+15+11`. `14+13+13` breaks the rule. Writing speed does not differ between the old and
new builds. 29.4 of the 30 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. No build and no code change. Scripts, logs, answers
and samples are in `out/handoff-m0014/`.

A = `14+15+11`, C = `14+14+12`, D = `14+13+13` (layers on 4070, first R9700, second R9700). Expert layers: A 9 / 12 / 7, C 9 / 11 / 8,
D 9 / 10 / 9. Conditions as in m0013; both loads in the order D, C, A, C, D, so C and D have two runs and A one.

## 1. Reading load (102,850 tokens five times)

Run 1 / run 2. Fan and watts are average, maximum. Hotspot is the maximum.

| Placement, card | Layers | Fan RPM avg | Fan RPM max | Fan % avg | Fan % max | Hotspot C | W avg | W max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A, first R9700 | 15 | 2495 | 2989 | 50.6 | 60.0 | 94 | 262 | 382 |
| A, second R9700 | 11 | 1808 | 2122 | 39.0 | 44.7 | 88 | 173 | 331 |
| C, first R9700 | 14 | 2395 / 2420 | 2897 / 2939 | 48.7 / 49.1 | 57.6 / 58.8 | 93 / 94 | 255 / 254 | 352 / 370 |
| C, second R9700 | 12 | 1862 / 1961 | 2171 / 2350 | 40.2 / 42.0 | 46.7 / 49.8 | 91 / 92 | 201 / 197 | 336 / 306 |
| D, first R9700 | 13 | 1895 / 2188 | 2343 / 2651 | 39.4 / 44.6 | 47.8 / 52.9 | 92 / 94 | 232 / 235 | 376 / 359 |
| D, second R9700 | 13 | 1995 / 2490 | 2795 / 3067 | 42.9 / 52.3 | 57.6 / 62.7 | 96 / 98 | 230 / 231 | 342 / 350 |

4070 (14 layers, all placements): fan 35 to 39% average, 38 to 51% maximum, hotspot (GPU temperature) 75 to 76 C, 214 to 219 W average.

| Placement | Time s | Read tok/s (median of 5) | Meter dBA median | Meter L90 | Card energy kJ |
| --- | --- | --- | --- | --- | --- |
| A | 93.7 | 6461 | 51.9 | 37.2 | 60.7 |
| C | 90.6 / 90.6 | 6722 / 6719 | 50.8 / 51.1 | 40.0 / 37.5 | 61.0 / 60.5 |
| D | 90.7 / 90.7 | 6715 / 6716 | 47.2 / 53.2 | 38.6 / 37.7 | 61.8 / 62.0 |

The first D run started colder (35 and 32 C) than the others (42 to 48 C), so its fans are lower.

## 2. Work load (40 turns)

| Placement, card | Layers | Fan RPM avg | Fan RPM max | Fan % avg | Fan % max | Hotspot C | W avg | W max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A, first R9700 | 15 | 1592 | 2047 | 32.9 | 42.7 | 93 | 136 | 449 |
| A, second R9700 | 11 | 1409 | 1560 | 30.9 | 33.7 | 86 | 114 | 318 |
| C, first R9700 | 14 | 1588 / 1538 | 1912 / 1836 | 32.8 / 31.7 | 40.0 / 37.6 | 91 / 93 | 130 / 130 | 360 / 327 |
| C, second R9700 | 12 | 1509 / 1491 | 1740 / 1736 | 33.1 / 32.6 | 38.8 / 37.6 | 88 / 89 | 123 / 121 | 308 / 304 |
| D, first R9700 | 13 | 1496 / 1442 | 1692 / 1649 | 31.0 / 29.9 | 34.9 / 34.9 | 90 / 93 | 121 / 120 | 320 / 353 |
| D, second R9700 | 13 | 1593 / 1487 | 2043 / 1775 | 34.9 / 32.6 | 43.9 / 38.8 | 94 / 95 | 130 / 129 | 305 / 313 |

4070: fan 31 to 32% average, 34 to 35% maximum, hotspot 70 to 73 C, 118 to 121 W average.

| Placement | Time s | Write tok/s | Read s in 40 turns | Meter dBA median | Meter L90 | Card energy kJ |
| --- | --- | --- | --- | --- | --- | --- |
| A | 138.9 | 231.0 | 29.9 | 39.0 | 36.4 | 51.1 |
| C | 134.8 / 136.3 | 239.5 / 236.8 | 29.6 / 29.7 | 39.6 / 39.4 | 36.7 / 37.1 | 50.3 / 50.4 |
| D | 135.1 / 135.9 | 239.2 / 239.2 | 29.7 / 30.3 | 39.8 / 39.8 | 37.8 / 37.1 | 50.2 / 50.0 |

## 3. The rule: second fan against first fan

Second R9700 relative to the first, RPM; allowed is up to +10%.

| Placement | Reading avg | Reading max | Work avg | Work max | Keeps the rule |
| --- | --- | --- | --- | --- | --- |
| A | -28% | -29% | -12% | -24% | yes |
| C | -22 / -19% | -25 / -20% | -5 / -3% | -9 / -5% | **yes** |
| D | +5 / +14% | +19 / +16% | +6 / +3% | +21 / +8% | **no** |

In percent of fan duty the picture is the same: C at most +3% (work average), D up to +26%.

## 4. Answers, speed, sound

- **Answers identical** to m0013: C and D for 21,249 and 102,850 tokens and the coding request, the 20 coding requests of task 5, and all
  40 turns of all five work loads.
- **Speed:** C and D read 4% faster than A; the 4070 now sets the pace (chunk period about 300 ms against 311). Writing does not differ
  (A's single 231 is below its 236 and 237 of m0013).
- **Sound:** no difference shown. Reading medians are 47 to 53 dBA with D's own two runs 6 dB apart; work is 39.0 to 39.8 dBA for all.

## 5. Writing speed, old build against new

A placement, `--vision cpu`, coding request five times per start, 2,321 tokens, same answer as m0013.

| Start, build | tok/s | Median |
| --- | --- | --- |
| 1, `pictures` | 170.4, 170.4, 171.2, 171.2, 170.5 | 170.5 |
| 2, `overlap` | 169.9, 171.2, 169.8, 169.2, 168.5 | 169.8 |
| 3, `vision` | 170.6, 170.5, 169.7, 168.7, 168.5 | 169.7 |
| 4, `overlap` | 168.6, 168.8, 169.0, 168.4, 168.8 | 168.8 |

**No build is slower.** The two `overlap` starts differ by as much as any two builds. None reached 176 tok/s, so the older reports' figure
did not come from the build. CPU use was sampled between requests: an unrelated process (`timing`, not from this turn) used one full core
in starts 1 to 3 and part of start 4, with short `kcompactd0` activity. Start 4, with less of it, was not faster.

## 6. Abnormal-state check

`normal` after all 14 starts, kernel logs empty, no process left, swap 0, available RAM never below 48 GiB, temperature watchdog silent.
Highest hotspot 98 C (second R9700, D reading), limit 110 C.

## 7. Recommendation

**`14+14+12`.** It keeps the rule with room to spare, brings the two fans within 5 to 9% during work and 19 to 25% while reading (A: 12 to
29%), reads 4% faster than today and writes the same. The second R9700 gets 3 to 6 C hotter than with A and the first stays about as
it is. `nano` still defaults to 14+15+11; until it changes, start with `./nano triple-256k --layers 14,14,12`.
