# Handoff m0009: pictures encoded by a helper on any card

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29. Replaces handoff m0008.

## Tier
2

## Objective
The picture encoder runs in a process of its own on a card of our choice, frees that card afterwards, and falls back to the processor when it cannot. Then the numbers to choose the default for `./nano`: the 4070 or the first R9700.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/vision`: `git fetch origin`, a clean `git status`, `git switch mistral/vision`, `git pull --ff-only`.
- **`build-ncx-hip-vision` and `build-ncx-cuda-vision` are the Human User's daily builds.** Do not rebuild, change or delete them, nor `...-split`. Start no GPU run while his server is running; do not stop it yourself.
- New: `ncx vision-worker`, started by the last stage with the first picture, ended by itself 60 s after the last one (`ncx_pictures.inc`). The layer order does not change. The log names it: `pictures: helper started on card`, `picture WxH: N rows in S s on card ...`.
- It checks for 4.0 GiB of free memory before it loads. With less, or after any failure, the processor encodes the picture and the log says why.
- `./nano NAME --pictures cpu|4070|r9700-1|r9700-2`. With `4070` the three-card layouts use 12+16+12 layers, to leave room there.
- **Not tested on a card.** With stand-ins: 136 checks, among them a helper that crashes, hangs, or ends just as a picture comes.
- Report m0007: with the encoder the second R9700 reached 108 C. The first had 92 C, the 4070 76 C, both with fewer pictures.

## Temperature limit
Sample hotspot, memory temperature, power and fan of all cards once per second, with a script that acts by itself. **The R9700s may run up to their rated 110 C hotspot. At 112 C or more for 3 seconds, or when the memory reaches its limit (`temp3_crit`): SIGINT to the server, and no more runs with the encoder on that card** (changed on 2026-12-29 by the Human User; before: 100 C for 10 seconds or 105 C). The other card is still tested.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py`, `test_system_probe.py`, and the stand-in tests into `out/handoff-m0009/fake` (136 checks).
2. **Builds** as in handoff m0001, both with `-DSTRATA_MIXED_SPLIT=ON`, into `build-ncx-hip-pictures` and `build-ncx-cuda-pictures`. `split-info` of both: the same `build`, `"picture_helper":true`. Every `./nano` below gets `--build pictures --port 8090`.
3. **First picture, 4070:** `./nano triple-256k --pictures 4070`. One small picture. Check the answer, the log lines, memory of the 4070 before, during and 70 s later (it must be free again), and the temperatures. Then a full page.
4. **Answers:** the pictures of m0006 and m0007 at temperature 0 with `cpu`, `4070` and `r9700-1`. Every reading right or wrong; and the coding request of m0006 as text, identical with `cpu` and `r9700-1` (same layers).
5. **Load, both cards:** the 14 pictures of m0007, then the same twenty in a row, with `4070` and with `r9700-1`. Per run: highest hotspot, time above 90 C, fan, power, sound if the meter is there, seconds per picture from the log.
6. **It goes away and comes back:** two pictures 90 s apart: two starts, both right. Then `--pictures-idle -1`: it starts with the engine and stays.
7. **It gives way:** fill the 4070 with a small CUDA program of the agent's own until less than 3 GiB are free, send a picture: the processor encodes it, the answer is right, nothing else fails. Free the memory: the next picture is on the card again.
8. **Ending:** Ctrl+C while a picture is being encoded, and SIGTERM to the helper during another. No process stays, the kernel log is empty; after the second, the server goes on.
9. **`two-128k --pictures 4070`:** one picture, one text request.

## Constraints
- One GPU job at a time; the server with its helper is one job. Never SIGKILL a GPU process.
- Between load runs wait until every hotspot is below 50 C.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- No change to fan curves, power limits or upstream's encoder. Small corrections elsewhere on this branch; repeat task 1 after any engine change.

## Hardware Test Budget
60 minutes. Builds, task 1 and cooling down do not count.

## Completion Criteria
Tasks 1 to 9, or the temperature limit for a card and the rest without it.

## Reporting
1. **Builds:** commit, corrections.
2. **Does it work:** tasks 3, 6, 7, 8, 9, one line each with the log lines that show it.
3. **Answers:** per picture and place right or wrong.
4. **Choosing the card:** one table, a row each for processor, 4070, first R9700: small picture, full page (first one with the start of the helper, and later ones), hotspot, fan, sound, memory while working and after, text speed of that layout.
5. **Abnormal-state check.**
6. **Recommendation:** default place and default seconds for `./nano`, and whether the new builds can replace `...-vision`.

No home paths, host or user names in the report.
