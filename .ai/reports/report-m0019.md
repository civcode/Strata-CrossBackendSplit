# Report m0019

**Status: Partial.** The varied coding load and the write-ahead-off drafting sweep are complete. Task 3 has only one observation of the best candidate with write-ahead on; the remaining five runs were not started within the 30-minute GPU budget. No answer differed. Use the existing defaults for daily work; see the recommendation below.

Starting commit `840483123609`. The m0018 HIP and CUDA `write` builds were used unchanged, build ID `0.1.96-b929fe99b2c4`. The user's server was off. One GPU job ran at a time, all with `HSA_ENABLE_SDMA=0`. Evidence is in `out/handoff-m0019/`; no build or engine change was made.

## 0. The m0016 SIGKILL

`out/handoff-m0016/run_shutdown.py` contains:

```python
# lines 24, 39-41
while not stop.wait(.2):
    ...
    if now-t0>600: reason.append('run timeout')
    if reason:
        os.killpg(p.pid,signal.SIGINT); return

# lines 64 and 81-85
c,r=start_stream();t=time.monotonic();c.sock.shutdown(socket.SHUT_RDWR);r.close();c.close()
...
except Exception as e: reason.append('request/start: '+repr(e))
finally:
    if p.poll() is None:
        os.killpg(p.pid,signal.SIGINT)
```

The client exception adds to the shared `reason` list. Cleanup and the watchdog can each send SIGINT to the same process group. If cleanup sends first, the watchdog can follow at its next 0.2-second check, plus scheduling and monitoring work; it can also win the race and send first, with cleanup following almost immediately. There is no strict 0.2-second upper bound. In the m0016 version of `nano`, the server was in that same group and received each group interrupt directly. A second interrupt while the server is closing can invoke `engine.proc.kill()` (`terminal/serve/server.py:12674-12680`).

**Does this explain the SIGKILL? Plausibly, but not proven.** The original run did not record its actual signal senders or times. The recorded engine SIGKILL is consistent with the race, but the code alone does not establish that it caused that particular SIGKILL.

## 1. Varied coding work

Four fresh starts in off/on/on/off order, each after at least two minutes of cooling. Ten different requests, temperature 0, explicit 600-token reasoning budget, maximum 2,000 output tokens; each completed naturally in 1,006–1,658 tokens, including reasoning. All ten answers matched across the four runs. Same `triple-256k` 14+14+12 layout, IQ3_XXS, DMTP5, 256K context, read-ahead on and 8 GiB conversation cache as m0018.

The measurement interval starts at request 2 and ends at request 10. Each entry below gives **average / highest 10-second average**; temperatures are R9700 hotspot, but NVIDIA GPU temperature rather than hotspot. NVIDIA fan RPM was unavailable, so only its percentage is reported. The A-weighted meter was connected; sound values are interval Leq with min–max, not an isolated measurement of the computer.

| Run | Session tok/s | J/token* | R9700 1: W; hotspot C; RPM; % | R9700 2: W; hotspot C; RPM; % | 4070: W; GPU C; fan % | Sound dB(A), Leq (min–max) |
| --- | ---: | ---: | --- | --- | --- | --- |
| off 1 | 172.52 | 1.91 | 102.5/104.1; 56.3/58.6; 1504/1525; 31.3/31.8 | 110.8/112.0; 56.6/59.5; 1439/1478; 31.4/31.8 | 89.2/91.5; 54.6/57.0; 13.1/30.3 | 53.6 (36.8–73.3) |
| on 1 | 184.09 | 2.18 | 123.9/136.4; 60.4/63.0; 1619/1753; 33.7/36.5 | 129.3/137.9; 61.2/64.1; 1543/1663; 34.1/36.9 | 108.1/121.3; 55.3/57.4; 23.1/31.0 | 49.1 (35.9–64.2) |
| on 2 | 184.27 | 2.18 | 123.5/133.6; 60.8/63.6; 1592/1714; 33.2/35.7 | 130.1/137.5; 61.8/64.9; 1531/1664; 33.7/36.4 | 107.4/119.9; 53.9/55.8; 27.5/31.4 | 44.4 (35.7–62.5) |
| off 2 | 172.66 | 1.92 | 103.1/105.9; 57.7/59.9; 1507/1528; 31.3/31.8 | 111.2/113.4; 58.4/61.2; 1424/1443; 31.4/31.8 | 90.1/92.8; 54.7/57.6; 13.5/30.5 | 43.5 (35.7–60.4) |

*Energy is the integral of the three active cards' sampled power plus CPU package power, less the CPU's 14.16 W idle baseline measured over one minute with no model loaded, divided by the 12,021 actual tokens written in the interval. It includes prompts and gaps, not loading or the first request. It excludes other system components. Sampling was approximately five times a second; 10-second averages are sample-weighted.

The second R9700's **average RPM** was 4.3–5.5% slower than the first in all four runs, so it met the stated 10% fan rule. On runs were about 6.7% faster in session tok/s, with higher sampled power and J/token. The sound readings vary substantially between runs, including a 73.3 dB(A) peak in off 1; the meter measures all sound at its location, so these runs do not establish the computer's noise difference.

An initial off trial used no explicit reasoning budget: nine of ten answers reached the 2,000-token limit. It is retained as `load-off1` but excluded from the table. The corrected four-run series above used the same explicit budget throughout.

## 2–3. Drafting settings

Task 2 used m0018's code and German requests, write-ahead off, temperature 0, one fresh start per setting, then three additional starts each in turn for 3/0.35, 3/0.5 and 4/0.35. Those last two were selected from the first sweep as the fastest code candidates; their German speeds were also considered. Every answer matched m0018. Task 3's single run used 3/0.5 with write-ahead on; it also matched.

