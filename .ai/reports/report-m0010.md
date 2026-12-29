# Report m0010

**Status: Stopped (safety).** Tier 2, 2026-12-29. **Tasks 1 to 5 are done; 6 and 7 were not run.** With the new builds the encoder on the
processor comes with the first picture and leaves after 60 s: the engine holds 1.8 GiB less RAM and gives the same answers. After
Ctrl+C during a full page (task 5) the helper was **still running** when the after-run check looked, so no further GPU run was made. It
ran on the processor only and ended by itself; no SIGKILL was sent. About 12 of the 30 GPU minutes were used, always with
`HSA_ENABLE_SDMA=0`. Scripts, logs, answers and memory samples are in `out/handoff-m0010/`.

## 1. Builds

- Commit `1442a9479`. `build-ncx-hip-pictures` and `build-ncx-cuda-pictures` rebuilt in place while no server ran; both `split-info`
  `0.1.96-1442a947914d` with `"picture_helper_cpu":true`. `-vision` and `-split` were not touched.
- Without a GPU: split off is the base; `test_ncx_tools` (11), `test_system_probe` (13) pass; `test_nano` (5) passed **five of five
  times**, output kept; stand-in tests 142 of 142.
- No corrections.

## 2. Old build against new

`./nano triple-256k`, encoder on the processor, temperature 0, one run each. RAM is PSS in GiB; "old" is the m0009 build, which loads
the encoder at the start.

| | Old | New |
| --- | --- | --- |
| RAM after the start (engine) | 5.7 | **3.9** |
| RAM while a full page is encoded (engine + helper) | 7.2 | 7.3 to 7.8 |
| RAM with the helper waiting | - | 6.1 |
| RAM 70 s after the last picture | 6.0 to 6.1 | **4.3** |
| First token, small picture: first / later, s | 3.9 / 3.1 | 4.6 (helper starts) / 3.1 |
| First token, page: with a new helper / later, s | - / 38.2 to 38.8 | 40.7 / 39.2 to 42.2 |
| Encoder, full page, s | 37.1 to 37.9 | 38.2 to 41.3 |
| Coding request, tok/s | 176 | 176 |
| Answers (4 pictures, coding request, 2 more pictures) | | **all identical**, reasoning included |

- Two pictures 90 s apart: two helper starts (`helper started on the processor`), both right. The four pictures within 60 s of each
  other: one start.
- The helper's environment has `CUDA_VISIBLE_DEVICES=-1` and `HSA_ENABLE_SDMA=0`.
- The page took up to 4 s longer with the helper in two of three encodes. One run, so not established.

## 3. Tasks 5, 6, 7

**Task 5, Ctrl+C 10 s into a page on the processor** (helper already loaded):

| After Ctrl+C | What happened | Evidence |
| --- | --- | --- |
| 20.5 s | the server's `STOP`/`QUIT` wait (20 s) ran out and it sent **SIGTERM** to the engine, which ended; workers with it | signal log of the server: `signal 15 to <engine>`; no signal 9 |
| about 23 s | the server had said `[strata] stopped` | console log |
| 22 s | **helper still running**, encoding | RAM samples; after-run check: `still running: engine pid ..` (the helper) |
| by 32 s | helper gone; cards at 57 MiB, kernel log clean | checked by hand |

- So the answer is: everything ended between 22 and 32 s after Ctrl+C (the exact moment was not caught, my script crashed on a bug of its
  own), the server does send a harder signal, SIGTERM and not SIGKILL, and one process outlives the server.
- **Why:** the engine waits for the helper's reply and reads no `QUIT` meanwhile. The helper sees that the engine is gone only when it
  has finished the picture. A page that starts later in the encode would leave it up to about 40 s.
- The old build was not tried this way. There the encoder is inside the engine, so SIGTERM should end it too.

**Task 6 (`--vision 4070`, `--vision r9700-1`): not run. Task 7 (`--vision-idle -1`): not run.** The card paths of this build have not
run on the hardware; m0009 tested them with the build before.

## 4. Abnormal-state check

`normal` after the two runs of tasks 2 and 4. After task 5: **failed**, one process still running, as above. Devices present, no kernel
error, no swap, temperature watchdog silent (highest hotspot 67 C). The leftover ended by itself; nothing was signalled by me.

## 5. Recommendation

**Do not merge yet.** The processor path does what was asked, but the card paths and `--vision-idle -1` are unchecked on this build.

1. **To finish:** the Human User's word to resume GPU runs, then tasks 6 and 7, about 4 GPU minutes.
2. **For Chat AI:** let the helper end when its engine is gone, for example a thread in `vision-worker` that watches the socket and exits
   when it closes. A small change in `ncx_pictures.inc`; it needs a rebuild and a repeat of task 5. Without it, a new start within that
   half minute would find the old helper and `./nano` would report that an engine is still running.
