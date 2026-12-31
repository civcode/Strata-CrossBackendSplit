# Report m0032: triple-256k layer and drafter balance

Keep `14,14,12` with the drafter on the second R9700 for daily `triple-256k`: the fan-rule winner, `13,14,13` with that same drafter and decode overlap off, cut the loudest 10-second fan by 11.2 points but made prefill 3.9 dB(A) louder, with thinking −2.1%, tool calls +6.3%, and prefill +7.3% in the 73-request proof.

Layer order: 4070 Ti SUPER / first R9700 / second R9700. Today uses `14,14,12`, drafter on the second R9700. All measurements use `win` (engine `0.1.99-c619d9fa071d`), `--zero-skip off`, and the default overlapped prefill unless noted. The campaign did not change `nano` defaults; the separate upstream branch update made zero-skip off the default, and this campaign still set it explicitly.

Decode (D) is the timed C++ replay (own answers at recorded sampling); Part F uses the 73-request slice. Prefill (P) uses successive uncached ~196K prompts, one output token, ≥3 minutes; the first minute is excluded. Power is GPU-only. Decode J/tok divides by generated tokens and excludes untimed cache preparation; prefill divides by new input tokens for whole requests after warm-up. Fan spread is the difference of the mean settings on the highest and lowest card. 4070 RPM is the greater intended RPM of its two NVML fan channels, not a tachometer reading; AMD RPM is from hwmon. Peak 10s is the highest rolling 10-second average, energy-weighted for sound. Sound is dB(A) only; ambient sound is included.

## Layout screen (B and C)

| Layers | Loudest fan % D/P | Spread pp D/P | Sound dB(A) D/P | tok/s think / tool / prefill | GPU J/tok D/P | AMD2/AMD1 RPM % D/P | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 14,14,12 | 51.5 / 97.6 | 3.8 / 22.1 | 36.7 / 52.9 | 102.2 / 163.8 / 9088.1 | 2.62 / 0.075 | 88.9 / 74.5 | in |
| 13,15,12 | 51.3 / 96.9 | 3.4 / 17.7 | 36.8 / 57.9 | 121.4 / 160.5 / 9676.7 | 2.43 / 0.076 | 89.2 / 68.3 | in |
| 13,14,13 | 53.8 / 81.0 | 2.3 / 4.4 | 36.4 / 56.7 | 101.1 / 161.5 / 9748.9 | 2.56 / 0.076 | 97.4 / 103.8 | in |
| 12,16,12 | 47.3 / 93.2 | 2.9 / 22.5 | 36.0 / 57.3 | 99.3 / 154.1 / 8839.8 | 2.66 / 0.078 | 85.5 / 60.5 | in: tools -5.9% within today’s scatter |
| 12,15,13 | 51.0 / 81.5 | 1.6 / 12.7 | 36.5 / 59.0 | 99.5 / 154.8 / 9750.4 | 2.63 / 0.077 | 96.1 / 86.2 | in: tools -5.4% within today’s scatter |
| 13,16,11 | 46.7 / 94.5 | 3.9 / 22.4 | 36.3 / 57.4 | 101.2 / 158.7 / 9203.7 | 2.62 / 0.076 | 85.1 / 60.5 | in: tools -3.1% within today’s scatter |

Eligible order: 13,14,13, 12,15,13, 13,16,11, 12,16,12, 13,15,12, 14,14,12.

## Part B

| Run | Layers | Mode | Loudest fan % D/P | Spread pp D/P | Sound dB(A) D/P | tok/s think / tool / prefill | GPU J/tok D/P | AMD2/AMD1 RPM % D/P | Decision | Sound L90 D/P | Sound peak 10s D/P |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B-01-14-14-12 | 14,14,12 | default | 54.5 / 95.8 | 2.5 / 21.7 | 37.2 / 52.8 | 102.4 / 158.5 / 9087.7 | 2.55 / 0.075 | 92.8 / 75.5 | measured | 36.1 / 51.3 | 46.9 / 56.1 |
| B-02-13-15-12 | 13,15,12 | default | 51.3 / 96.9 | 3.4 / 17.7 | 36.8 / 57.9 | 121.4 / 160.5 / 9676.7 | 2.43 / 0.076 | 89.2 / 68.3 | measured | 36.1 / 56.7 | 64.1 / 59.3 |
| B-03-13-14-13 | 13,14,13 | default | 56.3 / 78.5 | 2.7 / 4.7 | 36.5 / 56.7 | 101.1 / 160.1 / 9750.8 | 2.57 / 0.076 | 98.9 / 105.1 | measured | 35.9 / 56.2 | 50.9 / 57.5 |
| B-04-12-16-12 | 12,16,12 | default | 47.3 / 93.2 | 2.9 / 22.5 | 36.0 / 57.3 | 99.3 / 154.1 / 8839.8 | 2.66 / 0.078 | 85.5 / 60.5 | measured | 35.5 / 56.3 | 46.5 / 58.3 |
| B-05-12-15-13 | 12,15,13 | default | 44.1 / 67.7 | 1.4 / 15.5 | 36.5 / 58.9 | 100.7 / 155.0 / 9752.4 | 2.59 / 0.077 | 97.1 / 86.2 | measured | 36.1 / 58.1 | 47.1 / 59.5 |
| B-06-13-16-11 | 13,16,11 | default | 46.2 / 94.7 | 3.9 / 22.3 | 36.3 / 57.4 | 100.9 / 161.7 / 9214.9 | 2.60 / 0.076 | 85.1 / 60.7 | measured | 35.8 / 56.3 | 46.9 / 58.5 |
| B-07-14-14-12 | 14,14,12 | default | 50.0 / 99.6 | 4.8 / 23.9 | 36.3 / 53.0 | 102.7 / 176.4 / 9085.9 | 2.72 / 0.075 | 84.5 / 74.3 | measured | 35.7 / 51.8 | 44.2 / 56.7 |

