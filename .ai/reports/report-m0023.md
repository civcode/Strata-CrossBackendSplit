# Report m0023

**Status: tasks 1–4 passed.** The `draft` builds are now the default in `nano`; write-ahead remains off and the drafter remains on the last card unless requested. `--build chats2` is the first way back. The Human User's server was off. No builds were made or deleted. Both daily binaries report build **`0.1.96-071478412d3d`**, protocol 12.

All GPU runs used `HSA_ENABLE_SDMA=0`, one at a time. Tests used ISTA-DASLab IQ3_XXS and DMTP5, `triple-256k` at 14+14+12, read-ahead on, CPU pictures and 8 GiB conversation cache. Evidence and full answers are in `out/handoff-m0023/`.

## Task 1: daily build comparison

Each row is a fresh start with `NCX_R4_EXPERTS` unset; write-ahead was explicitly set to its default `off`, with no remote drafter. Each of the three requests was sent once per start, so twice per build. All answers **including reasoning** matched across all four starts. Speeds are API predicted tokens/s, single observations, in code / German / document order.

| Run | Code / German / document tok/s | 4070 / R9700 1 / R9700 2 used MiB at readiness |
| --- | --- | --- |
| chats2 1 | 170.7 / 139.1 / 141.1 | 13,509 / 15,690 / 13,045 |
| draft 1 | 170.9 / 139.4 / 142.1 | 13,509 / 15,690 / 13,045 |
| chats2 2 | 170.6 / 139.1 / 140.6 | 13,509 / 15,690 / 13,045 |
| draft 2 | 170.2 / 138.8 / 140.7 | 13,509 / 15,690 / 13,045 |

Ready free memory was respectively 2,435 / 16,934 / 19,579 MiB, rounded. The two builds had effectively the same readiness memory and similar speeds in these short observations; the document readings varied by up to 1.5 tok/s.

## Task 2: interrupt and restart

Each interrupt was sent to the `nano` process group after a streamed token, with write-ahead on. Times run from the first interrupt until `nano` exited; process monitoring and the post-run check also found no remaining engine or draft worker.

| Run | Result |
| --- | --- |
| 4070 drafter, one Ctrl+C | 0.614 s; draft worker ended; no signal 9 in console |
| 4070 drafter, three Ctrl+C within 0.3 s | 0.614 s; draft worker ended; no signal 9 in console |
| First R9700 drafter, one Ctrl+C | 0.664 s; draft worker ended; no signal 9 in console |
| Normal restart | Draft build started normally and a short request returned `4` |

All four post-run kernel logs were empty. No forced termination was used. The console and observed process lifetimes do not independently trace every possible external signal sender.

## Task 3: write-ahead-on power and fans

Ten coding requests with the 600-token reasoning budget, `NCX_R4_EXPERTS=0`, one fresh start per placement, each after at least two minutes of cooling. All ten answers including reasoning matched the m0022 R4=0 reference. Power and fan values are average / highest 10-second average over the request interval; the temperature is the maximum sampled. NVIDIA RPM was unavailable; sound was not measured.

| Drafter | Card | Power W | Fan RPM | Fan % | Hotspot / GPU temp C |
| --- | --- | --- | --- | --- | --- |
| Last | 4070 | 106.6 / 122.3 | unavailable | 26.6 / 31.7 | 64 GPU |
| Last | R9700 1 | 120.4 / 133.0 | 1,575 / 1,775 | 32.9 / 37.0 | 70 hotspot |
| Last | R9700 2 | 127.7 / 139.0 | 1,524 / 1,727 | 33.6 / 37.7 | 69 hotspot |
| 4070 | 4070 | 141.1 / 155.6 | unavailable | 27.4 / 31.7 | 64 GPU |
| 4070 | R9700 1 | 122.2 / 133.8 | 1,556 / 1,737 | 32.5 / 36.4 | 71 hotspot |
| 4070 | R9700 2 | 111.0 / 117.0 | 1,419 / 1,551 | 31.3 / 33.7 | 67 hotspot |

The second R9700's average fan RPM was below the first's in both runs, satisfying the 10% rule in these observations. Aggregate predicted speeds were 189.5 and 191.3 tok/s respectively; one run per placement is not a speed benchmark.

## Task 4 and safety

`nano` defaults to `draft`; the usage line, test fixtures and daily-build entry in `.ai/STATUS.md` were updated. The `chats2` way back is covered by a stand-in test. `python3 -m pytest -q mixed_split/tests/test_nano.py`: **12 passed**. `git diff --check` passed.

Every complete post-run kernel log was empty: **zero** `hogged CPU` lines and zero NVRM or amdgpu messages. The abnormal-state check reported normal after each run; no started engine, drafter or server process remained. Highest sampled R9700 hotspot was **89 C**, lowest available RAM 49,408 MiB, highest swap 518 MiB. Monitored GPU-job time was about 9 minutes 11 seconds, excluding cooling.
