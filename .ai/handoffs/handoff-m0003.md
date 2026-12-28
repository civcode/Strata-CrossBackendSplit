# Handoff m0003: drafting, the server, and what the split brings

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28, after report m0002. Replaces the first version, which was never started.

## Tier
2

## Objective
The split on two R9700s writes with drafts, answers through the Strata server like one process, and handles a failing worker (milestone M2). Then the number that decides how the project goes on: the same model and answers on one R9700 and on two.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m4-mixed-cards`. The builds of m0001 are current: no engine file has changed. `build-ncx-hip/strata-nemochonk` is the plain engine, `build-ncx-hip-split/strata-nemochonk` the split.
- Report m0002: plain steps and prompts are byte-identical at three cuts. **The DMTP5 drafter has never run in a split.** It runs on the host only.
- With the stand-in for the GPU runtime, a lost and a stuck worker end the request and the host.
- This build has the checkpoints of M3, so a follow-up should keep its tokens. The long sessions come in m0004.
- m0002 compared two *different* models (IQ2_XS writes 7 to 17% faster than IQ3_XXS on one card). Task 5 compares the *same* model on one and on two cards.
- `NCX_SPLIT_TIME=1` prints `[split]` lines: how long each stage worked, and how long the host waited for it.

## Tasks

### 1. Drafting with fixed windows
IQ2_XS, with `C`, `M`, `D`, `E` and the prompts file as in m0002, `O=out/handoff-m0003`, host on card 1, `S="--front-exe $E --front-layers 20 --front-gpu 0"`:
```bash
$E ident2 $C $S --dmtp5 $D --first-prompt 1 --gen 200 > $O/ident2-split.txt 2> $O/ident2-split.log
$E spec2  $C $S --dmtp5 $D --gen 256 > $O/spec2-split.txt 2> $O/spec2-split.log
```
Expected: `0 rows differ`, outputs identical for 4 of 4 prompts, and the same number of windows and cycles as `ident2-one.txt` and `spec2-one.txt` in `out/handoff-m0002/`.

### 2. Configs for the server
`BASE` is the one-card config of that model from m0002; for IQ3_S, copy one and change `--model`.
```bash
python3 mixed_split/tools/ncx_mixed_setup.py config BASE.json $O/split-<build>.json --stage $E:0 --stage $E:1 --ctx 131072
python3 mixed_split/tools/ncx_check_launch.py $O/split-<build>.json
```
Make one for IQ2_XS, IQ3_XXS and IQ3_S, with the cards free. Keep the table of cuts it prints. After each start, check the log with `--log LOG`, too. One server at a time.

### 3. The same answers through the server
IQ2_XS on the split, temperature 0, the three requests of m0002 (code, document, follow-up). Expected: the same text as on one card in m0002, or at least the same lengths (2,095, 584 and 403 tokens) if the text was not kept. Then a sampled request, one stopped in the middle, and a short one after it. If an answer differs, find the first token that differs and check whether one card alone repeats its answer, before anything else.

### 4. A lost worker
During an answer, send SIGTERM to the `front-stage` process. Expected: the request fails with a message, the host ends, no process stays. Then a normal start and one request.

### 5. One card against two
Only if tasks 1 to 4 are as expected. The three requests of m0002, temperature 0, drafting on, 131,072 context, a fresh server per run, `NCX_SPLIT_TIME=1` in the split's `env`:

| Order | Build | Cards |
| --- | --- | --- |
| 1, 3 | IQ3_XXS | split on two R9700s |
| 2, 4 | IQ3_XXS | one R9700, plain engine |
| 5 | IQ3_S | split on two R9700s |
| 6 | IQ3_S | one R9700, plain engine |

Per request: prompt and answer tokens, both speeds, drafts accepted; for the split, the `[split]` lines. **Compare speeds only where the answers are the same.** If they are not, say from which token on they differ, and give the time per window instead. Lowest available RAM per run.

## Constraints
- Never SIGKILL a GPU process. A worker that does not end is reported with its PID.
- Swap growth while a model loads is only recorded. More than 64 MiB after `READY`, or less than 8 GiB of available RAM, ends the run.
- Nothing is tuned in this handoff. A slower split is a finding, not a failure.
- Nothing under `~/data/models` is changed or deleted.

## Hardware Test Budget
45 minutes.

## Completion Criteria
Tasks 1 to 4 as expected, with accepted drafts in the split; the table of task 5.

## Reporting
1. **Drafting:** the `ident2` and `spec2` summaries beside those of one card.
2. **Server:** same answers or not, the sampled and the stopped request, the lost worker.
3. **One card against two:** the table, and in one line each for IQ3_XXS and IQ3_S: percent faster or slower when writing and reading.
4. **Where the time goes** in one window of the split: first stage, second stage, waiting and copies, drafting.
5. **Abnormal-state check,** and corrections if there were any.
6. **Recommendation** in at most five lines: what would make the split faster, judged by point 4.

No home paths, host or user names in the report.
