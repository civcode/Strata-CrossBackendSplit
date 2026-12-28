# Status: Mistral split

Turn holder: **Coding Agent, handoff m0005** on `mistral/m4-mixed-cards`.

**The goal since 2026-12-28 (the Human User):** a quiet setup with an even load and little RAM, at about the speed of one R9700. Speed alone does
not justify the split (report m0003). **Order:** m0005 (4070 + one R9700, then all three cards), then cuts for even load, then daily use,
then a decision on overlapped reading (M5). M6 and M7 wait. **Handoff m0004 is skipped on his word;** its session check is part of m0005.

**Report m0001 (2026-12-28): passed.** IQ3_XXS and IQ3_S are intact. HIP and CUDA build without changes, with and without the split. On
one R9700, IQ3_XXS answers through the Strata server with drafting (127 to 137 tok/s, single runs), golden files repeat, and two sessions
with checkpoints are identical. The 4070 answers.

**Report m0002 (2026-12-28): passed, M1 is done.** The split on two R9700s gives the bytes of one process at cuts 19, 20 and 22, with IQ2_XS
and without drafting. Two processes need about 3.3 GiB of RAM. **Ceiling test:** with all experts on the card (IQ2_XS) one R9700 writes only 7 to 17%
faster than IQ3_XXS does with 83% of them there, and reads a long document more slowly. The roadmap calls this case "little gain from
full VRAM: reconsider at gate 1". That comparison also had different prompt chunk
sizes in it (report m0003).

**Report m0003 (2026-12-28): passed, M2 is done.** Drafting, the server and a lost worker work on two R9700s, and at equal settings every
answer is that of one card. **Two cards against one, same answers:** IQ3_XXS writes 5% and IQ3_S 4% faster, about the spread between runs;
both read a 21,240-token document 21 to 24% faster. The hand-off costs 0.05 ms per window: each card simply waits while the other
works (8.5 and 10.3 ms). The split frees about 30 GiB of RAM. IQ2_XS, which fits one card, writes about 10% slower in the split.

- **Comparing one card with a split needs equal settings on the one card:** `--tmax 2048 --kv bf16`, and `NCX_PP_CHUNK=0` when not all
  experts are on it. Otherwise long prompts are read in other chunks and the answers differ. This applies to m0004 and m0005, too.
- **More speed needs both cards working at once:** reading (M5) at most about 1.7 times as fast by the measured stage times; writing (M7) is uncertain.

**Gate 1** stays the Human User's: his own agent tasks on Nano and on Qwen, each on one R9700. Under way.

| Branch, each built on the one before | Content | Handoff |
| --- | --- | --- |
| `mistral/m0-pinned-checkpoints` | upstream 0.2.44 with pinned copies of saved state on AMD | m0001: model check, builds, first tests |
| `mistral/m1-exact-cut` | layer ranges, row hand-off, worker and host | m0002 |
| `mistral/m2-serving` | draft windows, server, failures, time records | m0003 |
| `mistral/m3-sessions` | checkpoints on every stage | m0004 skipped, checked in m0005 |
| `mistral/m4-mixed-cards` | planner, setup and comparison tools | m0005 |

- **From m0002 on, all work and all handoffs are on `mistral/m4-mixed-cards`,** which contains the other branches and is already built. The milestones are still checked one after another. If a result is wrong, the branch of that milestone can be built alone to narrow it down.
- `mistral/m0-pinned-checkpoints` is in `feat/mistral-split`. The rest follows as a whole from `mistral/m4-mixed-cards`, because that is the build that was tested, once M3 has passed.
- **Checked without a GPU:** the full CUDA build of M1 links; every branch compiles for sm_89 and type-checks for gfx1201 (HIP 5.7 headers); with a stand-in for the GPU runtime, two to four real processes give the results of one on a toy model (`mixed_split/tests/fake_gpu`).
- **Never run anywhere:** long sessions in a split, a CUDA and a HIP process together.
- M5 to M7 are not started. Their order follows from the M4 measurements.
- **RAM in a split:** a stage must hold all its experts on its card, and then `ncx` makes no copy of them in RAM. The 25 to 30 GiB pinned in m0001 belong to a card that holds only a part. Measured in m0002.
- **Last known-good on the hardware:** the split on two R9700s with server and drafting, `c156e49c4` (report m0003); one process with server and drafting, `0b5104e45` (report m0001).
