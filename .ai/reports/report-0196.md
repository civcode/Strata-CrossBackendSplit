# Report 0196


## 1+2 (`c3df14-32`), the same request off and on in turn

| | thinking | code | long |
|---|---:|---:|---:|
| ms per window, off | 13.21 | 11.21 | 15.53 |
| ms per window, on | 12.89 | 10.96 | 15.22 |
| **on against off, median (range)** | **-2.4%** (-2.7 to -2.1) | **-2.2%** (-2.4 to -2.1) | **-2.0%** (-2.0 to -1.9) |
| rounds in which on was shorter | 10 of 10 | 10 of 10 | 10 of 10 |
| fresh windows, ms, off / on | 17.56 / 17.09 | 17.94 / 17.48 | 20.11 / 19.67 |
| windows started early, ms, off / on | 7.59 / 7.49 | 8.39 / 8.23 | 8.63 / 8.52 |
| writing, tok/s, off / on | 115.6 / 118.3 | 161.0 / 164.6 | 102.4 / 104.5 |
| rest of the second R9700 before a window, ms, off / on | 6.79 / 6.77 | 4.73 / 4.73 | 8.35 / 8.35 |
| rests of 2 ms and more, off | 70% | 58% | 72% |
| rests of 5 ms and more, off | 57% | 33% | 70% |
| empty kernels per window, on | 6.3 | 4.3 | 7.9 |
| different answers among 10, off / on | 1 / 1 | 1 / 1 | 1 / 1 |
| answers that came with both | 1 | 1 | 1 |
| prompt tokens, tokens written | 103, 1,000 | 68, 1,000 | 186,098, 1,000 |

Verdict by the fixed rule: the option helps (at least 1% shorter in all three texts)


**The predeclared default rule:**

| Criterion | Result |
|---|---|
| Windows at least 1% shorter in all three texts | Holds: −2.4%, −2.2%, −2.0%. |
| Neither replay phase more than 3% slower, means of three | Holds: thinking +1.5%, tool calls +4.7%. |
| Replay J/tok at most 2% higher, means of three | Holds: −0.2%. |
| No errors absent without it | Holds for the reported non-finite, window, link and request checks; driver pauses occur both ways. |

All four points hold in this one-PC session; the rule recommends the option as the 1+2 default. Three texts, one session: not a broader hardware claim. The 2x result is independent of the rule.

| W while writing, all counted requests | cards in use and CPU | J per 1,000 tokens written | by card (busy %) |
|---|---:|---:|---|
| off | 509 | 4,175 | CPU 43; amd:card1:0000:03:00.0 191 (83%); amd:card3:0000:07:00.0 124 (52%); nvidia:0:00000000:04:00.0 152 (50%) |
| on | 523 | 4,201 | CPU 43; amd:card1:0000:03:00.0 196 (84%); amd:card3:0000:07:00.0 130 (52%); nvidia:0:00000000:04:00.0 154 (50%) |

## 1+2, replays of the C++ session

| | off, three runs | on, three runs | on against off | more than 3% and all runs apart |
|---|---:|---:|---:|---|
| thinking, tok/s | 103.8 / 102.2 / 104.9 | 106.3 / 102.9 / 106.3 | +1.5% | no |
| tool calls, tok/s | 152.7 / 151.8 / 151.6 | 158.4 / 160.2 / 159.1 | +4.7% | yes |
| Prompts, average of all, tok/s | 2,032 / 2,181 / 2,167 | 2,176 / 2,184 / 2,070 | +0.8% | no |
| reading, s | 28.2 / 26.3 / 26.4 | 26.3 / 26.2 / 27.7 | -0.8% | no |
| ms per window | 13.43 / 13.61 / 13.49 | 13.19 / 13.02 / 12.93 | -3.4% | yes |
| W, cards in use and CPU | 517 / 516 / 514 | 533 / 532 / 529 | +3.0% | yes |
| J/tok* | 4.15 / 4.21 / 4.18 | 4.21 / 4.15 / 4.16 | -0.2% | no |

