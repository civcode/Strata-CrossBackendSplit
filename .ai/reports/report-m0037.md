# Report m0037 — quiet mode with awake cards

**Yes:** the fitted quiet-mode window at 180k tokens was shorter with the 1 ms keep-awake setting by **0.83 / 0.83 / 0.82 ms for thinking** and **0.75 / 0.79 / 0.83 ms for tool calls**, at 2 / 3 / 4 rows respectively. These are fitted replay estimates, not directly matched windows; the answers and overlap conditions remain relevant.

## Agent replay

C++ session, 40 requests from offset 110, recorded sampling, as-live cache, each run's own answers, context 262,144, ISTA-DASLab GSQ-RCO-IQ3_XXS and DMTP5, zero-skip and R4 experts off. All use `--build daily`. Quiet uses layers 14/14/12, last-card drafter and no MTP overlap; `quiet-4070` keeps those layers and puts the drafter on the 4070. `quiet-before` sets `NCX_KEEP_GPU_AWAKE_EVERY_MS=0`; `quiet-awake` and `quiet-4070` set it to 1 on all stages. Fast uses 13/14/13, 4070 drafter, MTP overlap, and the build's default: 1 ms on the AMD cards, off on NVIDIA. Solo uses the first R9700. The sequence is the requested order; 4070 and solo have two starts each, fast has two, quiet before/awake three each.

Power and fan averages cover the replay interval including incremental prefill and gaps; fan cells are **RPM / percent**, 4070 then AMD1 then AMD2. Peak temperatures cover the whole job; NVIDIA reports core temperature. GPU J/tok integrates active cards over the replay excluding untimed cache preparation; for solo it counts only its R9700. Solo has no split timeline, so per-window fields are unavailable. Sound is dB(A) at the meter's location, not source-isolated: the decode column is the median of distinct meter readings between first response token and response end over timed requests; prefill is the median during the approximately 165k-token warm-up request, excluding its first and last second. Warm-up prefill includes request overhead and one generated token, and the intervals are not matched across configurations. The large sound spread and the absence of controlled surroundings prevent a reliable noise comparison.

| Run | tok/s think / tool | tokens/window think / tool | ms/window think / tool | GPU J/tok | W 4070 / AMD1 / AMD2 | peak °C AMD1 / AMD2 / NV core | fans RPM/% 4070 / AMD1 / AMD2 | sound dB(A) decode / prefill |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| quiet-before-1 | 107.17 / 168.00 | 1.87 / 3.42 | 17.31 / 19.96 | 2.39 | 85.2 / 91.6 / 92.1 | 86 / 88 / 73 | 1026/30.9 ; 1378/28.6 ; 1243/27.4 | 41.7 / 51.1 |
| quiet-awake-1 | 110.89 / 171.05 | 1.84 / 3.22 | 16.44 / 18.62 | 2.47 | 87.2 / 95.9 / 97.4 | 91 / 91 / 73 | 1030/30.8 ; 1367/28.1 ; 1240/27.2 | 43.1 / 48.4 |
| quiet-awake-2 | 114.97 / 201.96 | 1.87 / 4.15 | 16.16 / 20.88 | 2.60 | 87.6 / 98.4 / 97.4 | 91 / 95 / 73 | 1026/30.9 ; 1368/28.1 ; 1229/26.9 | 44.7 / 48.9 |
| quiet-before-2 | 152.98 / 162.44 | 2.85 / 3.35 | 18.99 / 20.10 | 2.13 | 86.4 / 95.8 / 96.8 | 93 / 95 / 72 | 1016/30.6 ; 1339/27.4 ; 1220/26.7 | 40.6 / 46.5 |
| quiet-4070-1 | 112.47 / 181.64 | 1.87 / 3.57 | 16.34 / 19.47 | 2.45 | 91.2 / 98.3 / 94.4 | 91 / 93 / 73 | 1037/31.2 ; 1348/27.5 ; 1251/27.3 | 41.7 / 53.5 |
| solo-1 | 115.27 / 179.30 | — / — | — / — | 2.50 | 6.7 / 243.6 / 13.3 | 96 / 46 / 42 | 0/0.0 ; 2807/56.1 ; 1115/24.7 | 52.0 / 47.9 |
| quiet-before-3 | 107.28 / 171.45 | 1.87 / 3.53 | 17.29 / 20.49 | 2.41 | 84.6 / 91.6 / 92.4 | 90 / 88 / 73 | 1028/30.9 ; 1348/27.9 ; 1279/28.1 | 43.5 / 53.8 |
| quiet-awake-3 | 113.88 / 179.35 | 1.87 / 3.50 | 16.29 / 19.37 | 2.42 | 86.4 / 97.3 / 102.7 | 93 / 97 / 72 | 1018/30.6 ; 1341/27.5 ; 1274/27.8 | 42.4 / 45.1 |
| quiet-4070-2 | 116.07 / 174.94 | 1.91 / 3.39 | 16.36 / 19.10 | 2.47 | 91.7 / 98.7 / 95.0 | 96 / 98 / 72 | 1017/30.5 ; 1426/29.0 ; 1221/26.6 | 39.9 / 42.8 |
| solo-2 | 113.11 / 181.87 | — / — | — / — | 2.54 | 6.6 / 239.9 / 14.0 | 100 / 63 / 43 | 0/0.0 ; 2890/57.6 ; 1120/24.7 | 52.3 / 49.0 |
| fast-1 | 120.34 / 200.39 | 1.54 / 2.44 | 12.64 / 11.67 | 2.88 | 131.3 / 127.1 / 106.6 | 95 / 92 / 72 | 1062/32.1 ; 1456/29.8 ; 1429/31.1 | 43.2 / 49.7 |
| fast-2 | 119.82 / 206.42 | 1.53 / 2.51 | 12.73 / 11.66 | 2.87 | 129.7 / 125.2 / 109.6 | 99 / 105 / 72 | 1067/32.1 ; 1550/31.5 ; 1341/29.0 | 43.2 / 44.0 |

