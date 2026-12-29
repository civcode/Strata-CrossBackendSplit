# Handoff m0007: pictures encoded on the last R9700

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29, after report m0006.

## Tier
2

## Objective
Find out whether the encoder on the last R9700 reads pictures as well as the one on the processor, and how much faster. A full-size picture takes about 37 s on the processor.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/vision`: `git fetch origin`, a clean `git status`, `git switch mistral/vision`, `git pull --ff-only`. **No build needed:** no engine file changed since `build-ncx-hip-vision` and `build-ncx-cuda-vision`. These two are now the Human User's daily builds: do not rebuild, change or delete them.
- Start no GPU run while his server is running; do not stop it yourself. `./nano` writes to `out/nano/`; that is allowed from now on.
- The encoder for the card is upstream's (`ncx_vision.cu`), compiled with HIP. **We know of no test of it on an AMD card.** Memory: 1.6 GiB of weights, up to about 1 GiB more while it works. The last R9700 has 13 GiB or more to spare in every layout.
- Card and processor round differently. Small differences in the wording of an answer are not an error; a wrong reading is.

## Tasks
1. **Start** `./nano triple-256k --pictures gpu --port 8090`. Expected: `text and pictures (gpu)`, and `vision encoder on GPU` in `out/nano/triple-256k.log`. If the encoder or its libraries fail to load, report the message and stop there.
2. **The requests of m0006,** section 4, at temperature 0, then the same with `--pictures cpu`. Compare the content picture by picture.
3. **Difficult detail,** both ways: one more page at 1540 pixels with small text, digits and a table, and one tall and narrow picture. Known answers, as in m0006.
4. **Twenty pictures in a row** with `gpu`, small and large mixed: no error, VRAM on the last R9700 the same after the first and the last, kernel log empty.
5. **Text afterwards:** the coding request of m0006 gives the same answer with `gpu` as with `cpu`.
6. **Times:** first token for the small and the full-size picture, both ways; peak VRAM on the last R9700.
7. **The other layouts,** one picture and one text request each, with the better of the two settings: `triple-256k-blender`, `triple-128k`, `two-128k`.

## Constraints
- One GPU job at a time. Never SIGKILL a GPU process.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- Correct only small errors in tools. An error in the encoder itself is reported, not corrected: it is upstream's code.

## Hardware Test Budget
30 minutes.

## Completion Criteria
Both ways compared on all pictures, the twenty pictures, the times, and one picture in each other layout; or the message that stopped it.

## Reporting
1. **Does it work:** start, log line, errors.
2. **Reading quality:** per picture right or wrong, card and processor.
3. **Times and VRAM,** one table.
4. **Other layouts.**
5. **Abnormal-state check.**
6. **Recommendation:** should `./nano` encode pictures on the card by default, yes or no.

No home paths, host or user names in the report.
