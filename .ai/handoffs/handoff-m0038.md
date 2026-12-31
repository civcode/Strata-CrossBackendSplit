# Handoff m0038: remove the old builds

**Created by Claude Opus 5.6** (as Chat AI), 2026-12-31.

## Tier
1

## Objective
The Human User keeps two builds of Mistral: `daily` (default of `./nano`) and `win` (the way back). The older ones go. Giving this handoff to the Coding Agent is his word for the deletions listed here, and for nothing else.

## Context
- Branch `mistral/m9-strata-0.2.47`: `git fetch --prune origin`, a clean `git status` (the Human User's untracked folder in `docs/bench-results/` does not count), `git pull --ff-only`. No new worktree.
- Old branches on GitHub were removed on the same day. Local branches and worktrees are not part of this handoff.

## Tasks
1. **Look first, delete nothing.** In the root of this working folder: all `build*` folders with their size and date, and the free space of the disk.
2. **Check that `daily` and `win` are complete:** for each, both programs answer `split-info`; `./nano triple-256k --dry-run` and `./nano triple-256k --fast --dry-run` pass, with the default and with `--build win`.
3. **Nothing may run or point there:** no engine or server is running from a folder of the list; no file in `out/nano/` and not `out/handoff-m0001/nano-hip.json` names one of them in a way `./nano` still uses (`./nano` replaces the programs in the one-card config by itself).
4. **Delete exactly these folders,** `build-ncx-hip-NAME` and `build-ncx-cuda-NAME`, where they exist: `split`, `vision`, `pictures`, `overlap`, `chats`, `chats2`, `write`, `draft`, `v47`, `keys`, `keys2`, `keys3`, `prof`, `awake`. Only real folders directly in the root of this working folder; a link is reported, not followed.
5. **After it:** task 2 again, the free space, and the `build*` folders that are left.

## Constraints
- **Every other folder stays,** also a `build*` folder that is not in the list: name it in the report with its size.
- Not touched: `build-ncx-hip-daily`, `build-ncx-cuda-daily`, `build-ncx-hip-win`, `build-ncx-cuda-win`, everything in `out/`, model files, recordings, the working folder of the Qwen project and other worktrees.
- No sudo. No GPU run: `--dry-run` and `split-info` only.
- If a check of task 2 or 3 fails: delete nothing and report.

## Hardware Test Budget
None.

## Reporting
Short: what was deleted with its size, what is left, free space before and after, and the checks of tasks 2 and 5. No home paths, host or user names.
