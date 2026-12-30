# Handoff m0032: the night run (overlap settings, one R9700, balance of the three cards)

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31, on the Human User's word: everything in one handoff, he is asleep meanwhile.

## Tier
1

Why Tier 1: about 8 hours without anyone to ask, with choices by rule in between.

## Objective
1. The best setting for overlapping windows, and three cards against one R9700 (**part A is handoff m0031, complete**).
2. The layers per card and the place of the drafter that give the quietest loudest fan and the most even fans, at most 3% slower than today.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- Read `.ai/handoffs/handoff-m0031.md` (tasks, reporting) and `.ai/design/mistral-balance.md` (why, and what is known). **Step 2 of the latter, power limits, is dropped: no sudo, no change of power limits, clocks or fan curves.**
- `./nano` starts `v47` by default since 2026-12-30. **This handoff uses `--build win` for every run after the build**, so that all runs have the same engine. It is always `triple-256k`; the layers are given with `--layers`.
- **`--zero-skip off` in every run of every part, part A included** (the Human User, 2026-12-31): the R9700s keep no second copy of their experts (15 GiB). It is not `./nano`'s default, so it has to be given each time. Check it once per start: `NCX_W2_COLSKIP` is `0` in the config, and the log has no `hip-colw2` line. A run without it does not count and is repeated.
- **Today** means `--layers 14,14,12`, drafter on the last card.
- The Human User leaves the sound level meter on. `system_probe.py` records it by itself (`sound`).

## Nobody is there
- **Ask nothing, wait for nobody.** The handoff text releases the GPUs for the whole night. If something is unclear, take the careful reading, write it down and go on.
- Write a driver script in `out/handoff-m0032/` that does one run after the other and survives the end of your terminal session. Try it with one short run first. Every run leaves a line in a log: start, end, exit code, checks.
- **Commit and push after every part** (tables only), so that nothing is lost.
- **Something fails:**
  - a run does not start, or a client fails: once more, then leave it out and go on
  - the temperature watchdog stops a run: that layout is out, cool down for 10 minutes, go on
  - **an amdgpu or NVRM message, a GPU process that does not end by itself within 15 minutes, or an abnormal `after_run.py`: stop everything,** start no further GPU job, write the report with what there is
  - `... hogged CPU for >10000us N times` is allowed: note count and time, go on
- **No run starts after 08:15.** If time runs short, leave out in this order: part D, the overlap half of F, round 2 (C). Never part G, the report.

## One balance run (parts B, C, D, E, F)
1. Cool down with nothing running, at least 3 and at most 8 minutes, until all three cards are at 45 C or below (R9700: hotspot; 4070: core).
2. Start `./nano ... --zero-skip off`, wait until it is ready.
3. **Decode load:** the C++ replay as in m0029 (`session-0156b --start 110 --limit 40 --as-live --length own --sampling recorded`). In part F all 73 requests.
4. One minute without requests.
5. **Prefill load:** prompts of about 196,000 tokens, one token of answer, each with another first line so that nothing is reused, one after the other for at least 3 minutes. The first minute is warming up and does not count for fans, power and sound.
6. Stop with SIGTERM, `after_run.py`, kernel log.

`system_probe.py` runs from the start of 1 to the end of 6. The timeline (`ncx_profile_run.py`) is on in all of them.

**Per run and load:** per card power, fan in percent and RPM (average and highest 10 seconds), highest temperature, working share; sound in dB(A): median, L90, highest 10 seconds; thinking and tool calls in tok/s, prefill in tok/s, J/tok of the three cards; the spread of the three fans in percentage points; the second R9700's fan against the first one's in percent (RPM).

## The rule for the winner
1. **Out:** more than 3% slower than today (mean of today's runs) in thinking, tool calls or prefill; the second R9700's fan more than 10% faster (RPM, average) than the first one's in either load; a hotspot of 105 C or more; does not start.
   A layout that is only out by less than today's own spread stays in, with a note.
2. **Of the rest:** the lowest value for the highest 10 seconds of the loudest fan in percent, taken over both loads. Within 3 points: the smallest average spread between the fans over both loads. Within 2 points again: the lower J/tok.
3. If today wins, the second best takes the winner's place in the parts that follow, and the report says so.

## Parts

| | Part | Runs | About |
| --- | --- | --- | --- |
| **A** | **Handoff m0031, all tasks,** with its own limits. Its report goes into `.ai/reports/report-m0031.md`. **Its best setting is "the overlap setting" below;** without a result it is plain `--fast` | 10 to 12 | 100 min |
| **B** | Ten minutes of the idle room: sound, power, fans. Then **round 1:** `14,14,12` / `13,15,12` / `13,14,13` / `12,16,12` / `12,15,13` / `13,16,11` / `14,14,12` | 7 | 115 min |
| **C** | **Round 2,** the other way round: the best three by the rule and today | 4 | 60 min |
| **D** | **Drafter on the 4070** (`--drafter 4070`, without overlap): winner and today | 2 | 30 min |
| **E** | **The winner's answers,** temperature 0, everything else the same on both sides, each pair identical: drafting on and off (coding request of m0028, and `ncx_session.py run --start 180000 --turns 12`); overlapped prefill on and off at 200,000 tokens; default against the overlap setting. Then the 20 facts of m0030. **A difference: that layout is out, the second best takes its place, once** | - | 25 min |
| **F** | **With the overlap setting:** winner, today, today, winner. **Proof without overlap, all 73 requests:** winner, today, today, winner | 8 | 140 min |
| **G** | Five minutes of the idle room again; report | - | 15 min |

If the winner of part D is better with the drafter on the 4070 by the rule, part F uses it for the proof; say so.

## Constraints
- One GPU job at a time; never SIGKILL a GPU process.
- Temperature limit of `.ai/PROJECT.md` with a script that acts by itself, all night.
- RAM: stop a run cooperatively below 8 GiB available.
- No sudo, nothing on the machine is configured. The sound meter is only read.
- New builds only `build-ncx-hip-win` and `build-ncx-cuda-win`. No other build is changed, rebuilt or deleted. `nano`'s defaults stay; Chat AI changes them after the report.
- No engine change. A fault in one of the tools may be corrected in a commit of its own.
- No prompts, answers, home paths, host or user names in the reports. Recordings of sound are levels only.

## Hardware Test Budget
**About 8 hours, allowed by the Human User for this night.**

## Completion Criteria
Parts A to G, or a stop named above, or 08:15 and the report.

## Reporting
`.ai/reports/report-m0031.md` for part A as described there, and `.ai/reports/report-m0032.md`:
1. **First sentence:** which layers and which place of the drafter should `triple-256k` use, and what does that change for the loudest fan, the sound and the speed.
2. **Overview for the Human User:** one line per layout, today first: loudest fan (highest 10 seconds), spread of the fans, sound (median) in both loads, thinking, tool calls, prefill, J/tok, in or out and why.
3. Per card and load: power, fan in percent and RPM, temperature, working share.
4. Today's runs side by side: the spread of the night. A difference within it is no finding.
5. Winner against today with overlap and in the proof; the drafter on the 4070.
6. Sound: the idle room at the start and the end; is a difference between layouts larger than the scatter of the night?
7. Part E as a table.
8. What failed, was left out or decided by you. The abnormal-state checks with the kernel log.
