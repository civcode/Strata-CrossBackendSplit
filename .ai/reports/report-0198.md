# Report 0198 — fresh installation

**Verdict: NOT PASSED**

- s12: not done
- s12-again: not done
- s11: not done
- s11-again: not done
- r12: not done
- r11: not done

This is the runner's verdict, not evidence that installation or performance failed. The series could not be started in the required transient user service: `systemd-run --user` returned `Failed to connect to bus: No data available`. This environment also exposes neither `/dev/kfd` nor `/dev/dri`. No GPU run was started; nothing was killed. The six-run installation and speed verdict remains untested. This is one PC and one fresh clone, not a completed installation.

## First-time reader review

- README, Installation / Using existing files: the installation command precedes the warning that setup may move existing model files found in other Strata folders. Proposed wording before the first command: “If you have an existing Strata installation or model files, read Using existing files first; setup may otherwise move model files it finds on the same drive.”
- README, Using existing files: `ROCM_PATH` is listed beside command-line options rather than shown as an environment assignment. Proposed wording: “If ROCm is not in `/opt/rocm`, prefix the command with `ROCM_PATH=/path/to/rocm`.”
- Guide, Install / Choosing the AMD cards: the commands specify card indices but do not say explicitly that the interactive backend selection still matters. Proposed wording: “Select Cross-backend split when prompted; these options select the AMD side.”

Setup did not run, so there are no setup messages to review, no timings with or without builds, and no observed bookkeeping changes. The model and data comparison in the runner was not executed around a run.

## Checks and tables

- Public-address clone, branch `chat/setting-names`, commit `108acf75c`: succeeded; runner's `check` passed and recorded 76 files for its initial inventory.
- Fresh-clone tests: 184 passed, 2 skipped; `regex` was unavailable.
- Fresh-clone vanilla-off check: 13 of 13 files matched the referenced vanilla-plus-backports baseline.
- The prescribed tables command completed; its full verdict is reproduced above. No session or replay tables exist.
- `mixed_info.py --hardware` from s12: unavailable; s12 did not run.
- Expert slots, VRAM, MemAvailable, driver pauses, non-finite events, window or link errors, prompt mismatches and failed requests: not measured. No after-run GPU checks were applicable.

The clone and pending run outputs remain in `out/handoff-0198/`. To finish, run the prescribed series in an environment with the user service and GPU devices available; then generate the tables and complete this report. The model download remains outside the test's scope.