Entries below are **median (all observations in order)**. Window time is API predicted time divided by the engine's recorded MTP cycles; it is derived, not the engine's direct timing. German has two segments whose cycles are summed. Power is the mean of all three cards during the request, including prompt and response. Accepted/drafted are the API fields; for repeated runs every pair is shown. Single observations are not benchmarks.

| Ahead | Depth / DCUT | Request | tok/s | ms/window | accepted/drafted | total W |
| --- | --- | --- | --- | --- | --- | --- |
| off | 2 / .35 | code | 168.5 | 15.58 | 1007/1514 | 276.7 |
| off | 2 / .35 | German | 139.8 | 14.75 | 1167/2344 | 292.3 |
| off | 2 / .25 | code | 169.0 | 15.71 | 963/1479 | 289.7 |
| off | 2 / .25 | German | 139.6 | 14.76 | 1158/2326 | 299.7 |
| off | 3 / .35 | code | 169.7 (170.1, 169.9, 167.6, 169.5) | 16.70 (16.70, 16.70, 16.67, 16.74) | 1062/1756, 1055/1745, 993/1665, 1054/1742 | 283.9 (281.2, 286.2, 286.1, 281.6) |
| off | 3 / .35 | German | 138.7 (138.9, 138.9, 138.4, 138.5) | 15.04 (15.02, 15.02, 15.07, 15.05) | 1173/2487, 1172/2472, 1160/2461, 1171/2472 | 292.6 (292.1, 292.6, 293.8, 292.5) |
| off | 3 / .25 | code | 168.7 | 16.65 | 1046/1741 | 281.5 |
| off | 3 / .25 | German | 138.5 | 15.06 | 1170/2511 | 291.1 |
| off | 3 / .5 | code | 170.55 (170.8, 170.6, 170.5, 170.2) | 16.47 (16.47, 16.47, 16.46, 16.47) | 1050/1695, 1044/1690, 1044/1684, 1042/1685 | 284.5 (283.6, 285.3, 286.7, 283.6) |
| off | 3 / .5 | German | 139.05 (139.5, 135.1, 138.9, 139.2) | 14.96 (14.94, 14.85, 14.99, 14.97) | 1170/2435, 1107/2244, 1169/2459, 1170/2439 | 291.7 (290.9, 288.3, 292.5, 293.8) |
| off | 4 / .35 | code | 169.55 (171.3, 169.6, 152.1, 169.5) | 16.98 (17.00, 16.98, 15.48, 16.97) | 1048/1747, 1018/1722, 843/1343, 1017/1727 | 286.7 (286.7, 286.6, 280.2, 289.1) |
| off | 4 / .35 | German | 138.0 (138.2, 138.2, 137.8, 137.7) | 15.12 (15.14, 15.09, 15.19, 15.16) | 1166/2567, 1162/2490, 1168/2572, 1166/2539 | 298.4 (298.1, 298.6, 294.7, 299.1) |
| off | 4 / .25 | code | 169.6 | 17.00 | 1022/1737 | 291.6 |
| off | 4 / .25 | German | 138.2 | 15.11 | 1165/2495 | 296.9 |
| off | 5 / .35 | code | 169.7 | 17.16 | 1028/1741 | 284.7 |
| off | 5 / .35 | German | 138.1 | 15.09 | 1162/2482 | 292.6 |
| off | 5 / .25 | code | 169.5 | 17.22 | 1033/1749 | 283.8 |
| off | 5 / .25 | German | 138.0 | 15.13 | 1166/2510 | 292.7 |
| off | 5 / .5 | code | 170.4 | 16.94 | 1021/1688 | 284.2 |
| off | 5 / .5 | German | 138.6 | 14.99 | 1157/2436 | 298.0 |
| on | 3 / .5 | code | 185.2 | 14.59 | 976/1640 | 328.2 |
| on | 3 / .5 | German | 147.4 | 14.06 | 1151/2419 | 322.2 |

The 152.1 tok/s code result at 4/.35 and 135.1 tok/s German result at 3/.5 are outliers; they are retained. The candidate's median advantage over default is small and within observed run-to-run spread, so there is **no established tuning improvement**. No repeated on comparison was completed.

## Safety and recommendation

The temperature watchdog monitored both R9700 hotspots and memory temperatures, NVIDIA GPU temperature, RAM and swap, and could interrupt a run. Highest sampled R9700 hotspot was **83 C**; lowest available RAM was **49,801 MiB**; maximum sampled swap was **521 MiB**. All post-run abnormal-state checks reported normal and no started engine or server remained. The Python signal guard blocked any Python attempt to send SIGKILL; no such attempt was observed. It does not trace signals sent by non-Python processes.

There was one permitted kernel line at **10:14:57**: `amdgpu_amdkfd_restore_userptr_worker [amdgpu] hogged CPU for >10000us 67 times`. That is one message reporting a count of 67, not 67 log entries. No other amdgpu or NVRM message appeared in the captured run logs.

Observed GPU-job time was approximately **29.8 minutes**; cooling and the idle baseline are excluded. This includes an accidental start with a nonexistent workload path (`on-d3-c0.5`): the engine started, the client failed before submitting a request, and the engine stopped normally. The remaining time was insufficient for another full two-request run. Task 3 needs three alternating runs each of default and the selected candidate before its comparison is complete.

**Recommendation:** retain depth 3 and DCUT 0.35 for daily use. Write-ahead gave a repeatable speed gain on this short varied load, with higher card power and energy/token and with the average fan rule met. The sound measurements do not establish its noise cost; longer varied use, the unfinished on-setting comparison, and the shutdown limitations from m0018 remain open. Keep write-ahead opt-in.
