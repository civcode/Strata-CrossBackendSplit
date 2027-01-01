# Report 0197

## Decision: do not recommend `--spec 8` as the default

| Fixed criterion | Result |
|---|---|
| Replay tool calls >3% faster, all three 8 runs above all three 5 runs | **Does not hold:** mean −1.1%, ranges overlap. |
| Replay thinking no more than 3% slower | Holds: mean +0.1%. |
| Replay J/tok at most 2% higher | **Does not hold:** mean +2.7%. |
| No errors absent with 5 | Holds for the recorded failed-request, non-finite, window and link checks; driver pauses occurred with both. |

**Expert capacity:** no slots were lost. Both configurations reported 7,168 on the NVIDIA front, 9,216 on the first R9700 and 8,192 on the second R9700. Peak VRAM per physical card is in the replay table: with 8 it rose by 68 MiB on NVIDIA and 37 MiB on each R9700.

One PC, one session, four texts. The copy requests are best-case probes, not a measure of everyday use, and do not enter the decision rule.

## Requests that copy text: tok/s, median of four rounds

| text | copy-5-1 (--spec 5) | copy-5-2 (--spec 5) | copy-8-1 (--spec 8) | copy-8-2 (--spec 8) | 8 against 5, means | tokens a window, 5 / 8 | same answer |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 257.9 | 256.8 | 305.8 | 307.9 | +19.2% | 4.09 / 6.86 | yes |
| C++ | 256.0 | 249.0 | 285.3 | 291.5 | +14.2% | 3.59 / 5.87 | yes |
| JSON | 213.7 | 213.9 | 212.8 | 212.5 | -0.5% | 2.08 / 2.14 | yes |
| new code | 161.9 | 161.3 | 161.7 | 161.8 | +0.1% | 1.84 / 1.83 | yes |

## Replays of the C++ session

| | 5, three runs | 8, three runs | 8 against 5 | more than 3% and all runs apart |
|---|---:|---:|---:|---|
| thinking, tok/s | 101.7 / 103.9 / 102.3 | 102.7 / 103.9 / 101.6 | +0.1% | no |
| tool calls, tok/s | 152.3 / 160.0 / 159.4 | 154.7 / 154.4 / 157.4 | -1.1% | no |
| Prompts, average of all, tok/s | 2,173 / 2,194 / 2,170 | 2,180 / 2,188 / 2,191 | +0.3% | no |
| reading, s | 26.4 / 26.1 / 26.4 | 26.3 / 26.2 / 26.2 | -0.3% | no |
| tokens written per window | 1.79 / 1.80 / 1.79 | 1.75 / 1.77 / 1.76 | -1.7% | no |
| ms per window | 13.37 / 13.10 / 13.48 | 13.72 / 13.54 / 13.58 | +2.2% | no |
| W, cards in use and CPU | 510 / 536 / 519 | 513 / 515 / 513 | -1.5% | no |
| J/tok* | 4.10 / 4.04 / 4.06 | 4.20 / 4.15 / 4.18 | +2.7% | no |

