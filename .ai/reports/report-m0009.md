# Report m0009

**Status: Complete.** Tier 2, 2026-12-29. **The helper works on the 4070 and the first R9700: it reads every picture right, frees its card
after 60 s, gives way to the processor when the card is full, and ends cleanly.** A full page takes about 4 s on the 4070 and 6.5 s on
the first R9700, against 38 s on the processor. About 24 of the 60 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. Scripts,
configs, pictures, answers, card samples and the meter recording are in `out/handoff-m0009/`.

## 1. Builds

- Commit `76458580b` for the engines: `build-ncx-hip-pictures` and `build-ncx-cuda-pictures`, both `split-info`
  `0.1.96-76458580b2ad`, `"picture_helper":true`. The other build folders were not touched.
- Without a GPU: split off is the base; `test_ncx_tools` (11), `test_nano` (5), `test_system_probe` (13) pass; stand-in tests 136 of 136.
- **One correction, in `ncx_mixed_setup.py` (with a test), no engine change.** `--pictures 4070` never used the 4070 as handed over:
  its stage filled the room the 12+16+12 layers left with 3.1 GiB of "R4 cache", and the helper found 2.2 GiB free of 4.0 needed.
  When the helper shares a card with an NVIDIA stage, the config now sets `NCX_R4_EXPERTS=0`. `--front-arg --vram-gib` is no way to do
  this: Strata's server removes `--vram-gib` and its value, which breaks the worker's arguments (the engine refused to start).
- `test_nano.py` failed twice in about 30 runs (once 1, once 2 tests; output not kept) and not once in 24 repeats. Cause unknown.

## 2. Does it work

| Task | Result | Log lines / evidence |
| --- | --- | --- |
| 3, first picture on the 4070 | yes, after the correction. 4070: 10.35 GiB before, 13.16 after the small picture, 14.47 peak with the page, 10.35 again 70 s later | `helper started on card 0 (PID .., 0.7 s)`, `picture 672x448: 384 rows in 1.14 s on card 0`, `picture 1204x1540: 2365 rows in 3.75 s on card 0` |
| 6, goes and comes back | yes: two pictures 90 s apart, two starts, both right. `--pictures-idle -1`: helper there before any picture, still there after 90 s and 75 s; it holds 2.3 GiB at rest | two `helper started` lines; one with `-1` |
| 7, gives way | yes: with 2.5 GiB left free, the processor encoded it, right answer, text request fine; after freeing, the card again | `card 0: only 2.3 GiB free, 4.0 needed; the processor encodes this one`, then `384 rows in 0.76 s on card 0` |
| 8, SIGTERM to the helper while it works | the engine **started a new helper and encoded on the card**, not the processor; right answer, 8.0 s to first token; server went on | a second `helper started`, then `2365 rows in 7.12 s on card 0`. **No line says the first one ended** |
| 8, Ctrl+C while a picture is encoded | all processes ended, kernel log empty. The encoding finished (3.18 s); the request got `this instance is draining` | `after-ctrl-c`: no helper, no engine |
| 9, `two-128k --pictures 4070` | yes, both right; 4070 peak 3.0 GiB | `896x448: 512 rows in 1.31 s on card 0` |

Two wording matters: a helper that declines for lack of memory is first logged as `helper: the front stage worker ended with exit code
1`; and the retry after a helper dies in the middle of a picture is silent (`ask` in `ncx_pictures.inc` treats a closed socket like an
idle exit).

## 3. Answers

Temperature 0, the pictures of m0006 and m0007 with their conversation, swap and tool-result requests.

| Picture | Processor | 4070 | First R9700 |
| --- | --- | --- | --- |
| Terminal, chart, shapes, second shapes | right | right | right |
| Page at 1540 px | right | right | right |
| Page with table and footnote | right | right | right |
| 364x1540 packing list | right | right | right |
| Conversation, same-size swap, tool result | right | right | right |
| Twenty in a row | not run | 20 of 20 | 20 of 20 |

- Wording differs between the places in some picture answers; no value differs.
- **Coding request as text: identical, `cpu` against `r9700-1`** (also both turns of the text conversation). The first `r9700-1` run
  differed, because my first version of the correction also switched the 4070's cache off there; the run was repeated with the narrowed one.

## 4. Choosing the card

`triple-256k`, one run each. First token is what a client waits; "encoder" is the engine's log line.

| | Processor | 4070 | First R9700 |
| --- | --- | --- | --- |
| Small (672x448): first token / encoder, s | 3.1 / 2.8 | 0.56 / 0.29 | 0.79 / 0.52 |
| Full page, later ones: first token / encoder, s | 38.8 / 37.6 | 4.0 / 3.15 | 6.5 / 5.65 |
| First picture after the helper starts | - | page: 4.7 s first token (start 0.7 s) | 512-token picture: encoder 2.75 s, later 0.72 (start 0.8 s) |
| Hotspot of the encoding card, twenty in a row, max C | - | 72 (GPU temperature; no hotspot reading) | **98** (memory 76) |
| Above 90 C in the whole run | 0 s | 0 s | 68 s |
| Power of that card, max W | - | 295 | 364 |
| Fan of that card, max | - | **100%** | 3,121 RPM |
| Meter during the picture set, median dB(A) | 43 | 45 | 46 |
| Meter during twenty in a row, median dB(A) | not run | **58** | 53 |
| Card memory while working / 60 s after | - | +4.1 GiB / back | +4.1 GiB / not measured |
| Layers (4070 + R9700 + R9700) | 14+15+11 | 12+16+12, R4 cache off | 14+15+11 |
| Coding request, tok/s | 176 | 161 (another answer) | 176 |

- Idle was 34.5 dB(A). The meter is at one position; single maxima reached 68 to 72 dB(A) in most runs, the processor run too.
- The "picture set" part has text answers between the pictures, so it is nearer to real use than twenty pages back to back.
- The load runs and the second-card limit: the second R9700 never carried the encoder. No run on it was made.
- The 161 tok/s mixes the changed layers, the missing cache and another answer; they were not separated.

## 5. Abnormal-state check

`normal` after every GPU run, kernel logs empty, no amdgpu, NVRM or PCIe error, no process left, swap 0, available RAM never below 47 GiB.
The temperature watchdog never fired.

- **The limit changed during the turn** (`aa101f1d7`, pulled then). Nothing had been skipped or ended under the old one, so nothing was
  repeated for it. From task 6 on: R9700 112 C for 3 s or memory at `temp3_crit` (108 C); for the 4070 I used its slowdown temperature
  plus 2 (94 C for 3 s), after PROJECT.md.
- One start failed (the `--vram-gib` attempt in section 1); it ended by itself.

## 6. Recommendation

- **Default place: the first R9700 (`--pictures r9700-1`).** A full page in 6.5 s, the same layers and the same text as with the processor,
  and a quieter load than the 4070. Its 98 C under twenty pages in a row is within the card's rating.
- **Default seconds: 60.** A new start costs under 1 s.
- `4070` is the choice for the shortest wait (4 s), at full fan and somewhat slower text.
- **The `-pictures` builds can replace `-vision`:** text is identical and every case above passed. Keep `-vision` as the way back. Changing
  `./nano`'s defaults is a step of its own, on the Human User's word.

Not tested: `r9700-2` with the helper, sessions of hours, pictures near the context limit.
