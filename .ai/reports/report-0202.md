# Report 0202

**Yes, by the recorded checks:** with `f9-s28-2k` (9 / 19 / 20 layers and 2,048-token prompt chunks), all experts and the full 256K int8 K/V cache remained in VRAM at the measured points through the chat, picture, 226,800-token prompt and replay. Both AMD cards kept their own prompt buffers, the engine recorded no missing expert before a step, and the CPU recorded no expert lookup; this is evidence from the engine logs and driver counters, not a direct observation of every byte.

**Speed, one replay each:** UD-IQ4_XS thinking 95.7 tok/s, tool calls 146.4, prompts, average of all, 2,485.1 (23.1 s reading). Against IQ3_XXS: -7%, -10%, +14%; against UD-Q4_K_XL with seven front layers: +20%, +18%, +77%. The models produce different answers; the figures are one replay per model, not repeated benchmarks.

## The starts

| Placement | Layers 4070 / R9700 1 / R9700 2 | Result | Rules not kept |
|---|---|---|---|
| f9-s28 | 9 / 19 / 20 | lent | prompts: no expert lent: R9700 1: own buffers 2.70 of 5.04 GiB free; chunk 8192 |
| f9-s29 | 9 / 20 / 19 | lent | prompts: no expert lent: R9700 2: own buffers 2.70 of 4.69 GiB free; chunk 8192 |
| f9-s28-4k | 9 / 19 / 20 | next | room: no LOW line: 213 / 3250 / 1400 MiB free after loading |
| f9-s29-4k | 9 / 20 / 19 | next | room: no LOW line: 213 / 1738 / 2904 MiB free after loading |
| f9-s28-2k | 9 / 19 / 20 | good | none |

## Are all experts and the KV cache in VRAM? Placement f9-s28-2k

| | start | after the chat and the picture | after the prompt of more than 200,000 tokens | after the replay |
|---|---|---|---|---|
| experts: a filled slot for each | yes: 4070 and first R9700 4,608 / 9,728, second R9700 10,240 of 10,240; wanted 4,608 / 9,728 / 10,240 | yes: 4070 and first R9700 4,608 / 9,728, second R9700 10,240 of 10,240; wanted 4,608 / 9,728 / 10,240 | yes: 4070 and first R9700 4,608 / 9,728, second R9700 10,240 of 10,240; wanted 4,608 / 9,728 / 10,240 | yes: 4070 and first R9700 4,608 / 9,728, second R9700 10,240 of 10,240; wanted 4,608 / 9,728 / 10,240 |
| experts: the engine says 100% in VRAM | yes: 6 of 6 verifiers | yes: 6 of 6 verifiers | yes: 6 of 6 verifiers | yes: 6 of 6 verifiers |
| KV: whole in VRAM | yes: nothing streamed | yes: nothing streamed | yes: nothing streamed | yes: nothing streamed |
| room: no LOW line | yes: 823 / 3778 / 1928 MiB free after loading | yes: 823 / 3778 / 1928 MiB free after loading | yes: 823 / 3778 / 1928 MiB free after loading | yes: 825 / 3778 / 1928 MiB free after loading |
| prompts: no expert lent | yes: R9700 1: own buffers 1.08 of 5.04 GiB free; R9700 2: own buffers 1.08 of 3.22 GiB free | yes: R9700 1: own buffers 1.08 of 5.04 GiB free; R9700 2: own buffers 1.08 of 3.22 GiB free | yes: R9700 1: own buffers 1.08 of 5.04 GiB free; R9700 2: own buffers 1.08 of 3.22 GiB free | yes: R9700 1: own buffers 1.08 of 5.04 GiB free; R9700 2: own buffers 1.08 of 3.22 GiB free |
| VRAM: the counters rose by more than the experts | yes: rose 14.8 / 28.3 / 30.0 GiB, experts 10.2 / 21.7 / 24.3 GiB; R9700 memory in RAM +0.0 / 0.0 GiB | - | - | - |
| running: before every step all experts in VRAM | yes: 0 times one was missing | yes: 0 times one was missing | yes: 0 times one was missing | yes: 0 times one was missing |
| running: no expert computed by the CPU | yes: the CPU never looked for one | yes: the CPU never looked for one | yes: the CPU never looked for one | yes: the CPU never looked for one |
| no non-finite, window or link errors | yes: 0 | yes: 0 | yes: 0 | yes: 0 |

## The chat

Ready after 48 s, lowest free RAM 45.7 GiB, after-run check: normal.

| Check | | |
|---|---|---|
| short chat, with thinking | ok | '391', 0.9 s |
| long prompt, a question about it | ok | '731946', 25134 prompt tokens, 4.9 s |
| second question, the list is not read again | ok | '80', 30 tokens read, 0.2 s |
| picture | ok | 'Red', 0.7 s |
| a prompt of more than 200,000 tokens, a question about it | ok | '582013', 226,800 prompt tokens, 36.8 s |
| the drafter is on the 4070 | ok |  |
| 4 GiB of RAM or more stayed free | ok | 45.7 GiB |
| Ctrl+C: both engines ended by themselves | ok | after 1.57 s |

## Speed, one replay each

| | UD-IQ4_XS | IQ3_XXS (report 0198) | UD-Q4_K_XL, 7 layers (report 0200) |
|---|---:|---:|---:|
| thinking, tok/s | 95.7 | 103.4 (UD-IQ4_XS -7%) | 80.0 (UD-IQ4_XS +20%) |
| tool calls, tok/s | 146.4 | 162.3 (UD-IQ4_XS -10%) | 123.9 (UD-IQ4_XS +18%) |
| Prompts, average of all, tok/s | 2,485.1 | 2,182.7 (UD-IQ4_XS +14%) | 1,405.7 (UD-IQ4_XS +77%) |

