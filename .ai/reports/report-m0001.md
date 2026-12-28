# Report m0001

**Status: Complete.** Tier 2, 2026-12-28. All tasks ran and no source file was changed. About 7 of the 45 GPU minutes were used, always
with `HSA_ENABLE_SDMA=0`. Outputs are in `out/handoff-m0001/`.

## 1. The files

| File | Size | SHA-256 | Read time |
| --- | --- | --- | --- |
| IQ3_XXS | 37,009,231,456, correct | correct | 28.1 s (1.3 GB/s) |
| IQ3_S | 39,965,122,144, correct | correct | 30.4 s (1.3 GB/s) |

- Read with direct I/O, piped into `sha256sum`: 1.3 GB/s is a lower limit for the disk, because the hash may be the slower part.
- Free at the end: 87 GiB on the models' disk, 112 GiB on the working directory's disk.
- **IQ2_XS is being downloaded** into the model folder by an `hf download` that this turn did not start. It ran during the GPU tests and
  was not finished when this was written.
- The old models folder still exists, with Qwen and other models; there is no Nano in it. A Qwen3.8-Flash-Next GSQ-RCO folder is in
  the old and in the new place; the contents were not compared.

## 2. Builds

| Build | Commit | Result | Compile time |
| --- | --- | --- | --- |
| HIP (gfx1201, ROCm 10.1) | `0b5104e45` | first try, `--version` names HIP | 64 s |
| CUDA (sm_89, 13.0) | `0b5104e45` | first try, `--version` names CUDA | 103 s |
| HIP with the split | `c156e49c4` | first try | 64 s |
| CUDA with the split | `c156e49c4` | first try | 105 s |

**The CUDA program is called `ncx`, not `strata-nemochonk`.** Only the HIP CMake file renames it; in the CUDA one, `strata-nemochonk` is
another target. Paths in later handoffs need `build-ncx-cuda*/ncx`.

## 3. Tests

All speeds are single runs as the engine prints them: no comparison.

**R9700 alone (`gen`, `golden`):** no error. All 7,689 golden positions are finite. **`repeatable`:** both golden folders are identical.
`gen` wrote 84 to 93 tok/s (no drafter; made-up tokens).

```text
PLAN: context 0.78 + trunk 2.37 + state 0.34 (kv_max 0.31) + scratch 1.07 + experts 26.93 (pool 10696) = 31.48 GiB of budget 31.86 GiB
READY: trunk 2.49 GiB + experts 27.25 GiB (pool) + state 0.34 GiB; GPU used 31.48 GiB of 31.86 GiB (plan 31.48 GiB, delta 0 MiB); load 25.8s
```

12,685 of 14,336 experts were in VRAM. The others are copied over PCIe when needed; the engine turned its CPU experts off by itself.

**Setup:** finished, and the Qwen `settings.json` has the same checksum before and after. It downloaded about 1.7 GB plus Python packages. Four surprises:
- **It installed the CUDA engine (593 MB) although `--backend hip` was given.** The config says `"backend": "hip"` with
  `"exe": "component:strata-nemochonk"`. The start script setup wrote was not tried; the tests used our own HIP build.
- That engine went to the user's shared Strata components folder (750 MB, new), not to `--data-dir`. It was left there.
- The run config, start script and Python environment are in `terminal/` of the working directory (git-ignored). `Strata-data-mistral`
  is empty; no `settings.json` was written there.
- As expected, the config had no `HSA_ENABLE_SDMA` and no `--conversation-cache-mib`; both were added to the copy.

**Server on the R9700, 131,072 context:** effective engine options
`--ctx 131072 --conversation-cache-mib 0 --dmtp5 ... --ram-gib 30.49 --vram-gib 31.51` (the server added the last two).

```text
PLAN: context 0.78 + trunk 2.37 + state 1.29 (kv_max 1.25) + scratch 0.57 + experts 25.05 (pool 9951) = 31.14 GiB of budget 31.51 GiB
READY: trunk 2.49 GiB + experts 25.59 GiB (pool) + state 1.28 GiB; GPU used 30.41 GiB of 31.86 GiB (plan 31.14 GiB, delta -746 MiB); load 29.2s
```

`DMTP-5 loaded` is in the log, an `auto conversation cache` line is not. In the first round, three answers reached their token limit while still
thinking, so those three were sent again to a second server start with more room:

