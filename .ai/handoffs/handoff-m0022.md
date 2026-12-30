# Handoff m0022: the drafter on any card, compared with equal settings

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-30.

## Tier
2

## Objective
Show that the difference of report m0021 came from the 4070's expert cache and not from the drafter. Then the measurements that are still missing.

**First rule: `HSA_ENABLE_SDMA=0` in every GPU run.**

## Context
- **What m0021 compared:** with `--drafter 4070`, `nano` sets `NCX_R4_EXPERTS=0`, so the 4070's layers run without their cache of repacked experts. With `--drafter r9700-1` the cache was on (13,509 instead of about 13,220 MiB in use). So two things differed, not one.
- **Why the cache can change a word:** it holds the same weights, but its kernels add up other groups of eight (`iq_decode_lane` in `ncx_iq_codec.cuh`: weights 0 to 7, against 0 to 3 and 16 to 19). The sums differ in the last digit, by about 1e-7. When two words are almost equally likely, the other one can win. This is read from the code and not yet shown on the card.
- **The rule for comparing answers from now on:** the same layers on the same cards **and** the same `NCX_R4_EXPERTS`. `nano` passes the variable on from the shell: `NCX_R4_EXPERTS=0 ./nano ...`. The 4070's log says which it was: `experts: FULL + N/M R4 cache` or `experts: FULL,`.
- **No build, no engine change:** the `draft` builds of m0021. Branch `mistral/m8-drafter-place`, `git pull --ff-only`. Every `./nano` below gets `--build draft --port 8090`.

## Tasks
1. **The cause.** `triple-256k`, temperature 0, the first request of m0021 (the one that differed) and the coding request of m0018. Record the token ids or, if the API does not give them, the whole text with the reasoning:

   | Run | Drafter | `NCX_R4_EXPERTS` |
   | --- | --- | --- |
   | A | 4070 | 0 (set by `nano`) |
   | B | first R9700 | 0 |
   | C | last card (no `--drafter`) | 0 |
   | D | first R9700 | not set |
   | E | last card (no `--drafter`) | not set |

   **Expected:** A, B and C are identical, and D and E are identical. The two groups may differ. **If A, B and C are not identical, or D and E are not, stop: then it is the drafter.**
2. **Same answers,** all with `NCX_R4_EXPERTS=0`, against run C's setting: tasks 4 and 5 of handoff m0020.
3. **Speed:** task 6 of handoff m0020, all with `NCX_R4_EXPERTS=0`; and once more the last card without the variable, as in daily use: what is the cache worth with 14 layers?
4. **Power and fans, lost and ended:** tasks 7 and 8 of handoff m0020.

## Constraints
- As in handoff m0021. The `hogged CPU` line is allowed: report count and time. Any NVRM or other amdgpu message: stop.

## Hardware Test Budget
30 minutes. Cooling down does not count. If time runs short, leave out the first R9700 in task 3.

## Completion Criteria
Tasks 1 to 4, or a difference inside one group, or a kernel message.

## Reporting
1. **Task 1:** the table with the result, and the first word that differs between the groups.
2. **The rest** as in handoff m0020, with the recommendation: where should the drafter be, with write-ahead off and on?

No home paths, host or user names in the report.
