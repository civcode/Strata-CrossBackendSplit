# Report m0028

**No: keep `draft` as the daily build for now, because the tested `v47` replay did not establish a meaningful decode gain and the spare-memory copy's benefit is inconsistent for 15.20 GiB; correctness passed the requested checks, and long-prompt prefill improved.** This is a conservative recommendation, not a finding of a correctness failure in `v47`.

**Status: completed.** The server was confirmed off by the Human User. No build was made, changed or deleted; `nano` still defaults to `draft`. All GPU jobs used `HSA_ENABLE_SDMA=0`, one at a time, under an automatic temperature watchdog. The Human User explicitly allowed a **60-minute** GPU budget in place of the project's 30-minute default; 51.95 minutes were used. This increases cumulative hardware exposure. The no-card tests passed: 27 tests (`test_nano.py` and `test_ncx_tools.py`). The explicit decision that `NCX_W2_COLSKIP` settings are not comparable for answer identity was respected.

Evidence and the local analysis scripts are in `out/handoff-m0028/`. Builds were the existing `0.1.99-9116ac30b002` v47 and existing `draft`; the principal runs used ISTA-DASLab IQ3_XXS, DMTP5, 4070 plus two R9700s, 256K context, 14+14+12 layers, last-card drafter, prefill overlap on and 8 GiB conversation cache. The one-card copy test used IQ2_XS. The extra three speed starts followed the requested six-start sequence and `--fast`, giving the three starts per main variant required by the benchmark rule.

## Copy microbenchmark

Upstream's `colw2bench`, first R9700, IQ2_XS, 8192 context, other one-card options as m0027, no split options: all 36 `relL2` values are below 1e-5, and all nine layer types say `T1==T4 EXACT(0)`. These isolated-kernel timings do not establish end-to-end benefit. Complete output lines follow; only the model pathname in the header is replaced with the model's manifest name to avoid a home path.

