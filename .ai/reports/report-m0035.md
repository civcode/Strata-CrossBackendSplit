# Report m0035 — search and wake-up

**No, not yet:** the repaired search passed the requested correctness checks, and with `--fast` the three-run mean was 116.62 versus 111.35 thinking tok/s (+4.7%); tool calls were 193.05 versus 198.97 tok/s (−3.0%, within the old runs’ spread). Fitted windows are shorter, but differing answers confound end-to-end speed and the AMD wake-up diagnostic failed; this is not enough to recommend a default on all cards. No kernel was selected or changed in this handoff.

## Replay: old and new

Recorded C++ session, 40 requests from offset 110, as-live cache, recorded sampling, each run's own answers, context 262,144, ISTA-DASLab GSQ-RCO-IQ3_XXS and DMTP5 drafter, zero-skip and R4 experts off. Fast: 13/14/13 layers, drafter 4070, overlap on and one guess; quiet: 14/14/12 and last-card drafter. Old is `NCX_IDX_MMA=0`; new is the build default. Each job cooled at least 121 seconds before start. Timeline averages cover timed requests; solo has no split timeline. GPU J/tok integrates active cards during replay excluding untimed cache preparation. Power includes replay prefill and gaps, and solo's inactive-card power is shown but excluded from its J/tok. Peaks are whole-job sampled temperatures; NVIDIA is core, not hotspot.

| Run | tok/s think / tool | tokens/window think / tool | ms/window think / tool | GPU J/tok | W 4070 / AMD1 / AMD2 | peak °C AMD1 / AMD2 / NVIDIA core |
|---|---:|---:|---:|---:|---:|---:|
| fast-old-1 | 113.73 / 225.66 | 1.56 / 3.01 | 13.62 / 13.36 | 3.20 | 127.3 / 114.4 / 103.0 | 88 / 90 / 73 |
| fast-new-1 | 114.08 / 203.21 | 1.53 / 2.58 | 13.31 / 12.44 | 2.87 | 128.2 / 121.2 / 104.7 | 90 / 93 / 74 |
| fast-new-2 | 117.69 / 185.99 | 1.54 / 2.32 | 13.04 / 11.88 | 2.89 | 126.6 / 119.3 / 104.9 | 90 / 92 / 73 |
| fast-old-2 | 111.30 / 189.36 | 1.53 / 2.55 | 13.63 / 13.14 | 3.11 | 129.8 / 120.5 / 107.4 | 94 / 96 / 73 |
| fast-new-3 | 118.08 / 189.96 | 1.56 / 2.37 | 13.12 / 12.02 | 2.92 | 128.2 / 120.3 / 104.0 | 92 / 95 / 74 |
| fast-old-3 | 109.02 / 181.89 | 1.51 / 2.36 | 13.74 / 12.66 | 3.17 | 132.6 / 123.9 / 107.4 | 92 / 96 / 74 |
| quiet-old | 103.14 / 160.22 | 1.86 / 3.48 | 17.79 / 21.53 | 2.59 | 86.8 / 95.3 / 94.0 | 91 / 92 / 74 |
| quiet-new | 106.07 / 175.56 | 1.86 / 3.61 | 17.31 / 20.41 | 2.42 | 85.8 / 92.8 / 93.8 | 89 / 96 / 73 |
| solo-new-1 | 113.11 / 188.89 | — / — | — / — | 2.22 | 6.7 / 254.2 / 13.2 | 96 / 46 / 42 |
| solo-new-2 | 114.13 / 200.07 | — / — | — / — | 2.31 | 7.3 / 240.7 / 13.0 | 97 / 35 / 44 |

Fast old ranges: 109.02–113.73 thinking, 181.89–225.66 tool tok/s; new ranges: 114.08–118.08, 185.99–203.21. Means differ by +5.27 and −5.92 tok/s, respectively; the tool difference is far inside the old 43.77 tok/s spread. Old/new mean GPU J/tok: 3.16/2.89, but generated text differs. Quiet has just one run per variant and solo two; do not treat those differences as controlled speedups.

### Equal-row fit at 180,000 tokens

Separate least-squares fits per run and phase, `ms = intercept + row_coefficient*(rows−1) + length_coefficient*(position−180000)/100000`; only rows ≤8, timed windows, position roughly 166k–198k. Cells are fitted **2 / 3 / 4-row ms**, not directly matched windows. Fast includes overlapped and non-overlapped windows and varying proportions. Length slope is weakly constrained.

