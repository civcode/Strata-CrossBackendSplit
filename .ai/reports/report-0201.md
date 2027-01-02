# Report 0201

## The verdicts

The split against the ordinary path, the same file.

| | normal | fault? | UD-Q4_K_XL |  | IQ3_XXS (control) |  |
|---|---:|---:|---:|---|---:|---|
| text: same top token, % | >= 93.5 | < 91.0 | 94.9 | normal | 95.0 | normal |
| text: mean KL | <= 0.05 | > 0.08 | 0.033 | normal | 0.026 | normal |
| prompts: other top token, of 22 | <= 2 | > 4 | 1 | normal | 1 | normal |
| prompts: mean KL | <= 0.15 | > 0.4 | 0.017 | normal | 0.070 | normal |
| written: clearly not the most likely, % | <= 1.0 | > 3.0 | 0.4 | normal | 0.0 | normal |
| text: same top token, % after the work | >= 93.5 | < 91.0 | 94.4 | normal | 95.0 | normal |
| text: mean KL after the work | <= 0.05 | > 0.08 | 0.030 | normal | 0.026 | normal |
| prompts: other top token, of 22 after the work | <= 2 | > 4 | 1 | normal | 1 | normal |
| prompts: mean KL after the work | <= 0.15 | > 0.4 | 0.017 | normal | 0.079 | normal |
| written: clearly not the most likely, % after the work | <= 1.0 | > 3.0 | 0.0 | normal | 0.0 | normal |
| after the work: top token lost, points | <= 1.0 | > 2.5 | 0.5 | normal | 0.0 | normal |
| after the work: KL, times | <= 1.5 | > 2.5 | 0.9 | normal | 1.0 | normal |

**UD-Q4_K_XL: NO FAULT FOUND**

**IQ3_XXS (control): NO FAULT FOUND**

A fault in both columns speaks for the split as a whole or for the measurement; in UD-Q4_K_XL alone, for the experts in RAM and the swaps.

| Run | Ready, s | Minutes | After-run check | |
|---|---:|---:|---|---|
| q4-split | 64 | 9.7 | normal | done |
| q4-plain | 61 | 6.5 | normal | done |
| iq3-split | 48 | 7.0 | normal | done |
| iq3-plain | 41 | 4.0 | normal | done |


## UD-Q4_K_XL

| Text | positions | same top token, % | mean KL | KL p99 | perplexity, split | perplexity, ordinary |
|---|---:|---:|---:|---:|---:|---:|
| code | 999 | 97.50 | 0.0096 | 0.123 | 2.047 | 2.028 |
| docs | 999 | 90.49 | 0.0356 | 0.294 | 9.904 | 9.986 |
| english | 999 | 95.30 | 0.0115 | 0.087 | 4.259 | 4.269 |
| multilingual | 999 | 97.40 | 0.0091 | 0.094 | 2.686 | 2.690 |
| agent | 999 | 93.79 | 0.0977 | 1.949 | 4.749 | 4.700 |
| all | 4995 | 94.89 | 0.0327 | 0.369 | 4.059 | 4.052 |
| code, after the work | 999 | 97.00 | 0.0084 | 0.118 | 2.034 | 2.028 |
| docs, after the work | 999 | 90.49 | 0.0368 | 0.292 | 9.886 | 9.986 |
| english, after the work | 999 | 94.79 | 0.0127 | 0.099 | 4.247 | 4.269 |
| multilingual, after the work | 999 | 97.20 | 0.0089 | 0.112 | 2.700 | 2.690 |
| agent, after the work | 999 | 92.49 | 0.0853 | 1.443 | 4.538 | 4.700 |
| all, after the work | 4995 | 94.39 | 0.0304 | 0.346 | 4.018 | 4.052 |

Perplexity in docs/QUANTS.md: 4.068. Work: 240,000 tokens read, 18,000 written, 209 s.

| Written tokens | tokens | not the most likely, % | clearly not (1 nat), % |
|---|---:|---:|---:|
| split, read by itself | 3000 | 5.10 | 0.43 |
| split, read by the ordinary path | 3000 | 4.60 | 0.30 |
| the same after the work, by itself | 3000 | 3.03 | 0.00 |
| after the work, by the ordinary path | 3000 | 3.73 | 0.03 |
| ordinary path, read by itself (the floor) | 3000 | 0.00 | 0.00 |

| After a prompt | prompts | other top token | mean KL | largest KL |
|---|---:|---:|---:|---:|
| fresh | 22 | 1 | 0.0172 | 0.167 |
| after the work | 22 | 1 | 0.0175 | 0.146 |

## IQ3_XXS (control)