Equal-run spread in tok/s, thinking / tool: quiet-before **107.17–152.98 / 162.44–171.45**; quiet-awake **110.89–114.97 / 171.05–201.96**; quiet-4070 **112.47–116.07 / 174.94–181.64**; solo **113.11–115.27 / 179.30–181.87**; fast **119.82–120.34 / 200.39–206.42**. The quiet-before-2 thinking result is an outlier: one request hit the 8,192-token thinking budget and produced 8,206 reasoning stream chunks, so its 152.98 tok/s should not be treated as representative hardware throughput. Its effect on the mean is large. Answers vary across runs.

### Equal-row fits at 180,000 tokens

Separate least-squares fit per run and phase, `ms = intercept + row_coefficient*(rows−1) + length_coefficient*(position−180000)/100000`; only timed windows of up to 8 rows. Positions are roughly 166k–200k; length slope is weakly constrained. Cells are fitted **2 / 3 / 4-row ms**, not directly matched windows. Fast includes both overlapped and non-overlapped windows and their proportions vary; text can also affect the fit.

| Run | Thinking, 2 / 3 / 4 rows | Tool calls, 2 / 3 / 4 rows |
|---|---:|---:|
| quiet-before-1 | 15.65 / 17.43 / 19.21 | 15.48 / 17.16 / 18.84 |
| quiet-awake-1 | 14.98 / 16.76 / 18.55 | 14.51 / 16.20 / 17.88 |
| quiet-awake-2 | 14.70 / 16.47 / 18.23 | 14.95 / 16.55 / 18.14 |
| quiet-before-2 | 15.72 / 17.40 / 19.08 | 15.59 / 17.27 / 18.94 |
| quiet-4070-1 | 14.65 / 16.37 / 18.10 | 14.50 / 16.24 / 17.98 |
| quiet-before-3 | 15.58 / 17.40 / 19.21 | 15.35 / 17.08 / 18.82 |
| quiet-awake-3 | 14.77 / 16.52 / 18.27 | 14.71 / 16.39 / 18.08 |
| quiet-4070-2 | 14.65 / 16.45 / 18.24 | 14.60 / 16.35 / 18.10 |
| fast-1 | 12.57 / 13.91 / 15.25 | 10.67 / 11.59 / 12.51 |
| fast-2 | 12.63 / 14.19 / 15.76 | 10.59 / 11.54 / 12.48 |

Quiet-before → quiet-awake mean fit: thinking **15.65 / 17.41 / 19.17 → 14.82 / 16.58 / 18.35 ms**; tools **15.47 / 17.17 / 18.86 → 14.72 / 16.38 / 18.03 ms**. At 2 rows the quiet-before/awake per-run ranges are 15.58–15.72 / 14.70–14.98 ms thinking and 15.35–15.59 / 14.51–14.95 ms tool; at 4 rows 19.08–19.21 / 18.23–18.55 and 18.82–18.94 / 18.08–18.14 ms respectively.

## Against one R9700

