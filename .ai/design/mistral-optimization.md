# Making Nano faster in the split: what to measure, analyze and change

30 December 2026. Concept by Claude Opus 5.6 (Chat AI), on the Human User's word: the same route as for Qwen3.8-Flash-Next. Sources: the Qwen project's reports and rules
(`git show origin/release/mixed-split-preview:.ai/...`) and reports m0001 to m0023. Order: first the baseline (step 1), then the update to Strata 0.2.47 (M9), then the rest.

The two overlap concepts (short MTP windows, prompt chunks) are described in [`mistral-overlap-concepts.md`](mistral-overlap-concepts.md).

## 1. Goal

- **Agent sessions first:** thinking and tool calls in long conversations. That is the Human User's daily work, and it is what no speed test here has covered yet.
- **Quiet stays the default.** A change that costs noise becomes a part of `--fast`. A change that makes the same work cheaper goes into both.
- **Every answer stays the same** for the same layers, cards and `NCX_R4_EXPERTS`. A change of the numbers, as with a new Strata version, gets a check of its own.

## 2. What the Qwen project teaches

| Step there | Result | Lesson for Nano |
| --- | --- | --- |
| Record a real session of 30 minutes, replay parts of it (0156, 0157, 0180, 0185) | Replays within 1 to 3% of the live session | Short single requests are not enough. Thinking and tool calls are measured apart |
| Profile one replay on every card and the processor (0094) | Five hot spots with an upper limit each; the processor was none of them | Measure first, then choose. No step without an estimated limit |
| Overlap the windows (0170) | 113 to 138 tok/s, 288 to 425 W | Nano has this now (`--overlap-mtp`), but it gains 6 to 8% instead of 22% |
| Drafter on the 4070 (0158) | Quieter fans, not faster | Nano has this now (`--drafter`) |
| Even out the layers (0158) | Second fan 69 instead of 78 to 80%, same speed | Repeat it for `--fast`, where the cards are loaded differently |
| Read ahead past checkpoints (0170, 0173) | Long prompts 16 to 37% faster; calculated 16, 28 and 35% before | Nano has it (M5). A calculation from stage times is reliable enough to choose by |
| Cheaper checkpoints (0189) | 19 to 10 ms per call | Many short requests: their fixed cost counts, too |
| Send fewer rows (0189), move the draft chain (0145) | No gain, removed again | Try cheap things quickly, drop them without regret |

## 3. What is known about Nano

- **A window takes 16.7 ms** (code, three cards, no overlap, m0013): 3.4 on the 4070, 6.2 on the first R9700, 7.1 on the second with head and drafting. The cards take turns, so each is idle more than half of the time (31 to 40% busy, m0005).
- **Tokens per window:** 2.8 for code, 2.1 for German text (m0018, off).
- **Overlap (m0018, code):** 16.6 to 14.8 ms per window. A bit more than half of the windows started ahead were right.
- **Against Qwen,** both without overlap: about the same tokens per window (2.8 and 2.9), 16.6 against 25.7 ms. Other texts, so only a rough comparison.
- **Never measured:** writing speed beyond 22,000 tokens of real text; temperature 1.0, which the server uses when the client names none; a session's thinking and tool calls; the processor's part; what happens inside a stage.

## 4. The open question: the C++ agent task

The Human User sees Nano write much slower in the C++ task of the Qwen project (`.ai/runs/pi-sysgpu`) than in our tests. tok/s is tokens per window divided by the time per window, so the cause is in one of them, or in something else than writing.

