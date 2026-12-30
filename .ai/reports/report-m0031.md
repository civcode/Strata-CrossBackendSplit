# Report m0031: overlap settings and one R9700

Use `NCX_OVERLAP_DRAFTS=1 NCX_WRITE_AHEAD_MIN=0.15` with `--fast`: the screening run changed thinking by +6.9% and tool calls by -0.6% versus the plain `--fast` references.

Both `win` binaries: engine `0.1.99-c619d9fa071d`, split protocol 12, HIP `gfx1201` and CUDA `sm_89`; build source unchanged by the later handoff-only fast-forward. Check-off-is-upstream passed, `test_nano.py` and `test_ncx_tools.py` passed (31 tests), and stand-in `write_ahead` passed.

Every accepted run used `--zero-skip off` (including the solo config and both sides of each correctness pair). Earlier smoke/correctness attempts before the instruction update were discarded. One smoke preflight tripped over the campaign’s own CPU stand-ins; the repaired smoke passed after those tests ended. A local harness-only startup option that produced a server type error was removed before measurement.

## Correctness, temperature 0

| Pair | Request | Result |
| --- | --- | --- |
| one vs plain --fast | code | identical |
| one vs plain --fast | copy | identical |
| mixed vs plain --fast | code | identical |
| mixed vs plain --fast | copy | identical |
| v47 defaults vs old prefill switches; R4 off | 2000 | identical |
| v47 defaults vs old prefill switches; R4 off | 50000 | identical |
| v47 defaults vs old prefill switches; R4 off | 100000 | identical |

## C++ replay, 40 requests from offset 110

Recorded sampling, own answer length, as-live cache handling. Speeds are replay phase metrics; window data are from the timeline for timed requests only. Early = started for next window; right = next window reused. J/tok is GPU energy only, dividing by generated tokens with untimed preparation removed. A dash means not recorded or not applicable.

| Run | Draft cap ; early threshold | tok/s think / tool | Tokens/window think / tool | ms/window think / tool | Early / eligible think ; tool | Right / early think ; tool | Replay prefill tok/s | GPU J/tok | Prompt-count mismatches |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ref-1 | — ; — | 106.3 / 178.6 | 1.86 / 3.21 | 17.23 / 17.28 | 403/3626 / 1848/3129 | 154/403 / 908/1848 | 2292.6 | 2.95 | 40 |
| early | — ; 0.15 | 110.3 / 181.4 | 1.82 / 3.13 | 16.41 / 16.82 | 1895/4594 / 2945/3624 | 532/1895 / 1261/2945 | 2270.9 | 3.07 | 40 |
| one | 1 ; 0.15 | 112.8 / 187.2 | 1.52 / 2.40 | 13.38 / 12.54 | 3866/5195 / 4942/5075 | 1429/3866 / 2909/4942 | 2277.3 | 3.21 | 40 |
| two | 2 ; 0.15 | 110.3 / 184.6 | 1.77 / 3.03 | 15.86 / 15.16 | 2170/5065 / 1635/1832 | 645/2170 / 845/1635 | 2276.0 | 3.29 | 40 |
| mixed | 1,3 ; 0.15,0.05 | 112.3 / 183.9 | 1.51 / 3.12 | 13.40 / 16.34 | 3477/5141 / 2048/2110 | 1388/3477 / 802/2048 | 2277.8 | 3.34 | 40 |
| default | — ; — | 103.5 / 156.6 | 1.90 / 3.41 | 18.12 / 21.52 | 0/4727 / 0/3480 | — / — | 2257.8 | 2.64 | 40 |
| ref-2 | — ; — | 107.4 / 199.7 | 1.88 / 3.54 | 17.40 / 17.43 | 295/3403 / 2118/3421 | 121/295 / 1132/2118 | 2271.2 | 2.79 | 40 |
| solo-262144 | — ; — | 108.8 / 166.3 | — / — | — / — | — / — | — / — | 1443.5 | 2.39 | 40 |
| best-repeat | 1 ; 0.15 | 114.9 / 189.0 | 1.55 / 2.46 | 13.46 / 12.67 | 4411/5892 / 4633/4754 | 1603/4411 / 2737/4633 | 2279.5 | 3.16 | 40 |
| ref-3 | — ; — | 102.9 / 186.9 | 1.78 / 3.32 | 17.08 / 17.31 | 461/4891 / 1835/3240 | 194/461 / 993/1835 | 2280.3 | 2.87 | 40 |

