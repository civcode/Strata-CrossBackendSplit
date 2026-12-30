# Report m0018

**Status: Partial.** The stopping and speed work produced results, but the original shutdown script still fails at the client close, the exact 50-token close was not verified, and the signal instrumentation has limits described below. Tasks 5 and 7 are incomplete; task 6 was omitted first. **M7 is not fully validated; leave write-ahead off for daily use pending the remaining checks.**

Starting commit `b929fe99b2c4`. Evidence, including configs, full signal stacks, process observations, samples, responses and kernel logs: `out/handoff-m0018/`. No other build was rebuilt. The user's server was not running. All GPU runs used `HSA_ENABLE_SDMA=0`; jobs ran one at a time.

## Builds and CPU checks

- Both `build-ncx-hip-write` and `build-ncx-cuda-write` built. Both report build `0.1.96-b929fe99b2c4`, protocol 12 and `write_ahead: true`, without `-changed`.
- `test_nano.py`: 10 passed. CUDA build's ctest: 2/2 passed after building its initially missing test executables. The six requested stand-in groups passed (175 checks), and the five groups without `write_ahead` passed with `NCX_SPLIT_WRITE_AHEAD=1` (93 checks). These ctests are the two registered in this build; the three reported in m0016 were not reproduced here.
- The coding answer with the new build, off and on, matched m0016's off answer in every speed run. German matched m0016 too. The shortened JSON request finished by itself and matched across all ten runs.

## Stopping

The test used a copy of `nano` with only its root and output folder redirected to this handoff, to preserve the daily files. The original shutdown script was copied and its paths redirected. Its watchdog was corrected to avoid sending a second interrupt when the client exception set its shared error list. The original client code still raises `AttributeError: 'NoneType' object has no attribute 'shutdown'` after receiving output, as in m0016; it therefore does **not** establish a successful client-initiated close.

The signal spy records Python signal calls with timestamps, targets and stacks, and Python-observed child waits. It **blocks Python attempts to send SIGKILL**, as required by the user; none were observed in these runs. This changes the behavior that an attempted server SIGKILL would otherwise have had. It does not trace signals from non-Python processes or external senders. A `/proc` sampler records observed descendant starts and disappearances, but can miss short-lived processes and does not establish every worker's exit status or exact exit time. Host-engine waits observed by the Python server returned 0. No SIGKILL was observed; this is not proof that all signals system-wide were captured.

Times below are from the first group interrupt until `nano` was reaped. The host and worker processes were no longer present in the after-run checks. Each original-script case had one group SIGINT, forwarded once to the server; the driver exited 1 because of the client exception. Kernel checks were normal except for the allowed warning noted below.

| Case | Seconds | Result |
| --- | ---: | --- |
| On 1 | 0.714 | client exception; one SIGINT |
| On 2 | 0.764 | client exception; one SIGINT |
| On 3 | 0.814 | client exception; one SIGINT |
| On 4 | 0.764 | client exception; one SIGINT |
| On 5 | 0.614 | client exception; one SIGINT |
| Off | 0.614 | client exception; one SIGINT |
| Close after 50 nonempty streaming events, next request, one Ctrl+C | 0.564 | next answer matched m0016; one SIGINT |
| Client close, next request, three Ctrl+C within one second | 0.814 | next answer matched; three group SIGINTs, forwarded once |

The corrected client used the response socket, not `c.sock`. Its count is **streaming events, not verified model tokens**, so it does not prove a close after exactly 50 tokens. Earlier trial runs and their logs are retained in the same archive.

## Task 4: five alternating fresh starts

`triple-256k`, 14+14+12, IQ3_XXS, DMTP5, context 262144, read-ahead on, CPU pictures, chat cache 8 GiB. One server start handled the three requests, then stopped; off/on alternated. Values are in run order. Speed is API predicted tok/s. The window time is **derived** from API predicted time divided by the engine's recorded MTP cycles; it is not the engine's direct window timing and includes any API timing overhead. German has two engine segments; their cycles and guesses are summed. Guesses are started/right. Drafts are accepted/drafted, from API timings.

