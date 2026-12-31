# Even power and even fans: a campaign

30 December 2026, Claude Opus 5.6 (Chat AI). **Decided on 2026-12-31: one night run, handoff m0032, without power limits (no sudo).** The handoff holds the plan that counts; this page says why. **Result (report m0032): the layers stay at 14,14,12.** 13,14,13 won by the rule below, but was 4 dB(A) louder in prefill. The rule was wrong: percent of a fan says little about noise across different coolers. Next time the sound level decides.

## Goal
The loudest fan as low as possible, the three fans close together in percent, at most 3% less speed than today. Power is the lever, not the goal: the coolers differ, so equal watts do not give equal fans. The rule of 2026-12-29 stays: the second R9700's fan at most 10% faster (RPM) than the first one's.

## Where it stands (`triple-256k`, 14+14+12)

| | 4070 | First R9700 | Second R9700 |
| --- | --- | --- | --- |
| Decode in the replay, W (m0029) | 89 | 102 | 105 |
| Fan in the replay, % average / peak (m0028) | 30 / 36 | 26 / 51 | 27 / 43 |
| Prefill of 196K with the settings of m0030, W | 248 | 232 to 239 | 180 |
| Fan there, average % | **81 to 89** | 50 to 54 | 45 |

**Prefill is where the balance is off, and the 4070 also sets its pace.** Its work per prompt token is about 101 us with 14 layers, the first R9700's 84, the second's about 68 (at the start of a prompt).

**The sweep runs with `--zero-skip off`** (the Human User): without the second copy of the experts on the R9700s. The figures above were measured with it. Without it a window takes about 3% longer and 5% more energy (m0028), all of it on the R9700s.

## Levers
1. **Layers per card.** Calculated pace at the start of a prompt (the slowest card, us per token):

   | Layers | 4070 | First | Second | Pace against today |
   | --- | ---: | ---: | ---: | ---: |
   | 14+14+12 (today) | 101 | 84 | 68 | - |
   | 13+15+12 | 94 | 90 | 68 | 7% faster |
   | 13+14+13 | 94 | 84 | 74 | 7% faster |
   | 12+16+12 | 87 | 96 | 68 | 5% faster |
   | 12+15+13 | 87 | 90 | 74 | 12% faster |

   Decode: about 0.2 ms per window for every layer that leaves the 4070 (1%). Layers are not all alike (8 of 40 search the whole conversation), so only a measurement decides. 14+15+11 and 14+13+13 were measured in m0014.
2. **Power limits,** for prefill only: during decode the cards stay near 100 W. 4070: 285 (as delivered), 220, 180 W. R9700: 300, 250, 210 W. They need root and the Human User's word, and go back after every run.
3. **The kind of overlap:** the default and the best setting of m0031, whose load on the 4070 is higher.

## Steps

| | What | Runs | GPU time |
| --- | --- | --- | --- |
| 1 | **Layers:** the five of the table, today's first and last. Per run: cooled down to the same temperature, 40 requests of the C++ replay, then five prompts of 100,000 tokens in a row | 6 | about 60 min |
| 2 | **Power limits** on the best layers and on today's: one card at a time, long prompts only | 7 | about 40 min |
| 3 | **Proof:** the winner against today, in turn (A B B A), with the default and with the best overlap setting; answers and a session checked | 8 | about 75 min |

After every step the Human User decides whether the next one is worth it.

## Measured in every run
Per card: power, fan in percent and RPM (average and highest 10 seconds), hotspot. Together: thinking and tool calls in tok/s, prefill in tok/s, J/tok, the spread between the fans in percentage points, and the sound level when the meter is connected.

## How the winner is chosen
1. Out: more than 3% slower in thinking, tool calls or prefill; the second R9700's fan more than 10% faster than the first one's; a hotspot of 105 C or more.
2. Of the rest: the lowest peak of the loudest fan, then the smallest spread between the fans, then J/tok.