## Part C

| Run | Layers | Mode | Loudest fan % D/P | Spread pp D/P | Sound dB(A) D/P | tok/s think / tool / prefill | GPU J/tok D/P | AMD2/AMD1 RPM % D/P | Decision | Sound L90 D/P | Sound peak 10s D/P |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C-01-14-14-12 | 14,14,12 | default | 49.9 / 97.4 | 4.2 / 20.7 | 36.6 / 53.0 | 101.5 / 156.4 / 9090.7 | 2.61 / 0.075 | 89.4 / 73.5 | measured | 36.2 / 52.0 | 45.3 / 56.2 |
| C-02-13-16-11 | 13,16,11 | default | 47.1 / 94.2 | 3.9 / 22.5 | 36.3 / 57.4 | 101.5 / 155.7 / 9192.5 | 2.64 / 0.076 | 85.0 / 60.4 | measured | 35.8 / 56.4 | 47.8 / 58.5 |
| C-03-12-15-13 | 12,15,13 | default | 57.9 / 95.2 | 1.8 / 10.0 | 36.6 / 59.1 | 98.3 / 154.7 / 9748.5 | 2.67 / 0.077 | 95.2 / 86.3 | measured | 36.1 / 58.2 | 49.4 / 60.2 |
| C-04-13-14-13 | 13,14,13 | default | 51.2 / 83.5 | 1.9 / 4.1 | 36.3 / 56.7 | 101.1 / 162.9 / 9747.0 | 2.55 / 0.076 | 96.0 / 102.5 | measured | 35.8 / 56.1 | 46.6 / 57.7 |

## Part D

| Run | Layers | Mode | Loudest fan % D/P | Spread pp D/P | Sound dB(A) D/P | tok/s think / tool / prefill | GPU J/tok D/P | AMD2/AMD1 RPM % D/P | Decision | Sound L90 D/P | Sound peak 10s D/P |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D-01-13-14-13 | 13,14,13 | 4070 drafter | 53.9 / 98.8 | 2.3 / 5.8 | 36.7 / 56.6 | 104.0 / 165.3 / 9745.1 | 2.50 / 0.076 | 93.9 / 102.1 | measured | 36.1 / 55.7 | 48.0 / 58.2 |
| D-02-14-14-12 | 14,14,12 | 4070 drafter | 49.1 / 99.9 | 4.1 / 25.8 | 36.3 / 53.1 | 107.0 / 160.5 / 9086.7 | 2.53 / 0.075 | 89.3 / 73.2 | measured | 35.9 / 52.2 | 45.9 / 57.1 |

4070 placement did not replace the candidate’s last-card placement. 13,14,13: in; 14,14,12: in

## Part F

| Run | Layers | Mode | Loudest fan % D/P | Spread pp D/P | Sound dB(A) D/P | tok/s think / tool / prefill | GPU J/tok D/P | AMD2/AMD1 RPM % D/P | Decision | Sound L90 D/P | Sound peak 10s D/P |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F-01-13-14-13 | 13,14,13 | overlap | 47.6 / 79.4 | 2.4 / 2.9 | 37.6 / 57.2 | 108.6 / 176.1 / 9747.2 | 3.11 / 0.076 | 86.9 / 101.7 | measured | 36.4 / 56.7 | 44.7 / 57.8 |
| F-02-14-14-12 | 14,14,12 | overlap | 49.7 / 86.3 | 5.8 / 17.8 | 39.1 / 53.5 | 113.0 / 188.1 / 9077.7 | 3.11 / 0.075 | 77.9 / 72.2 | measured | 36.6 / 52.8 | 45.9 / 55.5 |
| F-03-14-14-12 | 14,14,12 | overlap | 50.5 / 96.2 | 7.6 / 21.6 | 39.5 / 53.7 | 113.1 / 178.9 / 9075.8 | 3.18 / 0.075 | 73.9 / 72.9 | measured | 37.0 / 52.9 | 45.8 / 56.0 |
| F-04-13-14-13 | 13,14,13 | overlap | 44.7 / 75.0 | 1.6 / 2.8 | 38.0 / 57.6 | 110.8 / 188.5 / 9744.7 | 3.06 / 0.076 | 89.7 / 101.6 | measured | 36.7 / 57.0 | 45.6 / 58.2 |
| F-05-13-14-13 | 13,14,13 | proof | 49.6 / 97.1 | 3.8 / 3.1 | 36.6 / 57.4 | 100.7 / 162.1 / 9746.5 | 2.46 / 0.076 | 99.4 / 102.2 | measured | 36.1 / 56.9 | 46.8 / 58.7 |
| F-06-14-14-12 | 14,14,12 | proof | 49.5 / 99.1 | 4.3 / 22.9 | 36.0 / 53.6 | 103.9 / 147.7 / 9081.5 | 2.62 / 0.075 | 92.7 / 72.5 | measured | 35.7 / 52.7 | 45.4 / 57.0 |
| F-07-14-14-12 | 14,14,12 | proof | 47.3 / 96.8 | 4.2 / 18.4 | 36.2 / 53.5 | 100.9 / 153.9 / 9088.0 | 2.53 / 0.075 | 91.8 / 73.4 | measured | 35.7 / 52.7 | 45.3 / 56.4 |
| F-08-13-14-13 | 13,14,13 | proof | 50.8 / 76.5 | 3.9 / 3.6 | 36.3 / 57.4 | 99.9 / 158.5 / 9754.2 | 2.52 / 0.076 | 100.0 / 103.0 | measured | 35.9 / 56.9 | 47.1 / 58.1 |

