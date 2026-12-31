# Report m0036 — keep the cards awake

**Yes:** with `NCX_KEEP_AWAKE_MS=1`, the mean fitted `--fast` window at 180k tokens was shorter by **0.59 / 0.96 / 1.32 ms for thinking** and **0.46 / 0.56 / 0.65 ms for tool calls**, at 2 / 3 / 4 rows respectively. These are fitted replay estimates, not directly matched windows; the measured tok/s of each run is below.

## Rest ladder and choice of X

`restladder spin` on each card, twice, with coherent host allocation and atomic mark. All six returned 0 and no mark timed out. Cells are **ran / returned in µs**; ranges show the two runs. “Wake before end” sends one empty kernel the stated time before the end of a 12 ms rest; “periodic” sends one every stated interval during that rest.

| Mode | ms | R9700-1 ran / returned | R9700-2 ran / returned | 4070 ran / returned |
|---|---:|---:|---:|---:|
| rest | 0.0 | 13 / 28 | 16 / 34 | 4 / 5 |
| rest | 0.1 | 16–17 / 32 | 19 / 37 | 14 / 15 |
| rest | 0.2 | 17–18 / 33 | 19 / 38 | 14 / 15 |
| rest | 0.5 | 21 / 41–42 | 20 / 39 | 14 / 15 |
| rest | 1.0 | 33–34 / 57 | 29 / 48–49 | 14 / 15 |
| rest | 2.0 | 295–296 / 319–320 | 288–290 / 314–315 | 14 / 15 |
| rest | 3.0 | 296–297 / 321 | 291–292 / 317–318 | 14 / 15 |
| rest | 5.0 | 444–445 / 468 | 475–476 / 501–502 | 14 / 15 |
| rest | 8.0 | 443–447 / 467–471 | 476–478 / 502–504 | 14 / 15 |
| rest | 12.0 | 445–446 / 470 | 476–478 / 503–504 | 14 / 15 |
| rest | 20.0 | 446 / 470 | 476–477 / 503 | 14 / 15 |
| rest | 50.0 | 446–447 / 470 | 475–478 / 502–505 | 14 / 15 |
| wake before end | 0.2 | 248–251 / 273–276 | 278–283 / 305–311 | 14 / 15 |
| wake before end | 0.4 | 51 / 76 | 82–83 / 110–111 | 14 / 15 |
| wake before end | 0.6 | 25 / 48–49 | 27 / 53–54 | 14 / 15 |
| wake before end | 1.0 | 29 / 53 | 22–27 / 44–53 | 14 / 15 |
| wake before end | 2.0 | 296–298 / 320–321 | 292 / 318–319 | 14 / 15 |
| wake before end | 4.0 | 294–295 / 318 | 290 / 316 | 14 / 15 |
| wake before end | 6.0 | 445–446 / 469–470 | 477–479 / 503–505 | 14 / 15 |
| periodic | 0.25 | 20–21 / 42–43 | 22 / 45–48 | 14 / 15 |
| periodic | 0.50 | 22 / 43–44 | 24–27 / 48–54 | 14 / 15 |
| periodic | 1.00 | 34 / 58 | 36 / 63 | 14 / 15 |
| periodic | 2.00 | 295–297 / 319–321 | 290–291 / 317–318 | 14 / 15 |
| periodic | 4.00 | 295 / 319 | 289–290 / 316 | 14 / 15 |

On both R9700s the first large delay appears at **2 ms** idle: returned rises from 28/34 µs without rest to about 315–320 µs, then to about 470/503 µs by 5 ms. On the 4070 it rises from 5 to 15 µs by 0.1 ms and remains there in these tests. For a 12 ms rest, sending a wake kernel 0.4–1.0 ms before the end met the 100 µs-over-no-rest criterion on both R9700s; 0.2 ms was too late, and 2 ms or longer was too early in these tests. Periods of **0.25, 0.5 and 1 ms** passed on both AMD cards; 2 and 4 ms did not. The prescribed longest passing period is **X = 1 ms**.

## Agent replay

Six fresh starts, in the requested unset/X/X/unset/unset/X order, with at least 121 seconds of cooling before each. `--fast --build awake`: layers 13/14/13, 4070 drafter, one guess, overlap enabled, context 262,144, ISTA-DASLab GSQ-RCO-IQ3_XXS and DMTP5, zero-skip and R4 experts off. C++ session: 40 requests from offset 110, recorded sampling, as-live cache, each run's own answers. `X` means `NCX_KEEP_AWAKE_MS=1`; unset is the same new build with the setting absent. Engine-process environments were checked at readiness, four per run, including the keep-awake value or its absence; this verifies configuration, not a count of individual keep-awake kernel launches.

GPU energy per token excludes untimed cache preparation. Power and sound are sampled over the replay interval, including prefill and gaps; hotspots are whole-job peaks, NVIDIA reports core temperature. The meter reported A weighting; each sound cell is the median of distinct meter readings during that interval at the meter's location, not a source-isolated GPU noise level.

