# Handoff m0002: the baseline, and the split on two R9700s

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-28, after report m0001. Replaces the first version, which was never started.

## Tier
2

## Objective
Two `ncx` processes on two R9700s give exactly the numbers of one process with IQ2_XS: prompts and plain steps, no drafting, no server. This is the first run of the split on real cards (milestone M1).

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** `git fetch origin`, a clean `git status`, `git switch mistral/m4-mixed-cards`, `git pull --ff-only`. All further handoffs stay on this branch: it contains M1 to M4 and was built in m0001.
- No engine file changed since the builds of m0001, so nothing needs building: `build-ncx-hip` is the reference (no split compiled in), `build-ncx-hip-split` the split. Build again as in m0001 only if one is missing.
- IQ2_XS is the only recommended build that fits completely on one R9700. Only then is one process an exact reference.
- With the stand-in for the GPU runtime, two to four processes gave byte-identical results at every cut of a toy model. On a card it has never run.
- **RAM:** a stage holds all its experts on its card, and then `ncx` makes no copy of them in RAM. So two processes should need far less than the 25 GiB that one pinned in m0001. That is from reading the code: task 3 measures it.
- Options on the host, one group per worker in layer order: `--front-exe` (absolute path), `--front-layers`, `--front-gpu` (the card's number in that worker's runtime). The host sets the worker's card itself.

## Tasks

### 1. The model file
`~/data/models/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/IQ2_XS/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_XS.gguf`: 31,086,095,968 bytes, SHA-256 `4ad38de37c7f537aa6ee4d23699a890f2b1fd05d9c91f53325353e8ebc15997a`. **If it is missing, incomplete or different, stop and report.** Do not start or restart a download, and run nothing on the GPUs while one is active.

### 2. The baseline, one process
`after_run.py begin` and `end` around the runs; it now also finds a leftover `ncx`.
```bash
export HSA_ENABLE_SDMA=0
R=$PWD/build-ncx-hip/strata-nemochonk; E=$PWD/build-ncx-hip-split/strata-nemochonk; O=out/handoff-m0002; mkdir -p $O
M=<the IQ2_XS file>; D=$HOME/data/models/nemochonk/NemoChonk-Nano-95B-A7B-DMTP5.strata
python3 mixed_split/tools/ncx_prompts.py $O/prompts.json
C="--model $M --prompts $O/prompts.json --ctx 32768 --tmax 2048 --kv bf16"
mkdir -p $O/golden-one $O/golden-other
HIP_VISIBLE_DEVICES=0 $R golden $C --out $O/golden-one   2> $O/golden-one.log
HIP_VISIBLE_DEVICES=1 $R golden $C --out $O/golden-other 2> $O/golden-other.log
diff -r $O/golden-one $O/golden-other && echo "both cards: identical"
export HIP_VISIBLE_DEVICES=0
$R gen    $C --gen 128 > $O/gen-one.txt 2> $O/gen-one.log
$R ident2 $C --dmtp5 $D --first-prompt 1 --gen 200 > $O/ident2-one.txt 2> $O/ident2-one.log
$R spec2  $C --dmtp5 $D --gen 256 > $O/spec2-one.txt 2> $O/spec2-one.log
```
The logs must say `experts: FULL`. **If one does not, the reference is not valid:** report the `PLAN` line and stop. Expected: `both cards: identical`, `0 rows differ` in `ident2-one.txt`. If the cards differ, run card 0 once more, to tell a difference between the cards from one between runs. `ident2` and `spec2` are for m0003; another result there is only a finding.

### 3. The split, three cuts
```bash
export HIP_VISIBLE_DEVICES=1
python3 mixed_split/tools/ncx_layers.py $M | tee $O/layers.txt
for K in $(python3 mixed_split/tools/ncx_layers.py $M --cuts); do
  S="--front-exe $E --front-layers $K --front-gpu 0"; mkdir -p $O/golden-$K
  $E golden $C $S --out $O/golden-$K 2> $O/golden-$K.log && diff -r $O/golden-one $O/golden-$K && echo "cut $K: identical"
  $E gen $C $S --gen 128 > $O/gen-$K.txt 2> $O/gen-$K.log
done
```
The tool picks the most even cut before a GDP, a DSA and an expert layer. Run the first cut by itself and look at it before the others: both stages named with their layers, `experts: FULL` twice, no process left. Expected: `identical` three times, and the same token lists as `gen-one.txt` (the times differ).

Record available RAM and swap before, at the lowest point and after, for the baseline and for the first cut.

### 4. Only if something differs
Same prompt with `dumptaps --taps DIR` in both setups. The host numbers its blocks from 0, so add K. The first block that differs shows where to look. Then the same cut with one more run: a result that changes from run to run is a different problem than one that is always wrong. Correct a clear mistake; report anything that changes the design.

### 5. The ceiling, one R9700
How much faster Nano gets when all experts are on the card limits what the split can bring for IQ3_XXS.
- Two copies of `out/handoff-m0001/nano-hip.json` (one with the IQ2_XS file), 131,072 context, drafting on, conversation cache 0, card 0, one server at a time.
- The coding request, the document and the follow-up of m0001 (second round), at temperature 0. Order: IQ2_XS, IQ3_XXS, IQ2_XS, IQ3_XXS.
- Per request: prompt and answer tokens, both speeds, drafts accepted. Say whether IQ2_XS still loads as `FULL` with the drafter and 131,072 context.

## Constraints
- One GPU job at a time; the two processes of a split are one job.
- Never SIGKILL a GPU process. A worker that does not end is reported with its PID.
- **Swap:** growth while a model loads is only recorded. Growth of more than 64 MiB after `READY`, or less than 8 GiB of available RAM at any time, ends the run.
- No speed comparison of the split in this handoff: the cards take turns, and nothing is tuned.
- Nothing under `~/data/models` is changed or deleted.

## Hardware Test Budget
30 minutes. Hashes do not count.

## Completion Criteria
A valid baseline; golden files byte-identical and token lists equal at all three cuts; all processes end by themselves; nothing new in the kernel log; the table of task 5.

## Reporting
1. **Model file:** size and hash.
2. **Baseline:** `PLAN` and `READY`, both cards identical or not, the `ident2` and `spec2` summaries.
3. **Split:** the three cuts and why each was picked, the result per cut, `PLAN` and `READY` of both stages for the first cut, RAM and swap.
4. **Ceiling:** one table, every run in its own row.
5. **Abnormal-state check,** and corrections if there were any.
6. **Recommendation for m0003** in at most five lines.

No home paths, host or user names in the report.
