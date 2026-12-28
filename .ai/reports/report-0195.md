## The C++ session with 8 cores

| | 4070 alone | one R9700 | 1+1, 16 GB (simulated) |
|---|---:|---:|---:|
| thinking, tok/s | 85.6 | 87.8 | 90.7 |
| tool calls, tok/s | 116.2 | 121.5 | 124.6 |
| Prompts, average of all, tok/s | 785 | 1,734 | 1,496 |
| reading, s | 73.0 | 33.1 | 38.3 |
| new tokens | 57,307 | 57,307 | 57,307 |
| thinking, tokens | 15,008 | 16,370 | 20,441 |
| tool calls, tokens | 33,444 | 26,086 | 31,178 |
| drafts accepted, % | 76.3 | 74.4 | 74.0 |
| expert hits in decode, % | 81.0 | 98.3 | 91.3 |
| expert slots in the log | 5,499 | 15,594 | 7,168 / 5,020 |
| K/V streaming | yes | yes | no |
| prompt mismatches | 0 | 0 | 0 |
| driver pauses | 0 / 0.0 s | 0 / 0.0 s | 0 / 0.0 s |
| non-finite, window or link errors | 0 | 0 | 0 |
| 4070: W (busy %), VRAM peak MiB | 178 (99%), 15,871 | - | 86 (27%), 15,405 |
| CPU: W (busy %) | 88 (24%) | 69 (24%) | 78 (26%) |
| W, cards in use and CPU | 266.5 | 359.5 | 389.3 |
| J/tok* | 2.80 | 3.52 | 3.74 |
| writing: ms per step | 26.9 | 25.2 | 24.3 |
| R9700: W (busy %), VRAM peak MiB | - | 290 (99%), 31,990 | 226 (90%), 15,718 |

\* The CPU's base draw of 15 W (measured idle, no model loaded) is subtracted, because the tokens do not cause it. Cards not in use are not counted. The 16 GB are simulated. RAM, mainboard and power supply losses are not included. Replays write fewer tokens than the recording while reading as much, raising J/tok, especially for slower readers.

## 1+1 at 16 GB: 8 cores against the runs with 16 cores, same session and engines, another day

| | 8 cores | 0192 256k-1 | 0192 256k-2 | 0193 11-16-same-1 | 0193 11-16-same-2 | 16 cores, mean (range) | difference |
|---|---:|---:|---:|---:|---:|---:|---:|
| thinking, tok/s | 90.7 | 92.3 | 91.0 | 88.6 | 88.9 | 90.2 (88.6-92.3) | +0.6% (inside the range) |
| tool calls, tok/s | 124.6 | 123.4 | 123.6 | 125.7 | 125.2 | 124.5 (123.4-125.7) | +0.1% (inside the range) |
| Prompts, average of all, tok/s | 1,496 | 1,516 | 1,511 | 1,517 | 1,519 | 1,516 (1,511-1,519) | -1.3% (outside the range) |
| reading, s | 38.3 | 37.8 | 37.9 | 37.8 | 37.7 | 37.8 (37.7-37.9) | +1.3% (outside the range) |
| writing: ms per step | 24.3 | 24.5 | 24.0 | 24.8 | 24.6 | 24.5 (24.0-24.8) | -0.9% (inside the range) |
| drafts accepted, % | 74.0 | 72.7 | 71.5 | 75.3 | 74.5 | 73.5 (71.5-75.3) | +0.7% (inside the range) |
| expert hits in decode, % | 91.3 | 90.7 | 91.0 | 90.6 | 90.1 | 90.6 (90.1-91.0) | +0.7% (outside the range) |
| W, cards in use and CPU | 389.3 | 412.3 | 413.1 | 416.1 | 411.9 | 413.3 (411.9-416.1) | -5.8% (outside the range) |
| J/tok* | 3.74 | 4.00 | 4.10 | 3.90 | 4.02 | 4.00 (3.90-4.10) | -6.6% (outside the range) |
| CPU: W (busy %) | 78 (26%) | 102 (49%) | 102 (49%) | 103 (49%) | 103 (48%) | - | - |

One run against four from other days: a value inside their range shows no difference; one outside is a hint, not a finding. The 1+1 thinking and tool-call rates are inside the range; reading is 1.3% slower than the four-run mean. The 4070's 85.6 / 116.2 tok/s against report 0157's 91.9 / 124.3 is only a rough comparison: the older engines and replay method made thinking appear too fast.

## Session time

For this one slice, using the recording's 56,410 written tokens and the replay summary's measured rates and pauses:

| | 4070 alone | one R9700 | 1+1, 16 GB (simulated) |
|---|---:|---:|---:|
| session time, s | 621 | 568 | 563 |
| speedup against 4070 | 1.00x | 1.09x | 1.10x |

# Report 0195 — method and safety

One C++ session, 54 requests, one replay per setup: `--as-live --length own --sampling recorded`. The engine main thread and seven workers use 8 cores; the server and other programs are not restricted. The 1+1 setup's 16 GB limit is simulated. HSA_ENABLE_SDMA=0 was set for every run. No build, code change or system setting change was made.

All three replays completed in the planned order with zero failed requests, normal after-run checks and placement as planned. No prompt mismatch, driver pause, non-finite event, window error or link error was recorded. Answering speeds are omitted because each run had fewer than 1,000 answering tokens.
