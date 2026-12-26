# Handoff 0190

**Created by Claude Fable 5.2** (as Chat AI), 2026-12-26, from a code review of `release/mixed-split-preview` at `92cd7e5`. **Draft until report 0189 is reviewed:** Chat AI or the Human User confirms it, or corrects the plan, before the agent starts. The number assumes 0189 is the handoff before it.

## Tier
1

The change touches vanilla's prompt chunk planning beside a front stage, and whether it is right can only be judged from prompts read on the cards.

## Objective
A study with a working switch: prompts of one chunk are read in several smaller chunks, so the NVIDIA card and the AMD cards read at the same time, and what that is worth on agent work. The report gives the figures the Human User decides the default from. Off by default.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** branch `fable/front-parts-sync` as report 0189 left it (or the release branch, if it was merged), on a new branch `feat/front-prompt-plan`. Not merged by the agent.
- **Nothing here is built or run.** Line numbers are those of `92cd7e5`.
- **What happens today.** A prompt of one chunk passes the cards one after the other: the front stage reads all of it, then each host card. The read ahead across the link (report 0078) only works from the second chunk on. Agent prompts are almost all below one chunk (8K on 1+2, 16K on 1+1; the largest new read in report 0123 was 11.6K), so while they are read at most one card works.
- **Why vanilla's option does not help.** `--prefill-pipe R` plans smaller chunks for a layer split (`Prefill::pipeline_chunk`, `prefill.cpp:3475`), but:
  - `Prefill::stage_count()` (`:3505`) counts local stages only, and `plan_chunk` (`:3511`) returns 0 below two. With one AMD card the option does nothing;
  - `read_part` (`generate.cpp:20921`) plans only when `stages` is not empty: the same;
  - with two AMD cards it plans for two stages, not three.
- **What is known.** Report 0078, 1+2 in the layout of that time: `--prefill-pipe 700` read a 4.9K prompt 27.6% faster (two chunks of 3,328 and 1,792), 16K the same, 32K 5.4% slower. It stayed off because of the 32K loss. Agent sessions were not the benchmark then, and 1+1 could not use it at all.
- **What it can be worth.** Reading is about 7% of an agent session's time on 1+2 (report 0180: 27 of 403 s) and more on the slower setups. A quarter less reading is 1 to 3% of a session, and a shorter wait for the first token after every tool result.

**Design (fixed):**
- A switch `STRATA_MIXED_PF_PLAN`, read once, inside `STRATA_MIXED_SPLIT`. Unset or `0`: today's behaviour, the same chunks bit for bit. `1`: beside a front stage the planner counts the front stage as a stage (`stage_count()` one more when the first local stage has a remote input), `read_part` plans with one local stage too, and **only a segment of at most one chunk is planned**; a longer one is read as today. `all`: vanilla's rule for every length, with the front stage counted.
- The ratio is `--prefill-pipe R`'s, as in vanilla: no new option, nothing learned at run time.
- The chunk a segment was planned in is kept with its checkpoints as vanilla keeps it (`ConvCheckpoint::PromptPlan`, `resume_plan`), so a read that goes on reads in the same chunks.

**To read before writing code** (each can decide the design; say what was found):
- the checkpoint rules with smaller chunks: the tail rule uses the chunk's size (`generate.cpp:15277`), and `pf_snapshot_due` must stay the first stage's rule exactly (a part at the wrong length ends the request);
- the lent buffers and `stream_all_min()`: a chunk below it reads the experts another way, which matters where the AMD card does not hold all of them (1+1 at 16 GB);
- `single_chunk`, the layer-major walk and the CPU share for a planned read (vanilla: "a read the pipe chunked takes no CPU share");
- the drafter's prompt rows with one host card, which go through the row buffer the chunk came in (`MixedSplitDrafter::prefill`), and item 5 of handoff 0189 beside smaller chunks.

## Tasks
1. Read the four points above; then the switch, built in `out/handoff-0190/` with both engines; `check_off_is_vanilla.py`; `pytest mixed_split/tests`; the CPU tests.
2. **Unchanged when off:** with the switch unset, the engine's log of the chunks it reads (`strata trace: prompt chunk`) for one 4K and one 32K prompt is the same as on the starting commit.
3. **Tokens:** on `12`, three probes as `.ai/RC.md` describes (64 tokens, greedy, top-5 logprobs) after prompts of about 2K, 6K and 12K new tokens, switch `1` with R 2000 against off: equal, or a near-tie by RC's rule. Smaller chunks change rounding, so "equal" is not required.
4. **Runs (fixed plan).** Setups `12`, `11-32` and `11-16` as handoff 0188's. The slice is `session-0156b` late (`--start 110 --limit 73 --as-live --length own --sampling recorded`). Per setup, in this order: off, `1` with `--prefill-pipe 700`, `1` with `--prefill-pipe 2000`, off. Twelve replays.
5. **Long prompts:** one quick bench `--think --long 64k,128k` per setup with `1` and the better R of task 4 (by that setup's reading time), and the log line that shows no segment above one chunk was planned.

## Constraints
- Every engine change inside `#if defined(STRATA_MIXED_SPLIT)`; vanilla's `pipeline_chunk` and its cost rule are used as they are.
- No new config keys; setup and the defaults are not changed.
- No run is added or repeated because of a result. A setup within about 3% of its reference is reported as undecided.
- If the reading in task 1 shows the design needs more than the switch (a change to vanilla's planning outside the guard, or to the checkpoint rules), stop there and report: that is a decision for the Human User.

## Hardware Test Budget
150 minutes (above the default; agreed with the Human User before the start). Expected: tokens 10, replays 110, quick benches 25.

## Completion Criteria
- The switch is in the tree, off by default, and task 2 shows today's chunks with it off.
- Tasks 3 to 5 done, or where it stopped and why.
- A recommendation per setup: on with which R, or off, with the figures behind it.

## Reporting
- What the four points of the reading showed, and any decision taken inside the design.
- Per setup and variant: "Prompts, average of all, tok/s" with the reading time in seconds; the reading time split by new tokens per request (under 1K, 1K to 4K, 4K and more); the chunks the planner chose for a few typical lengths.
- Thinking and tool calls in tok/s (they should not move), never one overall decode value; session time and speedup from `replay_session.py summary ... --ref` with the first `off` run as the reference; the two `off` runs beside each other as the drift.
- 64K and 128K from task 5 beside report 0174's figures for the same setups.
- Expert slots held and CPU load per setup for `11-16`, where smaller chunks may cost more streaming.
- Prompt mismatches, failed requests, checkpoint errors, non-finite events, pauses, after-run checks.
- Numbers only; no home paths, host or user names.
