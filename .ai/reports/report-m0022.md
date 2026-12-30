# Report m0022

**Status: partial, hardware budget reached.** Within each equal-cache group, both task 1 answers, including reasoning, matched across drafter placements. With the cache off, the longer answer checks and sessions also matched. The allowed difference between cache groups appeared again. No NVRM or amdgpu message was recorded. Write-ahead power/fan runs and the interrupt-while-writing test remain open.

Starting commit `df13a16caa15`. The Human User's server was off. No builds or engine changes were made: all runs used the m0021 `draft` builds, `HSA_ENABLE_SDMA=0`, one job at a time. The model was ISTA-DASLab IQ3_XXS with the DMTP5 drafter. Triple runs used 14+14+12 layers, 256K context, read-ahead on, 8 GiB conversation cache and CPU pictures. Full outputs, reasoning and logs are in `out/handoff-m0022/`.

## Task 1: equal settings

Both requests used temperature 0. Equality includes the API's complete answer and reasoning, not only the visible answer. Token IDs were not returned by the API.

| Run | Drafter | R4 setting | Short answer vs group | Coding answer vs group | Short accepted/drafted | Code accepted/drafted |
| --- | --- | --- | --- | --- | --- | --- |
| A | 4070 | 0 | identical | identical | 34/56 | 888/1,473 |
| B | first R9700 | 0 | identical | identical | 35/58 | 899/1,508 |
| C | last card | 0 | identical | identical | 34/56 | 891/1,450 |
| D | first R9700 | unset | identical | identical | 37/56 | 1,019/1,817 |
| E | last card | unset | identical | identical | 36/54 | 1,002/1,717 |

Between the two groups the first short-answer difference was in the reasoning: cache off had `I should just "42."`, cache on had `I should just respond "42."`; both visible answers were `42.`. The coding reasoning and final code also differed across the groups. Logs confirmed `FULL` without R4 cache in A–C and `FULL + 84/4608 R4 cache` on the 4070 in D–E. This supports the cache-setting explanation for m0021; it does not prove the numerical mechanism.

Before every run the 4070 had 15/15,929 MiB used/free and each R9700 had 57/32,567 MiB. At readiness:

| Run | 4070 used/free MiB | R9700 1 used/free MiB | R9700 2 used/free MiB | Ready, s |
| --- | --- | --- | --- | ---: |
| A | 15,126/818 | 15,690/16,934 | 11,951/20,673 | 19.0 |
| B | 13,225/2,719 | 17,620/15,004 | 11,951/20,673 | 19.0 |
| C | 13,225/2,719 | 15,690/16,934 | 13,045/19,579 | 18.0 |
| D | 13,509/2,435 | 17,620/15,004 | 11,951/20,673 | 19.0 |
| E | 13,509/2,435 | 15,690/16,934 | 13,045/19,579 | 18.0 |

These are single observations, not a startup benchmark.

## Task 2: answers and sessions, R4=0

- Coding request: identical on 4070, first R9700 and last-card drafter; also identical with 4070 drafter and write-ahead on.
- German request: identical on all three drafter placements, write-ahead off.
- Document question: identical on all three placements, write-ahead off.
- Forty-turn synthetic session, last-card/off against 4070/on: all 40 token sequences identical. Start 20,000 tokens, 600-token answers, 500-token growth.
- Three chats, 20,000-token start, four turns each, 4070 drafter: all 12 token sequences matched the sequential-chat reference. Drafts were accepted after returning to chats; for example one returned turn accepted 154 of 158 drafts.

The first session attempt used a server config containing picture-helper options unsupported by the direct session harness and exited before the engine started. A copied config with those options removed was used for the reported text-only session runs. No kernel error resulted.

## Task 3: speed, R4=0

Three fresh starts per setting, alternating in table order. Values are median [minimum–maximum] API predicted tokens/s. Window ms is derived from predicted time divided by logged MTP cycles; it is not direct latency. Accepted/drafted ranges are the individual request counts, not a combined acceptance percentage. Stage 0 is the logged busy time for the coding request. Drafter-step times are for the remote drafter; the host drafter does not log this measure.

