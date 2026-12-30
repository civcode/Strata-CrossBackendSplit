# Report m0016

**Status: Stopped (safety).** The kernel logged an `amdgpu` message in the last run. No further GPU runs were started. This is a stop under the Human User's instruction, even though the usual after-run checker returned `normal`: that checker selects kernel errors, while this message was a workqueue warning. No answer differed in the comparisons made. M7 is **not validated** and should remain off.

All GPU runs used `HSA_ENABLE_SDMA=0`. One job ran at a time; the existing server was not running. Evidence is in `out/handoff-m0016/`. Starting commit `2869bf3eb2e4`; no engine corrections.

## Checks and builds

- Task 1: split-off comparison passed; `test_ncx_tools.py` and `test_nano.py` passed (20 tests); `ctest` passed 3/3; stand-in passed 312 checks and, with write-ahead enabled, 186 checks.
- Task 2: HIP and CUDA built in `build-ncx-hip-write` and `build-ncx-cuda-write`. Both report build `0.1.96-2869bf3eb2e4`, protocol 12 and `write_ahead: true`. The daily and older builds were not rebuilt.
- Runs used `triple-256k`, layers 14+14+12, CPU picture encoding, read-ahead on, 8 GiB chat cache, IQ3_XXS and DMTP5.

## Answers and initial measurements

One run per variant, not a benchmark. Answers below include the reasoning and final content as returned by the API. Token rates are single observations, not evidence of a stable speed gain. Accepted/drafted are the API timing fields; they vary even when the answer is identical.

| Request | Comparison | Result | tok/s off → on | Accepted/drafted off → on |
| --- | --- | --- | --- | --- |
| Coding, `chats` vs `write`, both off | task 3 | identical | 170.5 → 170.4 | 1064/1770 → 1061/1760 |
| Coding, write build | task 4 | identical | 170.4 → 184.5 | 1061/1760 → 987/1692 |
| German text, about 600 words requested | task 4 | identical | 139.0 → 144.1 | 1159/2466 → 1139/2545 |
| Long JSON | task 4 | identical prefix, **both reached the 4,000-token limit**; not a complete JSON-answer check | 179.2 → 196.3 | 1566/2275 → 1542/2320 |
| Document question, 21,249 prompt tokens | task 4 | identical | 142.0 → 144.9 | 340/597 → 337/588 |
| Picture before text | task 4 | identical | 98.1 → 98.2 | 0/0 → 0/0 |
| Coding, temperature 0.7, seed 42 | task 5 | identical | 176.9 → 190.0 | 991/1571 → 952/1582 |

The observed accepted/drafted rates are not enough to establish that drafting is no worse (task 6). Forced wrong guesses and both session tests were not run. Tasks 7–11, their repeated speed/power/depth trials, the sound measurement and shutdown checks were not run. No `MIN` or depth recommendation can be made.

## Safety and fan observations

The full kernel log for the last run contains `workqueue: svm_range_restore_work [amdgpu] hogged CPU for >10000us 259 times, consider switching to WQ_UNBOUND` (`out/handoff-m0016/t4-on-kernel-all.log`). The four preceding runs had no `amdgpu` or `NVRM` line. The post-run checker reported `normal` after each run; no engine or server process remained. All cards were present according to that check. The temperature watchdog did not trip; lowest available RAM was 48,279 MiB, and no run grew swap by more than 64 MiB after readiness.

These are whole-run samples, including startup and shutdown, **not** task 10's controlled load. AMD fan percentages are PWM readings; NVIDIA fan RPM was not available from the sampled interface and was not measured. NVIDIA temperature is GPU temperature, not hotspot.

| Run | R9700 1 max hotspot | R9700 1 fan mean / max RPM (mean / max %) | R9700 2 max hotspot | R9700 2 fan mean / max RPM (mean / max %) | 4070 max GPU temp; fan mean / max % |
| --- | --- | --- | --- | --- | --- |
| chats off | 47 C | 1,216 / 1,372 (25.5 / 28.6%) | 47 C | 1,137 / 1,303 (25.5 / 28.6%) | 55 C; 0.0 / 0.0% |
| write off, coding | 49 C | 1,208 / 1,384 (25.5 / 28.6%) | 50 C | 1,139 / 1,315 (25.5 / 28.6%) | 58 C; 2.6 / 30.0% |
| write on, coding | 60 C | 1,204 / 1,363 (25.4 / 28.6%) | 60 C | 1,135 / 1,286 (25.4 / 28.6%) | 59 C; 30.1 / 31.0% |
| write off, mixed requests | 84 C | 1,433 / 1,708 (30.1 / 35.7%) | 78 C | 1,382 / 1,662 (30.6 / 36.9%) | 74 C; 10.8 / 36.0% |
| write on, mixed requests | 87 C | 1,395 / 1,640 (29.2 / 33.7%) | 88 C | 1,333 / 1,591 (29.6 / 34.9%) | 69 C; 30.2 / 33.0% |

These samples do not establish the sustained-load fan rule, noise, power or energy per token. The Human User must decide whether and how to resume hardware tests after the kernel message.
