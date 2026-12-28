# Handoff m0006: pictures in the split

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
Nano reads pictures on several cards: the answers of two R9700s are those of one, all three cards give correct answers about real pictures, and text works as before.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/vision`, on top of the tested split. `git fetch origin`, a clean `git status`, `git switch mistral/vision`, `git pull --ff-only`.
- **The Human User works daily with `./nano`, `build-ncx-hip-split` and `build-ncx-cuda-split`.** Do not rebuild, change or delete these two folders, `out/nano/` or `out/handoff-m0001/nano-hip.json`. Start no GPU run while his server is running; do not stop it yourself.
- How it works: the host encodes the pictures on the processor and sends the result to the first stage, which puts it in place of the picture's tokens. The server is upstream's and unchanged.
- **Not tested on a card.** With the stand-in for the GPU runtime and for the encoder, one to three workers give the answers of one process: a picture in the kept part of a conversation, a new one, several, one over several prompt chunks, a lost checkpoint, a failed step. The code compiles for sm_89 and type-checks for gfx1201 (HIP 5.7 headers). The real encoder has never run here.
- Upstream switches the DMTP5 drafter off for a request with a new picture, and for what follows it in that conversation. So writing is slower there. That is expected, also on one card.

## Tasks

### 1. Without a GPU
`check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py`, `test_system_probe.py`, then the stand-in tests (`mixed_split/tests/fake_gpu/README.md`) into `out/handoff-m0006/fake`. Expected: all pass, 122 checks in the last one.

### 2. Builds
As in handoff m0001, task 2, both with `-DSTRATA_MIXED_SPLIT=ON`, **into new folders:** `build-ncx-hip-vision` and `build-ncx-cuda-vision`. Expected: `split-info` of both shows the same `build` and `"images":true`. Correct ordinary build errors.

### 3. The picture module
1,742,110,720 bytes, SHA-256 `61441ddcea8bba6e78495407f3e85ce6b2d04b9c15a16012b664d32c4b7259bf`. Skip the download if the file is there and right.
```bash
hf download strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata NemoChonk-Nano-95B-A7B-Vision.strata \
  --revision d3b310494081437ae27c6617e733d733ce43a098 --local-dir ~/data/models/nemochonk
sha256sum ~/data/models/nemochonk/NemoChonk-Nano-95B-A7B-Vision.strata
```

### 4. Text is unchanged
Golden files with IQ2_XS on two R9700s, cut 20, new builds, options of m0002, against `out/handoff-m0002/golden-one`: identical. `ident2` with DMTP5 on all three cards (cut 15+15): `0 rows differ`.

### 5. Test pictures
Make five with Python and Pillow in `out/handoff-m0006/pictures/`, so that the right answer is known: a dark terminal screenshot with an error message and a line number; a bar chart with labels and values; coloured shapes with a clear left and right; a page of small text at 1540 pixels; and a second picture of exactly the same size as the shapes, with other shapes. No personal pictures or screenshots.

### 6. One card against two
IQ2_XS, both with the new HIP build, 131,072 context, `--tmax 2048 --kv bf16`, temperature 0, through the server: one process on one R9700 (`"nemochonk_vision_device": "cpu"`), and the split on two (`ncx_mixed_setup.py config ... --vision FILE`). The same requests in both:
1. each of the five pictures with a question;
2. a conversation: text, a picture, a question about it, then a text question about the same picture (it must keep its tokens), then a second picture and a question about both;
3. the shapes, then the same request with the other picture of the same size: the answer must change;
4. a text conversation afterwards.

Expected: identical answers, reasoning included, and the same number of kept tokens. If an answer differs, repeat it on one card alone before anything else.

### 7. All three cards
IQ3_XXS with `./nano triple-256k --build vision --port 8090`. It must say `text and pictures`. The requests of task 6, judged by content: is what it says about the pictures right? Then one picture as a tool result in a conversation, as an agent such as pi sends it.

### 8. Times
For `triple` and for one R9700: how long the encoder takes for a small and for the 1540-pixel picture, how long the prompt takes to read, writing speed in a text conversation and after a picture, RAM of the host process with and without the module.

## Constraints
- One GPU job at a time. Never SIGKILL a GPU process.
- Swap growth while a model loads is only recorded. More than 64 MiB after `READY`, or less than 8 GiB of available RAM, ends the run.
- Under `~/data/models` only the picture module is added.
- Small corrections on this branch; repeat task 1 after any engine change. Report anything that changes the design.

## Hardware Test Budget
45 minutes. Builds, hashes and task 1 do not count.

## Completion Criteria
Tasks 4 and 6 identical; task 7 right for the large, clear contents, with every mistake listed; the times of task 8.

## Reporting
1. **Builds and module:** commit, corrections, hash.
2. **Text unchanged:** golden files, `ident2`.
3. **One card against two:** one line per request.
4. **Three cards:** per picture the question, the right answer, what Nano said. Tell a wrong reading by the model from an error of the split: does one card say the same?
5. **Times and RAM,** one table.
6. **Abnormal-state check.**
7. **Recommendation:** is this build ready for the Human User's `./nano`, yes or no, and why.

No home paths, host or user names in the report.