| | replay-5-1 | replay-5-2 | replay-5-3 | replay-8-1 | replay-8-2 | replay-8-3 |
|---|---:|---:|---:|---:|---:|---:|
| thinking, tok/s | 101.7 | 103.9 | 102.3 | 102.7 | 103.9 | 101.6 |
| tool calls, tok/s | 152.3 | 160.0 | 159.4 | 154.7 | 154.4 | 157.4 |
| Prompts, average of all, tok/s | 2,173 | 2,194 | 2,170 | 2,180 | 2,188 | 2,191 |
| reading, s | 26.4 | 26.1 | 26.4 | 26.3 | 26.2 | 26.2 |
| new tokens | 57,307 | 57,307 | 57,307 | 57,307 | 57,307 | 57,307 |
| thinking, tokens | 8,583 | 16,800 | 18,952 | 18,750 | 16,516 | 14,801 |
| tool calls, tokens | 22,219 | 40,304 | 33,020 | 25,367 | 27,404 | 23,559 |
| answering, tokens | 0 | 0 | 24 | 0 | 59 | 0 |
| drafts accepted, % | 81.5 | 82.2 | 81.7 | 79.1 | 80.6 | 80.4 |
| expert slots in the log | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 | 7,168 / 9,216 |
| prompt mismatches | 0 | 0 | 0 | 0 | 0 | 0 |
| driver pauses | 5 / 9.7 s | 6 / 9.0 s | 13 / 10.1 s | 8 / 12.0 s | 6 / 8.0 s | 15 / 10.8 s |
| non-finite, window or link errors | 0 | 0 | 0 | 0 | 0 | 0 |
| amd:card1:0000:03:00.0: W (busy %), VRAM peak MiB | 189 (77%), 23,178 | 195 (79%), 23,178 | 192 (79%), 23,178 | 190 (78%), 23,215 | 190 (78%), 23,215 | 190 (78%), 23,215 |
| amd:card3:0000:07:00.0: W (busy %), VRAM peak MiB | 130 (53%), 22,391 | 143 (54%), 22,391 | 132 (53%), 22,391 | 130 (52%), 22,428 | 130 (53%), 22,428 | 131 (53%), 22,428 |
| nvidia:0:00000000:04:00.0: W (busy %), VRAM peak MiB | 147 (47%), 15,625 | 154 (50%), 15,625 | 151 (49%), 15,625 | 149 (48%), 15,693 | 150 (50%), 15,693 | 148 (48%), 15,693 |
| CPU: W (busy %) | 44 (6%) | 44 (6%) | 44 (6%) | 44 (6%) | 44 (6%) | 44 (6%) |
| W, cards in use and CPU | 510 | 536 | 519 | 513 | 515 | 513 |
| J/tok* | 4.10 | 4.04 | 4.06 | 4.20 | 4.15 | 4.18 |
| ms per window | 13.37 | 13.10 | 13.48 | 13.72 | 13.54 | 13.58 |
| amd:card1:0000:03:00.0: fan | 42%, 2,048 RPM | 44%, 2,193 RPM | 44%, 2,139 RPM | 43%, 2,120 RPM | 43%, 2,126 RPM | 43%, 2,120 RPM |
| amd:card3:0000:07:00.0: fan | 32%, 1,460 RPM | 36%, 1,685 RPM | 33%, 1,530 RPM | 32%, 1,478 RPM | 33%, 1,517 RPM | 33%, 1,535 RPM |
| nvidia:0:00000000:04:00.0: fan | 32% | 32% | 32% | 32% | 32% | 32% |
| tokens checked per window | 1.96 | 1.98 | 1.96 | 1.95 | 1.95 | 1.95 |
| tokens written per window | 1.79 | 1.80 | 1.79 | 1.75 | 1.77 | 1.76 |

\* The CPU's base draw of 15.1 W (measured idle, no model loaded) is subtracted, because the tokens do not cause it. Cards not in use are not counted.

## Session and validation

Replays used the first 54 requests of session-0156b, `--as-live --length own --sampling recorded`; all read 57,307 new tokens. Session times from `replay_session.py summary --ref nv`, for the same 56,410 recorded written tokens including pauses: 452 / 439 / 456 s with 5 and 471 / 462 / 464 s with 8, in run-number order. No NV reference was part of this fixed series, so speedup against NV is unavailable. Answering was 95.7 tok/s for 24 tokens in replay-5-3 and 117.3 tok/s for 59 tokens in replay-8-2, with no answering tokens in the other runs; these small samples are not compared. Replay J/tok is inflated relative to live sessions because the replay writes fewer tokens while reading as much. RAM, motherboard and PSU losses are excluded.

The engines reported front layers 0–13, AMD layers 14–31 and 32–47, two pipeline windows, context 262144, MTP on the front stage and `--mtp-max-t 2`; keep-awake was off and `HSA_ENABLE_SDMA=0` throughout. The manifest inputs were the `iq3_xxs` pack, Qwen3.8 Flash Next IQ3_XXS GGUF, MTP drafter and session-0156b. No build or code changes were made.

All ten runs completed, all after-run checks were normal and no started engine or server remained. Replay prompt mismatches and recorded non-finite, window and link errors were zero; no failed requests were reported. Replay driver pauses are listed above; copy runs had 7 / 7 / 7 / 4 pauses totaling 11.202 / 11.935 / 11.529 / 9.721 s for copy-5-1 / copy-5-2 / copy-8-1 / copy-8-2. Artifacts and full tables are in `out/handoff-0197/`.
