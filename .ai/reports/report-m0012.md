# Report m0012

**Status: Complete.** Tier 2, 2026-12-29. **Tasks 1 to 9 pass.** With read-ahead every compared answer is identical, and long prompts are
read about 2.3 times as fast on `triple-256k`. Under back-to-back long reads it is clearly louder. About 22 of the 45 GPU minutes were
used, always with `HSA_ENABLE_SDMA=0`. Scripts, logs, answers and samples are in `out/handoff-m0012/`; the sound recordings are in the
meter tool's folder.

## 1. Builds

- `build-ncx-hip-overlap` and `build-ncx-cuda-overlap`, both `0.1.96-8b045f672a9b`, protocol 10. The other builds were not touched.
- Without a GPU: split off is the base; `test_ncx_tools` (11), `test_nano` (5) and the 3 `ctest` tests pass; stand-in tests 182 of 183,
  and the read-ahead group 36 of 36 after the correction.
- **One correction, test only** (`8b045f672`): "the workers read at the same time" wanted more than 2.3 s without read-ahead. The workers
  get 10 slowed chunks of 500 rows, so 2.0 s plus overhead; measured 2.18 s three times (1.22 s with read-ahead). The bound is now 2.0 s.

## 2. Same answers

`triple-256k`, temperature 0, drafting on, 300 tokens, three runs each, a new first line per run so nothing was reused. Off and on came
from the same build; `read ahead` appears 9 times in the engine log with it on and never with it off.

| Prompt (tokens) | Off and on |
| --- | --- |
| 1,784 | identical, 3 of 3 |
| 4,533 | identical, 3 of 3 |
| 21,249 (document of m0005) | identical, 3 of 3 |
| 102,850 | identical, 3 of 3 |
| follow-up 1 (103,169) | identical; both resumed at 103,149 |
| follow-up 2 (103,488) | identical; both resumed at 103,468 |

## 3. Speed

Median of three runs.

| Prompt | Read tok/s off / on | First token s off / on | Read gain |
| --- | --- | --- | --- |
| 1,784 | 2647 / 2628 | 0.71 / 0.71 | none (one chunk) |
| 4,533 | 2586 / 4135 | 1.78 / 1.13 | 1.60 |
| 21,249 | 2906 / 6302 | 7.36 / 3.43 | 2.17 |
| 102,850 | 2882 / 6552 | 35.80 / 15.81 | 2.27 |

The first request after a start read at about 1,300 tok/s both off and on (1,784 tokens).

## 4. Where the time goes (102,850 tokens, 51 chunks of 2,017 rows)

```
off: [split] stage 2: ... each: stage 0 285.156 ms, stage 1 297.246 ms, host with drafting 120.021 ms
on:  [split] stage 2: 51 prompt chunks read ahead ...: one every 306.535 ms, 190.274 ms of it waiting for stage 1
on:  [split] stage 0: ... busy 285.186 ms      stage 1: ... busy 294.796 ms
```

The slowest is stage 1 (first R9700, 15 layers), the 4070 is close behind. The host (second R9700, 11 layers) waits about 60% of the time.

## 5. Tasks 5 to 8

| Task | Result |
| --- | --- |
| 5, `two-128k`, 21,249 tokens, three runs | identical; read 3264 / 5071 tok/s, first token 6.57 / 4.25 s, gain 1.55 |
| 6, `ncx_session.py`, 40 turns | **identical**, the same tokens kept; reading 77.5 / 44.7 s, whole session 113.7 / 81.1 s. The picture arguments were removed from the config copy: the tool cannot start with them |
| 7, close 1 s into the 100,000-token prompt | request ended (`the client closed its connection`); next answer (1,784 tokens) identical to the reference, done 2.56 s after the close |
| 7, Ctrl+C 2 s into it | helper 1.20 s, workers 1.32 s, engine 1.50 s, server and `nano` **1.67 s**; nothing left; no signal to the engine; kernel log empty |
| 8, picture in a 5,898-token prompt, `--vision cpu` | read right (`KeyError: 'amount'`, `build_report.py`, line 87); read ahead in 3 chunks |

## 6. Heat and sound

102,850 tokens five times in a row, `triple-256k`, one sequence each. Values are from the first request to the end of the last. Answers
identical again. Cards started below 50 C.

| | Off | On |
| --- | --- | --- |
| Time for 5 runs | 194 s | 94 s |
| First R9700: hotspot max, W avg / max, fan RPM avg / max | 86 C, 141 / 403, 1839 / 2112 | 93 C, 262 / 401, 2449 / 2948 |
| Second R9700 (host) | 80 C, 99 / 298, 1441 / 1589 | 87 C, 174 / 310, 1756 / 2120 |
| 4070 (GPU temperature, fan %) | 71 C, 131 / 176, 31 / 33 | 75 C, 214 / 261, 36 / 54 |
| Meter dBA, median / max | 42.2 / 66.6 | 51.0 / 56.0 |
| Energy per run, three cards | 14.3 kJ | 12.1 kJ |

- Meter before the first request: 36.3 and 35.7 dBA. The off maximum is a single spike.
- A first pair of sequences was **discarded for sound**: the room was at 48 to 51 dBA with all GPU fans idle. It agreed on time, power and
  energy. The repeats started after the meter was quiet.
- Fans were still rising at the end of the on sequence, so longer reading could be louder. CPU power was not measured.
- An unrelated CPU process (one core, not from this turn) was running during the sound runs.

## 7. Abnormal-state check

`normal` after every GPU run, kernel logs empty, no process left, swap 0, available RAM never below 48 GiB, temperature watchdog silent.

## 8. Recommendation

**Yes, read-ahead on by default.** Same answers, 2.2 to 2.3 times the reading speed on long prompts, 15% less card energy per long read,
no cost below 2,048 tokens. The price is sound and heat while it reads: 51 against 42 dBA in five reads in a row. One 100,000-token read
takes 16 s instead of 36; if quiet matters more, `NCX_SPLIT_AHEAD=0` gives the old behaviour.

**Another cut:** likely, not measured. `[14, 12]` instead of `[14, 15]` moves three layers from the slowest R9700 to the idle one. Writing
should not change (equal cards), the 4070 would become the slowest stage at 285 ms instead of 307 (about 7% faster reading), and the load on
the two R9700s would be more even. `[12, 13]` might read about 15% faster but would move two layers off the 4070, which writes faster per
layer (m0005), so writing would lose a percent or two. Layers do not all cost the same, so both need a measurement.