overlap: out: R9700 hotspot ≥105 °C; 2 candidate, 2 today. Full parity remains unverified. proof: in; 2 candidate, 2 today. Full parity remains unverified.

## Proof summary: candidate minus today

| Mode | Candidate | Loudest fan pp D/P | Spread pp D/P | Sound dB(A) D/P | Speed % think / tool / prefill | AMD fan ratio pp D/P | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| overlap | 13,14,13 | -3.9 / -14.0 | -4.7 / -16.8 | -1.5 / +3.8 | -3.0 / -0.7 / +7.4 | +12.4 / +29.1 | out: R9700 hotspot ≥105 °C |
| proof | 13,14,13 | +1.8 / -11.2 | -0.4 / -17.3 | +0.4 / +3.9 | -2.1 / +6.3 / +7.3 | +7.4 / +29.6 | in |

With decode overlap off, `13,14,13` passed the fan, speed and hotspot rule in both proof runs. Its mean prefill fan spread fell from 20.7 to 3.4 points, but the meter read 57.4 dB(A) in both runs, versus 53.5–53.6 for today. That difference is larger than the reference prefill sound scatter and the 0.2 dB(A) start-to-end idle change. The small decode sound difference was not consistent across the screen and proof. This is a room measurement, not a source attribution. With decode overlap on and the drafter on the 4070, the second R9700 reached 108 °C on the candidate, above the 105 °C selection limit; this did not trip the separate thermal watchdog. The 180K parity pair remains unverified, not failed.

## Today: starting-to-ending repeat scatter

The ranges below are the observed scatter, not a confidence interval. A layout change smaller than this scatter is not a finding.

| Measure | Low | High | Range width |
| --- | --- | --- | --- |
| thinking | 101.5 | 102.7 | 1.2 |
| tools | 156.4 | 176.4 | 20.0 |
| prefill_tps | 9085.9 | 9090.7 | 4.8 |
| decode peak_pct | 49.9 | 54.5 | 4.6 |
| decode spread | 2.5 | 4.8 | 2.2 |
| decode jpt | 2.5 | 2.7 | 0.2 |
| decode rpm_ratio | 84.5 | 92.8 | 8.4 |
| decode dB(A) | 36.3 | 37.2 | 0.9 |
| prefill peak_pct | 95.8 | 99.6 | 3.8 |
| prefill spread | 20.7 | 23.9 | 3.3 |
| prefill jpt | 0.1 | 0.1 | 0.0 |
| prefill rpm_ratio | 73.5 | 75.5 | 2.0 |
| prefill dB(A) | 52.8 | 53.0 | 0.2 |

## Part E: answer checks

| Layers | Pair | Result |
| --- | --- | --- |
| 13,14,13 | Drafting on/off: coding | identical |
| 13,14,13 | Drafting on/off: 180K session | not verified |
| 12,15,13 | Drafting on/off: coding | not verified |
| 13,14,13 | Overlapped prefill on/off: ~200K | identical |
| 13,14,13 | Decode overlap off/on, same 4070 drafter: coding | identical |
| 13,14,13 | Decode overlap off/on, same 4070 drafter: ~200K | identical |
| 13,14,13 | Long-context fact check | 20/20 |

## Sound in the idle room

| Sample | Seconds | Median dB(A) | L90 | Peak 10s | Readings |
| --- | --- | --- | --- | --- | --- |
| B-idle | 600 | 35.0 | 34.7 | 54.5 | 601 |
| G-idle | 299 | 35.2 | 34.8 | 56.1 | 300 |

Idle median changed by +0.2 dB(A) between the start and end. The meter records room sound; it cannot assign a change to an individual card.

## Per-card measurements

