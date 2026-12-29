# Report m0015

**Status: Complete.** Tier 2, 2026-12-29. **Tasks 1 to 9 pass.** With the cache, going back to a conversation takes about 1 s instead of
4 to 12 s (20,000 to 87,000 tokens), and every compared answer is identical. No kernel message in any run. About 14 of the 35 GPU
minutes were used, always with `HSA_ENABLE_SDMA=0`. Scripts, logs, answers and samples are in `out/handoff-m0015/`.

## 1. Builds

- `build-ncx-hip-chats` and `build-ncx-cuda-chats`, both `0.1.96-3ffce9ad37fd`, protocol 11, `"chat_cache":true`. The other builds were
  not touched. **No corrections.**
- Without a GPU: split off is the base; `test_ncx_tools` (11), `test_nano` (8), the 3 `ctest` tests and all 230 stand-in checks pass.

## 2. Same answers

`triple-256k` (14+14+12). For `ncx_session.py` the config is the one of `./nano --chats ...` without the picture arguments.

| Task | Result |
| --- | --- |
| 3, small (2 chats, 3 turns, 3,000 and 6,000 tokens) | complete; every change after the first round resumed |
| 4, 4 chats of 20,000 to 87,000 tokens, 5 turns, 8 GiB, against `--alone` without cache | **identical**, 20 of 20; all 16 changes after the first round resumed |
| 6, 100,000 and 200,000 tokens, 5 changes, against `--alone` | **identical**, 6 of 6; all 4 changes back resumed |
| 7, task 4 with 2 GiB | complete, no error. Every answer that differs from task 4 was read again from the start (kept 0); the others are identical |

## 3. What it saves

Seconds to the first token on a change back, including 1,500 new tokens to read. Without the cache the whole conversation is read again.
Medians of four changes (tasks 4 and 5); 100,000 and 200,000 tokens are from task 6, two changes each, "without" is their first read.

| Conversation (tokens) | Without cache | With cache | Park | Restore |
| --- | --- | --- | --- | --- |
| 22,000 to 27,000 | 3.72 s | 0.92 s | 93 to 101 ms | 13 to 22 ms |
| 42,000 to 47,000 | 6.50 s | 0.79 s | 168 to 186 ms | 20 to 27 ms |
| 62,000 to 67,000 | 9.25 s | 0.92 s | 215 to 233 ms | 25 to 34 ms |
| 82,000 to 87,000 | 12.25 s | 1.04 s | 284 to 453 ms | 32 to 40 ms |
| 100,000 to 103,000 | 14.8 s | 1.42, 1.51 s | 352 to 369 ms | 37 ms |
| 200,000 to 203,000 | 34.6 s | 1.46, 1.58 s | 625 to 641 ms | 63 to 64 ms |

Without any change (`--alone`) a turn took 0.6 to 1.0 s at 100,000 and 200,000 tokens, so a change costs about 0.6 s there.

## 4. RAM

PSS of all processes. The meter of task 8 and 9 includes the server and `nano`; the session runs are engine and workers only.

| | GiB |
| --- | --- |
| At rest, `./nano`, `--chats 8` and `--chats 0` | **9.29 and 9.29** (9,509 MiB both) |
| Of that: host engine, 4070 and first R9700 workers, server | 4.0, 3.7 and 1.3, 0.2 |
| Highest, real server (task 8, with the picture helper) | 12.8 |
| Highest, sessions: without cache / with 8 GiB / with 2 GiB | 11.6 / 15.1 / 13.3 |
| Lowest available RAM in any run | 45 |

- **Budget against use:** 8 GiB given, at most 3.60 GiB used (four chats 3.47, the two large ones 3.60), no eviction. Each of the two
  workers held up to 1.32 GiB of it, the host the rest (about 1 GiB).
- **2 GiB:** `used=` at most 1,987 of 2,048 MiB, 16 evictions. Only one change resumed: four conversations in turn are the worst case for
  dropping the oldest one.
- A conversation took about 1.3 GiB at 100,000 tokens and 2.3 GiB at 200,000.

## 5. Task 8, the real server

`./nano triple-256k --build chats --vision cpu`, two chats through the API in turn, one with a picture.

| Step | Result | Evidence |
| --- | --- | --- |
| Three changes | right answers (`HERON-4417`, then 4418; `build_report.py --month march`) | 4,915, 2,994 and 5,072 tokens cached; `conv-cache: restored ... in 4.9 to 7.6 ms` |
| Close 1 s into a 100,000-token prompt, back to the first chat | resumed and right | 5,176 of 5,191 tokens cached; first token after 0.58 s |
| The stopped prompt | not kept, as designed | `the conversation of 6144 tokens is not kept: ... the front stage holds 8192` |
| Ctrl+C right after a change (at the first token) | all ended after **0.82 s**, nothing left, **no signal to the engine** | helper 0.46 s, workers 0.58, engine 0.70; 3,155 tokens cached before it |

## 6. Abnormal-state check

`normal` after all nine runs (tasks 3, 4 twice, 5, 6 twice, 7, 8, 9). **The kernel log had no line after any of them.** No process left,
swap 0, temperature watchdog silent. Highest hotspot 95 C (both R9700s, sessions without cache or with 2 GiB). About 50 conversations
were parked and 30 restored; that is not a long run, so the copy path between the AMD cards and RAM is not proven beyond this.

## 7. Recommendation

**Yes, on by default in `./nano`, with 8 GiB.** It costs no RAM until a chat is left, the answers are exact, and a change back takes about
1 s instead of up to 35 s. 8 GiB holds about six chats of 100,000 tokens or three of 200,000. 2 GiB is too small for more than one long
chat beside the live one.