| Possible cause | What speaks for it | How it shows |
| --- | --- | --- |
| **Fewer accepted drafts at temperature 1.0:** a draft counts only if the sampled word is the same | All speed tests but one ran at temperature 0; that one, 0.7 with short code, was not slower (m0016) | Tokens per window fall, ms per window stay |
| **Thinking drafts worse than code** | German text gets 2.1 tokens per window, code 2.8; on Qwen thinking wrote a third slower than tool calls | The same, for thinking only |
| **Long conversations make windows slower:** 8 of the 40 layers search the whole conversation | Sessions of this task reach 150,000 to 240,000 tokens; upstream has made this part faster since 0.2.44 (#11444, #12312) | ms per window rise with the length |
| **No drafting at all** | The fault report of 30 December says "drafting off". Against it: on the stand-in 16 agent chats kept the drafter in step in all 256 answers | No `MTP_STATS` line in the engine's log; about half the speed |
| **Not writing, but reading or thinking longer** | Many short requests, each with a fixed cost; Nano may write more thinking for the same step | tok/s are fine, the session is still slow |

`mixed_split/tools/ncx_decode_speed.py` separates the first four with one table, by length and temperature. The replay shows the last one.

### Answer (report m0024)

The recorded C++ session, replayed on Nano: **thinking 103 tok/s, tool calls 161** (`--fast`: 106 and 179). Qwen on the same part with the same method: 95 and 154 (mean of five untraced starts, Qwen report 0189). So Nano is about 8% faster while thinking and 3% in tool calls, with `--fast` 11 and 16%. An earlier comparison with 110 and 155 used greedy replays with a shortened thinking. It is slower than our tests, which were short code at 170.

- **Thinking is the main part:** 28% of the tokens, 37% of the writing time. At the measured time per window that is about 1.75 tokens per window, against 2.7 for tool calls (calculated).
- **Long conversations:** 15.2 ms per window at 1,000 tokens, 17.5 at 208,000, on all three cards.
- **Temperature 1.0:** about 6% slower than 0 from 20,000 tokens on (two requests each, wide spread).
- **Drafting was on** in every log.

**What follows:** drafts for thinking (candidate C) move up. `--fast` hardly helps thinking (+3%), because its guesses are wrong too often there; it helps tool calls (+12%).

## 5. What is measured

Rules as in the Qwen project: one job at a time, a fresh start per run, the reference first and last, differences below 3% are undecided, traced runs are never compared with untraced ones, and the runs are fixed before the handoff starts.

| Measure | Tool | Used for |
| --- | --- | --- |
| Decode speed by length and temperature, tokens and ms per window, time on each card | `ncx_decode_speed.py` with `NCX_STAGE_TIMES=1` | Every change. About 5 minutes |
| Thinking / tool calls in tok/s, reading time, session time | `replay_session.py --as-live --length own --sampling recorded` on a fixed part of a recording | Every candidate for daily use |
| Power, hotspot, fan in RPM and percent per card, J/token | `system_probe.py` | The same replay |
| Identical answers | `ident2`, `ncx_session.py`, the requests of m0018 | Before every speed test |
| A new recording of the C++ task on Nano | `record_proxy.py`, 30 minutes with pi | Once, after M9, on the Human User's word |

**Reading in a replay:** Nano's engine does not know the pinned state that `--as-live` uses. It may read up to 4,096 tokens again per request. Writing can be compared with live sessions, reading only between replays.

## 6. What is analyzed

One profile of the same replay part, on the updated build (as report 0094, about 60 minutes, traced runs only for shares, not for speeds):

1. **Per window:** how many are fresh, started ahead and right, started ahead and wrong; what a wrong one costs.
2. **AMD cards (`rocprofv3`):** real work, waiting and the gaps between kernels. On Qwen the gaps were 11 to 14%.
3. **4070 (`nsys`):** the same, and the copies over its narrow PCIe link.
4. **Processor (`perf`):** which threads only wait. The splits draw about 18 W more there than one card (m0005).
5. **Between requests:** saving and restoring checkpoints, short prompts, changing the conversation.

6. **Prefill by the place in the prompt** (added on 30 December): the Human User's benchmark peaks at 64K (9,730 tok/s) and gives 5,420 at 256K. The time fits 0.65 s + 67 us x N + 0.43 ns x N^2 within 3% (N tokens). The likely cause: 8 of the 40 layers compare every new token with the key of every earlier one. Open: which card, which kernel, and whether that work is near the card's limit.

**Result:** a table of the five largest costs, each with the gain if it were gone. The Human User chooses from it.

### What it showed (report m0029)

| # | Cost | Size | What follows |
| --- | --- | --- | --- |
| 1 | The cards wait for each other | 11.1 of 19 ms per window, 58% | Windows of variable length with overlap (step 5b) |
| 2 | Rejected drafts, mostly thinking (49% accepted) | 1.9 ms per window, and the missing tokens | The same step: fewer guesses where the drafter is unsure |
| 3 | Pauses between the kernels on the R9700s | about 3.2 ms per window, 17% | Upstream's kernels; later |
| 4 | Key search in a long conversation | 2.9 ms per window at 182,000 tokens, 15% | Upstream's kernels; later |
| 5 | Key search in prefill, partly done twice | 200,000 tokens in 32.8 s; 23.4 with two switches | **First, handoff m0030:** no build, no code |

**About overlap:** a right early window saves about 10 ms. A wrong one costs 2.1 ms while thinking and 0.1 ms in tool calls. So an early start pays from a chance of about 18% on while thinking (2.1 / (9.5 + 2.1)) and nearly always in tool calls. `NCX_OVERLAP_MTP_MIN_CHANCE` is 0.3 for both, and only 10% of the thinking windows are started early. The price is power: 0.15 instead of 0.3 drew 20 to 31 W more for 1 to 3% (m0018).

## 7. Candidates, before the profile

The limits are calculated from the stage times above. They are ceilings, not forecasts.

| | Change | Ceiling | Noise | Effort |
| --- | --- | --- | --- | --- |
| A | **Strata 0.2.47 (M9):** new reading kernels for the R9700, faster expert sums while writing, faster search in long conversations | Measured (m0028): decode the same, prefill 14% faster (one start each) | About 3% less energy per window | Done, after one correction (m0027); on trial with `--build v47` |
| A1 | **Spare card memory (in 0.2.47):** AMD cards keep a second copy of expert weights in a better order. The split leaves 15 to 20 GiB free on the R9700s, one card alone has none | Measured (m0028), per MTP window: about 3% less time | About 5% less energy | Done: on by default, `nano --zero-skip off` leaves the memory free |
| A2 | **Wide windows (in 0.2.47):** copied text is checked in windows of up to 32 tokens instead of 8. Code edits copy a lot | For copied passages up to four times fewer windows | Less per token | Done without overlap (m0027: a file printed again 13% faster, code 4%); open with overlap, whose command ring has room for 8 rows |
| B | **More right guesses for the overlap:** a second-best guess, another threshold for sampled text, no guess after an uncertain draft | If every window overlapped, the slowest card would set the pace: 7.1 instead of 16.7 ms | More | Medium |
| C | **Drafting at temperature 1.0:** thresholds learned apart for thinking and tool calls; drafts from the conversation itself, which code edits repeat | Up to the difference between temperature 0 and 1 in step 1 | Less per token | Small to medium |
| D | **Head and drafting:** about 2 ms of the host's 7.1 | 12% | Less | Medium; first the profile |
| E | **Gaps between kernels on the R9700s:** fewer, larger steps; `GPU_MAX_HW_QUEUES` | About 10%, if Nano is like Qwen | Same | The queue setting is only a variable; the rest belongs upstream |
| F | **Layers for `--fast`:** the 4070 is the fastest card per layer (0.26 against about 0.4 ms), but its memory is full | A few percent; mainly even fans | Better | Only measuring |
| G | **Fixed cost of short requests** | Known after the replay | Less | Small |

## 8. Order

| Step | Content | Who | Decision afterwards | Status, 30 December, 21:00 |
| --- | --- | --- | --- | --- |
| 1 | **Baseline and the C++ question,** with today's `draft` builds: handoff m0024 | Coding Agent | Which cause is it? | **Done** (m0024): thinking drafts worse, long conversations cost 15% per window |
| 2 | **M9:** merge 0.2.47, build beside the old ones, correctness, then the measurements of step 1 again | Chat AI merges, Coding Agent builds and tests | Do the new builds become the daily ones? | **Measured** (m0025 to m0028); trial by the Human User |
| 3 | **Recording** of the C++ task on Nano, 30 minutes | Coding Agent, on the Human User's word | | Open; the Qwen recording serves until then |
| 4 | **Profile** (section 6) | Coding Agent | The Human User picks from the ranked list | **Done** (m0029), see section 6 |
| 5a | **Prefill:** the two switches of m0029 | Coding Agent | On by default? | **Done** (m0030): 256K in 30.5 s instead of 48.5, replay prefill 12.7 s instead of 19.2; on in `./nano` with builds of 0.2.47 |
| 5b | **Windows of variable length with overlap** ([`mistral-overlap-concepts.md`](mistral-overlap-concepts.md)): one guess where the drafter is unsure, up to three where it is sure; another threshold for thinking than for tool calls | Chat AI writes, Coding Agent measures | Keep, `--fast` only, or drop | **Done** (m0031): one guess per window, early from 15%; in `--fast` with the build `win`. Several guesses, also "one while thinking, three in tool calls", brought nothing more |
| 5c | **Key search of a decode window with the matrix units** (cost 4): expected 1 ms of 17 to 19 per window at 180,000 tokens | Chat AI writes, Coding Agent measures | On by default? | Right (m0033); fast on the 4070, on the R9700s only from 3 or 4 rows on. Cause found (m0034), repaired; right and 0.5 to 1.6 ms per window faster (m0035). Default of `./nano`: the Human User decides |
| 5d | **Wake-up of the R9700s:** about 0.5 ms per window and card. An empty kernel sent shortly before the window arrives might avoid it, if the stage before gives a sign | Coding Agent measures, then Chat AI writes | Worth it? | Works: 4 to 8% shorter windows with `--fast` (m0036), on there by default. 4 to 5% in the quiet setting (m0037) |
| 6 | **Comparisons for gates 1 and 4:** Nano against Qwen on the same session; three cards against two | Coding Agent | The Human User's decision on both gates | Open; one R9700 is to be measured again with the same version |

If step 1 finds a plain fault, it is fixed before step 2.
