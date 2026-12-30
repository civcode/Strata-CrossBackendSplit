# Report m0021

**Status: stopped on an answer difference.** At temperature 0, the first request with the drafter on the first R9700 differed from the same triple layout with the drafter on the 4070. The final visible answer was `42.` in both, but the reasoning differed. In the first differing span, the 4070 produced `I should just "42."`; the R9700 produced `I should just respond "42."`. The inserted word `respond` is the first differing text; its token ID was not recorded. No further GPU runs were started. This is not a safety stop, and it does not establish the cause of the difference.

Starting commit `071478412d3d`. The Human User's server was not running. All four runs used `HSA_ENABLE_SDMA=0`, one at a time; the daily build ran first, then the drafter alone on the 4070. The two requested draft builds were rebuilt; the daily `chats2` builds and all other builds were left alone. No source was changed. Run evidence is in `out/handoff-m0021/`.

## CPU checks and builds

- `check_off_is_upstream.py`: passed, `off is the base`.
- `test_ncx_tools.py`, `test_after_run.py`, `test_nano.py`: 42 passed. CPU ctest: 3/3 passed. Stand-in: 359 `ok` lines, all passed.
- HIP and CUDA `ncx` draft targets built successfully. The CUDA compiler reported an unused-variable warning. Stand-in and CPU test builds used directories inside `build-ncx-cuda-draft`, leaving other builds alone.

## Task 2: daily build

`triple-256k`, daily `chats2` build, one short request: returned `4`, with 7 of 10 drafts accepted in the logged request. Kernel log empty. Time to readiness was 18.0 seconds.

## Task 3: drafter alone on 4070

`two-128k --drafter 4070`, `CUDA_LAUNCH_BLOCKING=1`: all four requests completed, no fallback message; accepted/drafted were 20/36, 43/97, 58/92 and 44/72. Actual prompt lengths were 24, 38, 424 and 9,124 tokens, respectively; the fourth was longer than the requested approximately 5,000. The completion limit was 100 tokens; two finished earlier (43 and 81). Kernel log empty. Time to readiness was 19.0 seconds.

## Task 4: triple placements

The 4070 placement completed all four requests, accepting 34/56, 41/95, 52/79 and 44/66 drafts. The first R9700 placement accepted 37/55 on its first request, but its reasoning differed as described above; the remaining three requests were not sent. Both kernel logs were empty. Both took 19.0 seconds to readiness. The start-time differences are single observations, not a benchmark.

Memory below is used/free MiB before launch → at readiness, not after shutdown. The before values were the same in all four runs: 4070 15/15,929; each R9700 57/32,567.

| Layout | 4070 ready | R9700 1 ready | R9700 2 ready |
| --- | ---: | ---: | ---: |
| Daily triple | 13,509/2,435 | 15,690/16,934 | 13,045/19,579 |
| Two, drafter 4070 | 1,919/14,025 | 19,877/12,747 | 18,009/14,615 |
| Triple, drafter 4070 | 15,126/818 | 15,690/16,934 | 11,951/20,673 |
| Triple, drafter R9700 1 | 13,509/2,435 | 17,620/15,004 | 11,951/20,673 |

## Safety and remaining work

The four complete kernel-log excerpts contain no entries: zero `hogged CPU` messages, zero NVRM and zero amdgpu messages. `after_run.py` reported normal after each; no started engine, drafter or server process remained. Highest sampled R9700 hotspot was 81 C; lowest sampled available RAM was 50,828 MiB, peak swap 520 MiB.

During the short triple-4070 run, R9700 1 fan averaged 1,174 RPM / 24.8%, max 1,245 RPM / 25.9%; R9700 2 averaged 1,104 RPM / 24.8%, max 1,155 RPM / 25.9%. The 4070 fan averaged 1.5%, max 30%; its RPM was unavailable. These are whole-run samples, not sustained-load or highest-ten-second measurements, and cannot establish the fan rule under load. No process needed forced termination.

Task 5 and the rest of task 4 were not run because of the difference: no same-answer suite, session check, repeated speed measurements, power/fan workload, lost-drafter test, or interrupt test. No daily-use drafter placement or layer-change recommendation is supported by these results.
