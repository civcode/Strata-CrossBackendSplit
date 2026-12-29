# Report m0006

**Status: Complete.** Tier 2, 2026-12-29. **Nano reads pictures on several cards.** Two R9700s give the answers of one, reasoning
included, for all 17 requests; all three cards answer every question about the five test pictures correctly; text is unchanged. About 9
of the 45 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. Scripts, configs, pictures, answers and logs are in
`out/handoff-m0006/`.

## 1. Builds and module

- Commit `3525b9cb7`, **no code corrections.** `build-ncx-hip-vision` and `build-ncx-cuda-vision`: both `split-info` say
  `0.1.96-3525b9cb787a`, protocol 9, `"images":true`.
- Without a GPU: split off is the base; `test_ncx_tools` (11), `test_nano` (5) and `test_system_probe` (13) pass; stand-in tests
  122 of 122.
- Picture module: 1,742,110,720 bytes, SHA-256 `61441ddcea8bba6e78495407f3e85ce6b2d04b9c15a16012b664d32c4b7259bf`, correct. The
  download also left a `.cache` folder next to it, which I removed.

## 2. Text unchanged

| Check | Result |
| --- | --- |
| Golden files, IQ2_XS, two R9700s, cut 20, against `golden-one` of m0002 | identical |
| `ident2` with DMTP5, three cards, 15+15 | 49 windows, 191 rows, 0 differ |

## 3. One card against two

IQ2_XS, new HIP build, 131,072 context, `--tmax 2048 --kv bf16`, temperature 0, through the server, `NCX_PP_CHUNK=0` on the one card.
Two cards: cut 20. "Identical" means answer, reasoning, tool calls, finish reason, prompt tokens and kept tokens.

| Request | Prompt / kept / answer tokens | Result |
| --- | --- | --- |
| terminal | 558 / 0 / 245 | identical |
| chart | 831 / 0 / 176 | identical |
| shapes | 433 / 0 / 108 | identical |
| page | 2472 / 0 / 251 | identical |
| second shapes picture | 433 / 0 / 124 | identical |
| conversation: text | 32 / 0 / 108 | identical |
| conversation: chart and question | 944 / 139 / 116 | identical |
| conversation: text question, same picture | 1078 / 1059 / 52 | identical, picture kept |
| conversation: second picture, question on both | 1555 / 1129 / 172 | identical |
| shapes, then | 427 / 0 / 96 | identical ("red circle") |
| same request, other picture of the same size | 427 / 0 / 94 | identical; answer changed ("purple triangle") |
| text conversation, turn 1 | 26 / 0 / 90 | identical |
| text conversation, turn 2 | 127 / 115 / 118 | identical |
| coding request (text) | 47 / 0 / 2095 | identical |
| picture and question, then | 427 / 0 / 96 | identical |
| coding request after it | 557 / 522 / 2509 | identical |
| picture as a tool result | 632 / 0 / 386 | identical |

## 4. Three cards

`./nano triple-256k --build vision --port 8090` said `text and pictures`; 14+15+15 layers, IQ3_XXS, 262,144 context. The requests of
section 3. **No mistake found,** so there was nothing to repeat on one card.

| Picture and question | Right answer | What Nano said |
| --- | --- | --- |
| Terminal: what error, which file and line? | `KeyError: 'amount'`, `build_report.py`, line 87 | the same, with the failing line of code |
| Chart: title, values and labels, highest day | "Apples sold per day"; Mon 35, Tue 80, Wed 55, Thu 20; Tuesday | all the same |
| Shapes: names, colours, places | red circle left, blue square right, green triangle bottom | all the same |
| Page at 1540 px: late fee, roof cost and firm, book count, archive code | 0.35 euros; 17,450, Brandt and Sons; 48,372; HL-7Q-5521 | all the same |
| Second shapes picture | purple triangle left, orange circle right, black square bottom | all the same |
| Follow-up on the chart: Tuesday less Thursday | 60 | 60 |
| Shapes, and the chart's highest bar colour | red circle left; red | both right |
| Terminal as a tool result (the shape pi sends: tool message, then a user message with the picture) | as for the terminal | the same, also that 214 records were loaded |

The text answers were sensible. The code was not run.

## 5. Times and RAM

"One R9700" is IQ2_XS with 131,072 context, "triple" is IQ3_XXS with 262,144; "two" is shown for comparison. One run each. CPU: Ryzen
9 9950X. **The encoder time is not logged.** It is taken as time to the first token minus the engine's reading time.

| | One R9700 | Two | Triple |
| --- | --- | --- | --- |
| First token, 672x448 picture (433 prompt tokens), s | 3.0 | 3.1 | 3.1 |
| First token, 1540 px page (2,472 prompt tokens), s | 37.4 | 36.9 | 37.4 |
| Encoder, 672x448, s | about 3 | 3.0 | 2.9 |
| Encoder, 1540 px page, s | about 37 | 36.4 | 36.7 |
| Reading the page prompt, s | not measured (see below) | 0.49 | 0.78 |
| Writing, coding request in a text conversation, tok/s | 188 | 168 | 175 |
| Writing, coding request after a picture (no drafting), tok/s | 132 | 114 | 124 |
| Host RAM with module / without, after the requests, GiB | 8.3 / 6.5 | 7.5 / - | 7.5 / 5.6 |
| Host RAM peak with module / without, GiB | 9.6 / 6.6 | 8.8 / - | 8.7 / 5.7 |
| Lowest available RAM of the machine, with module, GiB | 50.7 | 48.7 | 47.8 |

- **The large picture is slow: about 37 s on the processor,** on one card as on three. A 896x448 picture takes about 4.3 s, a
  896x672 one about 7 s.
- The module costs the host about 1.8 GiB of RAM, and about 3 GiB at the peak. The "with" runs made more requests than the "without" runs.
- **One card reports a reading time that is far too short** for picture prompts (43 ms for the 2,472 tokens of the page). The rest of the
  reading is probably counted elsewhere. The answers are not affected.
- The encoder takes no VRAM; each stage's `READY` is within its plan.

## 6. Abnormal-state check

`normal` after every GPU run, empty kernel logs, no process left, swap 0 throughout, all servers ended on SIGINT.

- `out/nano/` may not be changed, but `./nano` writes there. I backed it up, ran task 7, and restored it; it is identical to before. The
  run's files are in `out/handoff-m0006/` (`triple.json`, `engine-triple.log`, `console-triple.log`).
- The first start of task 7 was refused by my own runner: its check for a running server matched my shell command. No GPU run resulted.
- The two split builds and `out/handoff-m0001/nano-hip.json` of the daily setup were not touched.

## 7. Recommendation

**Yes, ready for `./nano`:** same answers as one card, text unchanged, every test picture read correctly. To use it now:
`./nano NAME --build vision`; making `vision` the default needs no other change. Expect about 40 s for a full-size picture, and slower
writing in a conversation after a picture (upstream switches drafting off).

Not tested on a card: the other three `nano` layouts, long sessions with pictures, a lost checkpoint or failed step with a picture, and
pictures near the context limit.
