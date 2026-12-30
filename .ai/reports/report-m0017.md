# Report m0017

**Status: Completed, with one task 0 limitation.** The corrected `chats2` builds passed the checks and are the `nano` default. The precise timing and full signal-delivery history of the m0016 shutdown cannot be reconstructed from its logs. All m0017 GPU runs used `HSA_ENABLE_SDMA=0`, one at a time; the Human User's server was not running. Evidence is in `out/handoff-m0017/`.

## 0. Earlier SIGKILL and kernel messages

The m0016 client raised `AttributeError` before reaching its planned signal operation. The harness then executed **one explicit SIGINT** in `finally`, to the `nano` process group. In that older `nano`, the server shared that group and the engine had its own process group; there is no evidence in the retained files of a second explicit harness SIGINT. Other, unrecorded signal delivery cannot be ruled out. The log shows engine exit on signal 9, but neither the first SIGINT nor engine exit was individually timestamped. The entire monitored run was about 19.2 s, and the final log write was about 19.3 s after the first sample: the signal-to-exit delay cannot be given precisely, but the available start/end bounds exclude a 25-second shutdown. The proposed two-SIGINT explanation is **not established** by these files. Sources: `out/handoff-m0016/run_shutdown.py`, `shutdown.log`, `shutdown-samples.json`, `shutdown.state`, and the then-current `nano` and server lifeline code.

The Human User explicitly allowed the `svm_range_restore_work ... hogged CPU` line. The following tables list **every** `hogged CPU` line in the two saved boot logs, including other workers. Numbers are the cumulative counts printed by the kernel, not new events attributable to that particular program. Workloads are correlations with retained run intervals; `unknown` means the records do not establish which program caused the line. Full logs: `out/handoff-m0017/kernel-current.log` and `kernel-previous.log`.

Previous boot, 2026-12-28 (local time):

| Time | Worker and count(s) | Program at the time, where known |
| --- | --- | --- |
| 13:21:40 | AMD userptr: 4, 5, 7, 11 | Qwen benchmark m0194, R9700 quick run |
| 13:21:41 | AMD userptr: 19; SVM: 4 | same benchmark |
| 13:21:42 | AMD userptr: 35; SVM: 5 | same benchmark |
| 13:21:44 | AMD userptr: 67; SVM: 7 | same benchmark |
| 13:21:45 | SVM: 11 | same benchmark |
| 13:47:53 | SVM: 19 | Qwen benchmark m0195, R9700 replay |
| 13:47:54 | AMD userptr: 131 | same replay |
| 13:56:40 | SVM: 35 | Qwen benchmark m0195, 11+16 replay |
| 21:16:54 | AMD userptr: 259 | m0001 tests, approximate file-time correlation |
| 21:16:58 | SVM: 67 | m0001 tests, approximate file-time correlation |
| 21:28:21 | KFD release: 4 | m0001 server test, approximate file-time correlation |
| 21:29:42 | KFD release: 5 | m0001 session tests, approximate file-time correlation |
| 21:32:00 | KFD release: 7 | m0001 tests, approximate file-time correlation |
| 21:59:31 | `mmput_async_fn`: 4 | unknown |
| 22:03:41 | KFD release: 11 | unknown |
| 22:04:03 | SVM: 131 | unknown |
| 22:07:45 | AMD userptr: 515 | unknown |

Current boot, 2026-12-29 and 2026-12-30 (local time):

| Time | Worker and count(s) | Overlapping recorded work |
| --- | --- | --- |
| 29th 11:47:26 | SVM: 4 | m0006 triple server test |
| 11:52:45 | SVM: 5 | unknown |
| 12:18:42 | SVM: 7 | m0007 CPU-picture test |
| 14:04:05 | SVM: 11 | m0009 t3c |
| 16:17:09 | SVM: 19 | m0010 new |
| 16:18:53 | AMD userptr: 4 | m0010 new |
| 16:20:00 | `mmput_async_fn`: 4 | m0010 t5 |
| 17:50:01 | `mmput_async_fn`: 5 | unknown |
| 17:51:55 | AMD userptr: 5 | m0012 off |
| 18:50:28 | SVM: 35; AMD userptr: 7; `delayed_fput`: 4 | m0013 b1 |
| 20:18:51 | AMD userptr: 11 | m0014 s4 |
| 20:20:10 | SVM: 67 | m0014 s4 |
| 21:59:38 | `delayed_fput`: 5 | m0015 t4 |
| 22:15:33 | `delayed_fput`: 7 | m0015 t7 |
| 22:47:59 | AMD userptr: 19 | unknown |
| 22:52:50 | SVM: 131 | unknown |
| 22:53:25 | AMD userptr: 35 | unknown |
| 30th 07:29:08 | `mmput_async_fn`: 7 | unknown |
| 07:36:09 | SVM: 259 | m0016 t4-on |
| 07:51:51 | `delayed_fput`: 11 | m0016 40-turn off session |

SVM = `svm_range_restore_work`; AMD userptr = `amdgpu_amdkfd_restore_userptr_worker`; KFD release = `kfd_process_wq_release`.

## 1–7. Checks and changes

1. **CPU checks passed:** split-off comparison; 20 `test_ncx_tools.py`/`test_nano.py` tests; 3/3 ctests; 233 stand-in checks.
2. **Builds passed:** `build-ncx-hip-chats2` and `build-ncx-cuda-chats2`, both `0.1.96-1e739c4aabd3`, protocol 11, chat cache enabled. No engine changes. Other builds were not rebuilt.
3. **Coding request:** three alternating runs each, all six answers identical. `chats`: 170.1, 170.6, 170.2 tok/s, median 170.2; `chats2`: 170.3, 170.6, 171.7, median 170.6. No measurable difference within this spread.
4. **Four chats:** 20/20 token sequences identical against the zero-cache, `--alone` reference; starts 20,000 / 40,000 / 60,000 / 80,000 tokens, five turns, 200-token answers.
5. **Agent-shaped API session:** 20/20 requests completed without API errors or `out of step` / `is lost` in the engine log, with prompts from 42,414 to 77,094 tokens. Five last answers of 2,600 tokens were omitted; five older messages were edited with 7,917–7,956 text tokens following. The 19 checklist answers reached the 2,600-token output limit (`finish_reason: length`); they were not complete checklists. This exercises the requested cache changes, not answer quality.
6. **Ctrl+C while writing:** one SIGINT to the `nano` group ended `nano`, server and three engine processes in 0.865 s; three SIGINTs within 0.24 s ended them in 0.454 s. No signal 9 in either console, no process left, and both kernel excerpts were empty. The interrupted requests reported draining, as expected.
7. **Daily default:** `nano` now selects `chats2`; `--build chats` is the first way back. Updated `test_nano.py` and `.ai/STATUS.md`; the final `test_nano.py` passed 9/9. Dry runs checked both the new default and the fallback, each with SDMA disabled.

The post-run abnormal-state check returned `normal` after every GPU run. There were **no new `amdgpu` or `NVRM` lines**, including the permitted warning, in their full kernel excerpts. Highest R9700 hotspot was **94 C**; the watchdog did not trip. Lowest available RAM was 41,397 MiB and no post-ready swap-growth limit was crossed. About 10.4 GPU minutes were used. This is not a long-duration test.
