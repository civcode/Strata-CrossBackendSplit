# Report m0033: decode-window key search

No, the new kernel should not yet be enabled by default: in quiet mode its measured equal-row saving is about 0.7 ms at four rows but only one pair was run; with `--fast` the four-row fit improves about 0.9 ms but the two-row fit does not improve, and end-to-end speed differences are confounded by different answers and repeat spread.

The AMD kernel is slower than the old one for one row at 100K–250K keys, and about equal or slower for two rows; it is substantially faster at four and eight. The 4070 kernel is faster throughout this single microbenchmark. These are measurements, not a proof of a default-mode speedup.

Both `keys` builds are `0.1.99-fa3245194003`, split protocol 12, HIP gfx1201 and CUDA sm_89. No engine or `nano` default was changed. `check_off_is_upstream.py` passed; `test_nano.py` and `test_ncx_tools.py` passed (32 tests); the `exact`, `wide`, and `server` stand-in groups passed. The handoff's 100-minute hardware budget overrides the project default of 30 minutes; longer exposure is the risk. The user instructed: “Hardware budget: 100 minutes.”

Runs use the ISTA-DASLab GSQ-RCO-IQ3_XXS model and Strata DMTP5 drafter. Triple mode: context 262,144, zero-skip off, R4 experts off; `--fast` uses layers 13,14,13, drafter on the 4070, one guess, 15% early threshold and overlapping decode. Quiet uses 14,14,12, last-card drafter and no decode overlap. On means the new kernel; off sets `NCX_IDX_MMA=0`.

## Kernel alone

Each cell is old/new microseconds, **scores only; with choice of 2,048 keys**. Each timing is the benchmark's median of six batches; this is one start per card and length. Every old and new run checked 28 windows with zero rows having other bits than alone; all new runs ended `idxbench: ok`. Error columns are old/new mean and maximum absolute error against double precision. “Changed” counts keys chosen otherwise across all eight rows (16,384 selections).

| Card | Keys | 1 row | 2 rows | 4 rows | 8 rows | Mean error old/new | Max error old/new | Changed |
| --- | ---: | --- | --- | --- | --- | --- | --- | ---: |
| 4070 | 20,000 | 10/5; 33/29 | 16/6; 41/31 | 29/5; 52/30 | 52/6; 77/31 | 2.57e-08/5.37e-08 | 2.90e-07/8.28e-07 | 0 |
| 4070 | 100,000 | 38/16; 62/40 | 68/17; 93/42 | 129/18; 158/47 | 306/20; 304/56 | 2.69e-08/5.86e-08 | 4.31e-07/9.42e-07 | 0 |
| 4070 | 182,000 | 68/28; 91/51 | 123/29; 149/56 | 263/31; 281/61 | 508/65; 547/98 | 2.47e-08/5.33e-08 | 3.46e-07/6.22e-07 | 0 |
| 4070 | 250,000 | 110/106; 137/132 | 175/109; 213/135 | 399/113; 383/144 | 755/119; 725/162 | 3.10e-08/6.68e-08 | 5.63e-07/8.09e-07 | 0 |
| R9700-1 | 20,000 | 14/8; 72/67 | 18/8; 83/74 | 32/9; 96/77 | 60/9; 121/79 | 2.57e-08/3.17e-08 | 2.90e-07/4.95e-07 | 0 |
| R9700-1 | 100,000 | 57/81; 121/157 | 84/82; 142/152 | 148/84; 207/162 | 275/91; 328/174 | 2.69e-08/3.25e-08 | 4.31e-07/9.65e-07 | 0 |
| R9700-1 | 182,000 | 103/153; 153/253 | 149/154; 203/255 | 260/165; 306/261 | 484/182; 555/277 | 2.47e-08/3.00e-08 | 3.46e-07/4.45e-07 | 0 |
| R9700-1 | 250,000 | 140/207; 201/332 | 204/207; 260/332 | 351/210; 410/347 | 668/244; 768/362 | 3.10e-08/3.68e-08 | 5.63e-07/6.63e-07 | 0 |
| R9700-2 | 20,000 | 14/8; 72/68 | 18/8; 83/74 | 32/9; 96/77 | 60/9; 122/79 | 2.57e-08/3.17e-08 | 2.90e-07/4.95e-07 | 0 |
| R9700-2 | 100,000 | 58/77; 126/151 | 85/80; 144/149 | 147/82; 209/159 | 279/88; 336/170 | 2.69e-08/3.25e-08 | 4.31e-07/9.65e-07 | 0 |
| R9700-2 | 182,000 | 105/152; 155/250 | 149/152; 205/252 | 263/157; 310/257 | 490/150; 552/272 | 2.47e-08/3.00e-08 | 3.46e-07/4.45e-07 | 0 |
| R9700-2 | 250,000 | 144/208; 205/329 | 206/208; 266/335 | 356/210; 410/345 | 669/243; 763/361 | 3.10e-08/3.68e-08 | 5.63e-07/6.63e-07 | 0 |