## The runs

| | UD-IQ4_XS | IQ3_XXS (report 0198) | UD-Q4_K_XL, 7 layers (report 0200) |
|---|---:|---:|---:|
| thinking, tok/s | 95.7 | 103.4 | 80.0 |
| tool calls, tok/s | 146.4 | 162.3 | 123.9 |
| Prompts, average of all, tok/s | 2,485.1 | 2,182.7 | 1,405.7 |
| reading, s | 23.1 | 26.3 | 40.8 |
| new tokens | 57,307 | 57,307 | 57,307 |
| thinking, tokens | 14,505 | 12,847 | 11,523 |
| tool calls, tokens | 21,910 | 33,091 | 25,070 |
| answering, tokens | 25 | 0 | 0 |
| drafts accepted, % | 81.1 | 81.6 | 81.2 |
| expert hits in decode, % | - | - | 99.3 |
| context the engine reports | 262,144 | 262,144 | 262,144 |
| expert slots in the log | 4,608 / 9,728 | 7,168 / 9,216 | 3,584 / 8,854 |
| K/V streaming | no | no | no |
| answers shortened to the context | 0 | 0 | 0 |
| prompt mismatches | 0 | 0 | 0 |
| driver pauses | 3 / 5.7 s | 15 / 3.7 s | 0 / 0.0 s |
| non-finite, window or link errors | 0 | 0 | 0 |
| amd:card1:0000:03:00.0: W (busy %), VRAM peak MiB | 198 (79%), 29,052 | 193 (80%), 23,177 | 174 (76%), 31,989 |
| amd:card3:0000:07:00.0: W (busy %), VRAM peak MiB | 160 (61%), 30,852 | 134 (54%), 22,390 | 151 (65%), 31,907 |
| nvidia:0:00000000:04:00.0: W (busy %), VRAM peak MiB | 130 (40%), 15,265 | 153 (51%), 15,625 | 97 (30%), 15,769 |
| CPU: W (busy %) | 45 (5%) | 45 (6%) | 90 (42%) |
| W, cards in use and CPU | - | - | - |
| J/tok* | - | - | - |

The models differ, so the answers and the number of tokens do too: compare tok/s, not total times. Within about 3%: undecided.


## Memory, checks and limitations

- **VRAM free after loading**, reported by the engines, 4070 / first R9700 / second R9700: 823 / 3,778 / 1,928 MiB in fit and 825 / 3,778 / 1,928 MiB in replay. In the replay's sampled peaks, free VRAM was approximately 1,111 / 3,572 / 1,772 MiB, from total driver capacity minus peak used; fit peak was not continuously sampled. Driver counters include allocations outside the engine and need not equal the engine's free-memory figures.
- **Prompt buffers:** first R9700 1.08 GiB from 5.04 GiB free before buffer allocation; second 1.08 GiB from 3.22 GiB. Both reported no loan. The explicit prompt chunk was 2,048 tokens. The 4,096-token candidates held their own buffers but had a LOW free-VRAM line on the front card; the 8,192-token candidates needed an AMD card to lend expert slots.
- **Long prompt:** 226,800 tokens, 36.8 s, correct answer. The chat, follow-up and picture checks passed. The replay completed 54 requests with zero failed requests and zero prompt mismatches.
- **RAM and swap:** replay system probe's first sample had 56.6 GiB available; the lowest sampled available was 46.5 GiB. Swap in use was 985 MiB at the first sample and at most 985 MiB across the sampled replay. The fit's own lowest available RAM was 45.7 GiB; its pre-run RAM and swap were not recorded. CPU replay average was 45 W and 5% busy. A per-run idle CPU baseline was not measured, so J/tok is not reported. Total session-time speedup against a same-session reference was not calculated; the model outputs differ.
- **Driver pauses:** five in the chosen fit (398 ms between requests, then 313, 1,017, 129 and 1,496 ms during requests); three in replay totalling 5.7 s. No non-finite output, window or link error, or warning was logged in those runs. All final placement starts and replay had normal after-run checks. Every GPU run used `HSA_ENABLE_SDMA=0`; the series used a transient service, THP disabled and a memory-pressure watchdog.
- **Validation limits:** the verifier's missing-expert message and CPU counter cover what those mechanisms report. The K/V conclusion is based on the 256K configuration and absence of the engine's streaming message, not independent byte-level inspection. Replay VRAM peaks and RAM minima are sampled, not instantaneous extrema.

## Runner corrections and discarded attempts

The first series could not start a server: the runner had not created the engine log's parent directory. All twelve starts exited before an engine started; their after-run checks were normal. The runner now creates that directory, and the discarded files are retained under `sessions-try-1`.

The next series exposed a second runner fault: `--prefill auto:4096` and `auto:2048` both select 8,192 in this engine, so they did not test the planned smaller chunks. That series was stopped after fit; its starts and log files were retained under `sessions-try-2` and `run-state-try-1`. The runner now uses explicit `--prefill 4096` and `--prefill 2048`; the fixed plan was rerun from its first candidate, with no change to the acceptance rules. All checks on the discarded fit were normal.

The four model shards passed the fixed SHA-256 checks; the check distinguished the two historical control logs as required. No model or pack was downloaded.