| Text | positions | same top token, % | mean KL | KL p99 | perplexity, split | perplexity, ordinary |
|---|---:|---:|---:|---:|---:|---:|
| code | 999 | 97.30 | 0.0080 | 0.124 | 2.095 | 2.087 |
| docs | 999 | 92.89 | 0.0225 | 0.150 | 10.406 | 10.399 |
| english | 999 | 94.89 | 0.0100 | 0.067 | 4.317 | 4.321 |
| multilingual | 999 | 98.60 | 0.0048 | 0.060 | 2.699 | 2.692 |
| agent | 999 | 91.49 | 0.0840 | 1.485 | 4.942 | 4.954 |
| all | 4995 | 95.04 | 0.0259 | 0.345 | 4.166 | 4.163 |
| code, after the work | 999 | 97.30 | 0.0080 | 0.124 | 2.095 | 2.087 |
| docs, after the work | 999 | 92.89 | 0.0225 | 0.150 | 10.406 | 10.399 |
| english, after the work | 999 | 94.89 | 0.0100 | 0.067 | 4.317 | 4.321 |
| multilingual, after the work | 999 | 98.60 | 0.0048 | 0.060 | 2.699 | 2.692 |
| agent, after the work | 999 | 91.49 | 0.0840 | 1.485 | 4.942 | 4.954 |
| all, after the work | 4995 | 95.04 | 0.0259 | 0.345 | 4.166 | 4.163 |

Perplexity in docs/QUANTS.md: 4.119. Work: 240,000 tokens read, 18,000 written, 144 s.

| Written tokens | tokens | not the most likely, % | clearly not (1 nat), % |
|---|---:|---:|---:|
| split, read by itself | 3000 | 0.00 | 0.00 |
| split, read by the ordinary path | 3000 | 3.33 | 0.13 |
| the same after the work, by itself | 3000 | 0.00 | 0.00 |
| after the work, by the ordinary path | 3000 | 3.33 | 0.13 |
| ordinary path, read by itself (the floor) | 3000 | 0.00 | 0.00 |

| After a prompt | prompts | other top token | mean KL | largest KL |
|---|---:|---:|---:|---:|
| fresh | 22 | 1 | 0.0696 | 1.326 |
| after the work | 22 | 1 | 0.0791 | 1.519 |


## Method and limitations

The IQ3_XXS control is normal at every verdict point, as is UD-Q4_K_XL. These comparisons use fixed texts and model files; they do not measure performance on the user's tasks or test the server's chat template and tools. Both split workloads read 240,000 tokens and wrote 18,000 before the after-work measurement. No point in the verdict tables was unmeasured.

Ordinary-path perplexity was 4.052 versus the documented 4.068 for UD-Q4_K_XL (-0.4%), and 4.163 versus 4.119 for IQ3_XXS (+1.1%). The documented values used FP16 K/V; these runs used int8 K/V.

All GPU runs used `HSA_ENABLE_SDMA=0`; all four final after-run checks were normal. The final series ran sequentially in a transient user service with transparent huge pages disabled and a memory-pressure watchdog. MemAvailable and system swap use were not measured by a system probe.

## Expert caches, swaps and logs

- **q4-split:** front GPU cache 3,584 slots (10.94 GiB), host's first GPU 9,321 slots (26.67 GiB), second GPU 8,774 slots (25.68 GiB); 14.76 GiB of experts in page-locked RAM, 2,897 initially selected. The front reported 0 GiB in resident RAM. The host logged 10,014 cumulative exchanges with the VRAM tier by the end, and zero expert blob reads from file. Tail skip was ON by default on the front (which has no missing expert) and OFF on the host (73.6% cached). The link ended cleanly.
- **q4-plain:** first GPU 8,963 slots (26.16 GiB), second GPU 8,279 slots (24.16 GiB); no resident-RAM copy or adaptive swaps: uncached experts used the file tier. Tail skip was explicitly disabled.
- **iq3-split:** front GPU 7,168 slots (10.03 GiB), host's first GPU 9,216 slots (14.60 GiB), second GPU 8,192 slots (15.33 GiB); no resident-RAM expert tier or adaptive swaps. Tail skip was ON by default on the front (no missing expert) and OFF on the host (70.8% cached). The link ended cleanly.
- **iq3-plain:** first GPU 12,288 slots (17.72 GiB), second GPU 12,288 slots (22.24 GiB); no resident-RAM expert tier or adaptive swaps. Tail skip was explicitly disabled.

Driver pauses: q4-plain reported two (5,141 and 280 ms); iq3-split reported 20 (119–748 ms). Neither other final run reported a driver pause. No warning, non-finite output, window error or link error was reported in the filtered logs.

## Runner correction and discarded attempt

The original runner removed `--eos-ids`, but the serve engine then enabled its default end tokens. The first q4-split work phase consequently wrote only 1,167 rather than 18,000 tokens. The series was stopped after the already-started q4-plain completed; both after-run checks were normal. Their folders were retained as `q4-split-try-1` and `q4-plain-try-1`, and both results were discarded because the reference had been paired with the defective split run. The runner now sets `--eos-ids 2147483647`, an out-of-vocabulary ID, to disable end-token stopping without changing texts or limits; the four-run series was restarted. The first attempt began without THP disabled and the memory-pressure watchdog was started shortly after launch; the final series had both protections from the start.
