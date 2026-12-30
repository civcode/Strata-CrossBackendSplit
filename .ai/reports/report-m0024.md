# Report m0024

**The C++ replay spends its slowest writing time thinking: 103.4 tok/s versus 160.5 for tool calls in the default run; the saved agent log averaged 2.30 tokens per window, while the length test fell from 2.50 at about 1K tokens to 2.11 at about 208K and rose from 15.18 to 17.47 ms per window.** These observations identify contributors, not a proof of the cause of the Human User's particular session or a controlled estimate of task quality.

**Status: tasks 1–4 completed.** Starting revision `0abf22becf28`; daily HIP and CUDA `draft` builds `071478412d3d`, no build or engine change. The Human User's server was off. Before any GPU start, the contents of `out/nano/` were copied to `out/handoff-m0024/nano-snapshot/`; tests then used a copy of `nano` with its output directed to this handoff folder, so the original logs were not replaced. Full outputs and private recording-derived data stay in `out/handoff-m0024/`.

All GPU runs used `HSA_ENABLE_SDMA=0`, one at a time, ISTA-DASLab IQ3_XXS and DMTP5, 256K context, read-ahead on and an 8 GiB conversation cache. Default was 14+14+12, last-card drafter, no MTP overlap; `--fast` was 13+15+12, drafter on the 4070, MTP overlap on and `NCX_R4_EXPERTS=0`. Both use the 4070 and two R9700s. GPU-job time was about 26 minutes 47 seconds, within the 50-minute budget.

## 1. Saved logs

The main `triple-256k` console contains an agent session with tool calls, but the logs alone do not establish that it is the C++ session. Its engine reported **speculative decode on**. `ncx_writing_speed.py log` found 173 `MTP_STATS` lines, 160,000 emitted tokens in 69,610 windows, **2.30 tokens/window**, **58%** draft acceptance, and MTP drafts in 85% of windows. For 151 segments over 20 windows, the median was 2.32, range 1.66–6.63. The console has 173 completed-answer lines, but counts alone do not prove one statistic per request: 171 engine `spec` lines include one with three MTP records. Thus missing-stat requests in that agent session cannot be determined reliably from these counts.

Other preserved logs, all reporting speculative decode on:

| Engine log | MTP records | Tokens/window | Drafts accepted | Console completions |
| --- | ---: | ---: | ---: | ---: |
| triple-256k-even | 5 | 1.96 | 54% | 5 |
| triple-256k-even previous | 16 | 2.60 | 60% | 16 |
| dual/two-128k | 3 | 1.84 | 50% | 3 |
| dual/two-128k previous | 3 | 1.95 | 51% | 3 |
| triple-128k | 1 | 2.78 | 62% | 2 |
| triple-256k-blender | 1 | 2.78 | 64% | 2 |
| triple-256k previous | 0 | — | — | 1 |

In each of the triple-128k and blender logs, one of two decode segments had no preceding `MTP_STATS`; these were short logs, not established agent sessions. The previous triple-256k console's one completion was an error, and its engine log has no MTP or `spec` line; it is not evidence that a normal agent request disabled drafting.

## 2. Length and temperature

Each row has two requests per temperature, 800-token limit, after a warm-up. Conversation is the tool's mean actual prompt tokens; individual lengths can differ as its character/token estimate adjusts. Rates are median (both observations). Window time is predicted decode milliseconds divided by MTP cycles. These are one start per configuration, not repeated fresh-start comparisons; the spread is material in several rows. The last column is logged card time in order 4070 / first R9700 / last R9700 with head and drafting. `--fast` did not log comparable host stage-window timings for these rows.

### Default