| | off-1 | off-2 | off-3 | on-1 | on-2 | on-3 |
|---|---:|---:|---:|---:|---:|---:|
| thinking, tok/s | 103.8 | 102.2 | 104.9 | 106.3 | 102.9 | 106.3 |
| tool calls, tok/s | 152.7 | 151.8 | 151.6 | 158.4 | 160.2 | 159.1 |
| Prompts, average of all, tok/s | 2,032 | 2,181 | 2,167 | 2,176 | 2,184 | 2,070 |
| reading, s | 28.2 | 26.3 | 26.4 | 26.3 | 26.2 | 27.7 |
| new tokens | 57,307 | 57,307 | 57,307 | 57,307 | 57,307 | 57,307 |
| thinking, tokens | 19,201 | 16,268 | 12,797 | 20,471 | 15,292 | 12,518 |
| tool calls, tokens | 30,589 | 27,026 | 24,482 | 28,960 | 29,532 | 24,368 |
| answering, tokens | 22 | 0 | 0 | 0 | 0 | 0 |
| drafts accepted, % | 80.1 | 79.7 | 80.7 | 80.4 | 81.7 | 81.6 |
| expert slots in the log | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 |
| prompt mismatches | 0 | 0 | 0 | 0 | 0 | 0 |
| driver pauses | 13 / 13.9 s | 2 / 6.8 s | 9 / 10.1 s | 7 / 8.7 s | 10 / 9.2 s | 4 / 5.1 s |
| non-finite, window or link errors | 0 | 0 | 0 | 0 | 0 | 0 |
| amd:card1:0000:03:00.0: W (busy %), VRAM peak MiB | 192 (78%), 23,178 | 192 (78%), 23,178 | 190 (77%), 23,178 | 198 (80%), 23,178 | 196 (80%), 23,178 | 196 (79%), 23,178 |
| amd:card3:0000:07:00.0: W (busy %), VRAM peak MiB | 131 (53%), 22,391 | 130 (53%), 22,391 | 130 (52%), 22,391 | 138 (54%), 22,391 | 138 (54%), 22,391 | 138 (54%), 22,391 |
| nvidia:0:00000000:04:00.0: W (busy %), VRAM peak MiB | 151 (49%), 15,625 | 150 (49%), 15,625 | 149 (49%), 15,625 | 153 (50%), 15,625 | 153 (50%), 15,625 | 151 (49%), 15,625 |
| CPU: W (busy %) | 44 (6%) | 44 (6%) | 45 (6%) | 45 (6%) | 45 (6%) | 44 (6%) |
| W, cards in use and CPU | 517 | 516 | 514 | 533 | 532 | 529 |
| J/tok* | 4.15 | 4.21 | 4.18 | 4.21 | 4.15 | 4.16 |
| ms per window | 13.43 | 13.61 | 13.49 | 13.19 | 13.02 | 12.93 |
| rest of the second R9700 before a window, ms | 6.33 | 6.50 | 6.28 | 6.43 | 6.26 | 6.15 |
| rests of 2 ms / 5 ms and more | 64% / 63% | 65% / 63% | 64% / 62% | 65% / 62% | 64% / 61% | 64% / 61% |
| empty kernels | off | off | off | 184,372 | 163,171 | 133,566 |
| amd:card1:0000:03:00.0: fan | 43%, 2,128 RPM | 43%, 2,133 RPM | 43%, 2,098 RPM | 45%, 2,203 RPM | 44%, 2,181 RPM | 43%, 2,125 RPM |
| amd:card3:0000:07:00.0: fan | 32%, 1,476 RPM | 33%, 1,514 RPM | 32%, 1,503 RPM | 35%, 1,608 RPM | 34%, 1,591 RPM | 34%, 1,574 RPM |
| nvidia:0:00000000:04:00.0: fan | 32% | 32% | 32% | 32% | 32% | 32% |

\* The CPU's base draw of 15.2 W (measured idle, no model loaded) is subtracted, because the tokens do not cause it. Cards not in use are not counted.

## Two R9700s without the 4070, the same request off and on in turn

| | thinking | code | long |
|---|---:|---:|---:|
| ms per window, off | 13.41 | 11.43 | 15.82 |
| ms per window, on | 13.25 | 11.37 | 15.57 |
| **on against off, median (range)** | **-1.2%** (-1.5 to -0.8) | **-0.5%** (-0.6 to -0.5) | **-1.5%** (-1.7 to -1.2) |
| rounds in which on was shorter | 10 of 10 | 10 of 10 | 10 of 10 |
| fresh windows, ms, off / on | 16.75 / 16.46 | 17.20 / 16.92 | 19.07 / 18.68 |
| windows started early, ms, off / on | 9.45 / 9.43 | 10.00 / 10.00 | 10.65 / 10.64 |
| writing, tok/s, off / on | 113.4 / 114.8 | 163.5 / 164.3 | 99.7 / 101.3 |
| rest of the second R9700 before a window, ms, off / on | 4.91 / 4.92 | 2.36 / 2.35 | 6.27 / 6.26 |
| rests of 2 ms and more, off | 55% | 21% | 67% |
| rests of 5 ms and more, off | 54% | 20% | 61% |
| empty kernels per window, on | 4.5 | 1.9 | 5.9 |
| different answers among 10, off / on | 1 / 1 | 1 / 1 | 1 / 1 |
| answers that came with both | 1 | 1 | 1 |
| prompt tokens, tokens written | 103, 1,000 | 68, 1,000 | 186,098, 1,000 |

