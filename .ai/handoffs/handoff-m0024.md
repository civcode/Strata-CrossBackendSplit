# Handoff m0024: how fast Nano writes in long conversations, and why the C++ task is slow

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
The Human User sees Nano write much slower in the C++ agent task than in our tests. Find out which part it is: fewer accepted drafts, slower windows, or something else than writing. The same numbers are the baseline for the update to Strata 0.2.47. Background: `.ai/design/mistral-optimization.md`, sections 3 to 5.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m8-drafter-place`, `git pull --ff-only`. **No build, no engine change:** the daily `draft` builds. Every `./nano` below gets `--port 8090`.
- **Option names have changed:** `--overlap-mtp` (was `--write-ahead`), `--fast` = `--overlap-mtp on --drafter 4070`. `./nano --help` lists them.
- **`--fast` has other layers since this afternoon: 13+15+12** instead of 14+14+12. The attention cache on the 4070 is not allocated at the start; it grows with the conversation, by about 3.8 KiB a token (three attention layers, calculated), to 0.94 GiB at 256K. With 14 layers and the drafter only 818 MiB were free (report m0021), and a stage without room ends the server. **Check it:** the 4070's used memory at readiness and after the longest request of task 2, and the `[kv]` lines in its log. Its answers differ from those of 14+14+12; that is expected.
- **New tool:** `mixed_split/tools/ncx_writing_speed.py`. tok/s = tokens per window / ms per window; its table shows both, and the time on each card when the server runs with `NCX_SPLIT_TIME=1` (put it in front of `./nano`; the engines inherit it).
- **Replays:** the Qwen project's recording `session-0156b` is this C++ task (`git show origin/release/mixed-split-preview:.ai/DATA.md` has path and checksum; read only). `replay_session.py` has not run with Nano yet. Known: the server ignores its `strata_prefix`, so Nano may read up to 4,096 tokens again per request. **Compare writing, not reading, with Qwen.**

## Tasks
1. **No GPU: what the Human User's own session left.** In `out/nano/`, all `*.log`, `*.previous` and console logs that belong to his C++ or other agent sessions: `python3 mixed_split/tools/ncx_writing_speed.py log FILE`. Report the line "speculative decode on/off", tokens per window, accepted drafts, and whether requests without `MTP_STATS` exist (count `GEN`s or answers in the console log against them). Copy the logs to `out/handoff-m0024/` first: the next start replaces them. If none belongs to such a session, say so.
2. **Length and temperature:** `NCX_SPLIT_TIME=1 ./nano triple-256k`, then `ncx_writing_speed.py run out/handoff-m0024/default.json --log out/nano/triple-256k.log`. The same with `--fast` into `fast.json`. Both tables into the report.
3. **The C++ session, replayed:** `replay_session.py run RECORDING OUT --url http://127.0.0.1:8090 --start 110 --limit 73 --as-live --length own --sampling recorded`, a fresh start each, `NCX_SPLIT_TIME` not set, with `system_probe.py`:
   - `triple-256k`
   - `triple-256k --fast`

   First try it with `--limit 3`. If the server refuses a field of the recorded requests, name the field, leave it out in a copy of the recording under `out/`, and say so. No other changes to the requests.
4. **Read only:** the same slice on Qwen with three cards is in reports 0157, 0174 and 0180 (`git show origin/release/mixed-split-preview:.ai/reports/...`). Put their thinking and tool-call speeds beside task 3 and name the differences in the settings (greedy or recorded sampling, `--length`).

## Constraints
- One GPU job at a time; the Human User's server must be off: ask him, do not stop it. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. Exception, allowed by the Human User: `... hogged CPU for >10000us N times`. Report count and time, and go on.
- The recording holds prompts and code: only numbers into the report.

## Hardware Test Budget
50 minutes. If time runs short, leave out `--fast` in task 3.

## Completion Criteria
Tasks 1 to 4, or a failed request, or a kernel message.

## Reporting
1. **First sentence:** which part makes it slow, in numbers: tokens per window, ms per window, reading, or more tokens written for the same step.
2. The tables of tasks 2 to 4; for task 3 also reading time, tokens written (thinking and tool calls), drafts accepted, session time, and per card power, hotspot, fan in RPM and percent.
3. The abnormal-state check with the kernel log.

No home paths, host or user names in the report.