```text
COLW2BENCH model=IQ2_XS arch=AMD Radeon AI PRO R9700 (gfx1201) unique_layer_types=9
  layer= 0 c1=33 c2=32 T=1 zeros=87.4% | dense=28.3 us colw2=22.5 us (1.26x, save 0.16 ms/28L) | vs_dense max=9.31e-09 relL2=1.29e-07
  layer= 0 c1=33 c2=32 T=2 zeros=87.5% | dense=45.1 us colw2=33.8 us (1.34x, save 0.32 ms/28L) | vs_dense max=9.31e-09 relL2=1.28e-07
  layer= 0 c1=33 c2=32 T=4 zeros=87.5% | dense=83.4 us colw2=60.3 us (1.38x, save 0.65 ms/28L) | vs_dense max=1.12e-08 relL2=1.28e-07 | T1==T4 EXACT(0)
  layer= 0 c1=33 c2=32 T=8 zeros=87.5% | dense=158.2 us colw2=114.1 us (1.39x, save 1.24 ms/28L) | vs_dense max=1.12e-08 relL2=1.27e-07
  layer= 1 c1=34 c2=32 T=1 zeros=87.7% | dense=28.8 us colw2=27.6 us (1.04x, save 0.03 ms/28L) | vs_dense max=1.49e-08 relL2=1.26e-07
  layer= 1 c1=34 c2=32 T=2 zeros=87.6% | dense=45.2 us colw2=34.4 us (1.32x, save 0.30 ms/28L) | vs_dense max=1.49e-08 relL2=1.24e-07
  layer= 1 c1=34 c2=32 T=4 zeros=87.5% | dense=82.9 us colw2=59.7 us (1.39x, save 0.65 ms/28L) | vs_dense max=1.49e-08 relL2=1.24e-07 | T1==T4 EXACT(0)
  layer= 1 c1=34 c2=32 T=8 zeros=87.6% | dense=158.6 us colw2=112.8 us (1.41x, save 1.28 ms/28L) | vs_dense max=1.49e-08 relL2=1.24e-07
  layer= 3 c1=35 c2=33 T=1 zeros=87.6% | dense=23.7 us colw2=20.2 us (1.17x, save 0.10 ms/28L) | vs_dense max=1.12e-08 relL2=1.13e-07
  layer= 3 c1=35 c2=33 T=2 zeros=87.6% | dense=35.6 us colw2=31.5 us (1.13x, save 0.11 ms/28L) | vs_dense max=1.12e-08 relL2=1.12e-07
  layer= 3 c1=35 c2=33 T=4 zeros=87.5% | dense=65.8 us colw2=56.7 us (1.16x, save 0.25 ms/28L) | vs_dense max=1.12e-08 relL2=1.11e-07 | T1==T4 EXACT(0)
  layer= 3 c1=35 c2=33 T=8 zeros=87.5% | dense=124.2 us colw2=109.4 us (1.14x, save 0.41 ms/28L) | vs_dense max=1.12e-08 relL2=1.12e-07
  layer= 4 c1=33 c2=33 T=1 zeros=87.6% | dense=20.1 us colw2=19.8 us (1.02x, save 0.01 ms/28L) | vs_dense max=7.45e-09 relL2=9.97e-08
  layer= 4 c1=33 c2=33 T=2 zeros=87.5% | dense=35.7 us colw2=31.4 us (1.14x, save 0.12 ms/28L) | vs_dense max=7.45e-09 relL2=9.86e-08
  layer= 4 c1=33 c2=33 T=4 zeros=87.5% | dense=65.5 us colw2=57.1 us (1.15x, save 0.23 ms/28L) | vs_dense max=7.45e-09 relL2=1.00e-07 | T1==T4 EXACT(0)
  layer= 4 c1=33 c2=33 T=8 zeros=87.5% | dense=123.9 us colw2=109.5 us (1.13x, save 0.40 ms/28L) | vs_dense max=7.45e-09 relL2=9.99e-08
  layer= 6 c1=35 c2=34 T=1 zeros=87.4% | dense=21.8 us colw2=24.8 us (0.88x, save -0.09 ms/28L) | vs_dense max=1.12e-08 relL2=1.23e-07
  layer= 6 c1=35 c2=34 T=2 zeros=87.4% | dense=39.2 us colw2=33.1 us (1.18x, save 0.17 ms/28L) | vs_dense max=1.12e-08 relL2=1.22e-07
  layer= 6 c1=35 c2=34 T=4 zeros=87.4% | dense=70.2 us colw2=59.4 us (1.18x, save 0.30 ms/28L) | vs_dense max=1.12e-08 relL2=1.20e-07 | T1==T4 EXACT(0)
  layer= 6 c1=35 c2=34 T=8 zeros=87.4% | dense=133.3 us colw2=113.5 us (1.17x, save 0.55 ms/28L) | vs_dense max=1.12e-08 relL2=1.18e-07
  layer= 8 c1=37 c2=34 T=1 zeros=87.4% | dense=27.1 us colw2=25.2 us (1.08x, save 0.06 ms/28L) | vs_dense max=7.45e-09 relL2=9.89e-08
  layer= 8 c1=37 c2=34 T=2 zeros=87.4% | dense=38.7 us colw2=34.0 us (1.14x, save 0.13 ms/28L) | vs_dense max=7.45e-09 relL2=1.00e-07
  layer= 8 c1=37 c2=34 T=4 zeros=87.4% | dense=70.4 us colw2=60.0 us (1.17x, save 0.29 ms/28L) | vs_dense max=1.12e-08 relL2=1.03e-07 | T1==T4 EXACT(0)
  layer= 8 c1=37 c2=34 T=8 zeros=87.5% | dense=133.0 us colw2=114.0 us (1.17x, save 0.53 ms/28L) | vs_dense max=1.12e-08 relL2=1.04e-07
  layer= 9 c1=34 c2=34 T=1 zeros=87.1% | dense=21.9 us colw2=25.5 us (0.86x, save -0.10 ms/28L) | vs_dense max=7.45e-09 relL2=9.81e-08
  layer= 9 c1=34 c2=34 T=2 zeros=87.2% | dense=38.4 us colw2=33.8 us (1.14x, save 0.13 ms/28L) | vs_dense max=7.45e-09 relL2=1.00e-07
  layer= 9 c1=34 c2=34 T=4 zeros=87.3% | dense=70.6 us colw2=60.0 us (1.18x, save 0.30 ms/28L) | vs_dense max=7.45e-09 relL2=1.01e-07 | T1==T4 EXACT(0)
  layer= 9 c1=34 c2=34 T=8 zeros=87.3% | dense=133.2 us colw2=114.3 us (1.17x, save 0.53 ms/28L) | vs_dense max=7.45e-09 relL2=1.01e-07
  layer=10 c1=36 c2=34 T=1 zeros=87.5% | dense=25.5 us colw2=24.3 us (1.05x, save 0.03 ms/28L) | vs_dense max=9.31e-09 relL2=1.23e-07
  layer=10 c1=36 c2=34 T=2 zeros=87.6% | dense=38.8 us colw2=32.4 us (1.20x, save 0.18 ms/28L) | vs_dense max=9.31e-09 relL2=1.23e-07
  layer=10 c1=36 c2=34 T=4 zeros=87.5% | dense=70.7 us colw2=59.4 us (1.19x, save 0.32 ms/28L) | vs_dense max=9.31e-09 relL2=1.20e-07 | T1==T4 EXACT(0)
  layer=10 c1=36 c2=34 T=8 zeros=87.5% | dense=133.2 us colw2=113.7 us (1.17x, save 0.55 ms/28L) | vs_dense max=9.31e-09 relL2=1.19e-07
  layer=18 c1=35 c2=35 T=1 zeros=87.5% | dense=25.9 us colw2=24.6 us (1.05x, save 0.04 ms/28L) | vs_dense max=1.49e-08 relL2=1.31e-07
  layer=18 c1=35 c2=35 T=2 zeros=87.6% | dense=41.4 us colw2=32.6 us (1.27x, save 0.24 ms/28L) | vs_dense max=1.49e-08 relL2=1.32e-07
  layer=18 c1=35 c2=35 T=4 zeros=87.6% | dense=73.7 us colw2=59.2 us (1.25x, save 0.41 ms/28L) | vs_dense max=1.49e-08 relL2=1.32e-07 | T1==T4 EXACT(0)
  layer=18 c1=35 c2=35 T=8 zeros=87.5% | dense=139.3 us colw2=114.2 us (1.22x, save 0.70 ms/28L) | vs_dense max=2.98e-08 relL2=1.32e-07
```

