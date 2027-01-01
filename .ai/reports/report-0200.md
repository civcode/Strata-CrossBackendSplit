# Report 0200: seventh layer and expert residency

## The verdicts

Both runs of each, then the difference of the means:

### The seventh layer on the 4070: not all runs are done

### The RAM copy not page-locked: not all runs are done

### From the model files, no RAM copy: not all runs are done

The seven-layer pinned run finished. The seven-layer pageable run encountered repeated non-finite logits and failed; the series stopped there as designed. The remaining five runs were not started, so the predeclared two-run verdicts cannot be reached. The after-run checks were normal; this was an engine failure, not a safety stop.

## The runs

The table is from the runner's `tables` output. `6-ram-1` is report 0199's overlap run; the failed `7-free-1` is excluded by the runner and described separately below. Both completed replays used the same 54-request `session-0156b` slice, 256K context, picture reader on a GPU, MTP drafter on the NVIDIA card, and `HSA_ENABLE_SDMA=0`. The 6-layer reference was not rerun in this session.

| | 6-ram-1 | 7-ram-1 |
|---|---:|---:|
| thinking, tok/s | 79.7 | 80.0 |
| tool calls, tok/s | 120.2 | 123.9 |
| Prompts, average of all, tok/s | 1,372.4 | 1,405.7 |
| reading, s | 41.8 | 40.8 |
| new tokens | 57,307 | 57,307 |
| thinking, tokens | 13,094 | 11,523 |
| tool calls, tokens | 21,183 | 25,070 |
| answering, tokens | 0 | 0 |
| drafts accepted, % | 79.6 | 81.2 |
| expert hits in decode, % | 99.1 | 99.3 |
| context the engine reports | 262,144 | 262,144 |
| expert slots in the log | 3,072 / 8,798 | 3,584 / 8,854 |
| K/V streaming | no | no |
| answers shortened to the context | 0 | 0 |
| prompt mismatches | 0 | 0 |
| driver pauses | 13 / 41.2 s | 0 / 0.0 s |
| non-finite, window or link errors | 0 | 0 |
| AMD 03:00.0: W (busy %), VRAM peak MiB | 172 (75%), 31,946 | 174 (76%), 31,989 |
| AMD 07:00.0: W (busy %), VRAM peak MiB | 143 (62%), 31,911 | 151 (65%), 31,907 |
| NVIDIA 04:00.0: W (busy %), VRAM peak MiB | 86 (27%), 14,171 | 97 (30%), 15,769 |
| CPU: W (busy %) | 94 (42%) | 90 (42%) |
| W, cards in use and CPU | - | - |
| J/tok* | - | - |
| driver pauses during requests, s | 41.2 | 0.0 |
| driver pauses between requests, s | 0.0 | 0.0 |

The single completed pair gives no verdict under the fixed rule. `replay_session.py summary` normalizes to 56,410 recorded written tokens including pauses: 619 s for 6-ram-1, 575 s for 7-ram-1, or 1.08× against 6-ram-1, for this one slice. There is no NVIDIA-only reference in the series. J/tok is unavailable because there is no measured idle CPU baseline.

## Failed 7-free-1

The server started and completed requests 1–43; requests 44–54 failed with non-finite output. The engine log contains 45 actual non-finite prompt/decode window events; the replay summary records 22 errors and 11 prompt mismatches, the latter associated with failed requests lacking a prompt count. The run lasted 24.3 minutes, exited with benchmark status 1, and its after-run check was normal. No engine or server remained. The partial phase figures and session time are not valid comparisons with the complete replays. There were no logged window-never-finished or link errors. No extra run or tuning was performed.

## Pauses and memory movement

| Run | Engine pause during requests | Engine pause between requests | Probe total | Probe total in seconds with successful page migration |
|---|---:|---:|---:|---:|
| 6-ram-1 | 41.2 s | 0.0 s | not sampled | not sampled |
| 7-ram-1 | 0.0 s | 0.0 s | 10.775 s | 8.554 s (79.4%) |
| 7-free-1, failed | 21.558 s | 0.0 s | 29.770 s | 8.075 s (27.1%) |

The probe covers loading and shutdown as well as requests and sums per-process counters, so simultaneous pauses may be counted twice. Its one-second samples identify coincidence, not causation or exact overlap; a long pause may be charged to the second when its counter changes. The engine reports request-level pauses with different accounting. No 7-file run was started.

## Placement, capacity and I/O

With seven layers, the NVIDIA cache held 3,584 experts / 10.94 GiB. Free VRAM after loading was 303 MiB; peak used was 15,769 MiB in 7-ram-1. Neither started seven-layer run logged a `LOW` line. The pinned host complement was 16.09 GiB / 3,364 experts in 7-ram-1; 7-free-1 reported the same size and count as pageable. The front process reported a 0 GiB pageable complement. The 7-ram-1 decode hit rate was 99.3%; the failed pageable replay is not a complete-workload hit comparison.

The first logged request reported 75,081 MB of OS storage reads in 7-ram-1 and 71,085 MB in 7-free-1; all subsequent request-level file-tier read lines reported 0.0 MB. These are engine-reported OS counters, not a direct measurement of SSD traffic attributable solely to timed prompt reading. Report 0199's 6-ram-1 had a 17.68 GiB page-locked complement and 99.1% decode hits.

System probe minimum MemAvailable was 25.7 GiB for 7-ram-1 and 26.1 GiB for 7-free-1. Swap used at first sample / peak / last sample was 715 / 717 / 711 MiB and 711 / 1,527 / 1,404 MiB respectively. No `hogged CPU` lines were found in either replay log.

For daily work I would use the previously tested 6-ram configuration until a complete comparison is available, because 7-free failed and the seven-layer pinned configuration has only one completed replay with little VRAM headroom; the choice remains the Human User's.
