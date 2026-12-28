# Report m0002

**Status: Complete.** Tier 2, 2026-12-28. **The split on two R9700s gives the numbers of one process, byte for byte, at all three cuts.**
No source file was changed. About 7 of the 30 GPU minutes were used, always with `HSA_ENABLE_SDMA=0`. Outputs and the scripts used are
in `out/handoff-m0002/`.

## 1. Model file

IQ2_XS: 31,086,095,968 bytes and SHA-256 both correct. No download was active. The builds of m0001 were used; no engine or
`mixed_split` source changed since the split build (`split-info`: `0.1.96-c156e49c413d`, protocol 9).

## 2. Baseline, one process

```text
PLAN: context 0.78 + trunk 2.09 + state 0.34 (kv_max 0.31) + scratch 1.18 + experts 25.25 (full) = 29.65 GiB of budget 31.86 GiB
READY: trunk 2.21 GiB + experts 25.25 GiB (full) + state 0.34 GiB; GPU used 29.22 GiB of 31.86 GiB (plan 29.65 GiB, delta -435 MiB); load 1.8s
```

- `experts: FULL` in all five logs.
- **Both cards: identical** golden files.
- `IDENT2 49 windows, 191 rows checked against the plain run, 0 rows differ (bit for bit)`
- `SPEC2 TOTAL plain 104.5 tok/s, spec 143.5 tok/s (x1.37); outputs identical for 4 of 4 prompts`;
  `SPEC2 CYCLES 590 (plain 201), tau 1.73, draft 0.95 ms/cycle, verify 11.13 ms/cycle`

## 3. Split

Host on card 1, worker on card 0 (both cards' VRAM rose during the runs). The tool picks the most even cut before each kind of layer:

| Cut | Second stage begins with | Experts, stage 0 / 1 | Golden files | `gen` tokens (4 x 128) |
| --- | --- | --- | --- | --- |
| 20 | GDP layer with experts | 12.18 / 13.08 GiB | identical | equal |
| 22 | DSA layer | 13.18 / 12.07 GiB | identical | equal |
| 19 | the next most even cut before a layer with experts | 11.26 / 13.99 GiB | identical | equal |

Cut 20, both stages `experts: FULL`, 72 MiB of shared memory, no process left:

```text
stage 0: layers 0:20
PLAN: context 0.78 + trunk 0.86 + state 0.17 (kv_max 0.16) + scratch 1.07 + experts 12.18 (full) = 15.06 GiB of budget 31.86 GiB
READY: trunk 0.92 GiB + experts 12.18 GiB (full) + state 0.17 GiB; GPU used 14.45 GiB of 31.86 GiB (plan 15.06 GiB, delta -622 MiB); load 1.5s
stage 1 (host): layers 20:40
PLAN: context 0.78 + trunk 1.23 + state 0.17 (kv_max 0.16) + scratch 1.18 + experts 13.08 (full) = 16.44 GiB of budget 31.86 GiB
READY: trunk 1.29 GiB + experts 13.08 GiB (full) + state 0.17 GiB; GPU used 15.82 GiB of 31.86 GiB (plan 16.44 GiB, delta -640 MiB); load 1.5s
```

| MiB | Available before / lowest / after | Swap before / peak / after |
| --- | --- | --- |
| One process, `golden` | 58,074 / 55,270 / 57,988 | 918, constant |
| One process, `gen` | 57,950 / 55,403 / 57,963 | 918, constant |
| Split at 20, `golden` | 58,062 / 54,745 / 57,924 | 916, constant |
| Split at 20, `gen` | 57,887 / 54,744 / 57,894 | 916, constant |

**Two processes need about 3.3 GiB of RAM at the peak,** one needs about 2.7: neither pins a copy of the experts.

Task 4 was not needed.

## 4. Ceiling, one R9700

Server, 131,072 context, DMTP5, conversation cache 0, card 0, temperature 0, a fresh server per run. **IQ2_XS still loads as `FULL`**
with the drafter and this context (25.25 GiB; GPU used 29.68 of 31.86 GiB). IQ3_XXS has 11,917 of 14,336 experts in VRAM
(95.9 to 99.8% hits), with 30.49 GiB of RAM pinned.

| Run | Build | Request | Prompt (new) | Answer | Read tok/s | Write tok/s | Drafts accepted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | IQ2_XS | code | 47 (47) | 2,095 | 137 | 175.3 | 1,065 / 1,698 |
| 1 | IQ2_XS | document | 21,240 (21,240) | 584 | 2,593 | 142.6 | 255 / 518 |
| 1 | IQ2_XS | follow-up | 21,841 (18) | 403 | 2,038 | 151.3 | 184 / 335 |
| 2 | IQ3_XXS | code | 47 (47) | 2,917 | 106 | 149.4 | 1,274 / 2,147 |
| 2 | IQ3_XXS | document | 21,240 (21,240) | 837 | 3,018 | 133.1 | 371 / 737 |
| 2 | IQ3_XXS | follow-up | 22,094 (18) | 505 | 372 | 137.1 | 239 / 451 |
| 3 | IQ2_XS | code | 47 (47) | 2,095 | 141 | 175.9 | 1,062 / 1,663 |
| 3 | IQ2_XS | document | 21,240 (21,240) | 584 | 2,584 | 141.0 | 254 / 506 |
| 3 | IQ2_XS | follow-up | 21,841 (18) | 403 | 1,635 | 150.2 | 183 / 337 |
| 4 | IQ3_XXS | code | 47 (47) | 2,917 | 51 | 149.5 | 1,279 / 2,160 |
| 4 | IQ3_XXS | document | 21,240 (21,240) | 837 | 3,017 | 133.2 | 372 / 736 |
| 4 | IQ3_XXS | follow-up | 22,094 (18) | 505 | 372 | 136.9 | 239 / 450 |

- **IQ2_XS writes about 7 to 17% faster** (two runs each, which agree within 1% on writing). The answers differ between the builds, and so
  does the kernel work, so this is only a rough ceiling for what all experts in VRAM would bring IQ3_XXS.
- IQ3_XXS read the document about 16% faster than IQ2_XS. The read speeds of the two short prompts (18 and 47 tokens) say little.
- The answers were not judged for quality, and the code was not run.

RAM: IQ2_XS lowest 55,028 MiB available; IQ3_XXS 23,495. Swap grew by at most 4 MiB.

## 5. Abnormal-state check

`normal` after every GPU run: cards present, no restart, no kernel errors and, apart from the known `GECC is disabled` lines, no kernel
warnings. All processes ended by themselves or on SIGINT. No corrections.

## 6. Recommendation for m0003

- Go ahead as written: M1 passed, and the builds are current.
- The split's RAM need is small with IQ2_XS; keep the RAM and swap guard anyway.
- The ceiling gain is modest (7 to 17% writing). Judge the split for IQ3_XXS by the context and the VRAM it frees as much as by speed.
