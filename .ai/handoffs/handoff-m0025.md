# Handoff m0025: Strata 0.2.47 under the split (M9)

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
1

## Objective
Build the split on Strata 0.2.47, show that it answers as one process does, and measure it against the baseline of report m0024. The daily `draft` builds stay as they are.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`, `git fetch origin`, a clean `git status`, `git pull --ff-only`. No new worktree.
- **The branch also brings the new server** (`terminal/`). From the checkout on, the Human User's `./nano` runs the old engines with the new server. Task 2 tests that first. If it fails, go back to `mistral/m8-drafter-place` at once and report.
- **New for the split in 0.2.47:**
  - **Spare card memory:** an AMD card keeps a second copy of the experts' second matrix in another order, if memory is left (about 0.8 GiB per layer with experts, 1.5 GiB stay free). The log says `hip-colw2: N/M MoE layers`. `NCX_W2_COLSKIP=0` switches it off. Upstream calls it lossless.
  - **Wide windows:** text copied from the conversation or a prediction is checked in windows of up to 32 rows instead of 8. The log says `E9_WIDE_VERIFY`. `NCX_SPEC_WIDE_T=8` switches it off. With `--overlap-mtp on` the limit stays 8.
  - **A stage's attention cache stays on its card, allocated in full at the start,** as before. Upstream can now stream it from RAM; the split switches that off. The log must not say `streamed DSA KV ON`.
  - **Other numbers are expected:** upstream corrected a calculation on AMD (#11836) and reads prompts with new kernels. Answers may differ from the `draft` builds. They must not differ between one process and the split of the new builds.
- **Checked without a card:** both compilers, option off equals upstream 0.2.47 plus the pinned copies, and the stand-in suite with the real processes. The HIP kernels were not compiled to machine code.

## Tasks
1. **Builds** as in handoff m0015, into the new folders `build-ncx-hip-v47` and `build-ncx-cuda-v47`. The same `build` in both, protocol 12. Then `python3 mixed_split/tools/check_off_is_upstream.py`, `test_nano.py`, `test_ncx_tools.py`, `ctest`, and the stand-in suite.
2. **The old engines with the new server:** `./nano triple-256k --port 8090` (that is `draft`): one short request, one with a tool call, one picture, Ctrl+C.
3. **Correctness on the cards** (`--build v47`, temperature 0):
   - `ident2` and `spec2` with IQ2_XS on two R9700s against one R9700, as in report m0003 (equal settings on both sides)
   - `triple-256k`: `ncx_session.py`, 14 turns, drafting on against off: identical
   - the coding request of m0018: `NCX_SPEC_WIDE_T=8` against the default, and `NCX_W2_COLSKIP=0` against the default: identical, each pair with the same cards and layers
   - `--overlap-mtp on` against off, and `--drafter 4070` against the last card, both sides with `NCX_R4_EXPERTS=0`: identical
   - one picture; two chats in turn; Ctrl+C while it writes
4. **Speed against m0024:** `ncx_writing_speed.py` as in its task 2, for `triple-256k` with `draft`, `v47`, `v47` with `NCX_W2_COLSKIP=0`, and `draft` again; then `--fast --layers 13,15,12` with `v47` (the layers `--fast` had in m0024; since then it has 14+14+12 again, as in m0022 and m0023). And reading: the 102,850-token prompt of m0012, `draft` against `v47`, three times each.
5. **The C++ replay** of m0024's task 3 with `v47`, `triple-256k`, with `system_probe.py`. Add up the `MTP_STATS` of the run (`ncx_writing_speed.py log`): tokens per window, and how many windows were wide.

**If task 3 finds a difference:** stop there, no speed runs. Name the first token that differs and which pair it was.

## Constraints
- One GPU job at a time; the Human User's server must be off: ask him, do not stop it. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- No older build is deleted or rebuilt, and `nano`'s default stays `draft`.
- Compile errors in HIP code may be corrected if the correction is small and inside `#if defined(STRATA_MIXED_SPLIT)`. Errors in upstream's own code: report them.

## Hardware Test Budget
75 minutes. Builds and task 1 do not count. If time runs short, leave out task 5, then `--fast` in task 4.

## Completion Criteria
Tasks 1 to 5, or a difference in an answer, or a kernel message.

## Reporting
1. **First sentence:** may `v47` become the daily build, yes or no, and why.
2. **Memory per card at readiness,** `draft` and `v47`, with the `hip-colw2` line of each R9700.
3. **Task 3** as a table: pair, identical or not.
4. **Task 4** as one table against m0024: tok/s, tokens per window and ms per window by length and temperature; reading in tok/s. What do the spare memory and the wide windows bring?
5. **Task 5** beside m0024: thinking and tool calls in tok/s, reading time, power, hotspot, fan in RPM and percent per card.
6. The abnormal-state check with the kernel log.

No home paths, host or user names in the report.