| Request | Result | tok/s | Drafts accepted / drafted |
| --- | --- | --- | --- |
| Short question | correct (Canberra), 268 tokens | 127 | 137 / 223 |
| Coding (second round) | plausible, complete code (not executed); 2,917 tokens, 2,537 of them thinking | 131 | 1,215 / 1,927 |
| Document, 21,240 tokens (second round) | sensible; read in 7.0 s (3,013 tok/s), 837 written | 131 | 373 / 747 |
| Follow-up (second round) | sensible; **22,076 of 22,094 tokens kept**, first token after 0.1 s | 137 | 237 / 446 |
| Stopped after about 60 tokens | engine stopped at once; the next question was answered correctly | 163 | 40 / 62 |

In the first round the follow-up kept 20,480 of 21,255 tokens, because the unfinished thinking was not part of the next prompt.

**Session with checkpoints:** `complete` twice and **`identical`**. 12 of 14 turns kept tokens; the other two are the first turn and the one
after the foreign conversation, as designed. Drafts: 111 of 217 and 111 of 216 accepted (low because the tokens are made up).

| MiB | RAM available before / lowest / after | Swap before / ready / during the turns / after |
| --- | --- | --- |
| Session A | 56,555 / 22,116 / 56,468 | 810 / 950 / 949 falling to 939 / 939 |
| Session B | 56,488 / 21,146 / 55,553 | 939 / 1,019 / 1,023, constant / 1,023 |

**Swap grows while the model loads, not while it works.** I did not end the sessions for the 140 and 80 MiB during loading; a guard around the tool
would have sent QUIT at 64 MiB more after `READY` or 256 MiB in all. The largest step was the first server start: from almost 0 to about
1.6 GiB, seen only after loading; it did not grow during the requests. The server's `--ram-gib 30.49` pins 30.49 GiB; without it, as in the
sessions, the engine limits itself to 25.71 GiB (the TTM limit). The second server start added only 42 MiB, so the cause of the first step
is not established (the download ran at the same time).

**4070, `gen`, 2 prompts:** it answers, 54 and 84 tok/s. Lowest available RAM 21,331 MiB, swap +30 MiB.

```text
PLAN: context 0.78 + trunk 2.37 + state 0.03 (kv_max 0.31 elastic) + scratch 1.28 + experts 10.74 (pool 4266) = 15.19 GiB of budget 15.57 GiB
READY: trunk 2.66 GiB + experts 10.59 GiB (pool) + state 0.03 GiB; GPU used 15.25 GiB of 15.57 GiB (plan 15.19 GiB, delta 61 MiB); load 24.1s
```

4,944 of 14,336 experts were in VRAM. The log says `host link 6.7 GB/s ... CPU experts off (off at >= 18 GB/s)`: off despite the slow link. From
reading the code only, the rule on the share of experts in VRAM may be the reason.

## 4. Split code (`c156e49c4`, no GPU run)

| Command | Result |
| --- | --- |
| `split-info`, both | same `build` `0.1.96-c156e49c413d`, protocol 9, backends `hip` and `cuda` |
| `check_off_is_upstream.py` | `off is the base` |
| `test_ncx_tools.py` | `OK`, 6 tests |
| `mixed_split` build and `ctest` | 3 of 3 passed |
| `fake_gpu/build.sh` | built, 100 s |
| `run_split_tests.py` | `all passed`, 99 checks, 55 s |

No corrections were needed, so nothing was committed on that branch.

## 5. Abnormal-state check

`normal` after each GPU run: cards present, no restart, no kernel errors. All engines ended by themselves or on SIGINT; none is left running.
- **`after_run.py` does not see a leftover `ncx`:** it looks for programs named `strata`. I checked for `ncx` and `strata-nemochonk` separately.
- Kernel warnings, not errors: `amdgpu` work queues "hogged CPU" (`restore_userptr`, `svm_range_restore`, `kfd_process_wq_release`),
  around engine runs.

## 6. Recommendation for the next handoff

- Nothing found here is in the way of the IQ2_XS baseline or the first split run on two R9700s. The split itself has still not run on a card.
- There is room for IQ2_XS; its download is under way. Check size and SHA-256 first.
- Watch RAM and swap while loading: one process pins 25.7 to 30.5 GiB of the 60 GiB. What two split processes need was not measured.
- Use `build-ncx-cuda*/ncx`, and add `ncx` and `strata-nemochonk` to `after_run.py`.
- Always replace setup's `exe` on AMD: setup installs a CUDA engine there.