| Prompt tokens | Temp | tok/s (both) | Tokens/window | ms/window | Drafts accepted | Rows/window | Card ms |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 944 | 0 | 164.8 (169.8, 159.9) | 2.50 | 15.18 | 55% | 3.5 | 3.27 / 5.25 / 6.76 |
| 1,002 | 1 | 187.3 (229.7, 144.8) | 2.80 | 15.77 | 49% | 4.0 | 3.53 / 5.57 / 7.13 |
| 21,911 | 0 | 134.8 (136.7, 132.9) | 2.11 | 15.68 | 55% | 3.0 | 3.39 / 5.57 / 6.98 |
| 20,152 | 1 | 125.2 (127.2, 123.3) | 1.96 | 15.64 | 49% | 2.9 | 3.36 / 5.42 / 7.09 |
| 60,580 | 0 | 128.6 (128.6, 128.6) | 2.03 | 15.83 | 52% | 3.0 | 3.48 / 5.60 / 7.00 |
| 60,081 | 1 | 119.7 (118.0, 121.4) | 1.90 | 15.89 | 48% | 2.8 | 3.47 / 5.60 / 7.17 |
| 118,198 | 0 | 126.3 (128.7, 123.9) | 2.10 | 16.65 | 54% | 3.0 | 3.59 / 5.89 / 7.28 |
| 119,934 | 1 | 116.3 (115.1, 117.6) | 1.88 | 16.17 | 52% | 2.7 | 3.42 / 5.58 / 7.26 |
| 207,710 | 0 | 120.9 (120.2, 121.5) | 2.11 | 17.47 | 55% | 3.0 | 3.98 / 6.11 / 7.45 |
| 198,448 | 1 | 119.0 (107.5, 130.5) | 2.03 | 17.26 | 47% | 3.0 | 4.18 / 6.38 / 7.46 |

### Fast

| Prompt tokens | Temp | tok/s (both) | Tokens/window | ms/window | Drafts accepted | Rows/window | Card ms |
| ---: | ---: | --- | ---: | ---: | ---: | --- | --- |
| 944 | 0 | 182.1 (178.6, 185.7) | 2.51 | 13.80 | 56% | — | — |
| 1,002 | 1 | 148.2 (158.0, 138.4) | 2.04 | 13.83 | 49% | — | — |
| 21,911 | 0 | 145.2 (149.9, 140.4) | 2.16 | 14.93 | 55% | — | — |
| 20,152 | 1 | 127.0 (127.5, 126.5) | 1.90 | 14.95 | 47% | — | — |
| 60,580 | 0 | 137.5 (136.3, 138.6) | 2.12 | 15.42 | 53% | — | — |
| 60,081 | 1 | 132.9 (124.6, 141.1) | 2.01 | 15.19 | 55% | — | — |
| 118,198 | 0 | 141.0 (128.6, 153.4) | 2.20 | 15.76 | 55% | — | — |
| 119,934 | 1 | 144.9 (125.7, 164.2) | 2.22 | 15.63 | 51% | — | — |
| 207,710 | 0 | 126.5 (121.9, 131.1) | 2.06 | 16.32 | 56% | — | — |
| 198,448 | 1 | 119.7 (119.7, 119.8) | 1.95 | 16.34 | 53% | — | — |

The 4070 in `--fast` was **13,808 MiB used / 2,136 MiB free at readiness**, and **13,854 / 2,090 MiB** in the last stable samples after the longest requests, before shutdown. The largest actual prompt was 214,221 tokens, not the full 256K limit. No `[kv]` lines appeared in the captured log; it reported bf16 KV, `KV cache: plain allocation`, and a plan including `kv_max 0.94 GiB`. The measurements do not establish the proposed per-token growth or prove 256K capacity.

## 3. C++ recording replay

`session-0156b` checksum matched its manifest. The three-request trial and both fresh 73-request runs had zero errors; no recorded field had to be removed. A copy of the replay client was changed only to stop immediately on an error, not to change request bodies. Commands used `--start 110 --limit 73 --as-live --length own --sampling recorded`; trial used limit 3. `NCX_SPLIT_TIME` was unset. Each main result is one run. The server ignores the Qwen pinning field, and 72 of 73 prompts differ in token count from the recording; 69 had an untimed cache-preparation request. This and different tokenizers preclude comparing reading directly with Qwen/live.

