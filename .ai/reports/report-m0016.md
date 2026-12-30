# Report m0016

**Status: Stopped (safety).** During an interrupted-client/shutdown attempt, the server reported that the engine exited on **SIGKILL**. The test harness sent SIGINT to the `nano` process group, not SIGKILL; the source of the SIGKILL is unconfirmed. The full kernel log for that run was empty, the normal after-run check passed and no engine or server remained. No further GPU jobs were started. The shutdown check failed and M7 remains **unvalidated**; leave write-ahead off.

An earlier stop was caused by an `amdgpu` workqueue warning. The Human User described it as benign and explicitly instructed, “please continue with the handoff”; testing resumed on that instruction, with the original stop rule still applied to subsequent messages. No further `amdgpu` or `NVRM` message appeared in the GPU-run logs.

All GPU runs used `HSA_ENABLE_SDMA=0`. One GPU job ran at a time; the existing server was not running. Evidence is in `out/handoff-m0016/`. Starting commit `2869bf3eb2e4`. The daily and older builds were not rebuilt.

## Checks, builds and correction

- Task 1 passed initially and again after the engine correction: split-off comparison; 20 `test_ncx_tools.py`/`test_nano.py` tests; 3/3 `ctest`; 312 stand-in checks and 186 with write-ahead enabled.
- Both `build-ncx-hip-write` and `build-ncx-cuda-write` built, protocol 12 and `write_ahead: true`. Original build ID `0.1.96-2869bf3eb2e4`; corrected, uncommitted-source build ID `0.1.96-3373f8509177-changed`.
- The first 40-turn baseline, with write-ahead **off**, aborted at turn 16: `std::length_error: vector::_M_range_insert`, after restoring a checkpoint longer than the new prompt. The kernel log was empty. Static analysis found that parking could evict an unselected parked conversation while its checkpoint pointers remained eligible for use. The split-only correction clears those unselected pointers before parking. The corrected build completed 40 turns both off and on with identical token IDs, and passed the repeated task 1 checks. While this work was in progress, the remote branch advanced with an independent equivalent fix and an `agent` stand-in regression; that regression also passed with the corrected build. This is a targeted correction, not proof of all cache cases.
- Runs used `triple-256k`, layers 14+14+12, CPU picture encoding, read-ahead on, 8 GiB chat cache, IQ3_XXS and DMTP5.

## Answers and initial measurements

One run per variant, not a benchmark. API comparisons include reasoning and final content. Token rates are single observations. The first row compares the unchanged `chats` build against the corrected `write` build with write-ahead off; other rows use the corrected build. Accepted/drafted are the API timing fields.

| Request | Result | tok/s off → on | Accepted/drafted off → on |
| --- | --- | --- | --- |
| Coding, `chats` off vs corrected `write` off | identical | 170.5 → 169.9 | 1064/1770 → 1061/1751 |
| Coding, write off vs on | identical | 169.9 → 183.9 | 1061/1751 → 984/1686 |
| Coding, spoiled every second guess and `MIN=0` | identical to off | 169.9 → 182.2 | 1061/1751 → 984/1663 |
| German text, about 600 words requested | identical | 137.2 → 147.3 | 1097/2277 → 1054/2166 |
| Long JSON | identical prefix; **both hit the 4,000-token limit**, so not a complete-answer check | 178.0 → 196.4 | 1568/2351 → 1537/2318 |
| Document question, 21,249 prompt tokens | identical | 141.6 → 144.7 | 337/591 → 337/587 |
| Picture before text | identical | 99.8 → 99.7 | 0/0 → 0/0 |
| Coding, temperature 0.7, seed 42 | identical | 176.1 → 191.0 | 994/1576 → 968/1606 |
| 40-turn session, corrected build off vs on | 40/40 token sequences identical | — | — |
| Three chats, 20,000 / 40,000 / 60,000 starting tokens, four turns each | 12/12 token sequences identical; off baseline before the correction, on after | — | — |
| 40-turn load, 600 tokens/turn | both on runs matched the first off run, 40/40 each | see below | — |

