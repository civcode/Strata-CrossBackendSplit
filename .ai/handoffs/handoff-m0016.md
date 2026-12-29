# Handoff m0016: M7, the next words started before the last ones are checked

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-29.

## Tier
2

## Objective
While the server writes, all three cards work at the same time. Check that no token changes, and measure what it gains in speed and what it costs in power, heat and sound. Then the Human User decides when he uses it.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **New branch `mistral/m7-write-ahead`**, from `mistral/m6-chat-cache`: `git fetch origin`, a clean `git status`, `git switch mistral/m7-write-ahead`, `git pull --ff-only`. No new worktree.
- **New build folders `build-ncx-hip-write` and `build-ncx-cuda-write`.** The daily builds `...-chats` and the older ones stay as they are. Every `./nano` below gets `--build write --port 8090`.
- **How it works** (specification, section 5, "Windows started ahead"; `ncx_pipe.inc`, `window_ahead.hpp`): while the first cards compute a check window, the host's card drafts the next one, on the guess that all drafts of this one are right. The first card starts it at once. A right guess saves most of a round; a wrong one is undone on the workers from a copy of the recurrent state on the card.
- **Off by default.** `./nano ... --write-ahead on` or `NCX_SPLIT_WRITE_AHEAD=1`. `NCX_WRITE_AHEAD_MIN` (0.3) is how likely a guess must be. Protocol 12.
- `NCX_SPLIT_TIME=1` prints per request: `N windows, one every X ms, Y ms of it waiting for stage 1; A started ahead, B of them right`.
- Expected: 10 to 20% faster writing (an estimate). On Qwen the same idea gave 22% for 47% more power.
- **Not tested on a card.** New for the cards: the copy kernel `launch_block_copy`, windows launched from a thread of their own on every worker, and the drafter's chain up to 7 steps deep.
- `test_nano.py` fails when any other engine runs on the machine (it finds it and refuses to start, as it should). That may be the cause of the two failures in report m0009; it was not proven.

## Tasks
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py` (nothing else running), `ctest` of `mixed_split/`, and the stand-in tests into `out/handoff-m0016/fake` (312 `ok` lines here). Once more with `NCX_SPLIT_WRITE_AHEAD=1` for `server failures sessions ahead chats pictures tools` (186 here).
2. **Builds** as in handoff m0015, into the two new folders. The same `build` in both, protocol 12, `"write_ahead":true`.
3. **Nothing changes while it is off:** the coding request of m0006 with `--build chats` and `--build write`: identical, the same speed.
4. **Same answers with it on,** `triple-256k`, temperature 0, off against on. **Every answer must be identical;** if one is not, stop and report the first differing token.
   - the coding request of m0006, a German text of 600 tokens, a long JSON answer, the document question of m0005 (21,240 tokens)
   - the coding request once more with `NCX_SPLIT_TEST_GUESS=2` (every second guess spoiled) and with `NCX_WRITE_AHEAD_MIN=0`
   - `ncx_session.py` with 40 turns, and with `--chats 3 --start 20000 --turns 4`
   - a request with a picture before the text
5. **Sampled:** the coding request with temperature 0.7 and a fixed seed, off and on: identical.
6. **The drafter is not worse:** accepted of drafted tokens (the last fields of `DONE`, or `MTP_STATS`), off and on, for the requests of task 4.
7. **Speed:** the coding request, the German text and the JSON answer, five times each, off and on: tok/s, milliseconds per window, share of guesses started and right.
8. **Which guess is worth it:** the same three with `NCX_WRITE_AHEAD_MIN` 0.15, 0.3, 0.5 and 0.7, three times each. For each: tok/s and average power of all cards.
9. **Drafting depth,** off and on, `MIN` as it did best: `NCX_MTP_DEPTH` 3 (default), 4, 5 with `NCX_DCUT` 0.35 (default) and 0.25; the coding request and the German text, three times each. (Off, this is a question of its own: these values were never tuned for the split.)
10. **Power, heat, sound:** the 40-turn load of report m0005 in the order off, on, on, off. Per card: power, hotspot, fan in RPM and percent (average and highest); the meter's median and L90; tok/s; energy per written token. The fan rule: is the second R9700's fan at most 10% faster than the first one's?
11. **Stop and end:** a client that goes away while the server writes, then the next request is right; Ctrl+C while it writes: seconds until all has ended, no signal to the engine, kernel log clean.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task; stop at the first amdgpu or NVRM message.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.
- Small corrections on this branch are allowed; repeat task 1 after any engine change.

## Hardware Test Budget
60 minutes. Builds, task 1 and cooling down do not count. If time runs short, leave out task 9 first.

## Completion Criteria
Tasks 1 to 11, or a difference in task 4 or 5, or a kernel message.

## Reporting
1. **Builds:** commit, corrections.
2. **Same answers:** one line per request of tasks 3 to 5.
3. **Speed:** a table, request by off and on: tok/s (median and all values), ms per window, guesses started and right, drafts accepted.
4. **Task 8 and 9:** one table each.
5. **Power, heat, sound:** one table, both runs of each, with energy per token.
6. **Task 11,** one line each with evidence.
7. **Abnormal-state check,** with the kernel log.
8. **Recommendation:** when is it worth it; which `MIN` and depth; and is there a setting that writes faster without breaking the fan rule or getting louder?

No home paths, host or user names in the report.
