# Project rules: Mistral

Read this file at the start of every turn. The collaboration protocol is `.ai/WORKFLOW.md`.

> **FIRST RULE: `HSA_ENABLE_SDMA=0` in EVERY run.** SDMA has a known bug in the AMD driver. Every process that touches a
> GPU runs with it, and every run config's `"env"` has `"HSA_ENABLE_SDMA": "0"`. Upstream's setup does not write it: add
> it after every setup run and check it before every start. A run without it is invalid: its results are discarded and
> the report says so.

## What this project is

Mistral 5 Nano (NemoChonk-Nano-95B-A7B) across NVIDIA (CUDA) and AMD (HIP) cards, on upstream Strata. It is a sister
project of the Qwen split in the same repository (`civcode/Strata-CrossBackendSplit`, until 2026-12-30 `civcode/Strata-MixedGPU`), with its own branch, folder, handoffs and
status.

Upstream runs this model in its own engine, `ncx` (`engine/src/nemochonk/ncx`). It does not use `generate.cpp`,
`verify.cpp` or `prefill.cpp`, so the Qwen hooks do not apply. Only the library in `mixed_split/` is reused.

**Goal (the Human User, 2026-12-28): a quiet setup with an even load and little RAM, at about the speed of one R9700.**
Fan noise, power per card and free RAM count beside tok/s. A layout that is a little slower but quieter is a valid
result, not a loss. All three cards (4070 + two R9700s) are a wanted layout, also because each card then has VRAM left.

**Stage: early development.** The split's code (preparation and milestones M1 to M4 of
`.ai/design/mistral-split-roadmap.md`) may be written now, on `mistral/<topic>` branches, and is labelled as untested
until it has passed on the test machine. **M0 still decides whether the split is continued:** Mistral 5 Nano on plain
0.2.44 against Qwen3.8-Flash-Next, each on one R9700, on the Human User's own agent tasks. Compared are task success,
total time and tokens written, not tok/s alone. `feat/mistral-split` takes only code that has passed its milestone's
check. The design is in `.ai/design/mistral-split-specification.md`.

## Repository and folders

| What | Where |
| --- | --- |
| Base | upstream `v0.2.47`, commit `03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3` (since M9, 2026-12-30; before: `v0.2.44`, `464a7bde8`) |
| Working branch | `feat/mistral-split` |
| Branches per handoff | `mistral/<topic>` |
| README and documentation | `mistral/docs` (since 2027-01-02), from the working branch; goes back there on the Human User's word. No code, no handoffs |
| **The one working directory** | `~/workspace/Strata-MixedGPU-mistral` |
| Qwen project, read-only here | `~/workspace/Strata-heterogeneous` |
| Vanilla checkout, read-only | `~/workspace/Strata` |

- **Only the Human User creates worktrees.** Chat AI and agents never do.
- **Never merge or rebase** between this branch and the Qwen branches. Fixes to `mixed_split/` that both need are
  commits of their own, moved with `git cherry-pick`.
- `.ai/WORKFLOW.md` is a copy; the master is on the Qwen branch. Do not edit it here.
- **Numbering:** where the workflow says `NNNN`, this project uses `m0001`, `m0002` and so on: `handoff-m0001.md`,
  `report-m0001.md`, `out/handoff-m0001/`.

## Model

- Default build: ISTA-DASLab `GSQ-RCO-IQ3_XXS`, with Strata's DMTP5 drafter.
- Files: `~/data/models/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/<build>/`, Strata's own extras (drafter, tokenizer) in
  `~/data/models/nemochonk/`. **The disk is short of space:** no download beyond what a handoff names.
- Unsloth's `UD-Q4_K_XL` and `UD-Q8_K_XL` (MXFP4 experts) load since Strata 0.2.47, in `~/data/models/NemoChonk-Nano-95B-A7B-Preview-GGUF/<build>/`,
  downloaded by the Human User; `./nano --model`. Strata's server does not pass the drafter and the pictures on for them, `./nano` does (handoff m0038).
  Other community GGUFs (Q5_K, Q6_K, mixed experts) do not load in `ncx`.

## Implementation contract (applies once split code starts)

1. Use upstream code wherever possible. Add only what the split needs, inside `#if defined(STRATA_MIXED_SPLIT)`.
2. A build without the option behaves exactly as upstream (the base above). Any carried fix is labelled and listed in
   `.ai/DIVERGENCE.md`.
3. **One process per card.** `ncx` always opens device 0, so the launcher shows each process only its own card. The last
   process is the host: output head, drafter, sampling and serve loop.
4. Hooks go into one include file of their own where possible, to keep upstream updates easy.
5. Do not hard-code Nano's layer count or row size in the seam: read them from the model.
6. First version: every stage holds all its experts in VRAM, text only, one request at a time.
7. `ncx` ignores unknown options silently. The host therefore prints its layer range and refuses to start without its
   workers.
8. CUDA and HIP results differ slightly. Compare against each card alone; never expect bit-identical mixed output.

## Environment (test machine)

- Cards: NVIDIA RTX 4070 Ti SUPER (16 GB, sm_89, narrow PCIe link) and two AMD Radeon AI PRO R9700 (32 GB, gfx1201).
  Drivers: `nvidia`, `amdgpu`. The abnormal-state check covers them, their PCIe links and the NVMe drives.
