# Handoff m0038: Unsloth's UD-Q4_K_XL over three cards

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01.

## Tier
2

## Objective
Mistral 5 Nano with Mistral's own 4-bit experts (Unsloth's `UD-Q4_K_XL`, 53.4 GB) on the split. No R9700 holds it alone. Does it start, is it right, how fast is it, and how much memory is left on every card? Also `UD-Q8_K_XL` (58 GB, the rest in BF16), if the Human User has downloaded it.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- **No new build:** the engines of `daily` read these files (Strata 0.2.47, #11455). What was missing is in `./nano`: `--model ud-q4_k_xl` and `--model ud-q8_k_xl`.
- **Strata's server leaves the drafter and the picture module out for files that are neither Strata's nor ISTA-DASLab's, and says nothing.** `./nano` therefore writes `--dmtp5` and `--vision` into the arguments itself.
- **Layers:** `./nano` asks the engines for a plan for the memory that is free at the start (`planned layers ...`). Worked out without cards: 11,17,12 in the quiet setting, 9,18,13 with `--fast`. The desktop on the 4070 can change that.
- On the stand-in, models with the formats of both files give the same answers for every cut as one process. Nobody has run them over several cards.

## Tasks
1. **The files** in `~/data/models/NemoChonk-Nano-95B-A7B-Preview-GGUF/UD-Q4_K_XL/`. If the Human User's download is still running, wait for its end (not part of the budget); do not start or change a download. Both parts there, sizes and SHA-256 as Hugging Face lists them (reading that list is allowed). A wrong file: stop and report.
2. `test_nano.py`, `test_ncx_tools.py`, and the stand-in group `exact` once with `TOY=ud-q4` in the environment. Delete the stand-in's model files (`toy*.gguf`) afterwards.
3. **Start,** quiet and `--fast`, `./nano triple-256k --model ud-q4_k_xl`: planned layers, load time, memory used and free per card at readiness and after the longest request, lowest available RAM. The log must show the drafter and the picture module. One short answer, one picture.
   - Out of memory on a card: once more with one layer less there (`--layers`), and report both. A second time: stop.
4. **Correctness,** temperature 0: the coding request, and 800 tokens behind the 200,000-token prompt of m0033:
   - drafting on against off, quiet
   - `--fast` against quiet, **with the same `--layers`** (those of `--fast`) and the drafter on the 4070 in both
   - A difference is **a finding, no stop:** the expert kernels for this format are others than those of our 3-bit file, and we have never compared one row with several there. Report the first different token. Nonsense, NaN or an endless repetition is a stop.
   - The 20 facts of m0033, quiet.
5. **Agent work:** the C++ replay (`--start 110 --limit 40`) with timeline and `system_probe.py`, all with `daily`, in this order: UD quiet, IQ3_XXS quiet, UD `--fast`, IQ3_XXS `--fast`, UD `--fast`, UD quiet.
6. **Long prompts,** quiet, one output token, 64K, 128K, 196K and near 256K, one run each: UD and IQ3_XXS.
7. **Only if `UD-Q8_K_XL` is complete** and time is left: tasks 1 and 3 for it, the coding request of task 4 with drafting on and off, one replay quiet and one `--fast`.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process. The handoff text from the Human User releases the GPUs: do not ask before a run (`.ai/PROJECT.md`, GPU use). If his server is running all the same, do not stop it, tell him.
- **No cooling breaks.** Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself and keeps running when the agent is interrupted. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No sudo, no changed settings of cards or driver. Model files are neither changed nor deleted. `nano`'s defaults stay. No repair of the engine by the agent.

## Hardware Test Budget
75 minutes on the cards. **This replaces the 30 minutes of the project file for this handoff.** If time runs short, leave out task 7, then the last two runs of task 5.

## Completion Criteria
Tasks 1 to 6, or a stop named above. Task 7 when its files are there.

## Reporting
1. **First sentence:** does UD-Q4_K_XL run over the three cards, yes or no, and how fast in the quiet setting and with `--fast`.
2. One table, UD-Q4_K_XL against IQ3_XXS from this handoff's runs: thinking and tool calls in tok/s, tokens and ms per window, accepted drafts, J/tok, power per card, highest hotspots, fans, sound level, prefill at every length.
3. Memory: planned and used layers, GiB used and free per card, and what the plan had said.
4. Task 4 as a table. Task 7 in the same form, or one sentence why not.
5. The abnormal-state check with the kernel log.

No prompts, answers, home paths, host or user names in the report.
