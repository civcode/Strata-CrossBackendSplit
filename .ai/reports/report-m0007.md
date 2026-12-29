# Report m0007

**Status: Complete.** Tier 2, 2026-12-29. **The encoder on an AMD card works and reads every test picture correctly, but on the last
R9700 (the one `./nano` uses) it is hot and very loud: hotspot 108 C of a 110 C limit, 64 dB(A) against 34.5 idle.** On the other R9700
it was far quieter. About 28 of the 30 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. No build, engine file or tool was changed.
Scripts, configs, pictures, answers, samples and meter recordings are in `out/handoff-m0007/`.

Beyond the handoff, on the Human User's requests during the turn: the sound level meter was recorded, and the encoder was also tried
on the first R9700 and on the 4070. "First" and "second" R9700 are cards 0 and 1 of `./nano`; the second is the last stage there.

## 1. Does it work

`./nano triple-256k --pictures gpu` says `text and pictures (gpu)`; the log says `vision encoder on GPU: VRAM 1.68 GiB, RAM 0.00 GiB`.
No load error, no `ERR` or `is lost` in any engine log.

## 2. Reading quality

**Every picture was read correctly on the processor and on all three cards.** Each was asked at temperature 0.

| Picture | Processor | Second R9700 | First R9700 | 4070 |
| --- | --- | --- | --- | --- |
| Terminal, chart, shapes, second shapes (m0006) | right | right | right | right |
| Page at 1540 px (m0006) | right | right | right | right |
| New page at 1540 px: small text, table, 12 px footnote (7 values) | right | right | right | right |
| New 364x1540 packing list (5 answers) | right | right | right | right |
| Conversation, same-size swap, tool result (m0006) | right | right | right | right |

- Wording differs from the processor's in some answers; no value differs.
- **Twenty pictures in a row** (second R9700, small numbers and full pages in turn): 20 of 20 right, no error, kernel log empty. VRAM on
  that card was 14,631 MiB after the first (a small one), then 15,940 MiB after the second and unchanged to the twentieth.
- **Text afterwards:** the coding request gives the same answer and reasoning with the encoder on either R9700 as on the processor. With
  the 4070 as last stage it differs, as expected: the head then runs on CUDA.

## 3. Times, VRAM, heat and sound

`triple-256k`, one run each unless noted. Small is 672x448, full is the 1188x1540 page. Encoder time is first token less the engine's
reading time (it is not logged).

| Encoder on | Processor | Second R9700 | First R9700 | 4070 |
| --- | --- | --- | --- | --- |
| First token, small, s | 3.1 | 2.1 or 0.8 | 0.8 | 0.55 |
| First token, full, s | 37.7 | 17.3 or 6.2 | 6.2 | 4.3 |
| Encoder, full, s | 36.9 | 16.5 or 5.4 | 5.4 | 3.5 |
| Peak VRAM of that card, MiB (same card without encoder) | - | 15,942 (11,988) | 15,942 | 13,807 |
| Hotspot / temperature of that card, max C | 69 | **108** | 92 | 76 |
| Board power of that card, max W | 287 | 381 | 323 | 285 |
| Fan of that card, max | 1,377 RPM | **4,654 RPM** | 2,108 RPM | 100% |
| Meter, median / max, dB(A) | 37.0 / 42.4 | **64.4 / 66.6** | 41.0 / 43.7 | 36.8 / 60.2 |

- Idle, and the short single-picture runs: about 34.5 dB(A). The meter rows are whole runs, loading included, at one position.
- The second R9700 row's heat, fan and sound are from the run with 14 pictures and then 20 more. The other cards had the 14 only, so
  they are not loaded as long. In that run the second card was at 105 C or more for 139 of 348 s.
- The Human User heard the second card's fan. It was spin-down after a run: 4,000 to 1,100 RPM in about two minutes, card idle at 32 to 45 C.
- **Unexplained:** on the second R9700 the same page took 16.5 s to encode in two sessions (512-token picture first) and 5.4 s in two
  others (384-token picture first). The first R9700 and the 4070 were run only once each.
- The encoder costs the last stage's card about **2.2 GiB at rest and 4.0 GiB at the peak**; `ncx_mixed_setup.py` holds back 3.0 GiB.
- One small picture already takes the second card to 96 to 103 C.

## 4. Other layouts

Encoder on the card (second R9700), one picture and one text request each.

| Layout | Result | Peak VRAM of the second R9700, MiB | Its hotspot, max C |
| --- | --- | --- | --- |
| `triple-256k-blender` | both right | 16,136 | 96 |
| `triple-128k` | both right | 13,540 | 96 |
| `two-128k` | both right | 22,196 | 103 |

## 5. Abnormal-state check

`normal` after every GPU run; no amdgpu, NVRM or PCIe error in the kernel log (only the `svm_range_restore_work hogged CPU` notice);
no process left; swap 0 throughout. The hotspot stayed below the card's 110 C limit.

My own mistakes: the VRAM sampler of the first run crashed, and the repeat overwrote that run's answers (all shown again later). One
start on the first R9700 failed on a wrong log path in my runner, with the engine loaded and idle for 5 GPU minutes (counted above).

## 6. The 4070 as last stage

Order R9700, R9700, 4070 (16+16+8 layers, 256K), config in `out/`. Not a `nano` layout, and tried with one run only.

- **The server does not recognise the CUDA program:** it takes only a name starting with `strata-nemochonk` for Nano, and the CUDA build
  is `ncx`. Pictures were then refused with `this server was started without the vision encoder`. A symlink of the right name in `out/`
  cured it. A layout with the 4070 last would need this fixed.
- One follow-up there reported 3,551 prompt tokens in `usage` while the engine read 535. The answer was right; not followed up.

## 7. Recommendation

**No, not as `./nano` is ordered now:** keep `--pictures cpu` as the default. On the second R9700 the encoder runs near the card's
temperature limit and is very loud.

**Worth a follow-up:** make the first R9700 the last stage (`NVIDIA, AMD_2, AMD_1`, no engine change) and then default to the card. A full
page takes 6 s instead of 38 s at 41 dB(A). Before that: twenty pictures in a row and a normal session in this order.
