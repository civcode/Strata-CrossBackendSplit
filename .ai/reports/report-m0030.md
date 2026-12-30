# Report m0030: the two prefill switches

**Yes, `nano` may set both switches by default:** the on/on checks were identical, the 20-fact check passed, and long-prompt prefill was faster; however, `NCX_IDX_TILE=64` changed answers even below 128K, contrary to the expectation, so this is not a claim of bit-identical behavior or general answer quality.

**Status: completed with the qualification above.** No engine, build or `nano` default was changed. All GPU processes had `HSA_ENABLE_SDMA=0`; one worker's environment also showed both switches. The GPU jobs occupied 43.6 of the 45 allowed minutes, including loading and shutdown. Tests used `triple-256k`, v47, the 4070 Ti SUPER and both R9700s. Outputs and the generated test scripts are under `out/handoff-m0030/` (local, not committed).

## Answers and repeatability

Temperature 0. Off means neither switch; on means `NCX_DSA_FILTER=0 NCX_IDX_TILE=64`. The five off/on comparisons use 800 generated answer tokens, thinking off. Differences give the **1-based first differing token position**, obtained by retokenizing the returned text with the model's tokenizer; these are not captured engine token IDs. Four prompts shared a growing cached prefix; the 150K prompt was run from a fresh start. The first 150K attempt ended after 21 tokens in both settings; the table uses a revised request that produced 800 tokens.

| Pair | Result |
| --- | --- |
| Off / on, 2,367 prompt tokens | differs at token 28 |
| Off / on, 50,156 | differs at token 80 |
| Off / on, 99,884 | differs at token 115 |
| Off / on, 153,546 | differs at token 88 |
| Off / on, 199,936 | differs at token 95 |
| On / on, two starts, 199,936 | identical, 800 tokens |
| On / on, two starts, 153,546 | identical, 800 tokens |
| On / on, 199,946, thinking on | identical, 800 generated tokens |
| On, default / `--fast`, both `NCX_R4_EXPERTS=0`, about 200K | identical; two starts of each also identical |
| On, overlapping prefill on / off, about 200K | identical; two starts of each also identical |
| On, drafting on / off, 180K start, 12-turn session | identical token IDs across all 12 turns |
| On / on, 180K start, 12-turn session | identical token IDs across all 12 turns, including checkpoints, rollback and an intervening conversation |

For the 2K, 50K and 100K cases, `NCX_DSA_FILTER=0` alone matched off; `NCX_IDX_TILE=64` alone differed at exactly the same token positions as both switches. This is an observed difference, not evidence that either answer is wrong. The same attribution held in the separate thinking-on runs. The tests do not establish correctness for all requests.

## Finding facts

A generated fictional document had 20 facts at evenly spaced positions, 195,665 prompt tokens. One question per fact, temperature 0, thinking off: **off 20/20; on 20/20**. This is a narrow retrieval test, not a general quality suite.

## Prefill speed

The prompts come from `strata_bench.py`'s calibrated generator, with a different prefix for each length and no cached prompt tokens. Numbers are off/on/on/off, two starts per setting, except the near-256K row, which has one fresh start per setting. The actual lengths are shown; the requested 256K case leaves room in the 262,144-token context. First token is client wall time. Ranges are the observed spread, not a confidence interval.

| Prompt tokens (nominal) | Off tok/s | On tok/s | Off first token, s | On first token, s |
| --- | ---: | ---: | ---: | ---: |
| 32,390 (32K) | 9,563–9,580 | 9,552–9,587 | 3.43–3.44 | 3.43–3.44 |
| 64,668 (64K) | 9,718–9,729 | 9,746–9,751 | 6.87–6.87 | 6.85–6.86 |
| 129,169 (128K) | 7,743–7,746 | 9,457–9,458 | 17.04–17.05 | 14.00–14.02 |
| 193,857 (196K) | 6,544–6,564 | 9,088–9,093 | 30.08–30.17 | 21.88–21.89 |
| 260,739 (near 256K) | 5,392 | 8,590 | 48.55 | 30.54 |

At 256,294 tokens, the four earlier starts gave 5,407–5,416 off and 8,624–8,624 on, with first token 48.11–48.20 s and 30.50–30.51 s respectively. The near-256K row above was run separately with a closer target and has no within-setting spread.