## Correctness

Temperature 0, `v47`, `triple-256k`; the coding and file requests from m0027 on both sides. Answers include thinking, final text and tool calls. Each pair kept the same cards, layers and `NCX_R4_EXPERTS`; the last pair set `NCX_R4_EXPERTS=0` on both sides. Token position is not applicable because no pair differed. `hip-colw2` entries are given by physical R9700, not log order.

| Pair | Coding | File | First differing token | hip-colw2 on both sides, R9700 1 / 2 |
| --- | --- | --- | --- | --- |
| `NCX_W2_COLSKIP=0`, drafting on / off | identical, 3,426 tokens | identical, 2,150 tokens | — | no `hip-colw2` lines / no lines |
| MTP overlap off / on | identical, 3,408 tokens | identical, 2,186 tokens | — | `11/11` (+8.78 GiB) / `8/8` (+6.42 GiB) |
| Last-card / 4070 drafter, R4 off | identical, 3,167 tokens | identical, 2,150 tokens | — | `11/11` (+8.78 GiB) / `8/8` (+6.42 GiB) |

The picture was correctly interpreted as `KeyError: 'amount'` in `build_report.py` line 87. Two alternating chats each recalled their own word on both follow-ups. Ctrl+C during decode ended all processes in 0.66 s. Earlier v47 checks, including drafting on/off with the default copy, are in report m0027; these checks do not prove all workloads correct.