| Run | Load | Card | W | Fan % mean / peak 10s | RPM mean / peak 10s | Max °C | Sampled busy % | Trace working % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ref-1 | decode | 4070 | 121.5 | 31.5 / 34.9 | 1051.6 / 1153.3 | 66.0 | 33.5 | 40.0 |
| ref-1 | decode | R9700-1 | 113.2 | 28.9 / 44.2 | 1406.6 / 2168.2 | 91.0 | 39.0 | 46.0 |
| ref-1 | decode | R9700-2 | 94.7 | 27.3 / 35.7 | 1240.8 / 1627.8 | 86.0 | 34.9 | 39.8 |
| early | decode | 4070 | 135.7 | 32.2 / 36.5 | 1066.3 / 1192.3 | 70.0 | 40.1 | 46.7 |
| early | decode | R9700-1 | 122.1 | 31.1 / 50.4 | 1528.8 / 2520.0 | 92.0 | 45.9 | 54.6 |
| early | decode | R9700-2 | 96.3 | 27.2 / 44.6 | 1248.0 / 2086.0 | 87.0 | 35.8 | 40.8 |
| one | decode | 4070 | 141.5 | 32.5 / 38.7 | 1081.2 / 1253.8 | 67.0 | 40.1 | 50.9 |
| one | decode | R9700-1 | 139.1 | 33.4 / 51.5 | 1644.5 / 2582.5 | 93.0 | 54.0 | 65.3 |
| one | decode | R9700-2 | 104.9 | 27.4 / 44.3 | 1260.4 / 2087.7 | 87.0 | 41.5 | 47.6 |
| two | decode | 4070 | 129.1 | 32.0 / 40.4 | 1061.0 / 1300.8 | 68.0 | 34.4 | 45.4 |
| two | decode | R9700-1 | 114.3 | 32.4 / 52.0 | 1599.7 / 2609.0 | 94.0 | 42.6 | 53.6 |
| two | decode | R9700-2 | 95.3 | 28.0 / 47.8 | 1290.3 / 2287.0 | 82.0 | 35.8 | 41.4 |
| mixed | decode | 4070 | 133.3 | 32.2 / 41.0 | 1068.8 / 1319.6 | 70.0 | 38.8 | 49.1 |
| mixed | decode | R9700-1 | 122.1 | 33.5 / 51.9 | 1653.1 / 2603.6 | 94.0 | 48.2 | 60.6 |
| mixed | decode | R9700-2 | 95.0 | 27.5 / 46.1 | 1270.5 / 2198.9 | 91.0 | 36.0 | 43.7 |
| default | decode | 4070 | 86.9 | 30.8 / 43.1 | 1025.8 / 1410.7 | 63.0 | 20.7 | 21.2 |
| default | decode | R9700-1 | 97.4 | 28.7 / 51.7 | 1415.9 / 2597.7 | 92.0 | 33.2 | 35.6 |
| default | decode | R9700-2 | 95.7 | 27.2 / 47.0 | 1251.4 / 2244.6 | 89.0 | 37.1 | 42.5 |
| ref-2 | decode | 4070 | 122.2 | 31.4 / 34.3 | 1046.9 / 1131.4 | 69.0 | 35.6 | 40.1 |
| ref-2 | decode | R9700-1 | 114.1 | 31.7 / 51.5 | 1568.5 / 2594.3 | 92.0 | 40.5 | 47.1 |
| ref-2 | decode | R9700-2 | 102.4 | 28.5 / 47.7 | 1320.5 / 2285.0 | 93.0 | 34.7 | 40.0 |
| solo-262144 | decode | 4070 | 7.2 | 0.0 / 0.0 | 0.0 / 0.0 | 44.0 | 0.0 | — |
| solo-262144 | decode | R9700-1 | 259.2 | 61.3 / 68.8 | 3092.1 / 3507.7 | 99.0 | 89.4 | — |
| solo-262144 | decode | R9700-2 | 13.9 | 24.7 / 24.7 | 1121.9 / 1125.9 | 53.0 | 0.9 | — |
| best-repeat | decode | 4070 | 141.7 | 34.0 / 67.7 | 1130.0 / 2220.1 | 68.0 | 45.2 | 50.6 |
| best-repeat | decode | R9700-1 | 136.0 | 30.9 / 43.9 | 1512.9 / 2160.2 | 92.0 | 54.0 | 65.0 |
| best-repeat | decode | R9700-2 | 99.7 | 29.3 / 34.9 | 1338.3 / 1584.9 | 82.0 | 39.9 | 47.1 |
| ref-3 | decode | 4070 | 116.6 | 32.0 / 40.8 | 1064.2 / 1322.6 | 67.0 | 32.6 | 38.0 |
| ref-3 | decode | R9700-1 | 108.8 | 29.6 / 51.5 | 1456.1 / 2581.3 | 94.0 | 38.7 | 44.6 |
| ref-3 | decode | R9700-2 | 96.5 | 27.2 / 43.8 | 1248.1 / 2047.5 | 88.0 | 36.1 | 39.6 |

