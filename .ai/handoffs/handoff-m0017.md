# Handoff m0017: "the two sessions are out of step", fixed; new daily builds

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Replace the daily builds with ones that no longer end a request with "the two sessions are out of step". **Comes before m0016.**

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Seen** in 2 of 48 agent sessions of the overnight benchmark of 2026-12-29/30, with the `-chats` builds.
- **Cause,** since M6: a new request looks for the best state to go on from, among the live conversation's checkpoints and the kept conversations. When the live one was as good, the workers went back to it. Then the live conversation was kept in RAM, and that may drop an older copy of the same chat. The host still looked at the dropped copy. When its memory had been used again for the new copy, the host saw a longer state and went on from there, while the workers stood at the shorter one.
- **When:** a request changes a message further back than the last answer (an agent that leaves out earlier thinking, for example), and more than 1,024 tokens of the live conversation are left behind.
- **No wrong answers:** the host could only go wrong towards a longer state than the workers', and they refuse that. (A crash of the host was possible, too.)
- **Fix:** one line in `ncx_serve.inc`. New stand-in test `agent`: it fails on the old engine with the reported message.
- **Seen on the cards, too:** the 40-turn session of m0016 crashed at turn 16 (`vector::_M_range_insert`) from the same cause and passed with the fix.
- **`nano`: a second Ctrl+C no longer reaches the server.** `server.py` ends the engine with SIGKILL on it ("Ctrl+C again to end the engine at once"). With stand-ins this gives the message of report m0016, `the engine stopped unexpectedly (killed by signal 9 ...)`, with write-ahead on and off; one Ctrl+C ends cleanly. `nano` now runs the server in a session of its own and passes on the first signal only.
- **Branch `mistral/fix-chat-resume`,** from `mistral/m6-chat-cache`: `git fetch origin`, a clean `git status`, `git switch mistral/fix-chat-resume`, `git pull --ff-only`. No new worktree.
- **New build folders `build-ncx-hip-chats2` and `build-ncx-cuda-chats2`.** All older builds stay.

- **The kernel line of report m0016,** `svm_range_restore_work [amdgpu] hogged CPU for >10000us 259 times`: a warning about CPU time, no fault of a card. The kernel counts per function since the boot and prints at 4, 5, 7, 11, 19, 35, 67, 131, 259, 515 ... times. So most of the 259 came before that run, and task 0 shows when.

## Tasks
0. **Read only, m0016's SIGKILL:** from `shutdown.log`, `shutdown-samples.json` and the test script: how many SIGINTs were sent, to which processes, and how many seconds after the first did the engine end? Below 5 s with two SIGINTs is the case above. 25 s or more means the engine did not react to QUIT and SIGTERM: then stop and report before task 3.
   **Also read only, the kernel line:** every `hogged CPU` line of this boot and the boot before, with its time (`journalctl -k -b` and `-b -1`). Which program ran at each of them: the daily server, the benchmark, or m0016?
1. **Without a GPU:** `check_off_is_upstream.py`, `test_ncx_tools.py`, `test_nano.py` (no other engine running), `ctest` of `mixed_split/`, and the stand-in tests into `out/handoff-m0017/fake` (233 `ok` lines).
2. **Builds** as in handoff m0015, into the two new folders. The same `build` in both, protocol 11.
3. **Same answers and speed:** the coding request of m0006 with `--build chats` and `--build chats2`, `--port 8090`, three times each.
4. **Chats:** `ncx_session.py` with `--chats 4 --start 20000 --turns 5 --answer 200` and the cache of 8192 MiB, against `--alone` with 0: identical.
5. **The case itself,** on `./nano triple-256k --build chats2 --port 8090`, through the API at temperature 0. A script of your own, about 20 turns from 40,000 tokens up. Each turn, in changing order: go on with the answer; leave out the last answer (of 1,100 tokens or more) and go on; or change a message 3,000 to 10,000 tokens before the end. No request may end with an error; the log has no `out of step` and no `is lost`.
6. **Ctrl+C while it writes,** `./nano triple-256k --build chats2 --port 8090`: once; and three times within one second. Send it to the process group of `nano`. Each time: seconds until all has ended, no signal 9 in the console log, kernel log clean.
7. **Only if 1 to 6 pass: make them the daily builds.** In `nano`, the default of `--build` becomes `chats2` (and the usage line); the build paths in `test_nano.py` likewise; `test_nano.py` again; `.ai/STATUS.md`: "Daily use" names the new builds and their commit, `chats` becomes the first way back.

## Constraints
- One GPU job at a time; do not stop the Human User's server. Never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md`, with a script that acts by itself. Kernel log after tasks 3 to 6. Stop at the first amdgpu or NVRM message. The `hogged CPU` line is an exception only if the Human User's message allows it; then report its count and time.
- Do not change the engine. If a check fails, stop and report.

## Hardware Test Budget
25 minutes. Builds and task 1 do not count.

## Completion Criteria
Tasks 0 to 7, or a failed check, or a kernel message.

## Reporting
Commit of the builds; one line per task with evidence; the kernel log. No home paths, host or user names in the report.