## Decode speed, power and energy

Each row uses the `ncx_decode_speed.py` workload, nominal prompt size, temperature, and two requests per fresh start, after warm-up. Main variants have three starts; values separated by `/` are the median of the two rates at each start, in start order, so their spread is visible. `fast` has only one start and is exploratory, not a three-start comparison. Tokens/window and ms/window are pooled over the requests. W values are pooled time-weighted averages for the estimated decode intervals, in 4070 / first R9700 / second R9700 order. J/token is the sum of those three cards' sampled energy divided by decoded tokens, with no idle subtraction. Approximate decode intervals end at client receipt and have the engine-reported decode duration; network and sampling offsets can include a little non-decode time. NVIDIA power was polled about once per second and AMD about five times per second. These are estimates, not direct energy-meter readings. The two `NCX_W2_COLSKIP` settings can produce different answers and thus different acceptance patterns, so speed differences are not isolated causal estimates for the kernel.

`fast` used `--fast --layers 13,15,12`, 4070 drafter, MTP overlap on and R4 off; its copy lines were `12/12` and `8/8`. For the default v47 copy they were `11/11` and `8/8`. Readiness used/free MiB in card order: draft `13509/2435, 15690/16933, 13045/19578`; v47 `13523/2421, 24664/7959, 19617/13006`; no-copy `13523/2421, 15664/16959, 13041/19582`.