- ROCm: `/opt/rocm/core-10.1`. CUDA: 13.0 at `/usr/local/cuda-13.0` (leave `/usr/local/cuda`, 12.0, alone).
- HIP build: `cmake -S engine/src/nemochonk/hip` with `-DNC_HIP_ARCH=gfx1201`. CUDA build: `cmake -S engine/src/nemochonk`.
  In both, the target is `ncx`; both build on this machine (report m0001). **The program's name differs:**
  `build-ncx-hip*/strata-nemochonk`, but `build-ncx-cuda*/ncx`.
- **Setup always runs with its own settings and data,** so it cannot change the Qwen setup:
  `STRATA_SETTINGS_FILE=$HOME/workspace/Strata-data-mistral/settings.json` and
  `--data-dir $HOME/workspace/Strata-data-mistral`.
- **Names (the Human User, 2027-01-02):** the model is "Mistral 5 Nano" in text, never "Nano" alone; at the first mention in a
  document "Mistral 5 Nano (`NemoChonk-Nano-95B-A7B-Preview`)". "NemoChonk" alone is the family, with the larger Flash. `nemochonk` and
  `ncx` in commands, files and code are Strata's and stay. The start script is `mistral5-nano`; `nano` is a link to it. Reports and
  handoffs from before keep their wording.
- **One project, one README (the Human User, 2027-01-02):** `README.md` is the one on `main`: same structure, wording, pictures, model
  table and hardware table. A passage differs only where it would be false or a command would not run for Mistral 5 Nano. No benchmark
  results in it yet.
- **The Human User's daily start is `./mistral5-nano NAME`** (`./nano NAME` still works). Handoffs that need another engine build into other folders than
  `build-ncx-hip-vision` and `build-ncx-cuda-vision` (before 2026-12-29: `...-split`, kept as the way back); a new version for `nano` is a step of its own, on his word.
- **Never use the `"exe"` that setup writes for AMD:** with `--backend hip` it installed a CUDA engine here (report
  m0001). Copy the config and put in the absolute path of our own build.

## Storage locations

| Location | Holds | Agents |
| --- | --- | --- |
| The repository | code, handoffs, reports, short summaries; no host name, boot IDs or other system details | per turn ownership |
| `out/` (git-ignored) | run outputs: `out/handoff-m0001/` per turn, `out/shared/` for reused inputs | delete nothing |
| `~/data/models/` (moved from `~/models/` on 2026-12-28), `~/workspace/Strata-data-mistral/` | model files and Strata's data | used in place; do not change or delete files. New files only where a handoff allows it |
| `~/workspace/Strata-data/`, `~/workspace/strata-local-archive/` | the Qwen project's data and archive | read-only |

## GPU use and safety

- **The Human User decides which project uses the GPUs. Giving the Coding Agent the handoff text is his word** (Human User, 2026-12-30): it releases the GPUs for
  this handoff and its budget, and says that his server is off. The Coding Agent then works on its own until the handoff is finished or a stop condition is met. It does
  not ask for a confirmation before the first GPU run or between tasks.
- Before the first GPU run the Coding Agent looks by itself whether an engine or another GPU program is running. Only if there is one: do not stop it, do what needs no GPU, and tell the Human User.
- Budget: up to 30 minutes of GPU time per handoff, runs one after another, never two GPU jobs at once.
- **No cooling breaks between runs** (the Human User, 2026-12-31): the next run starts when the one before has ended and its checks are done. The temperature limit below stays.
- After each GPU run, make the abnormal-state check of `.ai/WORKFLOW.md`, Section 12. On a symptom: no further GPU runs
  in this turn, and report `Stopped (safety)`.
- **Never SIGKILL a GPU process.** Stop it with SIGINT, then SIGTERM. If it survives both, start nothing more and report.
- **Temperature:** sample every card during a GPU run. The limit is the card's own rated one: 110 C hotspot
  on the R9700s (Human User, 2026-12-29). A run up to it is allowed, and the card slows itself down there. End the run with SIGINT and report it when the hotspot
  stays 2 C above that limit for 3 seconds, or the memory reaches its limit (`temp3_crit`). Always report the highest hotspot.
- The tools in `mixed_split/tools/` were written for the Qwen engine. Check that one works with `ncx` before relying on it.
- **Open risk: saved conversation state on AMD.** `ncx` copies its checkpoints from the GPU straight into ordinary
  (pageable) RAM. The Qwen branch replaced this kind of copy with a pinned buffer after the host crash of 19 November,
  where that path was suspected but not proven (`.ai/HARDENING.md` there). This branch carries the same kind of fix
  (`.ai/DIVERGENCE.md`); two 14-turn sessions passed with it (report m0001). Longer runs are still untested: start every
  process with an explicit `--conversation-cache-mib` (`./nano` does), and watch RAM, swap and the kernel log.
  `ncx` turns this cache on by itself (up to 8 GiB) when the option is missing.

## Measuring

The rules for benchmarks, replays, decode phases and J/tok are the Qwen project's. Read them with
`git show release/mixed-split-preview:.ai/PROJECT.md`. In addition, every comparison with Qwen states both builds, the
cards used, the drafter, the context limit and the reasoning setting.

**Terms (Human User, 2026-12-30):** *prefill* for processing the prompt, *decode* for producing the answer. Not "reading" and "writing" any more, in reports,
handoffs, options and tables. Older documents stay as they are.
