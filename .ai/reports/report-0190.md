# Report 0190

**Status: Completed, with a correctness warning.** The 1+2 `R=700` replay encountered one non-finite-logits event in a prompt window at position 33,968. The engine dropped its cached state and the server retried successfully; its extra full-prompt read makes the 1+2 on/off prompt averages and reading totals **not comparable**. The four log matches in the generated table refer to that one event and its recovery, not four separate failures. The event's cause is not established by this run. No individual probe code that was correct with the plan off became wrong with it on, including the warm-up rounds; the baseline itself did not answer all codes correctly.

**Recommendation:** keep the feature off by default. For 1+2, do not enable `R=700` until the non-finite event is investigated, despite the probe's speed gains. For 1+1 at 32 GB, `R=700` is a promising opt-in candidate, but the single replay is not sufficient to establish robustness. For simulated 16 GB, keep it off: all tested ratios lost on the weighted probe.

## Probe results

Each setup used one server, five rounds with the first excluded; the tables show median (range) of four, seconds. Each ratio read the same texts behind approximately 50K cached tokens; conversation parking was disabled. The weighted T is the predetermined probe-selection score, not a measured session time. `same answer` compares each complete answer with the plan-off answer for the same text and round. The individually checked codes show no correctness regressions from baseline, even where an answer differs.

## 12: new tokens behind 50K, median (range) of four

| new tokens | as today | ratio 300 | ratio 700 | ratio 2000 |
|---|---:|---:|---:|---:|
| 1,079 | 0.57 s (0.56-0.57) | 0.53 s (0.52-0.56), -7% | 0.56 s (0.56-0.57), -0% | 0.56 s (0.56-0.57), -0% |
| 2,160 | 0.92 s (0.92-0.92) | 0.72 s (0.70-0.73), -22% | 0.71 s (0.71-0.72), -23% | 0.92 s (0.92-0.93), -0% |
| 4,364 | 1.64 s (1.63-1.64) | 1.13 s (1.12-1.13), -31% | 1.07 s (1.07-1.08), -35% | 1.21 s (1.21-1.22), -26% |
| 8,169 | 2.79 s (2.79-2.83) | 1.67 s (1.67-1.68), -40% | 1.64 s (1.64-1.67), -41% | 1.78 s (1.78-1.78), -36% |
| T, weighted | 14.8 s | 10.6 s (-28.6%) | 10.5 s (-29.0%) | 11.9 s (-19.5%) |
| codes right | 79 of 96 | 79 of 96 | 79 of 96 | 79 of 96 |
| same answer as today | 16 of 16 | 16 of 16 | 16 of 16 | 16 of 16 |

reused tokens: 50,918 to 50,926. Choice: ratio 700
chunks used: ratio 300: 512, 768, 1024; ratio 700: 768, 1536, 2048; ratio 2000: 2304, 2816

## 11-32: new tokens behind 50K, median (range) of four

| new tokens | as today | ratio 300 | ratio 700 | ratio 2000 |
|---|---:|---:|---:|---:|
| 1,079 | 0.67 s (0.67-0.68) | 0.68 s (0.67-0.68), +0% | 0.68 s (0.67-0.72), +1% | 0.68 s (0.67-0.68), +1% |
| 2,160 | 1.11 s (1.11-1.11) | 1.10 s (1.10-1.14), -0% | 1.08 s (1.06-1.11), -2% | 1.11 s (1.11-1.12), +0% |
| 4,364 | 1.88 s (1.87-1.88) | 1.72 s (1.70-1.74), -9% | 1.70 s (1.70-1.71), -9% | 1.88 s (1.87-1.88), -0% |
| 8,169 | 3.10 s (3.09-3.10) | 2.77 s (2.73-2.80), -11% | 2.78 s (2.74-2.82), -10% | 2.64 s (2.64-2.65), -15% |
| 13,080 | 4.83 s (4.82-4.83) | 4.08 s (4.08-4.12), -15% | 3.85 s (3.85-3.85), -20% | 3.93 s (3.92-3.93), -19% |
| T, weighted | 17.1 s | 16.1 s (-5.8%) | 16.0 s (-6.2%) | 16.2 s (-5.2%) |
| codes right | 99 of 120 | 99 of 120 | 99 of 120 | 99 of 120 |
| same answer as today | 20 of 20 | 19 of 20 | 20 of 20 | 20 of 20 |

reused tokens: 50,918 to 50,926. Choice: ratio 700
chunks used: ratio 300: 768, 1536, 2048, 2304; ratio 700: 1280, 1536, 2048, 3328; ratio 2000: 4096, 4608

## 11-16: new tokens behind 50K, median (range) of four