| Variant | Size | Temp | tok/s (start medians) | tokens/window | ms/window | W 4070 / R1 / R2 | J/token |
|---|---:|---:|---|---:|---:|---|---:|
| draft | 1k | 0 | 149.6/148.7/149.4 | 2.21 | 14.83 | 90/106/117 | 2.10 |
| draft | 1k | 1 | 165.9/166.7/166.3 | 2.49 | 15.41 | 90/106/117 | 1.94 |
| draft | 20k | 0 | 135.3/135.6/136.1 | 2.13 | 15.73 | 101/103/117 | 2.37 |
| draft | 20k | 1 | 123.7/123.4/124.1 | 1.89 | 15.32 | 94/101/115 | 2.51 |
| draft | 60k | 0 | 132.0/122.9/127.1 | 2.00 | 15.80 | 95/103/116 | 2.48 |
| draft | 60k | 1 | 127.4/129.1/125.9 | 2.05 | 16.18 | 90/104/116 | 2.43 |
| draft | 120k | 0 | 124.0/121.1/123.3 | 1.97 | 16.10 | 93/107/117 | 2.59 |
| draft | 120k | 1 | 118.4/117.0/115.4 | 1.89 | 16.20 | 90/104/116 | 2.65 |
| draft | 200k | 0 | 121.7/119.9/120.7 | 2.08 | 17.25 | 93/109/117 | 2.64 |
| draft | 200k | 1 | 115.4/110.9/114.4 | 1.88 | 16.56 | 88/105/115 | 2.71 |
| v47 | 1k | 0 | 152.9/150.8/156.4 | 2.23 | 14.62 | 90/101/110 | 1.97 |
| v47 | 1k | 1 | 142.9/138.3/127.3 | 1.94 | 14.55 | 87/97/106 | 2.17 |
| v47 | 20k | 0 | 137.3/139.1/140.0 | 2.16 | 15.57 | 106/100/113 | 2.30 |
| v47 | 20k | 1 | 123.7/125.0/125.9 | 1.90 | 15.21 | 94/98/110 | 2.43 |
| v47 | 60k | 0 | 138.5/138.2/137.8 | 2.19 | 15.87 | 103/101/113 | 2.30 |
| v47 | 60k | 1 | 127.6/118.9/126.3 | 1.96 | 15.86 | 91/99/111 | 2.44 |
| v47 | 120k | 0 | 132.6/132.8/132.0 | 2.19 | 16.52 | 90/104/113 | 2.32 |
| v47 | 120k | 1 | 110.6/118.6/118.0 | 1.91 | 16.55 | 90/99/112 | 2.61 |
| v47 | 200k | 0 | 128.1/127.3/127.9 | 2.19 | 17.20 | 87/105/113 | 2.39 |
| v47 | 200k | 1 | 117.0/115.5/116.6 | 1.97 | 16.92 | 89/102/112 | 2.60 |
| no-copy | 1k | 0 | 193.0/186.2/187.4 | 3.02 | 16.51 | 89/109/113 | 1.70 |
| no-copy | 1k | 1 | 178.3/178.5/178.7 | 2.88 | 16.88 | 91/107/115 | 1.83 |
| no-copy | 20k | 0 | 134.8/126.8/133.3 | 2.06 | 15.69 | 102/105/114 | 2.44 |
| no-copy | 20k | 1 | 122.4/116.1/122.9 | 1.93 | 16.08 | 93/104/113 | 2.58 |
| no-copy | 60k | 0 | 130.8/127.5/125.1 | 2.03 | 15.94 | 99/105/114 | 2.48 |
| no-copy | 60k | 1 | 122.0/113.2/116.9 | 1.90 | 16.20 | 90/103/112 | 2.60 |
| no-copy | 120k | 0 | 125.2/114.9/114.7 | 1.99 | 16.89 | 87/106/113 | 2.59 |
| no-copy | 120k | 1 | 121.4/109.4/109.7 | 1.93 | 17.05 | 87/104/112 | 2.68 |
| no-copy | 200k | 0 | 122.2/114.3/115.8 | 1.96 | 16.74 | 85/109/112 | 2.61 |
| no-copy | 200k | 1 | 120.4/117.4/119.6 | 2.08 | 17.45 | 89/108/114 | 2.60 |
| fast | 1k | 0 | 158.3 | 2.09 | 13.25 | 108/114/107 | 2.08 |
| fast | 1k | 1 | 157.8 | 2.19 | 13.92 | 116/116/108 | 2.16 |
| fast | 20k | 0 | 147.0 | 2.12 | 14.50 | 129/113/107 | 2.38 |
| fast | 20k | 1 | 133.5 | 1.94 | 14.56 | 113/111/106 | 2.47 |
| fast | 60k | 0 | 137.8 | 2.06 | 15.01 | 127/115/108 | 2.54 |
| fast | 60k | 1 | 145.8 | 2.12 | 14.70 | 116/120/110 | 2.40 |
| fast | 120k | 0 | 131.6 | 2.04 | 15.51 | 114/115/110 | 2.57 |
| fast | 120k | 1 | 127.4 | 1.97 | 15.50 | 115/118/109 | 2.69 |
| fast | 200k | 0 | 131.1 | 2.15 | 16.42 | 119/123/109 | 2.68 |
| fast | 200k | 1 | 144.9 | 2.26 | 16.00 | 109/121/112 | 2.42 |

**Copy decision:** no general benefit sufficient to justify reserving 15.20 GiB is established. For 120k/temperature 0, the median start rates are 132.6 versus 114.9 tok/s and pooled energy is 2.32 versus 2.59 J/token (copy versus no copy), but the no-copy start rates range 114.7–125.2 and outputs differ. At 1k/temperature 0, no-copy is faster (187.4 versus 152.9 tok/s) with lower estimated energy (1.70 versus 1.97 J/token), and at 200k/temperature 1 the rates and energy overlap closely. The direction is not stable across length or temperature; some differences exceed fresh-start scatter, but the divergent token streams prevent attributing them solely to the copy. A fixed-token/kernel-controlled comparison would be needed for that attribution.

## Prefill

