## The verdicts

| | 128K, both runs | 256K, both runs | difference of the means | |
|---|---:|---:|---:|---|
| thinking, tok/s | 90.8 / 95.0 | 92.3 / 91.0 | +1.4% | undecided |
| tool calls, tok/s | 129.4 / 128.4 | 123.4 / 123.6 | +4.4% | 128K better |
| Prompts, average of all, tok/s | 1,572 / 1,564 | 1,516 / 1,511 | +3.6% | 128K better |
| reading, s | 36.5 / 36.6 | 37.8 / 37.9 | -3.5% | 128K better |

**Important limitation:** the 128K runs each had 17 requested answer limits shortened to fit the context; the 256K runs had none. The recorded prompts match, but the answer limits, and potentially the work, differ. These verdicts follow the predeclared rule, not a fully like-for-like comparison of answer limits. A shortened limit does not by itself establish that an answer hit that limit.

This is one recorded session, 54 requests from its start, replayed in the order 128k-1, 256k-1, 256k-2, 128k-2. The 16 GB card is simulated on a 32 GB card. The 1+1 configuration has 14 front layers and MTP; the prompt plan is off. No engine was built or code changed. SDMA was disabled.

Within-setting differences, as a percentage of the pair's mean, are 4.5% / 1.4% for thinking, 0.8% / 0.2% for tool calls, 0.5% / 0.3% for prompts, and 0.3% / 0.3% for reading time (128K / 256K, respectively). Answering has fewer than 1,000 tokens in every run and is not compared.

## Runs

| | 128k-1 | 128k-2 | 256k-1 | 256k-2 |
|---|---:|---:|---:|---:|
| Context reported | 131,072 | 131,072 | 262,144 | 262,144 |
| K/V streaming | no | no | no | no |
| Expert slots, front / R9700 | 7,168 / 5,796 | 7,168 / 5,796 | 7,168 / 5,020 | 7,168 / 5,020 |
| Expert hits in decode, % | 93.1 | 92.7 | 90.7 | 91.0 |
| Thinking tokens | 23,369 | 17,295 | 16,896 | 19,804 |
| Tool-call tokens | 24,138 | 23,838 | 26,350 | 23,837 |
| Answering tokens | 0 | 23 | 27 | 0 |
| New prompt tokens | 57,307 | 57,307 | 57,307 | 57,307 |
| Drafts accepted, % | 70.4 | 72.9 | 72.7 | 71.5 |
| Answer limits shortened to context | 17 | 17 | 0 | 0 |
| Prompt mismatches | 0 | 0 | 0 | 0 |
| Failed requests | 0 | 0 | 0 | 0 |
| Driver pauses | 0 | 0 | 0 | 0 |
| Non-finite, window or link errors | 0 | 0 | 0 | 0 |
| After-run check | normal | normal | normal | normal |

The R9700 held 776 more experts at 128K, close to the calculated 800. The task 3 check passed after 256k-1. Session time and speedup against a 4070-only reference are unavailable: no matching reference was run in this series.

## Power

| | 128k-1 | 128k-2 | 256k-1 | 256k-2 |
|---|---:|---:|---:|---:|
| R9700, W | 226 | 228 | 225 | 226 |
| 4070, W | 86 | 87 | 85 | 85 |
| CPU, W | 100 | 100 | 102 | 102 |
| Cards in use and CPU, W | 412.7 | 415.0 | 412.3 | 413.1 |
| J/tok* | 4.02 | 3.93 | 4.00 | 4.10 |

Power was similar at both settings; it does not resolve the undecided thinking-speed comparison. Replay energy can be too high because the replay writes fewer tokens than the recording while reading as much.

\* The CPU's base draw of 15.1 W (measured idle, no model loaded) is subtracted, because the tokens do not cause it. Cards not in use are not counted. The 16 GB are simulated. RAM, mainboard and power-supply losses are not included.
