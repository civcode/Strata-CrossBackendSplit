# Status: Mistral split

Turn holder: **Coding Agent, handoff m0002** on `mistral/m4-mixed-cards`.

**Report m0001 (2026-12-28): passed.** IQ3_XXS and IQ3_S are intact. HIP and CUDA build without changes, with and without the split. On
one R9700, IQ3_XXS answers through the Strata server with drafting (127 to 137 tok/s, single runs), golden files repeat, and two sessions
with checkpoints are identical. The 4070 answers. **The split itself has not run on a card yet.**

**Gate 1** stays the Human User's: his own agent tasks on Nano and on Qwen, each on one R9700. Possible now.

| Branch, each built on the one before | Content | Handoff |
| --- | --- | --- |
| `mistral/m0-pinned-checkpoints` | upstream 0.2.44 with pinned copies of saved state on AMD | m0001: model check, builds, first tests |
| `mistral/m1-exact-cut` | layer ranges, row hand-off, worker and host | m0002 |
| `mistral/m2-serving` | draft windows, server, failures, time records | m0003 |
| `mistral/m3-sessions` | checkpoints on every stage | m0004 |
| `mistral/m4-mixed-cards` | planner, setup and comparison tools | m0005 |

- **From m0002 on, all work and all handoffs are on `mistral/m4-mixed-cards`,** which contains the other branches and is already built. The milestones are still checked one after another. If a result is wrong, the branch of that milestone can be built alone to narrow it down.
- `mistral/m0-pinned-checkpoints` is in `feat/mistral-split`. The others follow after their check has passed.
- **Checked without a GPU:** the full CUDA build of M1 links; every branch compiles for sm_89 and type-checks for gfx1201 (HIP 5.7 headers); with a stand-in for the GPU runtime, two to four real processes give the results of one on a toy model (`mixed_split/tests/fake_gpu`).
- **Never run anywhere:** the split on a card, the DMTP5 drafter in a split, a CUDA and a HIP process together.
- M5 to M7 are not started. Their order follows from the M4 measurements.
- **RAM in a split:** a stage must hold all its experts on its card, and then `ncx` makes no copy of them in RAM. The 25 to 30 GiB pinned in m0001 belong to a card that holds only a part. From reading the code; m0002 measures it.
- **Last known-good on the hardware:** one process, `0b5104e45` (report m0001).