Verdict by the fixed rule: the option does not help enough (not at least 1% shorter in all three texts)

| W while writing, all counted requests | cards in use and CPU | J per 1,000 tokens written | by card (busy %) |
|---|---:|---:|---|
| off | 545 | 4,534 | CPU 42; amd:card1:0000:03:00.0 217 (79%); amd:card3:0000:07:00.0 286 (89%) |
| on | 550 | 4,521 | CPU 43; amd:card1:0000:03:00.0 219 (80%); amd:card3:0000:07:00.0 288 (90%) |

## Stopping in the middle of an answer

| | engine ended after, s | server ended after, s | force-kill wanted | engine ended by itself | tokens before the stop | after-run check |
|---|---:|---:|---|---|---:|---|
| 12-ctrlc | 1.45 | 1.60 | no | yes | 544 | normal |
| 12-close | 1.28 | 1.38 | no | yes | 557 | normal |
| 11-ctrlc | 1.94 | 3.39 | no | yes | 508 | normal |
| 11-close | 1.75 | 3.20 | no | yes | 490 | normal |

## First, interrupted AB start (not part of the rule)

| | thinking |
|---|---:|
| ms per window, off | 13.19 |
| ms per window, on | 12.87 |
| **on against off, median (range)** | **-2.4%** (-2.6 to -2.1) |
| rounds in which on was shorter | 10 of 10 |
| fresh windows, ms, off / on | 17.54 / 17.07 |
| windows started early, ms, off / on | 7.59 / 7.49 |
| writing, tok/s, off / on | 115.6 / 118.3 |
| rest of the second R9700 before a window, ms, off / on | 6.79 / 6.77 |
| rests of 2 ms and more, off | 70% |
| rests of 5 ms and more, off | 57% |
| empty kernels per window, on | 6.3 |
| different answers among 10, off / on | 1 / 1 |
| answers that came with both | 1 |
| prompt tokens, tokens written | 103, 1,000 |

Verdict by the fixed rule: none, not all three texts have their 10 rounds


The first AB start was invalid for code because the model card supplied a repetition penalty and the engine decoded serially; the test was corrected to send zero and a full new AB was planned before its results. The earlier configuration tries stopped on ROCm discovery and a CMake generator mismatch; the original incomplete directory was retained. The corrected Ninja HIP build succeeded. Its complete options diff against 0191 showed only the CMAKE_HIP_COMPILER cache type (STRING versus FILEPATH), with the same compiler value. CPU checks: ctest 2/2; pytest 179 passed, 2 skipped without regex; virtual-environment server-stop tests 4/4; off-is-vanilla 13/13.

## Session, conditions and limits

The six replays are the first 54 requests of session-0156b, as-live with own length and recorded sampling. Session times for 56,410 recorded written tokens, including pauses, were 466 / 468 / 460 s off and 457 / 449 / 444 s on (off-1 / off-2 / off-3 and on-1 / on-2 / on-3 respectively). The requested `summary --ref nv` had no NV reference in this fixed series, so a speedup against NV is unavailable. Answering was 87.6 tok/s for 22 tokens in off-1 and zero tokens in the other five; it is not compared. Replay J/tok is inflated relative to live sessions because replays write fewer tokens while reading as much. RAM, motherboard and PSU losses are excluded.

The engine reported 14 front layers, HIP layers 14–31 and 32–47, two pipeline windows, context 262144 and MTP drafter on the CUDA front stage for 1+2; 1+1 uses serial windows and 2x uses the two AMD cards without a front stage. The 1+1 32 GB test is simulated. The pack, IQ3_XXS GGUF, MTP drafter and session-0156b are the corresponding entries in `.ai/DATA.md`. All configurations and GPU processes used HSA_ENABLE_SDMA=0.

All twelve planned runs completed; all after-run checks were normal. All replay prompt mismatches and recorded non-finite, window and link errors were zero. There were no failed requests reported. The AB engine logs recorded one GPU pause of 9.060 s for 1+2 and three pauses of 0.123, 0.111 and 0.121 s for 2x; replay pause counts and times are in the table. The engine and server ended without a forced kill in every stop test; no started engine or server remained. Run artifacts, logs and full tables are in `out/handoff-0196/`.