## Correctness, new kernel

Temperature 0, same layers, cards and settings within each pair. The long request generates up to 800 tokens. Identical means the collected answer, reasoning, finish and tool-call fields agree; the session compares token IDs.

| Pair | Case | Result |
| --- | --- | --- |
| Drafting on/off | coding | identical |
| Drafting on/off | file request | identical |
| Drafting on/off | 180K session, 12 turns | identical |
| Overlap MTP on/off, same 4070 drafter | coding | identical |
| Overlap MTP on/off, same 4070 drafter | ~200K | identical |
| Overlap prefill on/off | ~200K | identical |
| `ident_wide`, 1,500 tokens, 13,14,13 | 1–32 rows | 1,487 rows in 157 windows, 0 differ; 0 differences begin on each of the three stages |

The `ident_wide` process returned zero and printed the above success. Its wrapper then tried to read a nonexistent session log and labelled the job “safety”; this was a wrapper error, not a hardware symptom: the actual output was in `server.log`, the after-run check was normal, and no retry was needed.

## On against off

Different rounding is expected; these are not correctness failures. First differing token is from re-tokenizing the collected answer, not the original token stream.

| Request | Result |
| --- | --- |
| coding | identical |
| ~50K | answer token 26 differs |
| ~100K | answer token 694 differs |
| ~200K | answer token 104 differs |
| 20 long-context facts, on | 20/20 right |

## Decode speed by length

`--fast --overlap-mtp off`, 13,14,13 and 4070 drafter, two requests per temperature per length, one server start per variant. Cells: off/on **ms per window; tokens per window**. The first ~1K request actually started at 898 tokens, subsequent starts varied slightly; ~20K's first was 23,975. These are descriptive because answer text and acceptance vary.

| Length | Temperature 0 | Temperature 1 |
| --- | --- | --- |
| ~1K | 16.61/16.93; 2.84/3.06 | 15.64/16.36; 2.68/2.84 |
| ~20K | 15.87/15.40; 2.15/2.03 | 15.10/15.78; 1.90/2.00 |
| ~60K | 16.07/15.65; 2.11/2.04 | 15.80/16.03; 1.96/1.95 |
| ~120K | 16.52/16.34; 2.14/2.10 | 16.32/16.64; 1.94/1.99 |
| ~200K | 17.04/17.16; 2.07/2.14 | 18.02/16.97; 2.25/1.89 |

## C++ agent replay

40 requests from offset 110, recorded sampling, each model's own answer, as-live cache handling. A/B/B/A is off/on/on/off. Runs were cooled at least 121 seconds before each start. All 40 recorded prompt counts differ from the replay's own counts in each run, as in previous reports. J/tok is GPU energy during the replay excluding untimed cache preparation, divided by generated tokens; solo counts only its active R9700. Power is the mean over the replay interval, including its prefill and gaps. Window times are from the timeline for timed requests; solo has no split timeline.

