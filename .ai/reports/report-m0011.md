# Report m0011

**Status: Complete.** Tier 2, 2026-12-29. **Tasks 1 to 7 pass.** A stop during a picture on the processor now takes effect at once:
everything has ended 0.93 s after Ctrl+C, with no signal to the engine. The card paths and `--vision-idle -1` work with this build.
About 6 of the 20 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. Scripts, logs and answers are in `out/handoff-m0011/`.

## Builds

- Commit `b9c8ca730`. `build-ncx-hip-pictures` and `build-ncx-cuda-pictures` rebuilt in place while no server ran; both `split-info`
  `0.1.96-b9c8ca7307b2`. `-vision` and `-split` were not touched. **No corrections.**
- Without a GPU: split off is the base; `test_ncx_tools` (11) and `test_nano` (5) pass; stand-in tests 147 of 147.

## Tasks 3 to 7

`./nano triple-256k`, one run each.

| Task | Result | Log lines / evidence |
| --- | --- | --- |
| 3, small picture and coding request | both **identical** to m0010, reasoning included; 168 tok/s (m0010: 176) | `picture 672x448: 384 rows in 3.59 s on the processor` |
| 4, Ctrl+C 10 s into a page on the processor | helper ended after **0.50 s**, workers 0.70, engine 0.82, server and `nano` **0.93 s**; no SIGTERM, no SIGKILL; nothing left | `picture 1204x1540: stopped after 10.54 s on the processor`; the server's signal log is empty |
| 4, start again at once | no "already running"; ready, and a second picture read right; its Ctrl+C left nothing | `nano: ... text and pictures (cpu, loaded when needed)` |
| 5, client closes 5 s into a page | stopped 0.7 s later; the next small picture read right with a new helper | `picture 1204x1540: stopped after 5.60 s on the processor`, `helper started on the processor`, `384 rows in 3.26 s` |
| 6, `--vision 4070` | both right | `helper started on card 0`, `384 rows in 1.15 s`, `2365 rows in 3.77 s` |
| 6, `--vision r9700-1` | both right | `384 rows in 2.56 s`, `2365 rows in 5.66 s` |
| 6, Ctrl+C 3 s into a page on the first R9700 | all processes ended after **3.96 s**, as designed: the card finished the picture; no signal to the engine, kernel log clean | a second `2365 rows in 5.66 s on card 0`; `this instance is draining` to the client |
| 7, `--vision-idle -1`, processor | helper there before the first picture and 90 s after it, same process | `text and pictures (cpu, loaded at the start)`, one `helper started on the processor` |

## Abnormal-state check

`normal` after all six runs, kernel logs empty, no amdgpu, NVRM or PCIe error, no process left, swap 0, available RAM never below
47 GiB. The temperature watchdog stayed silent; highest hotspot 89 C (first R9700, task 6), 4070 76 C.

## Recommendation

**Yes, merge `mistral/vision` into `mistral/m4-mixed-cards` and `feat/mistral-split`.** The finding of m0010 is fixed and its open
tasks pass. Not repeated on this build: the full picture sets, a helper killed by SIGTERM and a full card (m0009, with the build before;
stand-ins cover them). The 168 tok/s of task 3 is one run with an identical answer and was not looked into.
