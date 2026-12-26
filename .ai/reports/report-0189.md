# Report 0189

**Status: Partial.** The series stopped at `c11-old-1`: its old front worker exited 1 before readiness, the host reported `front link: sendmsg: Broken pipe`, and the benchmark exited 2. Its after-run check was normal. The engine log also reports failure to reserve the 40,927 MiB shared expert arena (`Cannot allocate memory`) and an `mlock` failure with 10,964 MiB of holes; it does not establish a more specific cause for the front worker's exit. No run was repeated or added. Eight starts completed before the failure; the remaining 15 were not started. No process started by the series remains running.

## Borrowed prefix (item 6)

Neither old nor new engines logged a borrowed or restored conversation in this test: request C reused **0 of 25,205 tokens** in both. Both returned 12/12 correct codes, exactly the fresh server's 153 tokens, with maximum token log-probability difference 0.001. The fresh old and new servers also returned the same 153 tokens. **This did not exercise borrowing**, so it cannot establish whether a borrowed prefix is correct or whether the fix prevents borrowing.

## Checkpoints (item 1)

`b-spread`: 223 lists, here minus listed 0 throughout, 148 parts let go, maximum 32 parts in all, no missing parts. `t12-new` was not reached. The traced spread run had five graphics-driver pauses totalling 4.9 s during requests.

## Agent-session replay, 1+2

One start per row, `session-0156b` late, `--as-live --length own --sampling recorded`; `model-iq3_xxs`, `pack-iq3_xxs`, and the MTP drafter from `.ai/DATA.md`. The effective split was front layers 0–13, AMD layers 14–31 and 32–47; MTP was on the front, pipeline windows 2, MTP window 16,384. `b-spread` additionally used prompt-cache spread and tracing; do not compare its speeds with untraced runs.

| Run | Thinking tok/s | Tool calls tok/s | Answering tok/s (tokens) | Prompts, average of all, tok/s | Reading s | New tokens | Drafts accepted % |
|---|---:|---:|---:|---:|---:|---:|---:|
| b-spread | 95.4 | 153.8 | 95.6 (24) | 1,088 | 24.6 | 26,758 | 84.9 |
| c12-old-1 | 93.8 | 154.4 | – (0) | 1,050 | 25.5 | 26,758 | 84.5 |
| c12-new | 94.7 | 155.9 | – (0) | 1,089 | 24.6 | 26,758 | 84.2 |
| c12-old-2 | 95.0 | 151.8 | – (0) | 1,046 | 25.6 | 26,758 | 82.4 |

Thinking and tool-call differences are undecided under the 3% / old-run spread rule. Prompt average is about 3.7% above the mean of the two old starts, with less than 1% between those starts; this is one slice only. No answering comparison is warranted. No prompt mismatches, failed requests, non-finite events, window failures or link errors were recorded in these completed replays. Session time and speedup relative to `nv` cannot be calculated from this series: it contains no `nv` reference run.

For the traced spread run, `other session` was 363 calls at 10.21 ms/call on the host and 9.77 ms/call on the front. The planned old/new traced comparison (item 2), 1+1 replay comparison, prompt-row quick benchmarks and counters (item 5), and the pipeline-windows-1 question (item 3) were not reached. The four borrow-test starts also logged graphics-driver pauses. System probe minima of MemAvailable ranged from 5,887 to 6,897 MiB for the borrow starts, 46,152 to 46,451 MiB for the completed replays, and 14,290 MiB for the failed start; peak swap used was 4,394 MiB in that failed start.

## Checks and execution

CPU mixed-split ctest passed 2/2; pytest passed 167/167; off-is-vanilla passed 13/13, including the final check. Both engines built successfully at the original handoff revision; no source fixes. Both use Release, mixed split enabled, tests off, and the documented backend, architecture and MMQ options matching the old caches. The documented HIP build additionally sets `CMAKE_BUILD_RPATH=/opt/rocm/lib`, absent from the old cache. The corrected generator verified that old and new HIP engines load the same 29 library files and old and new CUDA engines the same 10; it produced the fixed 24-start plan. The first start's exit 3 was a faulty configuration check, corrected on the branch; the 1+1 file was unchanged and uses `STRATA_MTP_STAGE0=1`.

All nine attempted starts used `HSA_ENABLE_SDMA=0`; all nine after-run checks were normal. Outputs, complete tables and logs are under `out/handoff-0189/`. The old clone was left intact.
