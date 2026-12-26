# Handoff 0189

**Created by Claude Fable 5.2** (as Chat AI), 2026-12-26, from a code review of `release/mixed-split-preview` at `92cd7e5`. **Changed on the same day by Claude Opus 5.6** (as Chat AI): the engine's part is written too, so what is left is to build, run and report. The first version is commit `c2386d166`.

## Tier
2

## Second part (2026-12-26, after 8 of 24 runs): start here
The first eight runs are done and stay valid. What stopped the series and what is different now, from the engine logs of `e-old` and `c11-old-1`:
- **The borrow test shared too little.** Both conversations were kept, but the first one's first checkpoint was at token 26,314 (one card reads 39,470 tokens in three equal chunks), and the last request shared only about 23,000. The new test, `e2`, shares about 39,000 of 67,000 tokens. It fails with exit 4 if nothing is
  reused, so it cannot pass without testing anything.
- **`c11-old-1` did not get its RAM.** Linux refused the front stage the 40.9 GB shared arena with "Cannot allocate memory", and gave the same memory to the host in the same start. After the 1+2 runs the RAM was full of the model file's cache, and the system swapped (assumption: Linux ends such a request when it has to swap).
  - The **new engines** ask again, up to five times, two seconds apart (`expert_source.cpp`, inside `STRATA_MIXED_SPLIT`).
  - The **runner** drops the model files from the file cache before each start (`posix_fadvise`, read-only, no special rights), so the old engines start too. Only `d11-skip` starts without that, right after 1+2: it shows whether the new engines manage alone.

**Do now:**
1. `python3 -m pytest mixed_split/tests` (167) and `check_off_is_vanilla.py` (13 of 13).
2. Build both engines again in the same two folders (one source file changed); the rest of task 2 as before.
3. Task 3: `0189-configs.py`. The plan now has 28 lines: the 8 done runs, which the series skips, and 20 others: `e2` (4), `c11` (3), `t12` (2), `d12` (6), `d11` (2), `n12` (2), `a-pw1`.
4. Tasks 4 and 6 as before; the folder of `c11-old-1` stays as it is.
5. The report: complete `report-0189.md`; name the commits of both builds. `c12-new` and `b-spread` ran on the first build; the change since then only concerns the start.

GPU time for this part: up to 100 minutes, expected about 75. Where the text below differs from this section, this section counts.

## Objective
Build both engines from branch `fable/front-parts-sync`, and check and measure six changes on the cards:

1. The front stage keeps a checkpoint's part exactly as long as the host keeps the checkpoint.
2. The front stage no longer hashes the whole conversation once per part at every checkpoint.
3. `--pipeline-windows 1` starts with the drafter on the front stage.
4. A `Drop` no longer cancels a prompt chunk read ahead (tested on the CPU; no run of its own).
5. The host no longer copies and sends the drafter's prompt rows for chunks its window never reads.
6. With a front stage the host no longer borrows a prefix from a parked conversation.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of `fable/front-parts-sync`; work goes on there. The agent does not merge it. The Human User wants it now, before handoff 0188, which stays on hold.
- **Checked so far, without a GPU:** `mixed_split_tests`, `pytest mixed_split/tests` (167), `check_off_is_vanilla.py` (13 of 13), and `generate.cpp` passes the compiler's check with and without `STRATA_MIXED_SPLIT` against the CUDA headers. **No engine was built and nothing ran on the cards.** The HIP build is entirely unchecked.
- **Old engines:** `out/handoff-0176/clone` (`engine/strata`, `engine-front/strata`). The engine source did not change between them and this branch except for these six points. **Never delete that folder:** the Human User's daily configuration uses it.

### What each change does
- **1. Checkpoint parts.** The front stage chose for itself which part to drop, by the least-recently-used rule. With `--prompt-cache-spread` or a pinned prefix the host follows another rule, so a part could be gone that the host still needed; the restore then ended the engine ("no checkpoint at N tokens is kept here").
  Now every Snapshot carries the host's list (`HostCheckpoints`), and the front stage keeps those parts of the conversation and no others. Setup's configurations do not use the spread option.
  **Changed from the first version's design:** with two AMD cards the first card's thread sends the list while the last card's thread changes the checkpoints, and a checkpoint on its way through the cards is not among the stored ones yet. The list therefore has a lock of its own and names those too (`test_host_checkpoints`
  shows what the simple list would lose). If the front stage ever lacks a part the host lists, it says so at once: "no part of it is kept here".
- **2. Hashing.** 36 ms per checkpoint before, 0.1 ms after, at 242K tokens and 32 parts, timed on a CPU with the header alone.
- **3. `--pipeline-windows 1`.** The front stage loaded the drafter for 8 rows whenever the option was above 0, the host expects 8 only for 2. Both use the host's rule now.
- **5. Prompt rows.** 40 KiB a token, 320 MiB per 8K chunk. The front stage tells the host the drafter's window; a chunk that ends before it begins stays on the AMD card. For a 128K prompt on 1+2 that is 13 of 16 chunks. Estimate: 2 to 5% of the reading time from 64K on. `STRATA_MIXED_DRAFT_ROWS_ALL=1` sends every chunk, as before.
- **6. A borrowed prefix, 1+1 only.** The host can start a request from a checkpoint inside a parked conversation and leave that one parked. No call told the front stage, so its layers' K/V below the checkpoint stayed those of the conversation before, without an error. Read in the code by both Chat AIs, not observed yet; run e looks for it.
  Now the parked conversation is taken whole, which the front stage follows. The cost: the other conversation reads part of its prompt again when it comes back.

