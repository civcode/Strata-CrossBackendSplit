# Handoff m0018: M7, what report m0016 left open

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Finish the check of `--write-ahead`: stopping, repeated speed measurements, and the best setting. Then the Human User decides when he uses it. **Comes after m0017.**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Done in m0016, not to be repeated:** identical answers for all requests, 40 turns, three chats, spoiled guesses and sampling.
- **Branch `mistral/m7-write-ahead`:** `git fetch origin`, a clean `git status`, `git switch mistral/m7-write-ahead`, `git pull --ff-only`. If m0017 has made `chats2` the daily build, that is not in this branch yet: always give `--build`.
- **Builds:** the ones of m0016 are from uncommitted source (`-changed`). Build `build-ncx-hip-write` and `build-ncx-cuda-write` again from the branch.
- **The SIGKILL of m0016:** see handoff m0017. With stand-ins, 40 stops at random moments with 1,059 windows under way all ended within 0.11 s, and the real server with one Ctrl+C within 0.6 s. `nano` passes a stop on only once now.
- Every `./nano` below gets `--build write --port 8090`.

## Tasks
1. **Without a GPU:** `test_nano.py`, `ctest`, and the stand-in tests `server failures sessions chats agent write_ahead`, once more with `NCX_SPLIT_WRITE_AHEAD=1` without the last.
2. **Builds:** the same `build` in both, no `-changed`, `"write_ahead":true`. The coding request off and on: identical to m0016.
3. **Stopping, with write-ahead on,** through `./nano`: a client that closes its connection after 50 tokens, then the next request is right; one Ctrl+C while it writes; three within one second. Seconds until all has ended, no signal 9, kernel log clean. **If the engine ends by a signal, stop and report.**
4. **Speed:** the coding request, the German text and a JSON answer that ends by itself (below 4,000 tokens), five times each, off and on in turn: tok/s, ms per window, guesses started and right, drafts accepted.
5. **Which guess is worth it:** `NCX_WRITE_AHEAD_MIN` 0.15, 0.3, 0.5 and 0.7, the coding request and the German text, three times each: tok/s and average power of all cards.
6. **Drafting depth:** `NCX_MTP_DEPTH` 3, 4 and 5, each with `NCX_DCUT` 0.35 and 0.25, the same two requests, three times each, off and on (`MIN` as it did best).
7. **A coding load instead of the repetitive one:** ten different coding requests one after another, off, on, on, off, with two minutes of cooling down before each run. From the second request on, per card: power, hotspot, fan in RPM and percent (average, and highest 10-second average); tok/s; energy per written token. The sound meter if it is connected.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after every task.
- Stop at the first amdgpu or NVRM message. The line `svm_range_restore_work ... hogged CPU` is an exception only if the Human User's message allows it; then report its count and time.
- More than 64 MiB of swap growth after `READY`, or less than 8 GiB of available RAM, ends the run.

## Hardware Test Budget
50 minutes. Builds, task 1 and cooling down do not count. If time runs short, leave out task 6 first.

## Completion Criteria
Tasks 1 to 7, or a difference in an answer, or an engine ended by a signal, or a kernel message.

## Reporting
1. **Builds** and corrections.
2. **Stopping:** one line per case.
3. **Tasks 4 to 6:** one table each, median and all values.
4. **Task 7:** one table, both runs of each. The fan rule: is the second R9700's fan, as averages, at most 10% faster than the first one's?
5. **Abnormal-state check,** with the kernel log.
6. **Recommendation:** when is it worth it, and with which `MIN` and depth?

No home paths, host or user names in the report.