### Plain `--fast` repeat scatter

| Measure | Range | Range width |
| --- | --- | --- |
| thinking | 102.9 / 107.4 | 4.4 |
| tools | 178.6 / 199.7 | 21.1 |
| replay_prefill | 2271.2 / 2292.6 | 21.4 |

Differences inside the repeat range are not treated as findings. Settings were picked only if neither phase regressed beyond reference spread; relative gains in the two phases were weighted equally.

### Against one R9700

Solo context: 262,144 tokens. Experts in VRAM: 11375 seeded hot experts, 11375 hot slots (79%).

| Against solo | Thinking % | Tool calls % | Replay prefill % |
| --- | --- | --- | --- |
| triple default | -4.9 | -5.9 | +56.4 |
| one | +3.6 | +12.6 | +57.8 |

### Against Flash Next (report 0170)

Card order 4070 / first R9700 / second R9700. The comparison is cross-model and contextual only.

| Run | Trace working difference, pp | Power difference, W |
| --- | --- | --- |
| ref-1 | -4.0 / -23.0 / -8.2 | -16.5 / -55.8 / -23.3 |
| early | +2.7 / -14.4 / -7.2 | -2.3 / -46.9 / -21.7 |
| one | +6.9 / -3.7 / -0.4 | +3.5 / -29.9 / -13.1 |
| two | +1.4 / -15.4 / -6.6 | -8.9 / -54.7 / -22.7 |
| mixed | +5.1 / -8.4 / -4.3 | -4.7 / -46.9 / -23.0 |
| default | -22.8 / -33.4 / -5.5 | -51.1 / -71.6 / -22.3 |
| ref-2 | -3.9 / -21.9 / -8.0 | -15.8 / -54.9 / -15.6 |
| best-repeat | +6.6 / -4.0 / -0.9 | +3.7 / -33.0 / -18.3 |
| ref-3 | -6.0 / -24.4 / -8.4 | -21.4 / -60.2 / -21.5 |

## Safety and execution

- `after_run.py`: 15/15 logged checks normal; 15 successful jobs verified `NCX_W2_COLSKIP=0` and no `hip-colw2` line. Whole-job peak R9700-1 / R9700-2 hotspots and 4070 core: 101.0 / 106.0 / 73.0 °C. Lowest observed available RAM: 22.2 GiB.
- Kernel: no new amdgpu or NVRM message found in the checked intervals. Permitted workqueue notices: 1 (00:42:42: 131 times).
- All GPU starts used `HSA_ENABLE_SDMA=0`. Cooperative shutdown only; no SIGKILL was sent to a GPU process. The local server interlock blocked force-kill paths without changing the engine or `nano`.
- No changes to clocks, power limits, fan curves, meter settings or existing builds. Raw logs, traces and private inputs/outputs stay under `out/handoff-m0032/`.

