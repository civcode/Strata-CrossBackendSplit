# Handoff m0040: Unsloth's UD-Q8_K_XL over three cards

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01.

## Tier
2

## Objective
`UD-Q8_K_XL` (58 GB) has the same 4-bit experts as `UD-Q4_K_XL` and everything else in BF16, as Mistral released it. Does it start on the split, is it right, how fast is it, and how much memory is left?

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree, **no new build:** `daily`.
- `./nano triple-256k --model ud-q8_k_xl`, with and without `--fast`. It takes the layers measured for UD-Q4_K_XL (9,15,16 and 10,16,14) if they fit, else the engine's own plan. It prints which of the two.
- The BF16 part needs about 4 GB more on the cards than in UD-Q4_K_XL. The 4070 is the tight one.
- On the stand-in this format gives the same answers for every cut as one process. No card has run it.
- References, same replay, same builds: m0038 (UD-Q4_K_XL and IQ3_XXS) and m0039.

## Tasks
1. **The files** in `~/data/models/NemoChonk-Nano-95B-A7B-Preview-GGUF/UD-Q8_K_XL/`: both parts there, sizes and SHA-256 as Hugging Face lists them (reading that list is allowed). A wrong or unfinished file: stop and report; do not download.
2. **Quiet:** start. Layers and whether measured or planned, load time, memory used and free per card. The log must show the drafter and the picture module. One short answer, one picture. Then in the same server the C++ replay of m0038 (`--start 110 --limit 40`, same sampling and cache) with timeline and `system_probe.py`, then one prompt of about 196,000 tokens with one token of answer, nothing of it reused. Memory again.
3. **`--fast`:** the same without the picture.
4. **Correctness,** temperature 0, the coding request and 800 tokens behind the 200,000-token prompt of m0033:
   - quiet, drafting on against off
   - `--fast` against quiet with the same `--layers` and the drafter on the 4070 in both
   - A difference is a finding, no stop: report the first different token. Nonsense, NaN or an endless repetition is a stop.
- Out of memory on a card: once more with one layer less there (`--layers`), and report both. A second time: stop.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. The handoff text from the Human User releases the GPUs: do not ask before a run (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- **No cooling breaks.** Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself and keeps running when the agent is interrupted. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no changed settings of cards or driver. Model files are neither changed nor deleted. `nano`'s defaults stay. No repair of the engine by the agent.

## Hardware Test Budget
30 minutes on the cards. If time runs short, leave out the `--fast` comparison of task 4, then the 196,000-token prompt of task 3.

## Completion Criteria
Tasks 1 to 4, or a stop named above.

## Reporting
1. **First sentence:** does UD-Q8_K_XL run over the three cards, yes or no, and how fast in the quiet setting and with `--fast`.
2. One table: this model beside UD-Q4_K_XL and IQ3_XXS from m0038 and m0039 (say which run, and where the layers differ): thinking and tool calls in tok/s, tokens and ms per window, accepted drafts, prefill at 196K, J/tok, power per card, fans, highest hotspots, sound level.
3. Memory: layers, GiB used and free per card at readiness and at the end, and what `./nano` had said.
4. Task 4 as a table. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
