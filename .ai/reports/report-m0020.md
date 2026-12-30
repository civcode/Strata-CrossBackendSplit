# Report m0020

**Status: Stopped (safety).** The first real-card test with the drafter on the 4070 produced NVIDIA `NVRM` Xid 13 and 43 messages, including out-of-range-address exceptions. The drafter reported a CUDA illegal memory access and exited. No further GPU jobs were started after the post-run kernel check. **Do not use the new `draft` builds or a remote drafter for daily work on the strength of this test.** The cause of the illegal access is not established.

Starting commit `408ba8267aff`. The Human User's server was off. The two GPU runs were sequential and used `HSA_ENABLE_SDMA=0`. The test used a copy of `nano` with output redirected into `out/handoff-m0020/`, leaving the daily files and all older builds alone. Full evidence is in `out/handoff-m0020/`, particularly `start-far4070-kernel-all.log` and `nano-start-far4070/triple-256k.log`.

## Tasks 1–2: CPU checks and builds

- `check_off_is_upstream.py`: passed, `off is the base`.
- `test_ncx_tools.py` and `test_nano.py`: 22 passed. Mixed-split CPU ctest: 3/3 passed. All 359 stand-in checks passed.
- Both requested builds succeeded, each reporting `0.1.96-408ba8267aff`, protocol 12 and `far_drafter: true`. No source corrections were made.
- To honor the explicit instruction to build only inside the two named build folders, the stand-in was built and run in `build-ncx-cuda-draft/fake`, rather than the handoff's proposed `out/handoff-m0020/fake`; its logs are in the handoff archive. CPU ctest was built under `build-ncx-cuda-draft/cpu-tests`.

## Task 3: start and failure

A same-build baseline was run first, followed by `triple-256k --drafter 4070`, both with write-ahead off. Memory is used / free MiB at the snapshots before launch and after readiness. The ready snapshot precedes the request and the drafter fault. Times measure the driver's readiness polling and are single observations, not a startup benchmark.

| Configuration | Time to ready | 4070 before → ready | R9700 1 before → ready | R9700 2 before → ready |
| --- | ---: | --- | --- | --- |
| Drafter on last card | 18.02 s | 15 / 15,929 → 13,509 / 2,435 | 57 / 32,567 → 15,690 / 16,934 | 57 / 32,567 → 13,045 / 19,579 |
| Drafter on 4070 | 19.02 s | 15 / 15,929 → 15,102 / 842 | 57 / 32,567 → 15,690 / 16,934 | 57 / 32,567 → 11,951 / 20,673 |

The 4070 drafter process loaded and printed its placement, but on its first short request reported `cudaStreamSynchronize(st)` illegal memory access at `ncx_dmtp.inc:539`. The log then said `answers are written without it from now on`; the drafter worker ended with exit code 2. At 11:47:47 the kernel recorded 200 NVRM lines, including Xid 13 out-of-range-address and Xid 43 associated with the `ncx` drafter process. The regular `after_run.py` reported `normal`, but the separately captured full kernel log shows the forbidden messages; the handoff's stricter stop rule applies.

The short response, including reasoning text, matched the baseline, but the remote drafter had already failed and the engine fell back to writing without it. It is **not** a successful remote-drafter correctness check. The baseline accepted 7 of 11 drafts; the failed remote run accepted 0 of 1. No further placement, answer, speed, lost-drafter or fan-load tests were run.

## Safety and remaining work

Both runs ended and no started engine, drafter or server process remained. NVIDIA's status tool still listed the 4070 after the fault, and the AMD VRAM sysfs entries were present; this is not a hardware-health certification. Highest sampled R9700 hotspot was **39 C**, lowest available RAM **51,221 MiB**, and peak swap **520 MiB**. These samples cover startup and the short request only. During the failed run, R9700 1 fan averaged 1,168 RPM / 24.7% (maximum 1,171 RPM / 24.7%); R9700 2 averaged 1,100 RPM / 24.7% (maximum 1,101 RPM / 24.7%). NVIDIA reported 0% fan; its RPM was unavailable. These are not sustained-load measurements. There were **zero** allowed `hogged CPU` messages in the captured run logs.

The Python signal guard prevents Python from sending SIGKILL and recorded no such attempt; it cannot trace signals from non-Python processes. No processes required forced termination. The two sampled GPU runs occupied about 40 seconds in total.

Tasks 3–8 remain incomplete: the first-R9700 and two-card placements, remote-drafter correctness and sessions, accepted-draft comparison, repeated speed, power and fan load, and the intentional-loss/shutdown cases were not run. No recommendation can be made about remote-drafter placement, write-ahead, or changing the layer split. The Human User decides whether and how to resume hardware tests after this safety stop.
