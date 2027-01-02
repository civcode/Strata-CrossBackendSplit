# Report 0203

**Three non-finite events occurred in `switch`: 362 requests, 349 logged restores (233 live and 116 checkpoint).** There were none in `chat` (5 requests, no logged restores) or `replay` (54 requests, no logged restores). Of 240 checked switch answers, 11 failed the code check; none contained the other agent's code for the same entry under the script's check.

**Speed, one replay per model:** Q2_0 thinking 112.7 tok/s, tool calls 166.7, prompts, average of all, 2,279.2 (25.1 s reading). Against IQ3_XXS: +9%, +2.7% (undecided), +4%; against UD-IQ4_XS: +18%, +14%, -8%. The models produce different answers and token counts; these are single replays, not repeated benchmarks.

## The three events

All three were prompt-window events in the `switch` run. Each followed a restore, and the engine discarded the affected state and reread that same prompt from token 0; each request then completed, with no HTTP request failure. The turn numbers below are zero-based, as recorded by the runner. The three excerpts each contain the 40 preceding engine log lines, the event's finite checks and the completed reread: `out/handoff-0203/event-1.txt`, `out/handoff-0203/event-2.txt`, `out/handoff-0203/event-3.txt`.

1. **North, turn 119 (`back`):** position 181,724; last restore live at 168,985. At the event checkpoint, local stage 1 GDN state had 2,430,976 / 9,805,824 non-finite values and QSA tails 384 / 1,536; the drafter's final rows had 46,561,280 / 46,561,280 non-finite. The 181,731-token prompt was reread and produced an answer that passed the code check.
2. **North, turn 145 (`agent`):** position 104,041; last restore checkpoint at 98,304. Local stage 0 GDN had 4,892,672 / 10,622,976 non-finite and QSA tails 768 / 1,920; local stage 1 GDN 9,805,824 / 9,805,824 and QSA tails 1,536 / 1,536. Drafter final rows were 11,560,960 / 11,560,960 non-finite. The 104,046-token prompt was reread and produced 400 tokens; that agent answer was not checked for correctness.
3. **North, turn 150 (`on`):** position 105,629; last restore live at 105,526. Local stage 1 GDN had 4,882,432 / 9,805,824 non-finite and QSA tails 768 / 1,536; drafter final rows were 1,054,720 / 1,054,720 non-finite. The 105,636-token prompt was reread and produced an answer that passed the code check.

In all three checks, the inspected front-stage row buffers were finite; this observation does not identify the cause. The switch run logged 361 parks and completed 180 turns per agent plus their initial requests. `mixed_up` checks the other agent's code for the same numbered entry, not every code in the other register. The script checks whether the expected code appears in the first 60 characters; it does not independently validate all requested codes. A wrong answer or event did not stop, repeat or change the experiment.

## Output that is not finite