| Run | tok/s think/tool | tokens/window think/tool | ms/window think/tool | GPU J/tok | W 4070 / AMD1 / AMD2 | AMD2 whole-job peak °C |
| --- | --- | --- | --- | ---: | --- | ---: |
| fast off 1 | 110.77 / 190.71 | 1.53 / 2.54 | 13.69 / 13.07 | 3.04 | 134.1 / 123.8 / 108.7 | 97 |
| fast on 1 | 112.32 / 202.18 | 1.58 / 2.65 | 13.89 / 12.84 | 2.85 | 126.4 / 121.7 / 108.0 | 95 |
| fast on 2 | 110.93 / 196.59 | 1.55 / 2.54 | 13.78 / 12.47 | 2.88 | 124.7 / 120.3 / 105.5 | 95 |
| fast off 2 | 111.66 / 174.55 | 1.54 / 2.33 | 13.71 / 12.91 | 3.17 | 132.0 / 121.7 / 105.7 | 94 |
| quiet off | 101.07 / 154.40 | 1.82 / 3.35 | 17.72 / 21.41 | 2.65 | 86.3 / 95.3 / 94.0 | 93 |
| quiet on | 104.22 / 162.18 | 1.89 / 3.46 | 17.99 / 21.19 | 2.81 | 83.2 / 87.9 / 90.9 | 89 |
| one R9700, on | 165.64 / 175.44 | — | — | 1.93 | 6.1 / 255.8 / 13.1 | 42 |

Solo used 262,144 context, 11,375 hot expert slots (79%), and speculative decode on. Its own generated text differs; these single-run comparisons are not controlled speed gains. Versus solo, quiet on is -37.1% thinking / -7.6% tools; fast on mean is -32.6% / +13.7%. Fast equal-run spread is 0.89/16.16 tok/s off and 1.39/5.59 on (thinking/tools); quiet and solo have no repeat spread. Fast-on means versus fast-off means are +0.4% thinking and +9.2% tools, but tool gain lies within off-run spread.

### Equal rows and length

Least-squares fit separately per run and phase, `ms = intercept + row_coefficient*(rows-1) + length_coefficient*(position-180000)/100000`; only windows of at most eight rows. The timed replay covers roughly 166K–199K tokens, so length slopes are weakly constrained. These are fitted estimates, not direct paired windows; the fast fit includes overlapped and non-overlapped windows and their changing proportions. Cells below are fitted **2-row / 4-row ms at 180K**.

| Run | Thinking | Tool calls |
| --- | --- | --- |
| fast off 1 | 13.59 / 17.43 | 11.83 / 13.85 |
| fast on 1 | 13.66 / 16.65 | 11.61 / 13.44 |
| fast on 2 | 13.68 / 16.13 | 11.64 / 13.09 |
| fast off 2 | 13.59 / 17.31 | 11.64 / 14.16 |
| quiet off | 16.05 / 20.61 | 16.07 / 20.35 |
| quiet on | 16.29 / 19.85 | 16.17 / 19.62 |

At four rows, fast on is 0.98 ms faster for thinking and 0.74 ms for tools by mean fit; at two rows it is 0.08 ms slower and 0.11 ms faster respectively. The quiet pair gives -0.76/-0.73 ms at four rows but +0.24/+0.10 ms at two. Quiet has no repeats; do not infer a reliable default improvement from that pair.

### Host resources

Whole-system CPU utilization and RAM used during the replay interval, including prefill and gaps. Peak is the highest complete rolling 10-second mean; RAM is total minus available, not only engine memory.

| Run | CPU mean / peak 10s % | RAM mean / peak 10s GiB |
| --- | --- | --- |
| fast off 1 | 7.6 / 9.2 | 14.6 / 15.6 |
| fast on 1 | 7.5 / 9.2 | 14.7 / 15.6 |
| fast on 2 | 7.5 / 9.3 | 14.6 / 15.5 |
| fast off 2 | 7.6 / 9.2 | 14.6 / 15.4 |
| quiet off | 5.4 / 6.0 | 13.8 / 14.5 |
| quiet on | 5.3 / 6.1 | 12.3 / 12.5 |
| solo on | 4.2 / 4.5 | 38.3 / 38.3 |

## Safety

Every GPU start used `HSA_ENABLE_SDMA=0`; jobs ran serially with an independent temperature and kernel-log watchdog. No SIGKILL was sent to a GPU process. All 12 microbenchmarks and all 20 model jobs passed the actual after-run device, process and kernel checks; no new amdgpu or NVRM message, and no permitted workqueue hog notice, appeared in the checked intervals. The ident wrapper's erroneous status is explained above. Highest observed whole-job AMD hotspots were 99/106 °C and NVIDIA core 74 °C across the model jobs; the solo run reached 95 °C on AMD1. Lowest available RAM was 22.1 GiB. Final device/process check was normal. No clocks, fan curves, power limits, or other builds were changed. Evidence is in `out/handoff-m0033/`.