| Run | tok/s think / tool | tokens/window think / tool | ms/window think / tool | J/tok | W 4070 / AMD1 / AMD2 | peak °C AMD1 / AMD2 / NVIDIA core | sound median dB(A) |
|---|---:|---:|---:|---:|---:|---:|---:|
| unset-1 | 114.86 / 221.92 | 1.54 / 2.76 | 13.29 / 12.32 | 2.93 | 123.1 / 112.3 / 98.5 | 87 / 89 / 73 | 38.8 |
| awake-1 | 116.80 / 201.77 | 1.53 / 2.42 | 12.85 / 11.57 | 2.85 | 126.4 / 120.5 / 105.6 | 89 / 93 / 73 | 39.4 |
| awake-2 | 121.78 / 232.49 | 1.54 / 2.75 | 12.58 / 11.81 | 2.90 | 122.2 / 114.9 / 100.5 | 89 / 89 / 70 | 37.2 |
| unset-2 | 116.42 / 218.57 | 1.54 / 2.73 | 13.20 / 12.23 | 2.71 | 125.8 / 118.5 / 104.7 | 87 / 90 / 71 | 50.5 |
| unset-3 | 113.31 / 197.36 | 1.53 / 2.50 | 13.41 / 12.33 | 2.84 | 124.9 / 117.4 / 101.1 | 90 / 92 / 72 | 47.0 |
| awake-3 | 121.96 / 197.90 | 1.52 / 2.27 | 12.46 / 11.22 | 2.86 | 128.5 / 122.6 / 107.7 | 90 / 93 / 73 | 47.4 |

Unset thinking: 113.31–116.42 tok/s, mean **114.86**; X: 116.80–121.96, mean **120.18**. Unset tool calls: 197.36–221.92, mean **212.62**; X: 197.90–232.49, mean **210.72**. The tool-call difference is inside the equal-run spread. Answers and accepted drafts differ, so tok/s is descriptive rather than a paired proof. Sound medians vary widely across runs (37.2–50.5 dB(A)); do not attribute the variation to keep-awake without controlled acoustic measurements. The meter also recorded high transient levels; the readings do not establish their source.

### Equal-row fits at 180,000 tokens

Separate least-squares fit for each run and phase, `ms = intercept + row_coefficient*(rows−1) + length_coefficient*(position−180000)/100000`; only timed windows of up to 8 rows. Positions are roughly 166k–198k, so the length slope is weakly constrained. Cells are fitted **2 / 3 / 4-row ms**; fast includes both overlapped and non-overlapped windows and their proportions vary. This reduces row-count and length confounding; different text and overlap mix can still affect the fit.

| Run | Thinking, 2 / 3 / 4 rows | Tool calls, 2 / 3 / 4 rows |
|---|---:|---:|
| unset-1 | 13.18 / 15.09 / 17.00 | 11.39 / 12.16 / 12.93 |
| awake-1 | 12.84 / 13.98 / 15.12 | 10.86 / 11.53 / 12.20 |
| awake-2 | 12.47 / 14.00 / 15.52 | 10.80 / 11.67 / 12.53 |
| unset-2 | 13.04 / 14.62 / 16.20 | 11.15 / 11.93 / 12.71 |
| unset-3 | 13.37 / 15.12 / 16.87 | 11.22 / 12.14 / 13.06 |
| awake-3 | 12.51 / 13.98 / 15.46 | 10.72 / 11.37 / 12.01 |

Mean fits, unset → X: thinking **13.20 / 14.94 / 16.69 → 12.61 / 13.99 / 15.37 ms**; tool **11.25 / 12.08 / 12.90 → 10.79 / 11.52 / 12.25 ms**. At 2 rows the per-run fit ranges are 13.04–13.37 vs 12.47–12.84 ms thinking, and 11.15–11.39 vs 10.72–10.86 ms tools. At 4 rows they are 16.20–17.00 vs 15.12–15.52 ms thinking, and 12.71–13.06 vs 12.01–12.53 ms tools.

## Correctness

| Temperature 0, unset vs X | Result |
|---|---|
| Coding request | Identical collected answer, reasoning, finish and tool-call fields |
| Long prompt, 199,936 tokens; 800 generated tokens | Identical collected answer, reasoning, finish and tool-call fields |

## Builds and safety

Both new Release builds report `0.1.99-796fe4760635`, protocol 12, HIP gfx1201 and CUDA sm_89. `check_off_is_upstream.py` passed; `test_nano.py` and `test_ncx_tools.py` passed (32 tests). The fake-GPU `exact` and `write_ahead` groups passed sequentially. No engine was repaired, no other build was modified, and `nano` defaults remain unchanged.

All GPU jobs ran serially with `HSA_ENABLE_SDMA=0`. Automated monitoring covered both R9700 hotspots and memory limits and NVIDIA temperature, plus the kernel journal; the server had a SIGKILL interlock. No GPU process was SIGKILLed. No sudo or card/driver settings were changed. Each job exited and passed device/process/kernel after-run checks. No amdgpu/NVRM message or permitted CPU-hog notice appeared in the checked intervals. Across the handoff the highest sampled AMD hotspots were **92 / 97 °C**, and NVIDIA core **74 °C**. Final device/process check was normal.

The handoff specifies 75 minutes; the project file's stricter 30-minute GPU limit was observed. Conservative accounting including process setup and shutdown but excluding cooling was approximately **24.7 minutes**. All six replays completed. Full numeric outputs, telemetry, trace, private replay files and kernel logs are in `out/handoff-m0036/`.