| Request | Ahead | tok/s (median; all) | ms/window (median; all) | Guesses started/right, all | Drafts accepted/drafted, all |
| --- | --- | --- | --- | --- | --- |
| Code | off | 169.5; 170.8, 169.5, 169.7, 169.4, 169.1 | 16.64; 16.64, 16.68, 16.58, 16.58, 16.68 | 0 | 1055/1755, 1049/1740, 1046/1732, 1044/1732, 1056/1740 |
| Code | on | 183.7; 183.6, 183.7, 183.9, 183.2, 184.0 | 14.83; 14.80, 14.83, 14.83, 14.88, 14.86 | 275/151, 282/155, 277/151, 277/153, 277/151 | 982/1689, 985/1702, 985/1694, 985/1690, 988/1704 |
| German | off | 138.9; 139.0, 138.5, 138.9, 138.9, 138.5 | 15.01; 15.01, 15.02, 14.97, 14.97, 15.08 | 0 | 1173/2506, 1166/2468, 1166/2486, 1165/2509, 1175/2494 |
| German | on | 146.6; 146.6, 146.7, 146.6, 146.5, 146.6 | 14.19; 14.19, 14.25, 14.18, 14.23, 14.19 | 208/132, 212/133, 209/132, 207/130, 210/132 | 1159/2477, 1165/2550, 1158/2477, 1161/2479, 1158/2491 |
| JSON | off | 166.9; 166.9, 166.7, 167.4, 167.1, 165.8 | 16.51; 16.58, 16.51, 16.45, 16.51, 16.63 | 0 | 1035/1488, 1033/1483, 1034/1480, 1034/1484, 1033/1479 |
| JSON | on | 178.4; 178.4, 178.2, 178.8, 177.2, 179.4 | 14.11; 14.11, 14.15, 14.09, 14.13, 14.04 | 252/151, 250/149, 250/150, 251/152, 254/153 | 957/1333, 958/1341, 955/1335, 954/1331, 953/1328 |

The on medians are respectively 8.4%, 5.5% and 6.9% faster for these requests. These are not measurements of a varied coding workload or noise.

## Task 5: guess threshold, incomplete

Alternating thresholds in the order 0.15, 0.3, 0.5, 0.7 from fresh starts. The 30-minute standing GPU budget was reached during the third 0.3 run; the running case finished. Values are median followed by all observations. Power is the sampled **sum of all three cards during each request**, including its prompt and response, not decode-only power. The last two thresholds have only two observations and cannot support the requested three-run comparison.

| MIN | Request | tok/s median; all | Total W median; all |
| --- | --- | --- | --- |
| 0.15 | Code | 188.0; 189.2, 188.0, 183.7 | 358.6; 358.6, 356.2, 360.6 |
| 0.15 | German | 148.1; 148.1, 148.2, 147.3 | 336.5; 335.6, 336.5, 342.5 |
| 0.3 | Code | 183.4; 183.7, 183.4, 183.3 | 327.4; 324.5, 327.4, 327.4 |
| 0.3 | German | 146.3; 146.5, 146.2, 146.3 | 317.0; 317.0, 315.6, 318.5 |
| 0.5 | Code | 181.7; 181.7, 181.7 | 312.5; 310.7, 314.3 |
| 0.5 | German | 145.15; 145.2, 145.1 | 309.4; 308.8, 310.0 |
| 0.7 | Code | 174.95; 173.9, 176.0 | 294.8; 294.2, 295.4 |
| 0.7 | German | 142.9; 143.3, 142.5 | 302.55; 299.9, 305.2 |

## Tasks 6 and 7; recommendation

Not run: depth sweep and the varied ten-request coding load, including its fan rule, energy/token and sound measurements. Thus there is no supported best depth or MIN recommendation, and no conclusion about the second fan's 10% limit. MIN 0.15 consumed more power than 0.3 in these samples; the 0.15 code speeds also varied substantially. The default 0.3 improved the three measured requests, but is not yet a recommendation for daily use without the remaining shutdown and load checks.

## Safety and abnormal state

Observed GPU-job time was about 30.7 minutes, including the case already running when the standing 30-minute limit was reached; cooling and builds are excluded. The handoff's 50-minute budget cannot override the standing 30-minute project limit. Highest sampled R9700 hotspot was 92 C; lowest available RAM 50,895 MiB; swap remained at 521 MiB in samples. No watchdog limit tripped. Post-run checks reported normal and no started engine/server remained.

One allowed kernel warning appeared at **09:30:49**, during the traced off shutdown case: one `svm_range_restore_work [amdgpu] hogged CPU for >10000us 515 times` message. The 515 is the count reported by that kernel message, not 515 separate log lines. No other amdgpu or NVRM message appeared in the captured run logs. Other abnormal-state checks passed. No sound measurement was made.