No compared answer differed. The accepted/drafted observations do not prove that drafting is no worse (task 6). Tasks 7–9, including five repetitions, the `MIN` sweep and depth tuning, were not completed. No `MIN` or depth recommendation can be made.

## Load, power, heat and fans

Task 10 used the m0005 load: 40 turns, starting at 20,000 tokens, 600 per answer, 500 prompt tokens added per turn, order off/on/on/off. Each row is one fresh process, with **no controlled cooldown** between runs. This synthetic session's highly repetitive token stream benefits from lookup; its high rates are not coding-request rates. The sound-meter tool reported that no meter was connected, so sound was not measured. NVIDIA fan RPM and hotspot were unavailable from the sampled interface; its percentage and GPU temperature were sampled instead.

Power, temperature and fan statistics below cover the **whole process run**, including loading and shutdown, rather than m0005's post-warm-up interval. J/token integrates sampled card power over that whole interval and divides by 24,000 answer tokens; it includes startup and prompt work and is not decode-only energy. These two observations per variant and different starting temperatures are insufficient for a general performance or noise claim.

| Run | Session tok/s | J/token, whole run | R9700 1 W mean/max; hotspot mean/max; fan mean/max RPM (mean/max %) | R9700 2 W mean/max; hotspot mean/max; fan mean/max RPM (mean/max %) | 4070 W mean/max; GPU temp mean/max; fan mean/max % |
| --- | ---: | ---: | --- | --- | --- |
| off 1 | 228.4 | 1.54 | 109.8/327; 66.7/90 C; 1,371/1,426 (28.1/29.8%) | 108.1/303; 65.3/91 C; 1,309/1,379 (28.7/29.8%) | 101.8/254.3; 50.5/68 C; 28.3/34% |
| on 1 | 348.5 | 1.63 | 179.3/345; 79.8/94 C; 1,891/2,138 (38.8/43.9%) | 174.4/314; 81.4/98 C; 1,915/2,348 (41.1/49.8%) | 152.1/256.4; 57.9/69 C; 31.8/33% |
| on 2 | 347.1 | 1.64 | 179.0/305; 81.2/96 C; 1,906/2,139 (39.1/43.9%) | 172.4/311; 81.3/98 C; 1,978/2,389 (42.3/51.0%) | 153.0/264.4; 59.4/70 C; 32.7/34% |
| off 2 | 226.7 | 1.56 | 115.4/325; 75.2/96 C; 1,287/1,916 (26.4/38.8%) | 109.8/308; 71.9/98 C; 1,234/2,083 (26.9/43.9%) | 102.5/254.0; 51.5/71 C; 31.3/34% |

The second R9700's fan exceeded the first by more than 10% at individual samples in both on runs (peak pointwise ratios 1.114 and 1.324), and also during the final off run's changing conditions (1.165). Thus the strict pointwise fan rule was **not met** in those samples; this is not a steady-state comparison. Highest sampled R9700 hotspot in any run was **98 C**. The temperature watchdog did not trip; lowest available RAM was 46,225 MiB, and no run grew swap by more than 64 MiB after readiness.

## Shutdown and abnormal state

- Task 11 did **not** pass. The harness attempted to close the streaming client after the first token but failed with `AttributeError: 'NoneType' object has no attribute 'shutdown'`; it then sent SIGINT to the `nano` process group during cleanup. The server subsequently reported engine exit on signal 9. There is no evidence that the next request worked, or that Ctrl+C ended the engine without a signal. Logs: `out/handoff-m0016/shutdown.log`, `shutdown-kernel-all.log`, and `shutdown-samples.json`. The server code contains kill fallbacks, but the exact source of this SIGKILL was not established. The harness did not send SIGKILL itself.
- Earlier kernel message: `workqueue: svm_range_restore_work [amdgpu] hogged CPU for >10000us 259 times, consider switching to WQ_UNBOUND` (`out/handoff-m0016/t4-on-kernel-all.log`). The usual after-run checker returned `normal` because it filters for kernel errors rather than all messages.
- About 22 GPU minutes were used. All recorded post-run device/leftover checks passed. The Human User must decide whether and how to resume after the SIGKILL incident.
