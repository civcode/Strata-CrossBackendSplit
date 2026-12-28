# Status: Mistral split

Turn holder: **Coding Agent, handoff m0001** (rewritten 2026-12-28 before it was started). Code for the preparation and M1 to M4 is
written. **None of it has run on a GPU.**

**Next, handoff m0002 (to be revised after report m0001):** the IQ2_XS baseline on one R9700, the exact cut on two (M1), and the ceiling
test. It needs IQ2_XS (31.1 GB): neither IQ3_XXS nor IQ3_S fits completely on one card, so they cannot serve as the exact reference.

**Gate 1** stays the Human User's: his own agent tasks on Nano and on Qwen, each on one R9700. Possible once m0001 has passed.

| Branch, each built on the one before | Content | Handoff |
| --- | --- | --- |
| `mistral/m0-pinned-checkpoints` | upstream 0.2.44 with pinned copies of saved state on AMD | m0001: model check, builds, first tests |
| `mistral/m1-exact-cut` | layer ranges, row hand-off, worker and host | m0002 |
| `mistral/m2-serving` | draft windows, server, failures, time records | m0003 |
| `mistral/m3-sessions` | checkpoints on every stage | m0004 |
| `mistral/m4-mixed-cards` | planner, setup and comparison tools | m0005 |

- The handoffs are on their branches. Work through them in order; a branch comes into `feat/mistral-split` only after its check has passed.
- A fix goes into the earliest branch it belongs to and is then merged forward.
- **Checked without a GPU:** the full CUDA build of M1 links; every branch compiles for sm_89 and type-checks for gfx1201 (HIP 5.7 headers); with a stand-in for the GPU runtime, two to four real processes give the results of one on a toy model (`mixed_split/tests/fake_gpu`).
- **Never run anywhere:** the HIP build, the DMTP5 drafter in a split, a CUDA and a HIP process together.
- M5 to M7 are not started. Their order follows from the M4 measurements.
- **Last known-good on the hardware:** none on this project.
