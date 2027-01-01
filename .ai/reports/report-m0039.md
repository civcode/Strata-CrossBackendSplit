# Report m0039

**Provisional choices: fast 9/16/15 and quiet 10/16/14.** Against 9/18/13, fast changed thinking/tool speed from 87.95/200.92 to 87.14/223.99 tok/s, power from 78.4/170.4/116.0 to 73.3/163.3/130.0 W, and decode sound from 42.4 to 40.0 dB(A); quiet changed speed from 82.51–84.76/165.57–170.67 to 81.55/147.06 tok/s, power from 60.6–60.7/115.0–115.7/115.3–115.7 to 61.9/108.2/113.9 W, and pooled decode sound from 40.7 to 36.7 dB(A), in 4070/R9700-1/R9700-2 order. These are descriptive single-sweep comparisons, not established speed or noise improvements: the sound background varied, and the requested settling and measurement duration could not be established as described below.

## Settling and scope

For each m0038 replay, time starts with its warm-up. At half-second points, the trailing 20-second mean of power and fan RPM was compared with the last-minute mean for each card. A time is reported only if **all later sampled windows** stay within 5% on all six series. NVIDIA fan RPM is from the NVML sidecar. “Not observed” means no such time before the replay ended, not that it never settles.

| m0038 replay | Settling time | Replay elapsed |
|---|---:|---:|
| IQ fast | not observed | 200.1 s |
| IQ quiet | 200.0 s | 202.0 s |
| UD fast 1 | 239.5 s | 242.7 s |
| UD fast 2 | 226.0 s | 237.1 s |
| UD quiet 1 | not observed | 261.8 s |
| UD quiet 2 | 288.0 s | 291.5 s |

None settled within three minutes, so the handoff's fallback is **T = 240 s**. For the sweep's decode-only measurements, 180 s from replay start is used as the fallback cutoff, leaving at most the intended final minute; it is **not evidence that the hardware had actually settled**. All m0038 recordings stop at 40 timed requests, so their times cannot establish the smallest limit beyond 40. The sweep used an extrapolated common limit of **42**, while the quiet references necessarily contain only 40. Actual replay durations including warm-up were F0 249.9, F1 236.5, F2 238.6, Q1 247.0 and Q2 224.5 s: **F1, F2 and Q2 did not reach T**, and the references do not cover the same full request slice. This is a material limitation, not a completed 240-second measurement. No engine build was made; both requested Python test files passed, 37 tests.

## Sweep

Context 262,144, `daily`, UD-Q4_K_XL, DMTP5, zero-skip and R4 experts off. Replay starts at 110, recorded sampling, as-live cache, own answers. The power, fan and sound columns use only decode intervals after the 180-second fallback cutoff; the prefill sound is separate. Speed is from phase samples after the cutoff. The window columns are independent linear fits at three rows and 180,000 tokens, thinking/tool calls; the observed late-run positions are generally above 180,000, so these are extrapolations. J/tok integrates all cards over complete decode intervals after the cutoff and divides by their generated tokens. Whole-job peaks are R9700 hotspots and NVIDIA core. Sound is median dB(A) at the meter, not source-isolated. Prefill is one uncached request of 193,261 tokens for each new run; the m0038 reference used 193,857. The two reference runs share that single prior prefill measurement; no corresponding long-prompt sound was recorded.

| Run, layers, drafter | tok/s think / tool | fitted ms/window think / tool | 196K prefill tok/s | GPU J/tok | W NV / AMD1 / AMD2 | fans RPM (%) NV / AMD1 / AMD2 | peak °C AMD1 / AMD2 / NV | sound dB(A) decode / prefill | 4070 free at end GiB |
|---|---:|---:|---:|---:|---|---|---|---|---:|
| F0, 9/18/13, 4070 | 87.95 / 200.92 | 17.60 / 16.41 | 6043 | 2.92 | 78.4 / 170.4 / 116.0 | 1001 (30.0) / 1757 (36.4) / 1162 (25.7) | 98 / 90 / 67 | 42.4 / 49.0 | 2.21 |
| F1, 9/16/15, 4070 | 87.14 / 223.99 | 16.81 / 13.66 | 6450 | 2.60 | 73.3 / 163.3 / 130.0 | 1001 (30.0) / 1616 (33.1) / 1141 (24.9) | 100 / 100 / 63 | 40.0 / 48.0 | 2.21 |
| F2, 9/15/16, 4070 | 89.11 / 205.29 | 17.21 / 15.83 | 6866 | 2.51 | 73.6 / 147.8 / 130.8 | 1001 (30.0) / 1430 (29.0) / 1462 (31.9) | 101 / 104 / 64 | 38.7 / 47.6 | 2.21 |
| Q1, 10/17/13, AMD2 | 81.53 / 189.48 | 21.28 / 21.94 | 6243 | 2.32 | 62.1 / 111.2 / 113.7 | 1001 (30.0) / 1206 (24.7) / 1123 (24.7) | 100 / 95 / 66 | 36.9 / 48.7 | 2.77 |
| Q2, 10/16/14, AMD2 | 81.55 / 147.06 | 21.93 / 22.54 | 6508 | 2.48 | 61.9 / 108.2 / 113.9 | 1001 (30.0) / 1202 (24.7) / 1133 (24.9) | 100 / 100 / 62 | 36.7 / 48.3 | 2.78 |
| m0038 quiet 1, 9/18/13, AMD2 | 82.51 / 170.67 | 21.67 / 21.92 | 5973 | 2.44 | 60.7 / 115.7 / 115.7 | 1001 (30.0) / 1220 (24.9) / 1155 (25.3) | 94 / 94 / 64 | 36.9 / — | — |
| m0038 quiet 2, 9/18/13, AMD2 | 84.76 / 165.57 | 20.98 / 21.88 | 5973 | 2.51 | 60.6 / 115.0 / 115.3 | 1001 (30.0) / 1246 (25.5) / 1196 (26.0) | 98 / 94 / 67 | 44.8 / — | — |