| new tokens | as today | ratio 300 | ratio 700 | ratio 2000 |
|---|---:|---:|---:|---:|
| 1,079 | 0.96 s (0.92-0.96) | 0.95 s (0.95-0.97), -0% | 0.96 s (0.95-0.98), +0% | 0.96 s (0.93-0.97), +1% |
| 2,160 | 1.56 s (1.55-1.56) | 1.80 s (1.76-1.83), +15% | 1.61 s (1.56-1.68), +3% | 1.56 s (1.53-1.57), -0% |
| 4,364 | 2.54 s (2.53-2.54) | 2.84 s (2.83-2.88), +12% | 2.85 s (2.81-2.86), +12% | 2.54 s (2.53-2.55), +0% |
| 8,169 | 3.60 s (3.59-3.60) | 4.52 s (4.51-4.56), +26% | 4.53 s (4.51-4.56), +26% | 4.06 s (4.05-4.06), +13% |
| 13,080 | 5.54 s (5.53-5.55) | 9.07 s (9.07-9.08), +64% | 7.03 s (7.02-7.04), +27% | 5.93 s (5.93-5.94), +7% |
| T, weighted | 22.3 s | 25.7 s (+15.3%) | 25.0 s (+12.1%) | 23.3 s (+4.2%) |
| codes right | 99 of 120 | 99 of 120 | 99 of 120 | 99 of 120 |
| same answer as today | 20 of 20 | 20 of 20 | 20 of 20 | 20 of 20 |

reused tokens: 50,918 to 50,926. Choice: as today
chunks used: ratio 300: 768, 1536, 2048, 2304; ratio 700: 1280, 1536, 2048, 3328; ratio 2000: 4096, 4608


## Replay: first live C++ session

One `live-1` replay per variant, `--as-live --length own --sampling recorded`. The setup's probe selected `R=700` for both on variants. Answering was 127.5 tok/s (32 tokens), 0 tokens, 101.6 tok/s (51 tokens), and 0 tokens respectively; too few to compare.

| Run | Prompts, average of all, tok/s | Reading s | New tokens | Thinking tok/s | Tool calls tok/s | Planned reads | Prompt mismatches | Pauses during requests |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 12-off | 2,070 | 28.3 | 58,502 | 106.5 | 154.0 | 0 | 0 | 14 / 5.1 s |
| 12-on | 2,777* | 32.7* | 90,922* | 107.3 | 155.4 | 29 | 0 | 11 / 3.9 s |
| 11-32-off | 1,762 | 33.2 | 58,502 | 98.1 | 134.4 | 0 | 0 | 2 / 0.5 s |
| 11-32-on | 1,898 | 30.8 | 58,502 | 97.7 | 134.7 | 21 | 0 | 3 / 0.5 s |

*The retry after non-finite logits read 32,420 extra tokens; this is not the same prompt work as 12-off, so its prompt figure and reading time do not measure the switch's performance against 12-off. Thinking and tool calls in both setups changed by under 1%, undecided. The 1+1 prompt average improved 7.7%, and its reading time fell 2.4 s, in this one replay.

| Reads by new tokens | Under 1,000: count / time / median | 1,000–3,999 | 4,000 and more |
|---|---:|---:|---:|
| 12-off | 39 / 7.5 s / 0.17 s | 9 / 8.7 s / 0.93 s | 4 / 12.1 s / 3.03 s |
| 12-on* | 39 / 8.0 s / 0.18 s | 8 / 6.3 s / 0.77 s | 5 / 18.4 s / 3.27 s |
| 11-32-off | 39 / 9.6 s / 0.23 s | 9 / 10.2 s / 1.10 s | 4 / 13.4 s / 3.42 s |
| 11-32-on | 39 / 9.6 s / 0.24 s | 9 / 9.5 s / 1.06 s | 4 / 11.7 s / 2.99 s |

Normalized session times from `replay_session.py summary --ref nv`, for the same 84,759 recorded output tokens, were 669, 690*, 772 and 754 s respectively. No `nv` reference run was in this series, so speedup against `nv` is unavailable; the 12-on time also contains the retry and is not comparable. These are one-session figures, not nine-slice medians.

## Configuration and checks

The 1+2 engine reported front layers 0–13, AMD layers 14–31 and 32–47, front MTP, pipeline windows 2, MTP window 16,384. Both 1+1 variants used front layers 0–14 and AMD layers 15–47, front MTP, pipeline windows 0, `--prefill auto:16384`. The 16 GB variant was simulated by reserving 16,550 MiB; its AMD expert cache had 6,369 slots versus 15,530 at 32 GB. Probes used the same `@FILE` ratio switch, with 0 for baseline.

Inputs: `model-iq3_xxs`, `pack-iq3_xxs` and `mtp-rt` in `.ai/DATA.md`; the first recorded live C++ session from report 0183 (`out/handoff-0183/recordings/live-1`). Ctest passed 2/2; pytest passed 167/167; off-is-vanilla passed 13/13, including the final check. Both engines built at `5e8ac8e4e` with no source fixes, using the 0189 build options; loaded HIP and CUDA libraries match the old engines. Seven starts completed, all after-run checks normal, all with `HSA_ENABLE_SDMA=0`. Replays reported zero failed requests and no missing-checkpoint or link errors; the sole observed non-finite event is described above. Probes had no non-finite or checkpoint errors. There were no `hogged CPU` lines; probe-11-32 had two graphics-driver pauses, the other probes none. Across all starts minimum sampled MemAvailable was 5,122 MiB and maximum swap use 946 MiB. No GPU process started by this series remains running. Outputs, full tables and logs are under `out/handoff-0190/`; the old clone was left intact.