| Run | Thinking, 2 / 3 / 4 rows | Tool calls, 2 / 3 / 4 rows |
|---|---:|---:|
| fast-old-1 | 13.44 / 15.31 / 17.18 | 11.87 / 12.87 / 13.86 |
| fast-new-1 | 13.15 / 14.87 / 16.58 | 11.13 / 12.12 / 13.12 |
| fast-new-2 | 13.02 / 14.65 / 16.28 | 11.06 / 12.00 / 12.93 |
| fast-old-2 | 13.50 / 15.70 / 17.89 | 11.70 / 12.86 / 14.03 |
| fast-new-3 | 13.06 / 14.45 / 15.85 | 11.16 / 12.03 / 12.90 |
| fast-old-3 | 13.69 / 16.02 / 18.34 | 11.59 / 12.71 / 13.84 |
| quiet-old | 16.08 / 18.30 / 20.51 | 16.10 / 18.20 / 20.30 |
| quiet-new | 15.70 / 17.41 / 19.13 | 15.52 / 17.19 / 18.86 |

Fast new versus old mean fit saves approximately 0.47 / 1.02 / 1.57 ms at 2 / 3 / 4 rows for thinking, and 0.60 / 0.77 / 0.93 ms for tool calls. Equal-row fit is less dependent on text than aggregate tok/s, but is still observational.

## Wake-up ladder

The AMD diagnostic **did not measure the intended latency**: the host polling loop reached its hard-coded 100,000 µs timeout on essentially every rung, including no rest. The subsequent synchronization returned around 100,440 µs. This is not evidence that the kernel actually ran for 100 ms. Static code inspection: the kernel uses an ordinary store to host-allocated memory, with no explicit system-scope fence, and polling is before stream synchronization; visibility/coherency is a possible cause, not proven. `block` in the command uses the driver's default wait rather than explicitly setting a blocking scheduling flag. `HSA_ENABLE_INTERRUPT=0` also timed out. No threshold, effective pre-wake lead time, periodic interval, or card-versus-wait explanation can be determined on AMD from these results. The card responded and the journal was normal after each run; no kernel repair was attempted.

The following is the **spin** result, two runs, each cell `ran / returned` with run ranges. NVIDIA's first 0.1 ms rest is already 14/15 µs versus 4/5 µs at zero; all tested intervals and pre-wake leads remained 14/15 µs. Its driver-default runs likewise showed 4/5 at zero and 14/15 elsewhere. Two runs per mode on every card and the extra AMD interrupt run are in the local archive.

| Mode | ms | First R9700 ran / returned, µs | 4070 ran / returned, µs |
|---|---:|---:|---:|
| rest | 0.0 | 90598–90865 / 90621–90888 | 4 / 5 |
| rest | 0.1 | 100000 / 100442–100446 | 14 / 15 |
| rest | 0.2 | 100000 / 100443–100446 | 14 / 15 |
| rest | 0.5 | 100000 / 100443–100447 | 14 / 15 |
| rest | 1.0 | 100000 / 100437–100448 | 14 / 15 |
| rest | 2.0 | 100000 / 100441–100446 | 14 / 15 |
| rest | 3.0 | 100000 / 100441–100446 | 14 / 15 |
| rest | 5.0 | 100000 / 100441–100444 | 14 / 15 |
| rest | 8.0 | 100000 / 100445–100447 | 14 / 15 |
| rest | 12.0 | 100000 / 100443–100447 | 14 / 15 |
| rest | 20.0 | 100000 / 100446–100447 | 14 / 15 |
| rest | 50.0 | 100000 / 100445–100448 | 14 / 15 |
| wake before end | 0.2 | 100000 / 100446–100451 | 14 / 15 |
| wake before end | 0.4 | 100000 / 100444–100450 | 14 / 15 |
| wake before end | 0.6 | 100000 / 100444–100447 | 14 / 15 |
| wake before end | 1.0 | 100000 / 100446–100449 | 14 / 15 |
| wake before end | 2.0 | 100000 / 100446–100447 | 14 / 15 |
| wake before end | 4.0 | 100000 / 100444–100447 | 14 / 15 |
| wake before end | 6.0 | 100000 / 100443–100446 | 14 / 15 |
| periodic | 0.25 | 100000 / 100447–100450 | 14 / 15 |
| periodic | 0.50 | 100000 / 100444–100448 | 14 / 15 |
| periodic | 1.00 | 100000 / 100446–100449 | 14 / 15 |
| periodic | 2.00 | 100000 / 100444–100448 | 14 / 15 |
| periodic | 4.00 | 100000 / 100444–100448 | 14 / 15 |

