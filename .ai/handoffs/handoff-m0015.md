# Handoff m0015: M6, conversations kept in RAM

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
Going back to a conversation that was left must not read it again. Check that the answers stay exact, that the RAM budget holds for all processes together, and measure what it saves.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **New branch `mistral/m6-chat-cache`**, from `mistral/m5-overlap`: `git fetch origin`, a clean `git status`, `git switch mistral/m6-chat-cache`, `git pull --ff-only`. No new worktree.
- **New build folders `build-ncx-hip-chats` and `build-ncx-cuda-chats`.** The daily builds `...-overlap` and the older ones stay as they are. Every `./nano` below gets `--build chats --port 8090`.
- **How it works** (specification, section 8): when another conversation arrives, every stage copies its attention rows and checkpoints to RAM; when the first one comes back, every stage copies them back. The host alone decides what is kept. Protocol 11.
- `./nano ... --chats GIB`: the sum over all processes, default 8 with a build that can do it, 0 is off. About 1.3 GiB for 100,000 tokens. Conversations below 1,024 tokens are not kept.
- The log: `conversation cache ON`, `conv-cache: parked ... used=`, `conv-cache: restored ... in ... ms`, and per worker `conversations kept: N, X MiB here`.
- **The risk to watch: large copies between AMD cards and RAM.** They go through the pinned 4 MiB buffer (`ncx_state_copy.hpp`), as the checkpoints do, but a conversation is 40 times as large. The crash of 19 November was suspected in this path. Check the kernel log after every run of tasks 3 to 7, and stop at the first amdgpu message.
- **New in `ncx_session.py`:** `--chats N` changes between N conversations of `--start`, 2x, 3x ... tokens; `--alone` sends the same requests one conversation after the other. Both must be identical. It prints the RAM of the engine and its workers after every answer.
- **Not tested on a card.** With stand-ins: 230 checks, among them lost parts, refused steps, a small budget, and pictures.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py`, `ctest` of `mixed_split/`, and the stand-in tests into `out/handoff-m0015/fake` (230 checks).
2. **Builds** as in handoff m0012, into the two new folders. The same `build` in both, protocol 11, `"chat_cache":true`.
3. **Start small:** the `triple-256k` config without the picture arguments, `ncx_session.py run ... --chats 2 --start 3000 --turns 3`, then the kernel log.
4. **Same answers:** `--chats 4 --start 20000 --turns 5 --answer 200` (20,000 to 80,000 tokens, 19 changes) with `--conversation-cache-mib 8192`, against `--alone` with 0. **Identical is required**; if not, report the first differing token and stop. Every change after the first round must resume.
5. **What it saves:** the same requests with 0 and without `--alone`: seconds to the first token per change, with and without the cache; milliseconds to park and to restore, from the log. (Answers may differ here.)
6. **Large:** two conversations of 100,000 and 200,000 tokens, five changes: identical to `--alone`, times, RAM.
7. **The budget:** task 4 with 2048: `used=` never above it, RAM of all processes, evictions; answers identical to those of task 4 or read again without an error.
8. **The real server,** `./nano triple-256k`: two conversations through the API in turn, one of them with a picture (`--vision cpu`), three changes. The right answers, and `restored` in the log. Close the connection 1 s into a new 100,000-token prompt, then go back to the first conversation: resumed and right. Ctrl+C right after a change: seconds until all has ended, no signal to the engine.
9. **At rest:** RAM of all processes after the start with `--chats 8` and `--chats 0`. It must be the same: the budget is no reservation.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- Small corrections on this branch are allowed; repeat task 1 after any engine change.

## Hardware Test Budget
35 minutes. Builds and task 1 do not count.

## Completion Criteria
Tasks 1 to 9, or a difference in task 4, or a kernel message.

## Reporting
1. **Builds:** commit, corrections.
2. **Same answers:** tasks 4, 6 and 7, one line each.
3. **What it saves:** a table, conversation length by without and with the cache: seconds to the first token; park and restore in ms.
4. **RAM:** at rest, highest, per process, budget against use.
5. **Task 8,** one line each with evidence.
6. **Abnormal-state check,** with the kernel log after every run.
7. **Recommendation:** on by default in `./nano`, yes or no, and which size.

No home paths, host or user names in the report.