| Configuration | Thinking mean / range tok/s | Tool calls mean / range tok/s |
|---|---:|---:|
| Solo R9700, two runs | 114.19 / 113.11–115.27 | 180.59 / 179.30–181.87 |
| Quiet awake, three runs | 113.25 / 110.89–114.97 | 184.12 / 171.05–201.96 |
| Quiet awake, 4070 drafter, two runs | 114.27 / 112.47–116.07 | 178.29 / 174.94–181.64 |
| Fast, two runs | 120.08 / 119.82–120.34 | 203.40 / 200.39–206.42 |

Relative to the solo mean, quiet awake is −0.8% / +2.0%, quiet-4070 is +0.1% / −1.3%, and fast is +5.2% / +12.6% (thinking / tool calls). The recorded tasks are the same but generated answers differ; two-run ranges and the lack of phase-specific solo windows limit conclusions. Solo ran at roughly 240–244 W on its active card; three-card totals and noise appear in the table.

## Correctness, actual keep-awake work, and post-answer rest

| Temperature 0 comparison | Coding request | 199,936-token prompt, 800 generated tokens |
|---|---|---|
| Quiet daily, keep-awake 0 vs 1 | Identical | Identical |
| Fast daily vs fast awake build | Identical | Identical |

With `NCX_STAGE_TIMES=1`, the first logged window interval produced the following counters. A zero is inferred where the stage logged its windows but did not print the nonzero-only empty-kernel line. Stage 0 is 4070, stage 1 first R9700, stage 2 host R9700. The fast worker and host counters cover different logged intervals because their reset/report times differ; they are not paired windows.

| Setting | Stage 0: empty / windows (per window) | Stage 1: empty / windows (per window) | Stage 2: empty / windows (per window) |
|---|---:|---:|---:|
| Quiet, before | 0 / 967 (0) | 0 / 967 (0) | 0 / 967 (0) |
| Quiet, awake | 12,344 / 964 (12.81) | 10,580 / 964 (10.98) | 9,089 / 964 (9.43) |
| Fast daily, default | 0 / 2,692 (0) | 7,672 / 2,692 (2.85) | 3,771 / 1,702 (2.22) |

Each quiet server stayed idle after its long answer. Mean power from **5 to 25 seconds** after the answer, 79–80 quarter-second probe samples per card:

| Setting | R9700-1 | R9700-2 |
|---|---:|---:|
| Quiet, before | 14.99 W | 16.00 W |
| Quiet, awake | 15.42 W | 16.37 W |

This supports that the cards return to idle in these two trials; it does not establish a precise sub-watt difference.

## Builds and safety

Both new Release builds report `0.1.99-bb198fed3f36`, protocol 12, HIP gfx1201 and CUDA sm_89. `check_off_is_upstream.py` passed; `test_nano.py` and `test_ncx_tools.py` passed (34 tests); fake-GPU `exact`, `server` and `write_ahead` passed sequentially. Nano defaults and all other builds were left unchanged; no engine repair.

The user instructed “The hardware budget of this handoff is 70 minutes on the cards; it replaces the 30 minutes of the project file.” The increased hardware exposure was the risk. Conservative accounting including process setup and shutdown but excluding cooling was approximately **53.1 minutes**. All requested runs completed.

The user subsequently instructed: “no more cooling breaks between runs. Start each run as soon as the one before has ended and its checks are done.” This overrides the handoff's cooling rule; the risk is less thermal recovery. `quiet-before-3` had already had its two-minute cooling period when that instruction arrived. Starting with **quiet-awake-3**, no deliberate cooling break was taken; the limits stayed in force. The user interruption also ended the serial supervisor while `quiet-before-3` was running. The independent telemetry probe remained active, but the automatic thermal/kernel stop was briefly absent until a replacement watchdog attached. That run completed and shut down cooperatively; its saved temperature samples and kernel journal showed no safety symptom, and its after-run check was normal. Its results are retained with this monitoring-gap limitation.

All GPU jobs used `HSA_ENABLE_SDMA=0`; no GPU process was SIGKILLed, and there was no sudo or card/driver setting change. Apart from the supervisor gap noted above, automatic temperature and kernel-log monitoring was active; all after-run checks found devices present, no remaining engine/server and no abnormal kernel errors. No new amdgpu/NVRM message or permitted CPU-hog notice appeared in the checked intervals. Highest sampled hotspots were **100 / 105 °C** on the R9700s; NVIDIA core reached **75 °C**. Final device/process check was normal. Raw outputs, private replay files, telemetry, analysis and kernel logs remain in `out/handoff-m0037/`.
