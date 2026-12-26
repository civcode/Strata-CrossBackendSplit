# Report 0189

**Status: Completed.** All 28 planned starts completed, with normal after-run checks. The eight starts from the first series were retained; the second series skipped them. No GPU process started by the series remains running.

## Borrowed prefix (item 6)

In the corrected `e2` test, old engines **did borrow**: 27,014 of 41,317 prompt tokens were reused. They returned 12/12 correct codes and exactly the fresh server's 154 tokens; maximum token log-probability difference was 0.020. Thus the old engines answered correctly in this test despite borrowing; the suspected fault is smaller than the code review suggested, or requires different conditions.

New engines restored the parked conversation rather than borrowing, reused the same 27,014 tokens, and returned 12/12 correct codes and the same 154 tokens as the fresh server; maximum log-probability difference 0.005. Old and new fresh servers returned the same 154 tokens. The earlier `e` test reused zero tokens and is inconclusive; `e2` supersedes it.

## Checkpoints and hashing (items 1 and 2)

| Traced run | Host other-session calls, ms/call | Front calls, ms/call | Lists | Here minus listed | Parts let go | Missing parts |
|---|---:|---:|---:|---:|---:|---:|
| b-spread | 363 × 10.21 | 363 × 9.77 | 223 | 0 throughout | 148 | 0 |
| t12-old | 363 × 19.17 | 363 × 19.12 | — | — | — | 0 |
| t12-new | 363 × 10.16 | 363 × 9.72 | 223 | 0 throughout | 148 | 0 |

Both new traced runs held at most 32 parts in all. Other-session time per call fell about 47% on the host and 49% on the front, comparing the traced old and new replays.

## Agent-session replays

One start per row, `session-0156b` late, `--as-live --length own --sampling recorded`; manifest inputs `model-iq3_xxs`, `pack-iq3_xxs`, and `mtp-rt`. Effective 1+2 split: front layers 0–13, AMD layers 14–31 and 32–47, front MTP, pipeline windows 2, MTP window 16,384. Effective 1+1 split: front layers 0–14, AMD layers 15–47, front MTP, pipeline windows 0, `--prefill auto:16384`. `b-spread` additionally used prompt-cache spread and tracing; do not compare traced with untraced speeds.

| Run | Thinking tok/s | Tool calls tok/s | Answering tok/s (tokens) | Prompts, average of all, tok/s | Reading s | Drafts accepted % |
|---|---:|---:|---:|---:|---:|---:|
| b-spread | 95.4 | 153.8 | 95.6 (24) | 1,088 | 24.6 | 84.9 |
| c12-old-1 | 93.8 | 154.4 | — (0) | 1,050 | 25.5 | 84.5 |
| c12-new | 94.7 | 155.9 | — (0) | 1,089 | 24.6 | 84.2 |
| c12-old-2 | 95.0 | 151.8 | — (0) | 1,046 | 25.6 | 82.4 |
| c11-old-a | 86.8 | 129.4 | — (0) | 754 | 35.5 | 76.4 |
| c11-new | 86.5 | 130.1 | — (0) | 776 | 34.5 | 78.2 |
| c11-old-b | 84.4 | 129.0 | — (0) | 750 | 35.7 | 78.5 |
| t12-old | 97.9 | 152.7 | — (0) | 1,046 | 25.6 | 83.4 |
| t12-new | 93.5 | 156.0 | 99.6 (25) | 1,079 | 24.8 | 84.7 |

Each replay read 26,758 new tokens. Thinking and tool-call differences in both untraced setups are undecided under the 3% / old-run spread rule; answering has too few tokens to compare. For 1+2 the new prompt average is 3.7% above the mean of the old starts; for 1+1 it is 2.9% above the first old start and is undecided. These are single-slice results. There is no `nv` reference in this series, so a valid session-time speedup relative to `nv` is unavailable.

Completed replays had zero prompt mismatches, failed requests, non-finite events, window failures or link errors. Graphics-driver pauses during requests: `b-spread` 5 / 4.9 s, `c11-old-b` 1 / 0.3 s, `t12-old` 7 / 3.0 s, `t12-new` 3 / 6.0 s; none in the other listed replays.

## Prompt rows (item 5)

Quick bench `--think --long 64k,128k --runs 1`, fresh starts; 1+2 three alternating starts per variant, median and range in tok/s:

| Prompt | Rows skipped | All rows sent | Difference |
|---|---:|---:|---:|
| 64K | 7,069 (7,063–7,086) | 7,084 (7,082–7,088) | −0.2% |
| 128K | 7,551 (7,539–7,558) | 7,542 (7,540–7,543) | +0.1% |

No measurable speed gain at these lengths. Draft acceptance across the three starts was 73.0–76.8% with skipping and 75.0–78.8% with all rows; no quick-bench request failures. Traced counters agree: the skip run omitted 19 calls, while the all-rows run built no cell for 19 calls. The single 1+1 starts measured 4,361 / 4,619 tok/s at 64K / 128K with skipping and 4,336 / 4,569 with all rows; acceptance was 63.7% and 68.2%, respectively. Single starts do not establish a performance difference.

## Pipeline windows and startup

`--pipeline-windows 1` on 1+1 started with MTP on the front and answered the short question. `d11-skip` started after the 1+2 runs without dropping the file cache; no new-engine arena retry was logged in any start, so the retry path itself was not exercised.

The first series had stopped at `c11-old-1`: its old front worker exited 1 before readiness, the host saw a broken pipe, and the log reported failure to reserve the 40,927 MiB shared arena (`Cannot allocate memory`) and an `mlock` failure with 10,964 MiB of holes. Its after-run check was normal. The second series dropped model-file cache before each start except `d11-skip`; it used the separately named `c11-old-a` and preserved the failed folder. Minimum sampled MemAvailable during the second series was 3,468 MiB; peak swap used was 2,538 MiB. No `hogged CPU` lines were found. Graphics-driver pauses were also recorded in some borrow and quick-bench starts.

## Builds and checks

First-build revision `3c4c7ed65` supplied `b-spread` and `c12-new`; second-build revision `07f48b588` supplied the later new-engine runs. The intervening engine change concerns startup. Both HIP and CUDA rebuilt successfully with no agent source fixes. CPU mixed-split ctest passed 2/2 on the first build; pytest passed 167/167 and off-is-vanilla 13/13 on the second, including the final off check. Release, mixed split and backend/architecture/MMQ options match the old caches; the documented HIP build adds `CMAKE_BUILD_RPATH=/opt/rocm/lib`, absent in the old cache. Old and new HIP engines load the same 29 library files and CUDA engines the same 10. The initial configuration-generator exit 3 was a faulty check, since corrected; the tested 1+1 configuration was not changed.

Every attempted GPU start used `HSA_ENABLE_SDMA=0`; all after-run checks, including the earlier failed start, were normal. Outputs, complete tables and logs are under `out/handoff-0189/`. The old clone was left intact.