`system_probe.py` sampled the measured requests. Below, values are **ranges of per-request mean power and fan speed across starts**; temperature is the highest sampled hotspot across starts. Card order is 4070 / first R9700 / second R9700. The NVIDIA sensor reports core temperature, not hotspot, and the probe did not provide its fan RPM. Short requests are sensitive to fan carry-over from earlier work.

| Nominal, setting | Mean power W, three cards | Peak C, three cards | Mean fans: NVIDIA %; first AMD RPM (%); second AMD RPM (%) |
| --- | --- | --- | --- |
| 32K off | 200–202 / 190–195 / 146–173 | 72 / 92 / 84 | 15–30; 1,198–2,342 (25–47); 1,123 (25) |
| 32K on | 188–197 / 193–201 / 159–165 | 69 / 94 / 86 | 30; 1,201–2,373 (25–48); 1,123 (25) |
| 64K off | 243 / 194–231 / 176–183 | 73 / 92 / 92 | 33–59; 1,351–2,240 (28–45); 1,228–1,271 (27–28) |
| 64K on | 240–241 / 222–226 / 164–173 | 71 / 93 / 91 | 33–34; 1,455–2,264 (30–46); 1,270–1,278 (28) |
| 128K off | 218–222 / 230–238 / 159–167 | 73 / 96 / 95 | 45–88; 2,122–2,362 (44–48); 1,762–1,911 (38–41) |
| 128K on | 244–247 / 214–229 / 176–177 | 73 / 98 / 93 | 44–64; 2,252–2,302 (46–47); 1,864–1,908 (40–41) |
| 196K off | 201 / 231–234 / 166–168 | 72 / 97 / 95 | 36–56; 2,524–2,599 (51–52); 2,074–2,078 (44) |
| 196K on | 248 / 232–239 / 180–181 | 73 / 98 / 93 | 81–89; 2,476–2,676 (50–54); 2,092–2,103 (45) |
| near 256K off | 187 / 224 / 162 | 71 / 92 / 91 | 34; 2,206 (45); 1,822 (39) |
| near 256K on | 244 / 234 / 173 | 73 / 95 / 89 | 59; 2,116 (43); 1,683 (37) |

## Agent replay and room

The 40-request replay was run once per setting, recorded sampling, `--as-live`. Off / on: prefill **19.157 / 12.677 s**, for 28,573 / 28,694 new prompt tokens, or **0.479 / 0.317 s per request** including the initial long prefill. Thinking decode was **105.14 / 104.72 tok/s**; tool calls **165.08 / 163.53 tok/s**. Generated counts differed (20,270 / 19,863); each run reported 40 prompt-token mismatches against the recording, so this is not a matched-answer quality comparison.

Free VRAM immediately after start, MiB, 4070 / first R9700 / second R9700:

| | Off | On |
| --- | --- | --- |
| Default | 2,421 / 7,959 / 13,006 | 2,601 / 7,911 / 12,958 |
| `--fast` | 742 / 7,959 / 14,102 | 694 / 7,911 / 14,054 |

The AMD difference is 48 MiB per card. The default 4070 reading moved in the opposite direction; these are observed free-memory readings, not an asserted allocation delta.

## Checks and safety

- `pytest -q mixed_split/tests/test_nano.py mixed_split/tests/test_ncx_tools.py`: 30 passed. Stand-in `profile`, using its existing executable: all passed. No build was made or changed.
- Before GPU work, no engine or GPU compute process was running. The NVIDIA display process remained. Each GPU job used the automatic temperature watchdog and the `after_run.py` abnormal-state check; all checks ended normal and no GPU process was left behind. The first two session attempts exited before an engine started because of a missing generated config and then unsupported vision arguments; the text-only session config was corrected before the successful runs.
- No new amdgpu or NVRM message was observed. One permitted kernel workqueue `hogged CPU for >10000us` line occurred at 22:52:01, reporting 35 times; there were no other such lines in the run windows. Highest observed R9700 hotspots were **100 C / 106 C**, below their 110 C limits; lowest available RAM was 43.3 GiB, maximum swap in use 482 MiB. No SIGKILL was used.
- The pre-existing untracked benchmark folder was left untouched. No private prompts or answers are included in this report.
