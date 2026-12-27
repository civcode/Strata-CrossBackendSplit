## 1+2 (`c3df14-32`)

| | same core, both runs | apart, both runs | apart against same | |
|---|---:|---:|---:|---|
| thinking, tok/s | 105.0 / 104.8 | 105.2 / 101.9 | -1.2% | undecided |
| tool calls, tok/s | 158.5 / 152.9 | 153.6 / 153.4 | -1.4% | undecided |
| Prompts, average of all, tok/s | 2,263 / 2,225 | 2,221 / 2,225 | -0.9% | undecided |
| reading, s | 25.3 / 25.8 | 25.8 / 25.8 | +0.9% | undecided |

## 1+1 at 16 GB, simulated (`11-16`)

| | same core, both runs | apart, both runs | apart against same | |
|---|---:|---:|---:|---|
| thinking, tok/s | 88.6 / 88.9 | 87.7 / 90.4 | +0.4% | undecided |
| tool calls, tok/s | 125.7 / 125.2 | 123.9 / 124.5 | -1.0% | undecided |
| Prompts, average of all, tok/s | 1,517 / 1,519 | 1,511 / 1,508 | -0.6% | undecided |
| reading, s | 37.8 / 37.7 | 37.9 / 38.0 | +0.6% | undecided |

The verdicts use the predeclared rule: more than 3% between means and both runs of one placement above both of the other. One session, 54 requests from its start, two runs per placement per setup; the 16 GB card is simulated on a 32 GB card. The setups are not compared with each other. Answering has fewer than 1,000 tokens in every run and is not compared.

## Within-placement spread

Difference between the two runs as a percentage of their mean, calculated from the displayed figures:

| Setup and placement | Thinking | Tool calls | Prompts | Reading time |
|---|---:|---:|---:|---:|
| 1+2 same | 0.2% | 3.6% | 1.7% | 2.0% |
| 1+2 apart | 3.2% | 0.1% | 0.2% | 0.0% |
| 1+1 same | 0.3% | 0.4% | 0.1% | 0.3% |
| 1+1 apart | 3.0% | 0.5% | 0.2% | 0.3% |

## Placement, step time and power

The order in each table is same-1, same-2, apart-1, apart-2. The actual run order was same-1, apart-1, apart-2, same-2 for 1+2, then the same order for 1+1. All eight engine-log placement checks were as planned. CPUs 0 and 15 do not share an L3 cache: their L3 IDs are 0 and 1, respectively.

### 1+2

| | same-1 | same-2 | apart-1 | apart-2 |
|---|---:|---:|---:|---:|
| Writing, ms per step | 13.37 | 13.41 | 13.42 | 13.54 |
| CPU 0 / 16 load | 97% / 37% | 96% / 37% | 97% / 1% | 96% / 2% |
| CPU 15 / 31 load | 0% / 0% | 0% / 0% | 37% / 0% | 37% / 0% |
| CPUs 1–14 / 17–30, mean load | 2% / 1% | 2% / 1% | 2% / 1% | 2% / 1% |
| R9700 03:00.0, W | 189 | 194 | 191 | 191 |
| R9700 07:00.0, W | 129 | 133 | 131 | 131 |
| 4070 04:00.0, W | 151 | 149 | 150 | 147 |
| CPU, W | 45 | 44 | 52 | 51 |
| Cards in use and CPU, W | 514 | 520 | 524 | 520 |
| J/tok* | 4.06 | 4.14 | 4.19 | 4.23 |
| Driver pauses, count / seconds | 1 / 0.1 | 0 / 0.0 | 2 / 0.7 | 2 / 0.8 |

### 1+1, 16 GB simulated

| | same-1 | same-2 | apart-1 | apart-2 |
|---|---:|---:|---:|---:|
| Writing, ms per step | 24.8 | 24.6 | 24.2 | 24.1 |
| CPU 0 / 16 load | 88% / 29% | 87% / 29% | 87% / 2% | 87% / 3% |
| CPU 15 / 31 load | 94% / 2% | 93% / 2% | 29% / 10% | 30% / 10% |
| CPUs 1–14 / 17–30, mean load | 94% / 2% | 93% / 2% | 93% / 2% | 94% / 1% |
| R9700 03:00.0, W | 227 | 224 | 225 | 226 |
| 4070 04:00.0, W | 86 | 85 | 85 | 85 |
| CPU, W | 103 | 103 | 102 | 102 |
| Cards in use and CPU, W | 416.1 | 411.9 | 411.5 | 412.0 |
| J/tok* | 3.90 | 4.02 | 4.13 | 4.05 |
| Driver pauses, count / seconds | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 |

All speed verdicts are undecided. The load shift confirms the planned placement: CPU 16 becomes nearly idle and CPU 15 takes the front main thread. The 1+1 workers remain busy. Step times are slightly lower apart on 1+1 and slightly higher apart on 1+2; card power is similar. These observations do not replace the speed verdicts.

\* The CPU's base draw of 15.2 W (measured idle, no model loaded) is subtracted, because the tokens do not cause it. Cards not in use are not counted. The 16 GB are simulated. RAM, mainboard and power-supply losses are not included. Replay J/tok can be too high because the replay writes fewer tokens than the recording while reading as much.

## Checks

Every replay completed 54 requests with zero failed requests, zero prompt mismatches and zero non-finite, window or link errors. All eight after-run checks were normal. All used MTP and SDMA disabled; the engine priority was not changed. No build, code change or system-setting change was made. Session time and speedup against a 4070-only reference are unavailable: no matching reference was run in this series.
