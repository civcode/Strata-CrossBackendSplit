# Report m0029: what the three cards spend their time on

**Status: completed, tasks 1 to 8.** 31.2 of 70 GPU minutes, always with `HSA_ENABLE_SDMA=0`. `rocprofv3` and `nsys` both work. No engine change, no default changed.
Tables: `.ai/runs/m0029/`; traces: `out/handoff-m0029/` (local). Two short runs were **added** to the handoff (section 3): they measure an upper limit with switches that upstream already has.

## 1. The five largest costs

Nano, `triple-256k`, `prof`. Decode: the replay with the timeline (`tl`, 7,589 windows, 182,000 tokens of conversation on average): **19.05 ms and 2.60 tokens per window, 137 tok/s**. The limits overlap and must not be added.

| # | Cost | Size | Card, phase | Evidence | Upper limit if it were gone | Where a change belongs |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **The cards wait for each other** | 11.1 ms per window, 58% | all; thinking and tool calls | measured (`tl`): 4.2 + 6.7 + 6.7 ms of work plus 1.3 of drafting, one after the other; one card at work 99% of the time | 326 tok/s (derived: the pace of the slowest card, 8.0 ms). Not reachable: it needs every guess right. `--fast` brings 3% here | the split |
| 2 | **Rejected drafts** | 0.99 rows per window x 1.89 ms = 1.9 ms, 10%, and the tokens that are missing | all; mostly thinking (49% accepted, 1.86 tokens per window; tool calls 70%, 3.57) | measured: rows and acceptance; the 1.89 ms per row is a fit | 188 tok/s if every draft were right (thinking 158 instead of 107); 151 if only the wrong rows cost nothing (derived) | the drafting |
| 3 | **Pauses between the kernels on the R9700s** | about 3.2 ms per window, 17% | both R9700s; decode | derived: window time without profiler minus kernel time with it: 1.6 ms (first), 1.5 (second). The 4070: 0.2 ms, measured | 164 tok/s | upstream's kernels: 320 to 400 launches per window |
| 4 | **Key search in a long conversation** | 2.9 ms per window at 182,000 tokens, 15% (1.6 ms per 100,000) | all; decode | fit (`tl`); measured in kernels: `k_dsa_indexer_scores_window` 0.59 + 0.70 + 0.48 ms, choosing the best keys about 0.4 more | 161 tok/s | upstream's kernels |
| 5 | **Key search in prefill, part of it done twice** | 47 ms per 1,000 prompt tokens, 29% of a 200,000-token prompt | first R9700 from 64K on, the 4070 from 128K on | **measured:** 32.8 s, and 23.4 s with two switches | **prefill 6,090 -> 8,550 tok/s (+40%)**; decode unchanged | upstream's kernels; a switch exists, so the configuration can do it |

**Number 5 is the cheapest to act on.** It is last because prefill was only 12% of the replay's working time (19 s against 145 s of decode).

Not in the table: the matrices of the trunk are the largest group of kernels (6.4 ms per window), but that is the model's own work. The output head and sampling take about 1.1 ms on the second R9700 (derived).

## 2. Observation 1: why agent work is slower than the benchmark

| `tl` | Tokens per window | ms per window | Drafts accepted | tok/s | Conversation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Replay, thinking | 1.86 | 17.50 | 49% | 106.5 | 185,000 |
| Replay, tool calls | 3.57 | 21.08 | 70% | 169.5 | 177,000 |
| Benchmark, chat | 2.21 | 14.97 | 53% | 147.8 | 80 |
| Benchmark, agent | 1.96 | 15.22 | 52% | 128.8 | 8,400 |
| Benchmark `--think`, chat | 2.42 | 15.33 | 58% | 158.1 | 100 |
| Benchmark `--think`, agent | 2.51 | 16.58 | 58% | 151.4 | 8,100 |