| Run | Events (#879) | Requests | Restores in the log | Longest prompt | Wrong answers | Failed requests |
|---|---:|---:|---|---:|---|---:|
| chat | **0** | 5 | none | 226,800 | 0 of 8 checks | - |
| switch | **3** | 362 | live 233, checkpoint 116 | 181,731 | 11 of 240 | 0 |
| replay | **0** | 54 | none | - | - | - |

- switch: in a prompt window at position 181,724; the last restore before it: live, 168,985

- switch: in a prompt window at position 104,041; the last restore before it: checkpoint, 98,304

- switch: in a prompt window at position 105,629; the last restore before it: live, 105,526

switch: what was not finite, by the engine's own check:

- checkpoint at 181724, local stage 1, GDN state: 2430976 of 9805824 values not finite, the first in its GDN layer 9 of 12
- checkpoint at 181724, local stage 1, QSA tails: 384 of 1536 values not finite, the first in its QSA layer 3 of 4
- final rows for the drafter, tokens 177177 +4547: 46561280 of 46561280 values not finite, the first in row 0 of 4547
- checkpoint at 104041, local stage 0, GDN state: 4892672 of 10622976 values not finite, the first in its GDN layer 7 of 13
- checkpoint at 104041, local stage 0, QSA tails: 768 of 1920 values not finite, the first in its QSA layer 3 of 5
- checkpoint at 104041, local stage 1, GDN state: 9805824 of 9805824 values not finite, the first in its GDN layer 0 of 12
- checkpoint at 104041, local stage 1, QSA tails: 1536 of 1536 values not finite, the first in its QSA layer 0 of 4
- final rows for the drafter, tokens 102912 +1129: 11560960 of 11560960 values not finite, the first in row 0 of 1129
- checkpoint at 105629, local stage 1, GDN state: 4882432 of 9805824 values not finite, the first in its GDN layer 6 of 12
- checkpoint at 105629, local stage 1, QSA tails: 768 of 1536 values not finite, the first in its QSA layer 2 of 4
- final rows for the drafter, tokens 105526 +103: 1054720 of 1054720 values not finite, the first in row 0 of 103

## The turns of `switch`

| Kind | Turns | The other agent already waited, or came meanwhile | Right answers | With the other agent's code | New tokens, median | Written, median | Seconds with waiting, median | Nothing reused |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| on | 120 | 120 | 115 of 120 | 0 | 653 | 12 | 1.8 | 2 |
| agent | 120 | 120 | not checked | - | 10,855 | 400 | 9.59 | 8 |
| back | 120 | 120 | 114 of 120 | 0 | 650 | 12 | 4.93 | 4 |

- wrong: north, turn 2, back, prompt 93,497: '97502\n63001\n30076'

- wrong: north, turn 14, back, prompt 96,010: '92671\n85620\n63852'

- wrong: north, turn 72, on, prompt 140,327: '87907\n79944\n91275'

- wrong: north, turn 74, back, prompt 140,593: '62865\n15116\n49980'

- wrong: north, turn 90, on, prompt 148,511: '38282\n57203\n12005'

- wrong: north, turn 111, on, prompt 167,168: '14043\n95979\n85064'

- wrong: south, turn 113, back, prompt 81,329: '90325\n78215'

- wrong: north, turn 120, on, prompt 91,946: '73321\n65843\n24756'

- wrong: north, turn 125, back, prompt 93,192: '90264\n74176\n41223'

- wrong: north, turn 168, on, prompt 125,759: '94007'

- wrong: north, turn 176, back, prompt 126,630: '97016'

## The chat

Ready after 29 s, lowest free RAM 45.4 GiB, after-run check: normal.

| Check | | |
|---|---|---|
| short chat, with thinking | ok | '391', 0.7 s |
| long prompt, a question about it | ok | '731946', 25134 prompt tokens, 4.9 s |
| second question, the list is not read again | ok | '80', 30 tokens read, 0.2 s |
| picture | ok | 'Red', 0.6 s |
| a prompt of more than 200,000 tokens, a question about it | ok | '582013', 226,800 prompt tokens, 30.4 s |
| the drafter is on the 4070 | ok |  |
| 4 GiB of RAM or more stayed free | ok | 45.4 GiB |
| Ctrl+C: both engines ended by themselves | ok | after 1.53 s |

| after the prompt of more than 200,000 tokens | | |
|---|---|---|
| experts: a filled slot for each | yes | 4070 and first R9700 7,168 / 9,216, second R9700 8,192 of 8,192; wanted 7,168 / 9,216 / 8,192 |
| experts: the engine says 100% in VRAM | yes | 6 of 6 verifiers |
| KV: whole in VRAM | yes | nothing streamed |
| room: no LOW line | yes | 1517 / 12884 / 15668 MiB free after loading |
| prompts: no expert lent | yes | R9700 1: own buffers 2.69 of 15.43 GiB free; R9700 2: own buffers 2.69 of 18.14 GiB free; chunk 8192 |
| VRAM: the counters rose by more than the experts | yes | rose 14.1 / 19.4 / 16.6 GiB, experts 9.2 / 11.9 / 10.5 GiB; R9700 memory in RAM +0.0 / 0.0 GiB |
| running: before every step all experts in VRAM | yes | 0 times one was missing |
| running: no expert computed by the CPU | yes | the CPU never looked for one |
| no non-finite, window or link errors | yes | 0 |

## Speed, one replay each

| | Q2_0 | IQ3_XXS (report 0198) | UD-IQ4_XS (report 0202) |
|---|---:|---:|---:|
| thinking, tok/s | 112.7 | 103.4 (Q2_0 +9%) | 95.7 (Q2_0 +18%) |
| tool calls, tok/s | 166.7 | 162.3 (Q2_0 +3%) | 146.4 (Q2_0 +14%) |
| Prompts, average of all, tok/s | 2,279.2 | 2,182.7 (Q2_0 +4%) | 2,485.1 (Q2_0 -8%) |

## The runs

| | Q2_0 | IQ3_XXS (report 0198) | UD-IQ4_XS (report 0202) |
|---|---:|---:|---:|
| thinking, tok/s | 112.7 | 103.4 | 95.7 |
| tool calls, tok/s | 166.7 | 162.3 | 146.4 |
| Prompts, average of all, tok/s | 2,279.2 | 2,182.7 | 2,485.1 |
| reading, s | 25.1 | 26.3 | 23.1 |
| new tokens | 57,307 | 57,307 | 57,307 |
| thinking, tokens | 37,573 | 12,847 | 14,505 |
| tool calls, tokens | 24,408 | 33,091 | 21,910 |
| answering, tokens | 0 | 0 | 25 |
| drafts accepted, % | 77.6 | 81.6 | 81.1 |
| expert hits in decode, % | - | - | - |
| context the engine reports | 262,144 | 262,144 | 262,144 |
| expert slots in the log | 7,168 / 9,216 | 7,168 / 9,216 | 4,608 / 9,728 |
| K/V streaming | no | no | no |
| answers shortened to the context | 0 | 0 | 0 |
| prompt mismatches | 0 | 0 | 0 |
| driver pauses | 0 / 0.0 s | 15 / 3.7 s | 3 / 5.7 s |
| non-finite, window or link errors | 0 | 0 | 0 |
| amd:card1:0000:03:00.0: W (busy %), VRAM peak MiB | 197 (81%), 19,943 | 193 (80%), 23,177 | 198 (79%), 29,052 |
| amd:card3:0000:07:00.0: W (busy %), VRAM peak MiB | 133 (52%), 17,110 | 134 (54%), 22,390 | 160 (61%), 30,852 |
| nvidia:0:00000000:04:00.0: W (busy %), VRAM peak MiB | 149 (51%), 14,585 | 153 (51%), 15,625 | 130 (40%), 15,265 |
| CPU: W (busy %) | 46 (6%) | 45 (6%) | 45 (5%) |
| W, cards in use and CPU | - | - | - |
| J/tok* | - | - | - |

The models differ, so the answers and the number of tokens do too: compare tok/s, not total times. Within about 3%: undecided.


## Resources and execution

- VRAM free after loading in chat, 4070 / first R9700 / second R9700: 1,517 / 12,884 / 15,668 MiB. All 24,576 expert slots were filled, all six verifiers reported full VRAM residency, and no KV streaming or expert lending was reported in chat.
- Available RAM: first series-wide probe sample 56.6 GiB; lowest sampled 37.4 GiB. Maximum sampled swap in use was 997 MiB. Chat's independent lowest available RAM was 45.4 GiB. These are sampled figures.
- Driver pauses: none in chat, seven in switch totalling 8.390 s, none in replay. No window or link error was found; replay had zero prompt mismatches and zero failed requests. All three after-run checks were normal. All GPU runs had `HSA_ENABLE_SDMA=0`; the series used a transient service, THP disabled and a memory-pressure watchdog. No idle CPU baseline was recorded, so J/tok is not reported.
- The two model files passed their fixed SHA-256 checks. No model or pack was downloaded. The older November configuration and the cause of those historical events were not tested.

Before running, the scripts were adjusted to follow the explicit instruction not to stop for a wrong answer or non-finite event: chat continues to the long prompt after a failed answer check, and switch does not stop after three request failures. Neither adjustment changes the model, workload, or engine. No such request failures occurred.