| Run | Thinking tok/s | Tool calls tok/s | Thinking / tool-call sampled tokens | All generated tokens | Accepted/drafted | Timed reading s | Measured timed wall s | Calculated session s, same 49,934 tokens |
| --- | ---: | ---: | --- | ---: | --- | ---: | ---: | ---: |
| Default | 103.37 | 160.54 | 14,384 / 37,258 | 56,693 | 22,466 / 34,614 (64.9%) | 42.28 | 493.1 | 444 |
| Fast | 106.22 | 179.34 | 14,162 / 29,228 | 49,074 | 18,357 / 29,763 (61.7%) | 42.43 | 416.1 | 422 |

Phase figures are sampled `/metrics` totals, not all output tokens; stream chunks were respectively 15,884 / 40,271 thinking/tool-call chunks in default and 15,644 / 32,916 in fast. Measured wall excludes untimed preparations (54.9 / 55.0 s), as the tool defines it. Calculated session time adds measured reading, writing 49,934 tokens at each run's decode rate and remaining pauses; it is not measured end-to-end time. The recording itself had 49,933 written tokens, 26,872 new prompt tokens and 594 s, but these are Qwen tokens and settings, not directly interchangeable with Nano's. The default replay generated 56,693 Nano tokens, but that does not prove it did more useful work or quantify a same-step cost.

### System probe during replay

Average power and average / peak fans cover the entire probe interval, including warm-up and untimed preparations, not only writing. Temperature is maximum sampled hotspot for AMD, GPU core for NVIDIA. NVIDIA RPM was unavailable.

| Run | Card | Average W | Max C | Fan RPM avg / peak | Fan % avg / peak |
| --- | --- | ---: | ---: | --- | --- |
| Default | 4070 | 92.9 | 72 core | unavailable | 30.3 / 36.0 |
| Default | R9700 1 | 109.5 | 96 hotspot | 1,308 / 2,592 | 26.8 / 52.9 |
| Default | R9700 2 | 104.9 | 97 hotspot | 1,241 / 2,046 | 27.1 / 43.9 |
| Fast | 4070 | 118.3 | 71 core | unavailable | 30.4 / 35.0 |
| Fast | R9700 1 | 132.3 | 98 hotspot | 1,564 / 3,000 | 31.8 / 60.0 |
| Fast | R9700 2 | 104.6 | 99 hotspot | 1,266 / 2,369 | 27.5 / 49.8 |

The sampled AMD power peaks included 403–419 W readings on a 300 W-capped card, so those peaks are questionable and are not used as sustained-power claims. The connected sound meter reported 45.9 / 45.7 dB(A) Leq for default / fast over the probe intervals; its position measures the room, not an isolated card.

## 4. Qwen comparison, same recorded slice

Qwen3.8-Flash-Next, 4070 plus two R9700s, 256K context and MTP drafter; these are historical Qwen builds, not the Nano `draft` build. Phase rates are shown separately because the generated phase mix differs.

| Source / configuration | Thinking tok/s | Tool-call tok/s | Conditions |
| --- | ---: | ---: | --- |
| Nano default, this report | 103.37 | 160.54 | recorded sampling, own answer length, as-live attempt |
| Nano fast, this report | 106.22 | 179.34 | recorded sampling, own answer length, as-live attempt |
| Qwen report 0157 `b-late-c3df14-32` | 111.9 | 154.7 | greedy, recorded-length cap, uncorrected replay; build 0155 |
| Qwen report 0174 `b-late-12` | 110.4 | 154.8 | greedy, recorded-length cap, uncorrected replay; report 0173 build |
| Qwen report 0180 `12-live` | 110.1 | 155.4 | greedy, recorded-length cap, corrected as-live pinning; report 0176 setup |

These are not a controlled model ranking: sampling, answer limits, model, engine builds and pinning differ. In particular Qwen's later project rules report that greedy, recorded-length replays can write thinking 9–15% too fast relative to recorded-sampling own-length replays.

## Safety

Every full kernel excerpt was empty: **zero** allowed `hogged CPU` messages, zero NVRM and zero amdgpu messages. `after_run.py` reported normal after each run; no started server, engine or GPU worker remained. Highest sampled R9700 hotspot over the five starts was **100 C**; lowest sampled available RAM 40,626 MiB and highest swap 815 MiB. No GPU process was force-killed.
