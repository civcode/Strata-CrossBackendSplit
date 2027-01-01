# Handoff 0198

**Created by Claude Opus 5.6** (as Chat AI), 2027-01-01, on the Human User's word.

## Tier
2

## Objective
**Does a fresh installation from the public address work by following the README, on 1+2 and on 1+1, and is it as fast as the tested engines?** If it does, this branch goes to `main` and preview 2 can be tagged.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **Start:** the head of branch `chat/setting-names` (from `main`). Not merged by the agent. Handoff 0188 stays on hold.
- **New since the last installation test (reports 0175, 0176) and never built together:** the second R9700 kept awake by default on 1+2, the renamed settings with a warning for unknown ones (`.ai/SETTING_NAMES.md`), and a setup that is run again for other cards no longer leaves the earlier cards' settings behind. Both engines are built here by setup itself.
- **`.ai/runs/0198-runner.py` does what a person would do:** it runs setup in a terminal and answers its questions (setup's own suggestion everywhere, except the cards, the model and 256K), uses the server that setup starts, and stops it with Ctrl+C. Then it starts it again the two ways the README and the guide name.
- **What differs from a person's first run:** the model files and `Strata-data` are already there (`--data-dir`, `--gguf-dir`, as in the README's "Using existing files"), port 8099, no browser window, and a settings file of its own (`STRATA_SETTINGS_FILE`), so that the Human User's installation is not touched. So the download of the model is not tested.
- **`ROCM_PATH` is not set, on purpose:** the README says it is only needed if ROCm is not in `/opt/rocm`.
- **Checked without a GPU:** pytest (186), `check_off_is_vanilla.py` (13 of 13), and the script against a made-up clone, with the cases that have to stop it.

- **State on 2027-01-01, 11:05: the first try found a fault, and this is the second one.** After Ctrl+C the server was gone within 0.28 s and the front stage still ran. Cause: `./setup.sh` started the server as a child, and Python's `subprocess.call` kills a child with SIGKILL 0.25 s after Ctrl+C, in the middle of its stop; the engines then ended without it. Now setup's process becomes the server, as with `run-<model>.sh` (`run_server` in `setup.py`; a test shows the fault without the fix). The script waits for both engines after the server too, and **`s12-again` now presses Ctrl+C in the middle of a long answer.**

## Tasks
0. **Put the first try aside:** `mv out/handoff-0198 out/handoff-0198-try-1` (kept, not used). Then everything from task 2 on again, in full, decided before its results. Task 1 is done and stays valid. Run it from a shell that has the cards and `systemd-run --user`, as in the first try's second attempt.
1. **Read first, run nothing:** `README.md` from "Requirements" to "Benchmarking", and in `docs/MIXED_SPLIT.md` the sections "Install", "Use model files you already have" and "Start", as someone who has never seen this project. Note every step that is missing, unclear, in the wrong order or not true on this PC. Go on with this list while the runs are going.
2. **The fresh clone,** from the public address:

   ```sh
   mkdir -p out/handoff-0198
   git clone https://github.com/civcode/Strata-CrossBackendSplit.git out/handoff-0198/clone
   git -C out/handoff-0198/clone switch chat/setting-names
   ```

   In the clone: `python3 -m pytest mixed_split/tests` (187; without the module `regex` 185 and 2 skipped) and `python3 mixed_split/tools/check_off_is_vanilla.py`. If the second one misses vanilla's commit, note it and run it in this checkout.
3. `python3 .ai/runs/0198-runner.py check`. Exit 3: stop and report.
4. **The runs,** detached in a transient user service with the user's `PATH` and nothing else from this shell: `python3 .ai/runs/0198-runner.py series` (`touch out/handoff-0198/stop` ends it after the current run; never `systemctl stop`). In this order:

| Run | What | About |
|---|---|---:|
| `s12` | `./setup.sh --setup`, answer 3: builds both engines, starts 1+2. A short chat, a long prompt (about 20,000 tokens) with a question about it, a second question, a picture, `mixed_info.py --hardware`, Ctrl+C | 10 min, half of it building |
| `s12-again` | `./setup.sh`, with the old name `STRATA_MIXED_C3` set: the terminal has to call it unknown. A short chat, a long answer, Ctrl+C in the middle of it | 3 min |
| `s11` | `./setup.sh --setup` again in the same folder, answer 4: 1+1. The same tests as `s12` | 5 min |
| `s11-again` | the `run-<model>.sh` that setup wrote. A short chat, Ctrl+C | 3 min |
| `r12` | a replay on the configuration of `s12`: `session-0156b`, 54 requests | 9 min |
| `r11` | a replay on the configuration of `s11`: `live-1`, as in report 0190 | 15 min |

5. `python3 .ai/runs/0198-runner.py tables > out/handoff-0198/tables.md`, then the report.

- **A check that fails is a result:** it is noted and the series goes on. Nothing is repeated or added because of a result.
- **The installation itself is not repaired:** if setup, a build or a start fails, save what the terminal said and report. That is what this test is for.
- **A fault of the test script is yours to fix,** for example a question it does not know: give it the answer a person would give, but never one that installs, downloads, moves or deletes something. Commit the fix, rename that run's files in `out/handoff-0198/sessions/` (`s12-try-1.txt`, ...), run the series again and say so in the report.
- **If an engine or a server is still running after a run,** the series ends: report, and kill nothing.

## Constraints
- No change to setup, the engine, the README or the guide; write proposals into the report. No system setting. `STRATA_ENGINE_NICE` is not set.
- Nothing in `~/models` and `~/workspace/Strata-data` is changed or deleted; the script compares both before and after. Setup's own bookkeeping file there (`verified.json`) may be rewritten.
- **Never delete `out/handoff-0176/clone`, `out/handoff-0190/cuda`, `out/handoff-0191/hip` or `out/handoff-0196/hip`.** Nothing in `out/` is deleted.

## Hardware Test Budget
60 minutes, above the default of 30. Expected: about 40. The build is not counted.

## Completion Criteria
- The six runs done and the tables made; or where it stopped and why.

## Reporting
- **Replace the text of `report-0198.md`;** the first try gets a short paragraph, and its list from task 1 stays.
- **For every stop: the seconds until both engines and the server had ended,** and whether the engines ended first.
- **First the verdict, as the script prints it,** with every point that did not hold. The rule was fixed before the runs: all checks ok, both configurations as expected, normal after-run checks, and in both replays thinking, tool calls and "Prompts, average of all, tok/s" at most 5% below the slowest earlier run. Single replays differ by up to about 3%.
- **Then the list from task 1,** one line each: where, what is unclear or wrong, a proposed wording. Also everything setup said that would confuse or worry a new user, with the exact words.
- The tables. How long setup took, with and without the builds. What changed in `Strata-data`.
- The output of `mixed_info.py --hardware` from `s12` (`out/handoff-0198/sessions/s12-hardware.txt`).
- Expert slots per card, VRAM, MemAvailable; driver pauses, non-finite events, window or link errors, prompt mismatches, failed requests.
- One PC, one installation: say so. Numbers only; no home paths, host or user names.