| Drafter / write-ahead | Code tok/s | German tok/s | Code / German window ms | Code stage 0 ms | Remote step ms, code / German | Accepted/drafted, code / German |
| --- | --- | --- | --- | --- | --- | --- |
| Last / off | 173.5 [167.1–173.5] | 144.2 [143.5–144.4] | 16.56 / 15.48 | 3.40 | — | 884–895 / 1,396–1,452; 969–1,076 / 2,078–2,281 |
| 4070 / off | 164.8 [163.5–169.1] | 145.4 [143.6–145.8] | 15.36 / 15.26 | 3.25 | 0.419 / 0.422 | 814–875 / 1,179–1,394; 1,066–1,075 / 2,260–2,292 |
| Last / on | 193.2 [193.0–193.3] | 154.3 [153.8–154.5] | 14.58 / 14.48 | 3.45 | — | 874–877 / 1,448–1,456; 982–987 / 2,120–2,147 |
| 4070 / on | 197.3 [192.7–197.8] | 155.2 [155.1–157.1] | 13.62 / 14.34 | 3.40 | 0.420 / 0.470 | 841–850 / 1,381–1,418; 984–992 / 2,090–2,239 |

The German stage-0 and direct window figures were not reliably available per request in these logs, particularly with write-ahead. For comparison with daily cache settings, one last-card run without `NCX_R4_EXPERTS` gave code/German 169.9/138.4 tok/s off and 182.7/146.4 on. These single observations, and their different answers, do not establish the cache's speed effect. The first-R9700 speed series was omitted to preserve the budget for task 4.

## Task 4: power, fans and failure

Ten coding requests with the 600-token reasoning budget, one run per setting, after at least two minutes of cooling. R4=0 and write-ahead off. All ten answers including reasoning matched between placements. Power and fan values are average / highest 10-second average over the request interval; hotspot is the maximum sampled. NVIDIA RPM was unavailable; sound was not measured.

| Drafter | Card | Power W | Fan RPM | Fan % | Hotspot / GPU temp C |
| --- | --- | --- | --- | --- | --- |
| Last | 4070 | 88.7 / 92.5 | unavailable | 8.3 / 30.6 | 58 GPU |
| Last | R9700 1 | 103.6 / 108.3 | 1,459 / 1,504 | 30.1 / 31.0 | 65 hotspot |
| Last | R9700 2 | 110.8 / 114.7 | 1,396 / 1,450 | 30.6 / 31.8 | 65 hotspot |
| 4070 | 4070 | 93.7 / 98.3 | unavailable | 16.2 / 30.5 | 58 GPU |
| 4070 | R9700 1 | 102.2 / 105.5 | 1,449 / 1,500 | 30.0 / 31.0 | 63 hotspot |
| 4070 | R9700 2 | 102.8 / 106.1 | 1,391 / 1,447 | 30.6 / 31.8 | 61 hotspot |

In both sampled loads, the second R9700's average RPM was below the first's, satisfying the 10% rule for these runs only. Write-ahead-on power/fan runs were not run.

With `NCX_DRAFT_TEST_DIE=50`, the 4070 drafter ended after 49 recorded steps and the log said `answers are written without it from now on`. The current coding answer and a second request both matched the R4=0 reference. The worker's exit code 1 was expected for this intentional loss. Interrupt while writing and its shutdown timing were not tested.

## Safety and recommendation

Full post-run kernel logs contained **one** allowed `hogged CPU` line at **13:33:00**, reporting **19 times**. There were no NVRM or other amdgpu messages, and the abnormal-state tool reported normal after each run. The highest sampled R9700 hotspot was **95 C**, during the 40-turn remote session. No started GPU process remained. No forced termination was used; external signal senders were not independently traced.

The last run began with about 44.8 seconds of the 30-minute GPU budget left and finished normally; total monitored GPU-job time was about **30 minutes 10 seconds**. No further GPU run was started. Cooling time was excluded.

The last-card drafter remains the conservative daily choice. The measured off results do not show a reliable 4070 advantage; on results are close and overlap in the coding run spread. Neither the incomplete on-load fan comparison nor shutdown test supports changing daily placement or layers yet.
