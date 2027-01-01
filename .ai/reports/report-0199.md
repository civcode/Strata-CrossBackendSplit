# Report 0199: UD-Q4_K_XL on 1+2

UD-Q4_K_XL runs with 256K context, the picture reader on a card, and experts outside VRAM; the chat and picture checks passed. Against report 0198's IQ3_XXS `r12`, overlapped thinking is **22.9% slower**, tool calls **26.0% slower**, and prompts **37.1% slower**. Overlap is faster than serial in all three measurements; each result is one replay, not a range.

## Method and chat gate

The November four-shard model was prepared with `--hashed`: the user's previously checked hashes were trusted, and no files were downloaded. The engines and 1+2 setup are from report 0198; layers 0–5 and the MTP drafter are on the NVIDIA card, layers 6–26 and 27–47 on the two AMD cards. The RAM budget is 30 GiB; `HSA_ENABLE_SDMA=0` was set for every GPU run. Decode timing was enabled. Both replays use the same 54-request `session-0156b` slice, `--as-live --length own --sampling recorded`; different models generate different answers and numbers of tokens.

| Chat check | Result |
|---|---|
| Startup | ready in 87 s |
| Short thinking chat | 391, correct |
| 25,134-token prompt | access code 731946, correct |
| Second question | 80, correct; 30 tokens reread |
| Picture | red, correct |
| Drafter | on NVIDIA card |
| Free RAM | 53.7 GiB before, 25.9 GiB loaded, minimum 23.3 GiB |
| Ctrl+C | both engines ended, 2.56 s |
| After-run check | normal |

## Replay results

| | IQ3_XXS r12 | UD-Q4 overlap | UD-Q4 serial |
|---|---:|---:|---:|
| Thinking, tok/s | 103.4 | 79.7 (−22.9%) | 69.9 (−32.4%) |
| Tool calls, tok/s | 162.3 | 120.2 (−26.0%) | 104.9 (−35.4%) |
| Prompts, average of all, tok/s | 2,182.7 | 1,372.4 (−37.1%) | 1,104.4 (−49.4%) |
| Reading, s | 26.3 | 41.8 | 51.9 |
| New prompt tokens | 57,307 | 57,307 | 57,307 |
| Thinking tokens | 12,847 | 13,094 | 11,818 |
| Tool-call tokens | 33,091 | 21,183 | 26,414 |
| Answering, tok/s (tokens) | — (0) | — (0) | 79.6 (20) |
| Drafts accepted | 81.6% | 79.6% | 74.2% |
| Decode expert hits | not reported | 99.1% | 99.2% |
| Context | 262,144 | 262,144 | 262,144 |
| K/V streaming | no | no | no |
| Answers shortened to context | 0 | 0 | 0 |
| Prompt mismatches | 0 | 0 | 0 |
| Driver pauses / total | 15 / 3.7 s | 13 / 41.2 s | 13 / 57.0 s |
| Non-finite, window or link errors | 0 | 0 | 0 |
| Failed requests | 0 | 0 | 0 |

Answering has fewer than 1,000 tokens and is not compared. Overlap is 14.0% faster than serial for thinking, 14.6% for tool calls and 24.3% for prompts. The comparison is one slice and one run per configuration; the reference was not rerun in this session.

| | IQ3_XXS r12 | UD-Q4 overlap | UD-Q4 serial |
|---|---:|---:|---:|
| Normalized session time, s | 432 | 619 | 687 |
| Speedup against r12 | 1.00× | 0.70× | 0.63× |
| Normalized written tokens | 56,410 | 56,410 | 56,410 |
| CPU package W (busy %) | 45 (6%) | 94 (42%) | 87 (41%) |
| AMD 03:00.0 W (busy %), peak VRAM MiB | 193 (80%), 23,177 | 172 (75%), 31,946 | 110 (45%), 32,007 |
| AMD 07:00.0 W (busy %), peak VRAM MiB | 134 (54%), 22,390 | 143 (62%), 31,911 | 114 (45%), 31,974 |
| NVIDIA 04:00.0 W (busy %), peak VRAM MiB | 153 (51%), 15,625 | 86 (27%), 14,171 | 66 (16%), 14,027 |

Session time includes pauses and normalizes writing to the recorded token count, from `replay_session.py summary`. This is a single slice, not a nine-slice median. There was no NVIDIA-only reference in the series, so speedup against it is unavailable. J/tok is unavailable: an idle CPU baseline was not collected.

## Expert placement and timing

In the chat startup log the NVIDIA card holds all 3,072 of its 3,072 experts, 9.47 GiB. AMD 03:00.0 holds 8,810 of 10,752, 25.21 GiB; AMD 07:00.0 holds 8,774 of 10,752, 25.68 GiB. The host process has a 17.68 GiB page-locked, mapped RAM complement, 3,920 experts including the prompt copies; the NVIDIA process reports 0 GiB pageable complement. The host prompt path borrows 1,104 and 1,069 slots respectively, 2,173 total / 6.32 GiB; all 2,173 retain RAM copies. The front prompt path allocates its own buffers rather than borrowing. The prefill plan identifies 9.4 GiB in the file tier, so not every expert is in VRAM or the pinned complement. Immediately after loading, free VRAM was 1,897 MiB NVIDIA, 892 MiB AMD 03:00.0 and 912 MiB AMD 07:00.0, before later graph captures.

Weighted by the number of windows in the engine's decode-timing lines, overlap reports 17.88 ms/window, of which verification is 17.88 ms, GPU-reach wait 14.05 ms, per-layer host 0.38 ms and the CPU-expert timing field 0.50 ms. Serial reports 30.47 ms/window: verify 26.34 ms, GPU-reach wait 12.78 ms, per-layer host 0.42 ms, CPU-expert field 0.64 ms, draft 2.73 ms, commit/emit 0.97 ms and adaptive wait 0.43 ms. These are instrumentation fields, not independent additive wall-clock components: overlapping stages and per-layer work can overlap. The logged CPU-expert field is not broken down by physical card, so a per-card CPU wait cannot be established from these logs. High decode cache hits and the small reported CPU field do not establish a single cause for the performance gap.

The first logged request's file-tier accounting reports 77,771.1 MB read from storage in overlap and 77,828.0 MB in serial; subsequent logged requests report 0.0 MB. These are OS read counters reported by the engine, not a direct measurement of SSD traffic attributable solely to timed prompt reading. Chat's first request reported 80,026.2 MB. System-probe minimum available RAM across the replay processes was 22.0 GiB overlap and 22.4 GiB serial; system swap used was 501/1,001/931 MiB and 757/964/957 MiB respectively at first sample / peak / last sample. No `hogged CPU` messages were found in replay logs. Both replay after-run checks were normal.

## Runner correction

The first chat attempt exited before the server started: system Python lacked `regex`; no engine was left running and its after-run check was normal. The runner was corrected to re-exec with the checkout's existing virtual environment for series and run commands, the first attempt's files and directory were retained with `-try-1` names, and the prescribed series was restarted. No engine or setup code was changed, and no extra GPU run or tuning was added. Full tables and logs are in `out/handoff-0199/`.