Free memory is the engine's approximately 15.57 GiB usable 4070 budget minus the last sampled used memory before the long request finished; it includes desktop use. Decode samples totalled only **33.5 / 37.3 / 28.4 s** after the cutoff for F1/F2/Q2, respectively. All five runs completed 42 requests with zero replay errors; their answers varied.

For the stated selection rule, the mean of thinking and tool fits is 17.01/15.23/16.52 ms for F0/F1/F2. F0 and F2 are over 3% slower than F1, leaving F1. For quiet, the equal-run mean of the two reference fits is 21.61 ms, Q1 is 21.61 and Q2 is 22.23: Q2 is within 3% by **0.11 percentage points**. Pooled reference sound is 40.7 dB(A); Q1 and Q2 are within 1 dB of one another, and Q2's AMD fan difference is 69 RPM versus Q1's 83 RPM. Thus the literal rule picks Q2. Using the faster individual reference run rather than the equal-run layout mean would instead exclude Q2, so the choice is especially fragile. Q1 and Q2 differ by about 2.9% in fitted window time, above the 1% repeat trigger. F3 was omitted to reserve the remaining 30-minute budget for both quiet runs; no repeat was run.

## Timeline: card work per window

Cells are **ms / percent of phase decode time**, thinking then tool calls. The 4070 and its separate drafter are combined; host-local drafting is included on AMD2. Concurrent work can make shares add to more than 100%. These are traced spans, not direct GPU utilization, and use the same post-cutoff decode windows as the fits.

| Run | Thinking: 4070 / AMD1 / AMD2 | Tool calls: 4070 / AMD1 / AMD2 |
|---|---|---|
| F0 | 5.75/33.8% ; 11.66/68.6% ; 8.12/47.8% | 5.54/36.6% ; 11.86/78.2% ; 8.98/59.3% |
| F1 | 5.84/33.9% ; 11.02/64.0% ; 8.84/51.3% | 5.73/35.9% ; 11.49/72.0% ; 10.01/62.7% |
| F2 | 5.77/33.5% ; 10.33/59.9% ; 9.25/53.7% | 5.68/36.1% ; 10.80/68.7% ; 10.37/66.0% |
| Q1 | 3.42/15.6% ; 8.22/37.5% ; 10.14/46.2% | 5.08/17.3% ; 11.49/39.1% ; 12.67/43.1% |
| Q2 | 3.41/15.6% ; 7.95/36.3% ; 10.44/47.6% | 4.14/16.6% ; 9.31/37.3% ; 11.35/45.6% |
| m0038 quiet 1 | 3.06/13.9% ; 8.65/39.3% ; 10.16/46.2% | 4.47/15.2% ; 12.11/41.3% ; 12.61/43.0% |
| m0038 quiet 2 | 3.04/13.7% ; 8.83/39.9% ; 10.13/45.7% | 4.13/14.9% ; 11.48/41.5% ; 11.94/43.2% |

## Safety

Approximately **25.0 GPU-job minutes** were used. Jobs started serially immediately after the previous checks; there were no cooling breaks. Every GPU job used `HSA_ENABLE_SDMA=0`. The detached supervisor monitored all cards and the kernel log throughout, and all after-run checks and the final device/process check were normal. No new amdgpu or NVRM message, including the permitted CPU-hog message, appeared during this handoff. Highest sampled R9700 hotspots were **101/104 °C**, NVIDIA core **67 °C**. No OOM, SIGKILL, sudo, card-setting change or model-file modification occurred. Defaults were not changed. Evidence and private replay output are in `out/handoff-m0039/`.