AMD0 power sampled at ~10 Hz during the approximate last 20 seconds of its first spin run (which includes the periodic table and timeout polling): median 15 W, mean 15.1 W. During the separate NVIDIA rest-ladder run when AMD0 was inactive, AMD0 averaged 10.9 W. These are not controlled matched idle/keepalive phases; the AMD timeout and asynchronous power reporting make any keepalive power attribution unreliable.

## Correctness

`idxbench`: all reported `ok`, all new ways had zero rows with different bits across windows; on each R9700 new ways 2 and 3 matched new 1 bit-for-bit. Each cell below shows overall status and, on AMD, the number of equal-bit checks.

| Card | 20,000 | 182,000 | 250,000 |
|---|---|---|---|
| R9700-1 | ok; 2/2 equal | ok; 2/2 equal | ok; 2/2 equal |
| R9700-2 | ok; 2/2 equal | ok; 2/2 equal | ok; 2/2 equal |
| 4070 | ok; n/a | ok; n/a | ok; n/a |

| Pair, temperature 0 | Coding request | ~200k prompt, up to 800 generated tokens |
|---|---|---|
| Fast, drafting on / off | Identical | Identical |
| Fast, overlap MTP on / off, same cards and drafter | Identical | Identical |

The long prompt had 199,936 tokens and each run generated 800 tokens. The long-context fact suite got **20/20**. These checks do not prove every possible prompt or GPU model.

## The solo yardstick

| Solo run | Thinking / tool tok/s | Sampled thinking tokens | All-request emitted / window | MTP accepted / drafted | History lookup accepted / drafted |
|---|---:|---:|---:|---:|---:|
| m0031 | 108.83 / 166.28 | 8,779 | 2.51 | 8,856 / 14,507 | 5,187 / 8,168 |
| m0033 | 165.64 / 175.44 | 15,073 | 3.32 | 7,586 / 13,393 | 12,603 / 15,972 |
| m0035 solo 1 | 113.11 / 188.89 | 8,242 | 2.65 | 7,949 / 14,140 | 5,800 / 8,894 |
| m0035 solo 2 | 114.13 / 200.07 | 6,482 | 2.59 | 5,513 / 9,830 | 4,087 / 6,159 |

Thinking token counts are the phase sampler's counted tokens, not the full generated-token count. Emitted/window and acceptance counts are **all-request** engine counters, not phase-specific; the solo logs do not provide a phase-tagged window timeline or the number of history-lookup windows, so phase-specific tokens/window, accepted guesses and copied-window counts cannot be reconstructed. In m0033, one nearly all-thinking request produced 8,206 reasoning stream chunks and hit the 8,192-token thinking budget. Its main engine segment emitted 8,191 tokens in 1,035 windows (7.91/window), with 7,150/7,152 history-lookup draft tokens accepted and only two MTP-used windows. This unusually long, highly copy-accepted segment materially explains the 165.64 tok/s aggregate; it is not a stable hardware yardstick. Whether the text repeated itself rather than matching prior prompt/history cannot be checked: the replay logs did not save generated text. No answer is reproduced here.

Against the mean of the two new solo runs (113.62 / 194.48 tok/s), fast-new mean is +2.6% / −0.7%; quiet-new is −6.6% / −9.7%. Answers differ, so these are descriptive comparisons, not matched-work gains. Solo peak AMD1 was 96–97 °C; fast and quiet exercise all three cards and draw more combined power.

## Build and safety

**Status: Partial.** All requested runs completed, but the AMD wake-up questions and the solo phase-specific window breakdown remain unresolved for the measurement and logging limitations described above.

Both `keys3` Release builds: `0.1.99-5ed40bf1ad23`, protocol 12, HIP gfx1201 and CUDA sm_89. `check_off_is_upstream.py` passed; `test_nano.py` and `test_ncx_tools.py` passed (32 tests); fake-GPU `exact` and `server` groups passed. Builds and tests did not touch other builds. Nano defaults were not changed.

The user instructed “Hardware budget: 110 minutes,” overriding the 30-minute project default for this handoff; longer exposure was the risk. Every GPU process used `HSA_ENABLE_SDMA=0`. Jobs ran sequentially, with automatic temperature and kernel-log monitoring, and an interlock against server SIGKILL. No GPU process was SIGKILLed, no sudo or card/driver settings were changed. Highest sampled R9700 hotspots across the handoff were 97 °C and 96 °C; NVIDIA core reached 74 °C. All after-run checks found devices present and no remaining engine/server; no new amdgpu/NVRM message or permitted CPU-hog notice appeared. The kernel journal was used without sudo. Raw outputs, telemetry, private replay inputs and responses, analysis, and per-run kernel logs remain in `out/handoff-m0035/`.
