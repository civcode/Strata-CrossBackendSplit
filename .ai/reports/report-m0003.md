# Report m0003

**Status: Complete.** Tier 2, 2026-12-28. **The split drafts, answers through the server like one card at the same settings, and ends
cleanly when a worker is lost.** On IQ3_XXS and IQ3_S, which do not fit one R9700, two cards write about 5% faster and read a long
document 21 to 24% faster. No source file was changed. HIP only, about 15 of the 45 GPU minutes, always with
`HSA_ENABLE_SDMA=0`. Configs, scripts, logs and answers are in `out/handoff-m0003/`.

## Corrections to the handoff

1. **`spec2` does not use fixed windows** (roadmap: it picks sizes from measured times), so its cycle count cannot be expected to
   repeat. `ident2` is the fixed-window check.
2. **The one-card configs of m0002 read prompts in other chunk sizes than the split,** so long prompts gave other answers. The split
   always uses `--tmax 2048`; one card uses the R9700 table's 1024, and in pool mode 4096 (`NCX_PP_CHUNK`). With equal settings
   (`--tmax 2048 --kv bf16`, for pool mode also `NCX_PP_CHUNK=0`) every answer is identical, reasoning included. m0002's
   IQ3_XXS against IQ2_XS comparison had this difference in it, too. Not changed in any tool.

## 1. Drafting (IQ2_XS, cut 20)

| | One card (m0002) | Split |
| --- | --- | --- |
| `ident2` | 49 windows, 191 rows, 0 differ | 49 windows, 191 rows, 0 differ |
| `spec2` identical outputs | 4 of 4 | 4 of 4 |
| `spec2` cycles (plain), tau | 590 (201), 1.73 | 603 (202), 1.69 |
| `spec2` plain / drafting tok/s | 104.5 / 143.5 | 89.1 / 123.9 |
| Draft / verify ms per cycle | 0.95 / 11.13 | 0.95 / 12.75 |

## 2. Server

Cuts chosen by `ncx_mixed_setup.py` at 131,072 context (layers, GiB left per card): IQ2_XS 22+18, 14.80 / 14.27; IQ3_XXS 21+19,
11.57 / 11.99; IQ3_S 21+19, 10.29 / 10.52. All experts are in VRAM; `ncx_check_launch.py` passed with each start's log.

- **Same answers: yes, at equal settings** (IQ2_XS): code 2,095, document 785, follow-up 470, sampled (seed 7) 600 and short 90
  tokens, all identical to one card. Against m0002's settings only the code answer matched (document 785 against 584); one card
  repeated its own 584 and 403.
- **Stopped request:** closed after 50 chunks; the short one after it answered normally.
- **A full-on-one-card model gains nothing:** IQ2_XS writes about 10% slower in the split (158 / 124 / 130 against 176 / 138 / 142
  tok/s, one run each).
- **Lost worker:** SIGTERM to `front-stage` during an answer. The request failed with `mixed split: stage 0: front link: the front
  stage worker closed the socket`, host and worker ended, no engine process stayed. A new start answered a request.

## 3. One card against two

Temperature 0, drafting on, 131,072 context, fresh server per run. **A** = split, **B** = one card with its own defaults (the
handoff's runs), **C** = one card with the split's chunk sizes (added; the only runs whose answers equal A's). One card holds the
experts in pool mode (25 GiB VRAM; pinned RAM 30.5 GiB XXS, 33.2 GiB S). Each cell: code / document / follow-up. Prompts are 47,
21,240 and 21,8xx or 22,0xx tokens (18 new in the follow-up).

| Run | Build | | Answer tokens | Write tok/s | Read tok/s (document) | Drafts accepted | RAM low MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | XXS | A | 2917 / 579 / 422 | 162.5 / 126.8 / 134.4 | 3332 | 1265/2009, 257/484, 198/335 | 52,588 |
| 3 | XXS | A | 2917 / 579 / 422 | 161.9 / 126.4 / 134.6 | 3322 | 1264/2016, 257/487, 202/350 | 52,497 |
| 7 | XXS | C | 2917 / 579 / 422 | 149.7 / 131.5 / 140.7 | 2760 | 1282/2162, 257/526, 206/378 | 23,391 |
| 2 | XXS | B | 2917 / 837 / 505 | 149.3 / 132.6 / 137.0 | 3001 | 1282/2155, 372/739, 239/446 | 23,447 |
| 4 | XXS | B | 2917 / 837 / 505 | 141.4 / 135.6 / 136.8 | 2997 | 1261/2000, 385/748, 241/458 | 23,368 |
| 5 | S | A | 2648 / 519 / 442 | 145.1 / 117.9 / 131.5 | 3322 | 1286/2074, 232/463, 208/350 | 52,499 |
| 8 | S | C | 2648 / 519 / 442 | 134.5 / 123.7 / 136.4 | 2674 | 1304/2237, 230/497, 197/378 | 20,554 |
| 6 | S | B | 2648 / 771 / 494 | 134.3 / 127.1 / 143.2 | 2946 | 1305/2235, 380/715, 196/387 | 20,574 |

- **IQ3_XXS: writes 5% faster, reads 21% faster** (A against C; code +8%, document and follow-up -4%).
- **IQ3_S: writes 4% faster, reads 24% faster** (A against C; code +8%, document -5%, follow-up -4%).
- Against B, one card as it starts by itself: reading +11% (XXS) and +13% (S); the code answer, identical there too, is written
  about 12% and 8% faster.
- **The writing gain is about the size of the run-to-run spread** (one card's code answer: 141 to 150 tok/s over three runs). C and
  the IQ3_S runs are single runs. Two cards hardly write faster.
- The answers were not judged for quality. The read speeds of the short prompts say nothing.
- Swap did not grow in any run.

## 4. Where the time goes (IQ3_XXS, code answer, per window of 4.1 rows)

| Part | ms |
| --- | --- |
| First stage (layers 0:21) | 8.47 |
| Waiting and copies (host's wait 8.52 less that) | 0.05 |
| Second stage, head, sampling and drafting | 10.33 |
| of which drafting | about 1 (0.95 in `spec2` on IQ2_XS; `[split]` does not separate it) |

The two run one after the other: 955 windows x 18.85 ms = 18.0 of the answer's 18.75 s. IQ3_S is alike (8.25 and 10.28). A prompt
chunk of about 1,930 rows: first stage 348 ms, host 238 ms, also one after the other. Commits: 0.02 ms.

## 5. Abnormal-state check

`normal` after every GPU run, kernel logs empty, no process left. All processes ended by themselves, on SIGINT, or on the test's
SIGTERM.

## 6. Recommendation

The link costs almost nothing; each card waits while the other works.
Reading: let the stages work on different prompt chunks at once (at most about 1.7x by the times above).
Writing: only faster kernels, or overlap across windows, which drafting makes hard; expect little.
Decide on the split for IQ3 by the freed RAM (about 30 GiB) and VRAM and by reading speed, not by writing speed.