- **Thinking in the replay against the benchmark's chat with `--think`: about two thirds of the difference are fewer accepted drafts, one third is the slower window.** Against its chat without thinking it is half and half.
- **The length of the conversation costs time per window, not drafts:** +2.9 ms at 185,000 tokens. In report m0028 tokens per window stayed the same from 1,000 to 200,000 tokens at temperature 0 (2.23 and 2.19).
- **Thinking itself is not what the drafter does badly.** In the benchmark it does better with `--think`. The replay differs in its recorded sampling (m0028: temperature 1 costs about 0.2 tokens per window at 200,000 tokens) and its text; the two were not separated here.
- 49% of the thinking windows bring only one token.
- Tool calls are fast because 41% of their windows copy from the conversation (3.4 accepted drafts each).
- **Reference without timeline** (median, benchmark's own figures): chat 148.0 without and 155.8 tok/s with `--think`; agent 130.2 and 135.4. The nine chat answers of one run spread from 118 to 168.
- **Not compared:** Flash Next was not run.

**Short additions are a cost of their own in agent work.** The 40 requests added 28,694 tokens in 19.2 s: about 0.16 s per request plus 0.45 s per 1,000 tokens, more than four times the pace at the start of a long prompt. Two reasons: they stand at 180,000 tokens, where the search is long, and below 2,048 tokens the cards do not overlap.

## 3. Observation 2: why prefill falls after 64K

us per token, one prompt of 199,799 tokens. Pace = time between chunks.

| Place | Pace | 4070 | First R9700 | Second R9700, kernels only (`amd`) |
| --- | ---: | ---: | ---: | ---: |
| 0 to 16K | 99.5 | **98.9** | 84.7 | 68 |
| 16 to 32K | 101.9 | **101.2** | 87.4 | (113, disturbed) |
| 32 to 64K | 105.6 | **104.9** | 93.3 | 73 |
| 64 to 96K | 146.2 | 115.8 | **159.0** | 119 |
| 96 to 128K | 169.2 | 122.2 | **170.0** | 118 |
| 128 to 160K | 190.0 | 156.9 | **194.2** | 133 |
| 160 to 196K | 226.5 | 187.9 | **230.1** | 154 |

**The 4070 sets the pace before 64K, the first R9700 after it.** The expected cause is right (the key search; everything else stays flat), but most of the jump is not the growing search:

1. **AMD, from 64K: a shortcut that fails and is paid for on top.** `k_dsa_scores_filter_hip_wmma` and three helpers are meant to replace the full search. **In 98% of the calls (26,188 of 26,799 on the first R9700, 17,605 of 17,866 on the second) the full search runs afterwards as well.** Cause, from the source (`ncx_dsa_prefill.cuh`): the filter keeps all keys above the 2,048th best of every 16th key. That is 16 x 2,048 = 32,768 on average, and its list holds exactly 32,768. One row over it, and the whole block is searched again. Cost: 42 to 57 us per token on the first R9700.
2. **4070, from 128K: a slower kernel.** At 256K context the search works in blocks that shrink with the prompt (4.2 million scores / tokens). Below 32 rows `k_dsa_indexer_scores_fast` cannot be used, and `k_dsa_indexer_scores_tc` costs 30 to 44 us per token instead.
3. **All cards: `k_topk_det_fast`** grows from under 1 to 61 us per token on the first R9700. The small blocks leave most of the card empty (reading of the source, fits run 3 below).

**Added runs, the same prompt, one each:**

| Setting | Prefill | tok/s | Pace at 160 to 196K |
| --- | ---: | ---: | ---: |
| as it is | 32.8 s | 6,093 | 226.5 |
| `NCX_DSA_FILTER=0` | 27.3 s | 7,309 | 188.4 |
| `NCX_DSA_FILTER=0 NCX_IDX_TILE=64` | 23.4 s | 8,551 | 127.1 |

**Not checked: whether the answers stay the same with these switches.** By the source, `NCX_DSA_FILTER=0` leaves out a search that is meant to be exact. `NCX_IDX_TILE=64` makes other kernels do the sums, so last bits may change. `tile 64` took 48 MiB more on each R9700. This needs a correctness check before use.

## 4. Working, waiting and power

| Decode in the replay | Works / waits | Kernels run / pauses / edges, ms per window | W, default / `--fast` | Clock, MHz |
| --- | --- | --- | --- | ---: |
| 4070 | 22% / 78% | 3.88 / 0.16 / 0.02 (`nsys`) | 89 / 123 | 2,653 |
| First R9700 | 35% / 65% | 5.05 / 1.89 / 0.52 (`rocprofv3`) | 102 / 118 | 2,310 |
| Second R9700 | 42% / 58% | 5.21 / 1.90 / 0.53, plus 1.47 drafting | 105 / 106 | 1,991 |

The profiler makes the pauses on AMD longer; cost 3 above has that taken out.

**The low power draw is mostly waiting.** In prefill, at 99% and 84 to 98% work, the 4070 draws 256 W and the first R9700 234 to 256. With `--fast` the 4070's power follows its working share closely (correlation 0.86); on the R9700s the link is weaker (0.55 and 0.14), so there it rests on the prefill comparison.

**Waiting does not slow the R9700s down much:** with `--fast`, the first one needs 6.4 ms for a 4-row window right after another and 6.8 after a pause of 10 ms (5%).

## 5. `--fast`

| Replay | Started ahead | Right | A right one saves | A wrong one costs |
| --- | ---: | ---: | ---: | ---: |
| Thinking | 10% | 44% | 9.5 ms | 2.1 ms |
| Tool calls | 52% | 50% | 10.5 ms | 0.1 ms |

Savings and costs are against a window of the same rows and length that was not started ahead (fit). Two cards worked at once 16% of the time. Whole replay: 17.0 instead of 19.05 ms per window, but 2.40 instead of 2.60 tokens, so 141 instead of 137 tok/s. **Thinking gains nothing (106.4 against 106.5): its windows are rarely started ahead.** Tool calls: 187 against 170. Every answer was different text, one start each.

## 6. What measuring costs

| Run | tok/s | ms per window | Against `tl` at equal rows and length |
| --- | ---: | ---: | --- |
| Reference 1 / 2, no timeline (40 requests) | 132.2 / 133.7 | 19.0 / 19.2 | - |
| Timeline | 136.1 | 19.1 | none visible |
| Timeline and `rocprofv3` (12 requests) | 123.0 | 21.0 | about 10% slower |
| Timeline and `nsys` (12 requests) | 121.1 | 18.6 | about 2% slower |

Spread of the references: thinking 103.8 / 103.3, tool calls 157.9 / 165.1 tok/s. The 200,000-token prompt: 32.8 s with the timeline, 34.2 with `rocprofv3`, 33.0 with `nsys`.

## 7. Builds, checks, safety

- `build-ncx-hip-prof`, `build-ncx-cuda-prof`: both `0.1.99-2fb820dd48b2`, protocol 12, `"trace":true`. No other build was touched.
- **The timeline changes nothing:** coding request at temperature 0, `v47`, `prof`, `prof` with timeline: identical, 3,408 tokens each.
- `check_off_is_upstream.py` and `test_nano.py` pass. Two checks do not pass cleanly, neither because of the engine's answers:
  - `test_ncx_tools.py` fails under `pytest` and passes when started directly: its shell line uses a descriptor above 9, which `dash` refuses.
  - Stand-in group `profile`: "stages work at the same time only with overlap" failed in all 4 runs. It wants more than 10% overlap in both overlapped cases; this machine gives 8 to 9%. `server` and `write_ahead` pass.
- **Tool corrected (own commit):** `ncx_profile.py` shortens rocBLAS's 1,000-letter kernel names and counts the large prefill kernels as experts and matrices, not "other".
- `ncx_profile.py report` says "That is little" for very short runs: loading and warm-up count there. Within the requests 86 to 99% of the kernel time lay in the steps. The host's prompt chunks are not in the timeline; section 3 takes them from its kernels.
- **Abnormal-state check: normal after all 13 GPU jobs.** No amdgpu, NVRM or `hogged CPU` line. Highest hotspot 98 to 99 C (first R9700) and 106 C (second, `--fast`), limit 110. Lowest available RAM 41 GiB, swap at most 490 MiB. No process left, no SIGKILL.
- `git status` was not quite clean at the start: an untracked benchmark folder of the Human User in `docs/bench-results/`. It was left as it is.