| Run | Load | Card | W | Fan % mean / peak 10s | RPM mean / peak 10s | Max °C | Sampled busy % | Trace working % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B-01-14-14-12 | decode | 4070 | 87.4 | 31.3 / 54.5 | 1042.7 / 1780.9 | 65.0 | 20.7 | 21.4 |
| B-01-14-14-12 | decode | R9700-1 | 92.0 | 29.1 / 35.7 | 1407.1 / 1714.7 | 82.0 | 32.9 | 35.7 |
| B-01-14-14-12 | decode | R9700-2 | 93.3 | 28.7 / 32.9 | 1306.4 / 1517.5 | 74.0 | 37.7 | 42.2 |
| B-01-14-14-12 | prefill | 4070 | 243.8 | 66.1 / 95.8 | 2169.7 / 3253.7 | 74.0 | 94.5 | — |
| B-01-14-14-12 | prefill | R9700-1 | 239.1 | 55.3 / 57.4 | 2759.3 / 2870.6 | 99.0 | 83.8 | — |
| B-01-14-14-12 | prefill | R9700-2 | 174.3 | 44.5 / 44.8 | 2084.1 / 2107.1 | 94.0 | 74.6 | — |
| B-02-13-15-12 | decode | 4070 | 83.8 | 31.0 / 51.3 | 1029.2 / 1606.5 | 65.0 | 19.3 | 20.1 |
| B-02-13-15-12 | decode | R9700-1 | 99.3 | 29.1 / 45.4 | 1415.6 / 2243.0 | 91.0 | 34.8 | 37.3 |
| B-02-13-15-12 | decode | R9700-2 | 95.5 | 27.6 / 32.9 | 1262.4 / 1526.2 | 81.0 | 37.7 | 41.9 |
| B-02-13-15-12 | prefill | 4070 | 241.2 | 65.4 / 96.9 | 2132.8 / 3285.3 | 74.0 | 93.2 | — |
| B-02-13-15-12 | prefill | R9700-1 | 281.0 | 66.2 / 67.1 | 3372.2 / 3425.9 | 99.0 | 93.3 | — |
| B-02-13-15-12 | prefill | R9700-2 | 182.1 | 48.5 / 51.2 | 2303.5 / 2440.4 | 95.0 | 77.0 | — |
| B-03-13-14-13 | decode | 4070 | 82.9 | 31.2 / 56.3 | 1040.3 / 1849.3 | 63.0 | 19.3 | 19.8 |
| B-03-13-14-13 | decode | R9700-1 | 90.7 | 28.5 / 40.8 | 1385.3 / 2003.1 | 85.0 | 30.5 | 32.3 |
| B-03-13-14-13 | decode | R9700-2 | 101.6 | 29.8 / 42.0 | 1369.9 / 1954.7 | 85.0 | 42.0 | 47.2 |
| B-03-13-14-13 | prefill | 4070 | 241.4 | 61.8 / 78.5 | 2003.8 / 2523.7 | 73.0 | 93.2 | — |
| B-03-13-14-13 | prefill | R9700-1 | 245.9 | 57.5 / 59.8 | 2882.8 / 2991.5 | 98.0 | 84.5 | — |
| B-03-13-14-13 | prefill | R9700-2 | 220.5 | 62.3 / 63.8 | 3030.1 / 3129.5 | 102.0 | 86.0 | — |
| B-04-12-16-12 | decode | 4070 | 75.9 | 30.4 / 35.7 | 1012.4 / 1161.6 | 60.0 | 16.9 | 16.6 |
| B-04-12-16-12 | decode | R9700-1 | 107.0 | 30.1 / 47.3 | 1466.9 / 2349.6 | 89.0 | 37.7 | 40.9 |
| B-04-12-16-12 | decode | R9700-2 | 91.8 | 27.5 / 31.8 | 1254.6 / 1449.8 | 75.0 | 36.4 | 41.8 |
| B-04-12-16-12 | prefill | 4070 | 207.5 | 44.4 / 93.2 | 1471.9 / 3161.3 | 75.0 | 73.1 | — |
| B-04-12-16-12 | prefill | R9700-1 | 284.9 | 66.3 / 67.7 | 3375.2 / 3450.9 | 99.0 | 94.9 | — |
| B-04-12-16-12 | prefill | R9700-2 | 169.4 | 43.8 / 44.7 | 2040.6 / 2102.2 | 91.0 | 73.3 | — |
| B-05-12-15-13 | decode | 4070 | 75.2 | 30.7 / 42.4 | 1018.3 / 1308.6 | 57.0 | 18.3 | 16.4 |
| B-05-12-15-13 | decode | R9700-1 | 96.1 | 29.2 / 44.1 | 1423.7 / 2163.4 | 90.0 | 33.7 | 36.2 |
| B-05-12-15-13 | decode | R9700-2 | 99.0 | 30.1 / 43.9 | 1382.1 / 2044.4 | 84.0 | 40.6 | 46.6 |
| B-05-12-15-13 | prefill | 4070 | 221.1 | 51.0 / 63.4 | 1664.2 / 2052.7 | 74.0 | 81.6 | — |
| B-05-12-15-13 | prefill | R9700-1 | 281.3 | 66.4 / 67.7 | 3386.4 / 3450.9 | 98.0 | 94.1 | — |
| B-05-12-15-13 | prefill | R9700-2 | 217.6 | 60.4 / 62.0 | 2919.3 / 3016.3 | 97.0 | 85.7 | — |
| B-06-13-16-11 | decode | 4070 | 82.1 | 30.9 / 45.4 | 1031.2 / 1506.5 | 61.0 | 18.7 | 19.8 |
| B-06-13-16-11 | decode | R9700-1 | 99.8 | 29.8 / 46.2 | 1451.3 / 2281.7 | 82.0 | 35.8 | 39.3 |
| B-06-13-16-11 | decode | R9700-2 | 89.5 | 27.1 / 31.8 | 1235.7 / 1450.6 | 77.0 | 35.4 | 40.2 |
| B-06-13-16-11 | prefill | 4070 | 233.5 | 60.2 / 94.7 | 1963.4 / 3193.0 | 74.0 | 88.2 | — |
| B-06-13-16-11 | prefill | R9700-1 | 285.0 | 66.0 / 67.1 | 3360.8 / 3423.1 | 98.0 | 94.7 | — |
| B-06-13-16-11 | prefill | R9700-2 | 159.8 | 43.8 / 44.7 | 2040.3 / 2102.0 | 89.0 | 68.5 | — |
| B-07-14-14-12 | decode | 4070 | 86.7 | 31.2 / 50.0 | 1033.9 / 1507.9 | 65.0 | 21.7 | 21.1 |
| B-07-14-14-12 | decode | R9700-1 | 91.6 | 29.5 / 40.0 | 1430.0 / 1952.5 | 81.0 | 32.1 | 35.3 |
| B-07-14-14-12 | decode | R9700-2 | 92.0 | 26.5 / 31.8 | 1207.8 / 1452.8 | 79.0 | 36.6 | 42.8 |
| B-07-14-14-12 | prefill | 4070 | 245.1 | 68.3 / 99.6 | 2253.9 / 3485.1 | 74.0 | 94.9 | — |
| B-07-14-14-12 | prefill | R9700-1 | 240.6 | 56.0 / 58.2 | 2797.8 / 2909.8 | 99.0 | 84.4 | — |
| B-07-14-14-12 | prefill | R9700-2 | 170.3 | 44.4 / 44.9 | 2080.0 / 2115.8 | 93.0 | 72.6 | — |
| C-01-14-14-12 | decode | 4070 | 87.2 | 31.0 / 49.9 | 1035.8 / 1664.2 | 66.0 | 20.1 | 21.3 |
| C-01-14-14-12 | decode | R9700-1 | 94.8 | 28.3 / 42.0 | 1375.0 / 2050.1 | 89.0 | 33.4 | 35.6 |
| C-01-14-14-12 | decode | R9700-2 | 94.5 | 26.9 / 31.8 | 1228.7 / 1452.8 | 81.0 | 37.4 | 42.4 |
| C-01-14-14-12 | prefill | 4070 | 245.6 | 65.0 / 97.4 | 2133.1 / 3304.9 | 74.0 | 94.5 | — |
| C-01-14-14-12 | prefill | R9700-1 | 242.9 | 56.5 / 58.7 | 2828.0 / 2940.5 | 97.0 | 84.4 | — |
| C-01-14-14-12 | prefill | R9700-2 | 170.0 | 44.4 / 44.8 | 2079.2 / 2110.1 | 93.0 | 72.3 | — |
| C-02-13-16-11 | decode | 4070 | 81.9 | 31.0 / 46.4 | 1032.9 / 1540.1 | 61.0 | 19.9 | 19.8 |
| C-02-13-16-11 | decode | R9700-1 | 101.4 | 29.8 / 47.1 | 1453.4 / 2337.5 | 89.0 | 36.4 | 39.2 |
| C-02-13-16-11 | decode | R9700-2 | 89.1 | 27.0 / 31.8 | 1235.0 / 1453.4 | 83.0 | 34.5 | 40.2 |
| C-02-13-16-11 | prefill | 4070 | 233.2 | 59.9 / 94.2 | 1954.9 / 3181.3 | 74.0 | 87.7 | — |
| C-02-13-16-11 | prefill | R9700-1 | 284.6 | 66.2 / 67.0 | 3372.0 / 3423.3 | 99.0 | 94.7 | — |
| C-02-13-16-11 | prefill | R9700-2 | 159.0 | 43.7 / 44.7 | 2035.8 / 2101.1 | 88.0 | 67.8 | — |
| C-03-12-15-13 | decode | 4070 | 75.2 | 31.4 / 57.9 | 1040.3 / 1742.2 | 65.0 | 17.5 | 16.5 |
| C-03-12-15-13 | decode | R9700-1 | 96.4 | 29.6 / 44.0 | 1441.9 / 2163.0 | 87.0 | 33.9 | 36.4 |
| C-03-12-15-13 | decode | R9700-2 | 98.9 | 29.9 / 43.9 | 1372.1 / 2046.2 | 84.0 | 40.4 | 46.4 |
| C-03-12-15-13 | prefill | 4070 | 220.5 | 56.3 / 95.2 | 1869.3 / 3230.1 | 74.0 | 83.9 | — |
| C-03-12-15-13 | prefill | R9700-1 | 282.6 | 66.3 / 67.2 | 3379.3 / 3434.6 | 98.0 | 93.7 | — |
| C-03-12-15-13 | prefill | R9700-2 | 219.9 | 60.3 / 61.7 | 2915.4 / 2997.9 | 99.0 | 86.2 | — |
| C-04-13-14-13 | decode | 4070 | 82.4 | 31.1 / 51.2 | 1034.0 / 1627.6 | 63.0 | 20.3 | 19.9 |
| C-04-13-14-13 | decode | R9700-1 | 90.7 | 29.2 / 40.8 | 1413.7 / 2001.6 | 82.0 | 30.4 | 32.3 |
| C-04-13-14-13 | decode | R9700-2 | 100.4 | 29.7 / 37.9 | 1357.2 / 1740.4 | 92.0 | 41.2 | 47.1 |
| C-04-13-14-13 | prefill | 4070 | 241.6 | 61.9 / 83.5 | 2007.9 / 2582.7 | 74.0 | 93.2 | — |
| C-04-13-14-13 | prefill | R9700-1 | 247.7 | 57.8 / 59.8 | 2896.0 / 2991.9 | 98.0 | 85.0 | — |
| C-04-13-14-13 | prefill | R9700-2 | 221.1 | 61.2 / 63.0 | 2969.4 / 3074.1 | 102.0 | 86.0 | — |
| D-01-13-14-13 | decode | 4070 | 85.9 | 31.3 / 53.9 | 1037.7 / 1681.7 | 66.0 | 22.8 | 25.3 |
| D-01-13-14-13 | decode | R9700-1 | 89.4 | 29.1 / 40.8 | 1410.0 / 1952.4 | 86.0 | 30.1 | 32.5 |
| D-01-13-14-13 | decode | R9700-2 | 95.3 | 29.0 / 34.9 | 1323.9 / 1597.3 | 87.0 | 36.6 | 41.0 |
| D-01-13-14-13 | prefill | 4070 | 243.2 | 63.1 / 98.8 | 2063.4 / 3361.4 | 74.0 | 95.0 | — |
| D-01-13-14-13 | prefill | R9700-1 | 246.4 | 57.3 / 59.3 | 2865.8 / 2960.0 | 97.0 | 84.7 | — |
| D-01-13-14-13 | prefill | R9700-2 | 220.4 | 60.5 / 62.7 | 2926.0 / 3058.3 | 102.0 | 85.9 | — |
| D-02-14-14-12 | decode | 4070 | 91.5 | 31.2 / 49.1 | 1038.3 / 1597.9 | 64.0 | 23.7 | 27.0 |
| D-02-14-14-12 | decode | R9700-1 | 93.8 | 28.5 / 42.0 | 1385.6 / 2050.4 | 84.0 | 32.7 | 35.8 |
| D-02-14-14-12 | decode | R9700-2 | 89.1 | 27.1 / 31.8 | 1236.8 / 1450.8 | 79.0 | 32.4 | 36.0 |
| D-02-14-14-12 | prefill | 4070 | 245.1 | 70.1 / 99.9 | 2327.4 / 3511.8 | 74.0 | 95.2 | — |
| D-02-14-14-12 | prefill | R9700-1 | 240.9 | 56.6 / 58.8 | 2827.2 / 2941.6 | 98.0 | 83.8 | — |
| D-02-14-14-12 | prefill | R9700-2 | 172.2 | 44.2 / 44.7 | 2069.9 / 2104.8 | 91.0 | 73.4 | — |
| F-01-13-14-13 | decode | 4070 | 132.4 | 31.6 / 47.6 | 1050.8 / 1554.9 | 68.0 | 39.7 | 46.9 |
| F-01-13-14-13 | decode | R9700-1 | 121.7 | 31.8 / 42.8 | 1544.6 / 2092.6 | 90.0 | 48.7 | 59.0 |
| F-01-13-14-13 | decode | R9700-2 | 108.8 | 29.4 / 38.0 | 1341.7 / 1741.8 | 91.0 | 44.9 | 53.6 |
| F-01-13-14-13 | prefill | 4070 | 241.1 | 60.3 / 79.4 | 1955.6 / 2556.3 | 74.0 | 94.2 | — |
| F-01-13-14-13 | prefill | R9700-1 | 248.2 | 59.1 / 60.4 | 2964.0 / 3025.6 | 98.0 | 84.5 | — |
| F-01-13-14-13 | prefill | R9700-2 | 221.3 | 62.0 / 64.4 | 3014.0 / 3161.6 | 103.0 | 86.3 | — |
| F-02-14-14-12 | decode | 4070 | 143.5 | 32.3 / 49.7 | 1072.9 / 1637.2 | 70.0 | 42.7 | 51.4 |
| F-02-14-14-12 | decode | R9700-1 | 138.4 | 34.2 / 43.0 | 1667.3 / 2105.0 | 93.0 | 54.2 | 65.5 |
| F-02-14-14-12 | decode | R9700-2 | 103.7 | 28.4 / 37.0 | 1299.3 / 1702.8 | 89.0 | 41.5 | 48.1 |
| F-02-14-14-12 | prefill | 4070 | 243.8 | 62.4 / 86.3 | 2026.5 / 2768.7 | 74.0 | 93.2 | — |
| F-02-14-14-12 | prefill | R9700-1 | 244.1 | 58.0 / 60.1 | 2905.6 / 3011.2 | 99.0 | 84.5 | — |
| F-02-14-14-12 | prefill | R9700-2 | 172.8 | 44.6 / 45.9 | 2096.6 / 2158.1 | 94.0 | 74.3 | — |
| F-03-14-14-12 | decode | 4070 | 144.0 | 32.4 / 50.5 | 1077.0 / 1584.4 | 70.0 | 43.2 | 51.3 |
| F-03-14-14-12 | decode | R9700-1 | 140.0 | 35.3 / 42.9 | 1718.0 / 2104.2 | 93.0 | 54.4 | 65.7 |
| F-03-14-14-12 | decode | R9700-2 | 104.4 | 27.7 / 35.1 | 1269.4 / 1620.4 | 90.0 | 41.4 | 47.8 |
| F-03-14-14-12 | prefill | 4070 | 244.2 | 66.5 / 96.2 | 2180.6 / 3273.8 | 74.0 | 95.2 | — |
| F-03-14-14-12 | prefill | R9700-1 | 241.4 | 57.8 / 59.8 | 2895.8 / 3001.8 | 98.0 | 83.9 | — |
| F-03-14-14-12 | prefill | R9700-2 | 169.6 | 44.9 / 45.9 | 2111.6 / 2165.5 | 94.0 | 72.6 | — |
| F-04-13-14-13 | decode | 4070 | 133.8 | 31.8 / 44.7 | 1054.1 / 1430.3 | 69.0 | 41.1 | 47.2 |
| F-04-13-14-13 | decode | R9700-1 | 125.1 | 31.6 / 42.7 | 1543.7 / 2099.1 | 94.0 | 49.2 | 59.2 |
| F-04-13-14-13 | decode | R9700-2 | 112.7 | 30.2 / 42.1 | 1385.5 / 1925.8 | 102.0 | 46.4 | 54.4 |
| F-04-13-14-13 | prefill | 4070 | 241.2 | 61.0 / 75.0 | 1978.6 / 2417.3 | 74.0 | 93.7 | — |
| F-04-13-14-13 | prefill | R9700-1 | 249.8 | 59.9 / 60.8 | 3009.4 / 3058.4 | 98.0 | 84.9 | — |
| F-04-13-14-13 | prefill | R9700-2 | 221.8 | 62.6 / 64.8 | 3057.6 / 3182.3 | 105.0 | 86.7 | — |
| F-05-13-14-13 | decode | 4070 | 82.4 | 30.5 / 49.6 | 1017.1 / 1634.3 | 65.0 | 20.2 | 20.3 |
| F-05-13-14-13 | decode | R9700-1 | 91.8 | 26.7 / 42.7 | 1301.5 / 2064.3 | 92.0 | 30.2 | 32.2 |
| F-05-13-14-13 | decode | R9700-2 | 102.0 | 28.2 / 36.9 | 1294.2 / 1707.0 | 91.0 | 41.2 | 46.7 |
| F-05-13-14-13 | prefill | 4070 | 242.5 | 62.2 / 97.1 | 2028.7 / 3296.7 | 73.0 | 93.4 | — |
| F-05-13-14-13 | prefill | R9700-1 | 251.0 | 59.2 / 60.5 | 2974.6 / 3040.7 | 98.0 | 85.4 | — |
| F-05-13-14-13 | prefill | R9700-2 | 221.1 | 62.4 / 63.9 | 3038.7 / 3137.3 | 102.0 | 86.8 | — |
| F-06-14-14-12 | decode | 4070 | 85.8 | 30.5 / 49.5 | 1017.8 / 1672.0 | 63.0 | 20.7 | 21.4 |
| F-06-14-14-12 | decode | R9700-1 | 95.6 | 26.5 / 42.7 | 1290.8 / 2097.2 | 92.0 | 33.0 | 35.5 |
| F-06-14-14-12 | decode | R9700-2 | 94.2 | 26.2 / 31.8 | 1196.9 / 1451.9 | 90.0 | 37.1 | 42.4 |
| F-06-14-14-12 | prefill | 4070 | 244.8 | 67.5 / 99.1 | 2223.1 / 3394.8 | 74.0 | 94.4 | — |
| F-06-14-14-12 | prefill | R9700-1 | 241.2 | 57.7 / 59.0 | 2889.1 / 2958.7 | 98.0 | 83.6 | — |
| F-06-14-14-12 | prefill | R9700-2 | 172.0 | 44.7 / 45.9 | 2095.8 / 2149.7 | 95.0 | 73.7 | — |
| F-07-14-14-12 | decode | 4070 | 86.5 | 30.4 / 47.3 | 1015.7 / 1559.5 | 64.0 | 22.2 | 21.6 |
| F-07-14-14-12 | decode | R9700-1 | 96.1 | 26.8 / 42.0 | 1305.9 / 2051.8 | 92.0 | 33.0 | 35.5 |
| F-07-14-14-12 | decode | R9700-2 | 95.5 | 26.2 / 31.0 | 1199.4 / 1417.2 | 90.0 | 37.3 | 42.2 |
| F-07-14-14-12 | prefill | 4070 | 244.5 | 63.5 / 96.8 | 2073.4 / 3275.7 | 74.0 | 95.0 | — |
| F-07-14-14-12 | prefill | R9700-1 | 243.2 | 57.7 / 59.2 | 2892.9 / 2967.6 | 99.0 | 84.4 | — |
| F-07-14-14-12 | prefill | R9700-2 | 169.7 | 45.1 / 46.1 | 2123.1 / 2166.2 | 95.0 | 72.8 | — |
| F-08-13-14-13 | decode | 4070 | 82.4 | 30.5 / 50.8 | 1016.2 / 1677.6 | 65.0 | 19.1 | 20.1 |
| F-08-13-14-13 | decode | R9700-1 | 91.9 | 26.6 / 42.7 | 1292.2 / 2053.8 | 93.0 | 30.0 | 32.2 |
| F-08-13-14-13 | decode | R9700-2 | 103.5 | 28.2 / 42.0 | 1291.9 / 1909.2 | 93.0 | 41.7 | 46.9 |
| F-08-13-14-13 | prefill | 4070 | 241.4 | 60.9 / 76.5 | 1977.3 / 2460.2 | 74.0 | 93.5 | — |
| F-08-13-14-13 | prefill | R9700-1 | 248.3 | 59.0 / 60.3 | 2966.5 / 3026.5 | 99.0 | 85.0 | — |
| F-08-13-14-13 | prefill | R9700-2 | 221.2 | 62.6 / 65.2 | 3054.3 / 3211.7 | 102.0 | 86.5 | — |
| B-idle | idle | 4070 | 7.5 | 0.5 / 30.1 | 16.7 / 1001.5 | 45.0 | 0.0 | — |
| B-idle | idle | R9700-1 | 12.4 | 24.7 / 24.7 | 1199.9 / 1211.8 | 69.0 | 1.1 | — |
| B-idle | idle | R9700-2 | 13.5 | 24.7 / 24.7 | 1118.1 / 1127.1 | 61.0 | 0.9 | — |
| G-idle | idle | 4070 | 7.2 | 2.1 / 32.0 | 64.4 / 1020.8 | 45.0 | 0.0 | — |
| G-idle | idle | R9700-1 | 12.6 | 28.4 / 55.3 | 1392.6 / 2806.9 | 66.0 | 1.1 | — |
| G-idle | idle | R9700-2 | 13.6 | 29.6 / 60.3 | 1370.4 / 2948.8 | 56.0 | 0.9 | — |

