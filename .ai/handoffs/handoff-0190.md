# Handoff 0190

**Created by Claude Fable 5.2** (as Chat AI), 2026-12-26. **Changed on the same day by Claude Opus 5.6** (as Chat AI) after report 0189: the reading is done, the switch is written, and the runs are fewer. The first version is in commit `ed825bd11`.

## Tier
2

## Objective
Prompts of one chunk are read in several smaller chunks, so that the NVIDIA card and the AMD cards read at the same time. Build it, and measure what it is worth for new tokens behind a long conversation, and in one agent session. Off by default; the report gives the figures the Human User decides the default from.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `feat/front-prompt-plan` (from `release/mixed-split-preview` with report 0189's changes). Not merged by the agent. The Human User wants it now, before handoff 0188, which stays on hold.
- **What happens today.** A prompt of one chunk (up to 8K tokens on 1+2, 16K on 1+1) passes the cards one after the other. The read ahead across the link starts with the second chunk. Agent prompts are almost all below one chunk.
- **What it can be worth.** In the live sessions of report 0187 reading took 19 to 34 s of 10 minutes, and roughly half of that was in reads of 1,000 new tokens and more; shorter ones are not cut. A quarter off those is **about half a percent of a session.** More noticeable is the wait after a long tool result: about 3 s for reads of 4,000 tokens and more.
- **Checked without a GPU:** `mixed_split_tests`, `pytest mixed_split/tests` (167), `check_off_is_vanilla.py` (13 of 13), `generate.cpp` against the CUDA headers with and without `STRATA_MIXED_SPLIT`, the runner with a stand-in server. **No engine was built, nothing ran on the cards.**

### The switch
`STRATA_MIXED_PF_PLAN=R`, read inside `STRATA_MIXED_SPLIT`; unset or `0`: today's chunks. Vanilla's rule (`Prefill::pipeline_chunk`) picks the chunk with the front stage counted as a stage; R is what a chunk costs whatever its length, in tokens. `@FILE`: the number is read from FILE at every request, for the comparison on one server.
Only a segment of at most one chunk is planned.

**Different from the first version, and why:**
- **R is the switch's own value, not `--prefill-pipe`'s.** That option also plans the long segments, inside `Prefill::run_impl`; leaving them as today would have needed a second change there. `stage_count()` stays as it is, because the layer-major rule uses it too.
- **1+1 lends its buffers for the planned chunk.** The buffers of one AMD card are laid out for exactly the segment to read. A layout for the whole segment has no room for a smaller chunk below the stream floor, and `run_impl` then ends the request (`layout_reads_in` checks this now; if it does not fit, the segment is read as today).
- **The variants are compared on one server,** with the same texts, instead of in twelve replays.

**What the four points of the reading showed:**
- **Checkpoints:** the host and the front stage judge by the same chunk size (`pf_snapshot_due` gets the chunk that ends there), so smaller chunks keep them in step. A checkpoint inside a planned segment does not keep the plan; what goes on from it is planned on its own length.
- **Buffers and stream floor:** see above. Where the AMD card does not hold all experts (1+1, above all at 16 GB), every chunk may stream them again: that is what the runs have to show.
- **CPU share:** with two AMD cards a planned read takes none, as vanilla's rule says (on 1+2 all experts are on the cards anyway). With one it stays as today.
- **The drafter's prompt rows** go through the buffer their chunk came in, as they do today from the second chunk on. Report 0189's item 5 is removed and plays no part.

## Tasks
1. The CPU checks here: the seam library's `ctest`, `python3 -m pytest mixed_split/tests` (167), `python3 mixed_split/tools/check_off_is_vanilla.py`.
2. **Build both engines** into `out/handoff-0190/hip` and `out/handoff-0190/cuda` with the options of handoff 0189's builds. A compile error in the changed lines may be fixed if the fix does not change what the code does; name it. Anything else: stop and report.
3. `python3 .ai/runs/0190-runner.py configs out/handoff-0190/hip/strata out/handoff-0190/cuda/strata`. Exit 3: stop and report.
4. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0190-runner.py series` (`touch out/handoff-0190/stop` ends it after the current run; never `systemctl stop`). In this order:
   - **`probe-12`, `probe-11-32`, `probe-11-16`:** one server each; 1,000 to 7,500 new tokens (1+1 also 12,000) behind 50K, as today and with R 300, 700 and 2,000, five rounds, the first not counted. The conversation cache is off there, so that every text is really read.
   - **`12-off`, `12-on`, `11-32-off`, `11-32-on`:** the first live C++ session of report 0183 (`live-1`), `--as-live --length own --sampling recorded`, as today and with the R that setup's probe chose. **The choice is the script's** (the rule is at the top of `0190-probe.py`); if it chooses "as today", that setup's two replays are left out.
5. After `probe-12`: its engine log has lines "mixed split: N prompt tokens in C-token chunks". If not, touch the stop file and report.
6. `python3 .ai/runs/0190-runner.py tables > out/handoff-0190/tables.md`, then the report.
- **A run that fails** ends the series: report. Nothing is repeated or added because of a result.

## Constraints
- Every engine change stays inside `#if defined(STRATA_MIXED_SPLIT)`; vanilla's `pipeline_chunk` is used as it is. Setup and the defaults are not changed.
- **Never delete `out/handoff-0176/clone`.** Nothing in `out/` is deleted.

## Hardware Test Budget
100 minutes, above the default of 30. Expected: about 75 (probes 25, replays 50). The builds are not counted.

## Completion Criteria
- Both engines built, the three probes done, the replays done or left out by the rule; or where it stopped and why.

## Reporting
- Per setup the probe's table: seconds per size and variant with range, codes right, answers equal to today's, the chunks used, the choice. Smaller chunks change rounding, so an answer may differ; a wrong code that today's reading has right is a fault and comes first in the report.
- **Power (the Human User, 2026-12-26: "if the results are close i would inspect power/engery. we are aiming at higher utilization so we want higher power draw"):** the tables give W and J for the same texts, by card, and W and J per 1,000 new tokens in the replays' longer reads. Where the times are within 3%, say what the power shows: more W at the same J means the cards wait less, more W with as much more J means extra work and not a faster read. The choice of the ratio stays the script's, by time.
- The replays: "Prompts, average of all, tok/s" with the reading seconds, the reads by size, thinking and tool calls (they should not move), never one overall decode value. A difference within about 3% is undecided.
- A recommendation per setup: on with which R, or off.
- Compile fixes, prompt mismatches, failed requests, checkpoint errors, non-finite events, pauses, after-run checks.
- Numbers only; no home paths, host or user names.