The m0012 prompt was exactly 102,850 tokens, with a different first line on each request so cache reuse was zero. One fresh start per build, three requests each: `draft` 6,612.4 / 6,717.6 / 6,723.0 tok/s (median **6,717.6**); `v47` 7,657.5 / 7,595.6 / 7,746.4 (median **7,657.5**, 14.0% higher). These are three requests within one start per build, not three fresh-start trials. The request times do not identify pure prefill energy precisely enough to report it separately.

## C++ replay and energy

The same m0024 recorded slice: requests 110–182, recorded sampling, own answer length, as-live cache preparation, one fresh start. `v47` completed 73 requests with zero errors; 72 prompt token counts differed from the recording, and preparation is untimed. The engine reported 56,218 tokens in 20,969 windows, **2.68 tokens/window**, 62% draft acceptance, and **291 wide windows** from 45 `E9_WIDE_VERIFY` records. The replay generated 56,291 total tokens; the MTP log excludes short segments without a statistics record.

| Run | Thinking tok/s | Tool-call tok/s | Thinking / tool-call sampled tokens | Timed prefill s | GPU W 4070 / R1 / R2 | J/token |
| --- | ---: | ---: | --- | ---: | --- | ---: |
| m0024 draft | 103.37 | 160.54 | 14,384 / 37,258 | 42.28 | 92.9 / 109.5 / 104.9 | not measured |
| m0028 v47 | 102.62 | 158.11 | 14,879 / 36,512 | 42.24 | 91.5 / 101.9 / 98.2 | 2.99 overall |

Phase figures are sampled `/metrics` totals, not all generated tokens. Both replay rows are single starts with different generated text; no meaningful decode improvement is established. The v47 probe's 168.5 kJ over its whole 577.8 s interval divided by 56,291 generated tokens gives **2.99 J/token**, including warm-up, prefill, untimed preparations and pauses. For an approximate phase-only estimate, the sampled phase intervals were aligned to the first untimed-preparation timestamp, then the three cards' watchdog power samples integrated over those intervals: thinking **2.84 J/token** (14,879 sampled tokens), tool calls **1.94 J/token** (36,512). The phase collector does not save an absolute start time; this alignment is approximate, and phase sampling omits some tokens. Energy for prefill alone cannot be separated reliably here.

| Run | Card | Average W | Max temperature C | Fan RPM avg / peak | Fan % avg / peak |
| --- | --- | ---: | ---: | --- | --- |
| m0024 draft | 4070 | 92.9 | 72 core | unavailable | 30.3 / 36.0 |
| m0024 draft | R9700 1 | 109.5 | 96 hotspot | 1,308 / 2,592 | 26.8 / 52.9 |
| m0024 draft | R9700 2 | 104.9 | 97 hotspot | 1,241 / 2,046 | 27.1 / 43.9 |
| m0028 v47 | 4070 | 91.5 | 70 core | unavailable | 30.3 / 36.0 |
| m0028 v47 | R9700 1 | 101.9 | 96 hotspot | 1,290 / 2,484 | 26.3 / 51.0 |
| m0028 v47 | R9700 2 | 98.2 | 100 hotspot | 1,223 / 2,011 | 26.6 / 42.7 |

Probe averages include warm-up, preparation and pauses, not just decode. NVIDIA hotspot and fan RPM were unavailable. Some AMD power samples exceeded the card's 300 W cap, so individual peaks are not reliable sustained-power claims.

## Safety

`after_run.py` reported normal after every GPU job; no started engine, server or worker remained. Kernel excerpts and guard samples are in the output folder. There were no disallowed amdgpu or NVRM messages. One explicitly allowed message at **20:15:46** reported `svm_range_restore_work [amdgpu] hogged CPU for >10000us 1027 times`; testing continued as instructed. Highest sampled R9700 hotspots were 101 C and 100 C; minimum available RAM 39,551 MiB and maximum swap used 859 MiB. No GPU process was SIGKILLed.
