# Status: Mistral split

Turn holder: **the Human User.** Code for the preparation and M1 to M4 is written. **None of it has run on a GPU.**

**Decides next:** M0 (handoff m0001) says whether the split is continued.

| Branch, each built on the one before | Content | Handoff |
| --- | --- | --- |
| `mistral/m0-pinned-checkpoints` | upstream 0.2.44 with pinned copies of saved state on AMD | m0001 |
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