## Decisions and omissions

- Ranking uses mean run metrics within each layout; an R9700 hotspot ≥105 °C in any part of a run excludes it. The 3 pp and 2 pp tie bands are applied in order. The energy tiebreaker is the unweighted mean of the per-load GPU J/tok. Temperature shutdowns are not retried.
- After Part C, the local report generator initially failed the whitespace check. The report was repaired and the campaign resumed with Part D; no completed run was repeated or discarded.
- The 4070 stabilized at 46 °C with its fan stopped after the short Part E coding test. The 45 °C cold-start rule was not relaxed. An unstarted parity test is not a mismatch: the independent checks and proof were allowed to try their own cold-start windows, but the layout cannot become the recommendation without complete parity.

## Safety and execution

- `after_run.py`: 51/51 logged checks normal; 43 successful jobs verified `NCX_W2_COLSKIP=0` and no `hip-colw2` line. Whole-job peak R9700-1 / R9700-2 hotspots and 4070 core: 101.0 / 108.0 / 75.0 °C. Lowest observed available RAM: 22.2 GiB.

| Attempt | Result | Process exit | After-run check |
| --- | --- | --- | --- |
| E-13-14-13-session-on | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-13-14-13-session-on-retry | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-13-14-13-session-off | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-13-14-13-session-off-retry | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-12-15-13-on | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-12-15-13-on-retry | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-12-15-13-off | cooldown did not reach 45 C within 8 minutes | None | normal |
| E-12-15-13-off-retry | cooldown did not reach 45 C within 8 minutes | None | normal |

- Kernel: no new amdgpu or NVRM message found in the checked intervals. Permitted workqueue notices: 2 (00:42:42: 131 times, 02:53:30: 2051 times).
- All GPU starts used `HSA_ENABLE_SDMA=0`. Cooperative shutdown only; no SIGKILL was sent to a GPU process. The local server interlock blocked force-kill paths without changing the engine or `nano`.
- No changes to clocks, power limits, fan curves, meter settings or existing builds. Raw logs, traces and private inputs/outputs stay under `out/handoff-m0032/`.

