# Report 0196

**Partial — `ab-12` has no script verdict.** Its measurement was declared invalid at `code` round 0 on: `not one block of lines in the log` (AB exit 4). The engine says that request decoded serially because it had repetition penalties (`penalty_last_n`), so it emitted no pipeline window block. The series stopped as specified; no run was repeated or added. One PC, one session; only the first of the three texts completed.

The completed **thinking-text subset**, calculated from its ten counted pairs, is preliminary and does not constitute the three-text verdict:

| Text | Off, median ms/window | On, median ms/window | Paired change, median (range) | Shorter rounds |
|---|---:|---:|---:|---:|
| Thinking | 13.194 | 12.874 | −2.41% (−2.57% to −2.11%) | 10/10 |

The ten off answers were identical, the ten on answers were identical, and all ten pairs matched. With the option off, the second R9700 rested on average 6.78 ms across 6,546 measured rests; 69.5% were at least 2 ms and 57.3% at least 5 ms. The two other texts, replays, 2x and stop tests were not run.

The predeclared default rule is **undecided**: the window criterion requires all three texts; replay speed, replay J/tok and comparative errors were not measured. No default recommendation follows from the partial subset.

The first two build attempts stopped on ROCm discovery and then a generator mismatch. The old incomplete build directory was preserved as `out/handoff-0196/hip-try-1`; a new Ninja HIP engine built successfully with 28 jobs. The complete options diff had only the `CMAKE_HIP_COMPILER` cache type (`STRING` versus `FILEPATH`), with the same compiler value; no option required a rebuild. No source was changed. Config generation succeeded. CPU checks from the preceding continuation: seam ctest 2/2; pytest 179 passed, 2 skipped without `regex`; virtual-environment server-stop tests 4/4; off-is-vanilla 13/13.

The engine reported 14 front layers, HIP layers 14–31 and 32–47, two pipeline windows, context 262144 and MTP drafter on the front stage. The first 22 thinking requests and the code warm-up each generated 1,000 tokens. The code request itself completed but was invalid for the window measurement. The front stage ended cleanly; after-run check was normal, and no started engine or server remained. No prompt mismatch, non-finite event, GPU pause or link error was observed in the inspected logs. `HSA_ENABLE_SDMA=0` was set for the run.

The prescribed `tables` command exited 1 with `no run is done`; its output, partial results and logs are in `out/handoff-0196/`. The recording was not reached; the run used the `iq3_xxs` pack, Qwen3.8 Flash Next IQ3_XXS GGUF and MTP drafter named in the data manifest.