## Tasks
1. **The CPU checks here:** `cmake -S mixed_split -B out/handoff-0189/ms -DCMAKE_BUILD_TYPE=Release`, build, `ctest`; `python3 -m pytest mixed_split/tests` (167); `python3 mixed_split/tools/check_off_is_vanilla.py`.
2. **Build both engines** into `out/handoff-0189/hip` and `out/handoff-0189/cuda` with the options of `docs/MIXED_SPLIT.md`, the same ones as in the `CMakeCache.txt` files of the old engines; name any difference. A compile error in the changed lines may be fixed if the fix does not change what the code does; name it in the report. Anything else: stop and report.
3. `python3 .ai/runs/0189-configs.py out/handoff-0189/hip/strata out/handoff-0189/cuda/strata` writes the configurations and `plan.txt` (24 runs) and prints them. Exit 3: stop and report.
   - **Second start (2026-12-26).** The first one stopped here before any GPU run: the script asked for `STRATA_MIXED_FRONT_DRAFTER=1` in report 0174's 1+1 file, which has `STRATA_MTP_STAGE0=1` instead. With one AMD card both put the drafter on the 4070 (report 0175 lists the difference). The file was right, the check was wrong;
     it accepts both now. The runs use the tested file as it is.
   - **Tasks 1 and 2 are done and stay valid:** the engine source did not change since. Do not build again.
   - The script also compares which library files the old and the new engines load, because the new HIP build has a search path of its own (`CMAKE_BUILD_RPATH`). If they differ, it stops with exit 3 and names them.
4. **The runs,** detached in a transient user service with the user's `PATH`: `python3 .ai/runs/0189-runner.py series`. The service must not be stopped with `systemctl stop`; `touch out/handoff-0189/stop` ends the series after the current run. In this order:
   - **e** (4 starts of `11-32`, `0189-borrow.py`): conversation A, conversation X, then a request that begins with A up to a checkpoint that is not its last; the same request on a fresh server. Old and new engines.
   - **b** (`12` with `--prompt-cache-spread`, traced): one replay; the front stage's parts beside the host's list.
   - **c** (`12` and `11-32`, each old, new, old, untraced) and two traced replays (`12`, old and new). All replays: `session-0156b` late, `--as-live --length own --sampling recorded`.
   - **d** (quick bench `--think --long 64k,128k --runs 1`): on `12` three fresh starts each with and without the rows, alternating; one start each on `11-32`; two traced starts on `12` for the counters.
   - **a** (`11-32` with `--pipeline-windows 1`): one start and one short question. It is last because it may refuse to start; that is a result, not a reason to go on looking.
5. After the first replay (`b-spread`): its engine log has checkpoint lines with "the host lists N, here N", and no "no part of it is kept here".
6. `python3 .ai/runs/0189-compare.py > out/handoff-0189/tables.md`, then the report.
- **A run that fails:** the series stops there. If its after-run check is not normal: no further GPU runs, report. If it is normal: report too, except for `a-pw1`. No run is repeated or added because of a result.

## Constraints
- Every engine change stays inside `#if defined(STRATA_MIXED_SPLIT)`; `check_off_is_vanilla.py` passes at the end too.
- Setup, the defaults and the user documentation are not changed here.
- Nothing in `out/` is deleted.

## Hardware Test Budget
130 minutes, above the default of 30. Expected: about 105 (e 8, b 7, c 56, d 30, a 2). The builds are not counted.

## Completion Criteria
- The CPU checks pass on the test machine, both engines build, all 24 runs are done (`a-pw1` ready or refused); or where it stopped and why.

## Reporting
- **First, item 6:** did the old engines say "borrowed", and were their codes and tokens the fresh server's? And the new ones? If the old engines answer correctly although they borrowed, say so plainly: the fault would then be smaller than read.
- **Item 1:** here minus listed over all lists of `b-spread` and `t12-new` (it has to be 0), parts let go, missing parts.
- **Item 2:** "other session" time per call on both sides, old against new, traced.
- **Run c:** per setup old, new, old: thinking, tool calls, "Prompts, average of all, tok/s" with the reading seconds. Never one overall decode value. A difference within the distance of the two old runs, or within 3%, is undecided.
- **Item 5:** prompt tok/s at 64K and 128K with and without the rows, median and range; drafts accepted in both; the two counters, which have to be equal.
- **Item 3:** ready and answered, or the line that refused.
- Compile fixes, prompt mismatches, failed requests, non-finite events, link errors, pauses, after-run checks.
- Numbers only; no home paths, host or user names.
