# Report 0191

**Completed.** No non-finite events occurred in 400 timed reads per way, nor in the 400 short requests preceding each way's reads. The healthy-state check examined 35 parts and found no non-finite values. There are no event blocks or first bad layers to report; the cause remains open. Under independent, stationary trials, zero in 400 gives an approximate 95% upper bound of 1 in 130 per way; these repeated reads do not establish independence.

| Way | Timed reads | Events in timed read | Events in preceding request | New tokens, median | Reading median (10th–90th percentile), s | Failed requests |
|---|---:|---:|---:|---:|---:|---:|
| today | 400 | 0 | 0 | 1,593 | 0.724 (0.705–0.728) | 0 |
| cut | 400 | 0 | 0 | 1,593 | 0.656 (0.634–0.660) | 0 |
| cut-batched | 400 | 0 | 0 | 1,593 | 0.721 (0.701–0.726) | 0 |

The log recorded 800 cut reads in 1,024-token chunks and 400 reads with the last tokens batched. The run lasted 21.9 minutes; the graphics driver paused 33 times for 7.5 seconds total. No window or link errors, guard lines, or `hogged CPU` lines were recorded. The after-run check was normal, and no process started for the run remains. `HSA_ENABLE_SDMA=0` was set throughout.

The effective 1+2 configuration had front layers 0–13, local layers 14–31 and 32–47, pipeline windows 2, MTP drafter on the front, and conversation cache 0. Inputs were `model-iq3_xxs`, `pack-iq3_xxs`, and `mtp-rt` in `.ai/DATA.md`. HIP was built from `dc762682d`; CUDA reused the 0190 engine. The configuration check accepted the library files and tested configuration. No source fixes were needed. Initial HIP configuration needed the ROCm package prefix; the corrected build succeeded.

CPU checks: ctest 2/2, pytest 167/167, and off-is-vanilla 13/13. Full tables, logs and run data are in `out/handoff-0191/`. `out/handoff-0176/clone` was preserved.
