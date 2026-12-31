# Report m0034 — key-search diagnostic

## Ladder at 182,000 keys

First R9700 and RTX 4070 Ti SUPER, side by side. Times are **µs**, two independent runs shown as a range (equal rounded values shown once). “Other” rotates six key sets; “rested” includes host-to-device launch and synchronization after 15 ms idle. A dash means that backend does not expose that rung. These are two runs, not the three fresh starts normally required for benchmark claims; differences within their spread are not established.

| Rung | R9700 other | R9700 rested | 4070 Ti SUPER other | 4070 Ti SUPER rested |
|---|---:|---:|---:|---:|
| an empty kernel | 2.3 | 478.1–487.8 | 1.4 | 55.5–55.8 |
| in a row, 4 bytes per lane | 77 | 541–561 | 75 | 132–133 |
| in a row, 8 bytes per lane | 76 | 552–557 | 75 | 133–134 |
| in a row, 16 bytes per lane | 76 | 552–557 | 75 | 133 |
| the same, 128 lanes per block | 76 | 547–554 | 75 | 114–132 |
| one key per warp and no more (the old kernel's reading) | 76 | 543–558 | 75 | 129–133 |
| 16 keys at once (way 1's reading) | 222 | 700–720 | 111 | 142–170 |
| whole keys through shared memory (way 2's reading) | 76 | 555–559 | 75 | 97–132 |
| the matrix steps alone | 6.7 | 486.7–494.9 | 17.2 | 68.9–69.3 |
| old kernel, 1 row | 104 | 565–592 | 84–85 | 111–141 |
| old kernel, 1 row, then the choice | 158.5–159.0 | 645.5–656.8 | 104.4–105.2 | 152.1–157.6 |
| new 1 kernel, 1 row | 226 | 695–721 | 77 | 105–136 |
| new 1 kernel, 1 row, then the choice | 290.0 | 760.3–790.3 | 99.0 | 149.2–151.6 |
| new 2 kernel, 1 row | 81 | 531–557 | — | — |
| new 2 kernel, 1 row, then the choice | 144.1–144.3 | 605.7–617.9 | — | — |
| new 3 kernel, 1 row | 224 | 688–717 | — | — |
| new 3 kernel, 1 row, then the choice | 287.2–287.3 | 756.3–791.1 | — | — |
| old kernel, 2 rows | 150 | 620–649 | 135–137 | 187–192 |
| old kernel, 2 rows, then the choice | 204.6–205.4 | 676.4–723.7 | 156.9–157.7 | 209.2–212.0 |
| new 1 kernel, 2 rows | 226 | 697–724 | 79 | 135–138 |
| new 1 kernel, 2 rows, then the choice | 290.2–290.4 | 785.4–799.7 | 100.9–101.0 | 152.8–154.3 |
| new 2 kernel, 2 rows | 83 | 557–592 | — | — |
| new 2 kernel, 2 rows, then the choice | 147.1–147.2 | 635.9–661.5 | — | — |
| new 3 kernel, 2 rows | 223 | 713–739 | — | — |
| new 3 kernel, 2 rows, then the choice | 287.2 | 783.6–819.7 | — | — |
| old kernel, 4 rows | 255–257 | 738–761 | 251–253 | 295–314 |
| old kernel, 4 rows, then the choice | 320.5–322.1 | 837.5–852.9 | 279.0–281.5 | 322.6–331.3 |
| new 1 kernel, 4 rows | 227 | 691–763 | 80 | 134–138 |
| new 1 kernel, 4 rows, then the choice | 300.3–300.6 | 773.5–854.2 | 105.4 | 149.7–157.8 |
| new 2 kernel, 4 rows | 86 | 567–604 | — | — |
| new 2 kernel, 4 rows, then the choice | 159.4–159.5 | 623.6–704.3 | — | — |
| new 3 kernel, 4 rows | 225 | 690–754 | — | — |
| new 3 kernel, 4 rows, then the choice | 297.1–297.4 | 803.7–832.2 | — | — |
| the choice alone, 1 row | 62.6 | 563.9 | 23.1–23.2 | 94.0–95.3 |
| the choice alone, 2 rows | 63.0–63.1 | 567.8–584.0 | 25.1–25.2 | 49.2–96.2 |
| the choice alone, 4 rows | 72.9–73.0 | 581.8–592.9 | 29.4–29.5 | 94.8–96.1 |

## What the rungs show

- The first R9700 reads **615 GB/s** with 16-byte contiguous loads or one key per warp, `other` (76 µs, 46.6 MB), close to the stated 640 GB/s rating. The old kernel's read-only rung itself also reaches 615 GB/s; the **whole** old kernel, one row, reaches 447–449 GB/s (about 27% below that reading ceiling). Four rows reach 181–182 GB/s, but this effective figure counts the key bytes only once although the old implementation does more work per row. Way 1's reading alone is 210 GB/s, about 66% below the ceiling, and the whole new 1 kernel is 205–206 GB/s. Way 2's shared-memory reading alone is 611 GB/s, its whole kernel 539–577 GB/s for 1–4 rows. These are measured modes, **not a kernel selection**.
- The matrix-steps-alone rung is 6.7 µs `other` on R9700 (17.2 µs on NVIDIA), small beside 76–222 µs read rungs, though not zero. Whole old one-row is 104 µs versus 76 µs reading alone; whole new 1 is 226 µs versus 222 µs; whole new 2 is 81 µs versus 76 µs. Do not infer additive costs from separately timed kernels.
- The R9700 empty-kernel `rested` time is 478–488 µs versus 2.3 µs `other`; the first launch after rest is much slower even without reading. The 4070 empty rung is 55.5–55.8 µs versus 1.4 µs. Host launch/synchronization is included, so these numbers do not isolate device execution. Sampled AMD clocks fall during the rest windows, consistent with clock/power-state changes, but the samples do not establish which part of the overhead the clocks cause.
- The earlier ~100 µs vs ~50 µs choice increment is not a fixed extra cost of selection after the new kernel. At one row, `again`, the new 1 combined rung is 254.6–258.5 µs versus 155 µs alone (roughly 100 µs), whereas `other` is 290.0 minus 226 ≈ 64 µs; choice alone is 62.6 µs. Old `other` adds roughly 55 µs. Cache residency and ordering are plausible contributors, but this timing does not identify a proven mechanism. Compare 4-row choice-alone 72.9–73.0 µs and the combined rungs; the choice itself is material.
- `GPU_MAX_HW_QUEUES=1` and `HIP_FORCE_DEV_KERNARG=1` each ran once: other empty 2.3 µs, new 1 one-row 226 µs, choice alone 62.6 µs in both; no material change in those rungs. Single runs do not establish equivalence. Both names occur in this installation's HIP runtime binary; no claim that either changed runtime behavior.

## Clocks, configuration and builds

- Both R9700s report **UMC ECC enabled** (also DF enabled; many other blocks disabled), `BOOTUP_DEFAULT` power profile, `auto` performance level. Highest *listed* DPM levels: core 2350 MHz, memory 1258 MHz, on both; actual sampled core readings exceed that listed level, so the list is not an observed cap. No setting was changed.
- Sampling every 85 ms, all cards throughout each run: 17,886 samples, maximum adjacent gap 86 ms. For the first 182k run, approximate phase windows inferred backward from each rung's completion: first R9700 median core/memory/power `again` 3332/772 MHz/208.5 W, `other` 3394/1258 MHz/209 W, `rested` 103/1124 MHz/44 W; second R9700 3365/772/209, 3432/1258/211, 101/1124/45. NVIDIA 2805/10251/157.6, 2790/10251/179, 2790/10251/210.2. These are approximate windows, not launch-instant measurements; 15 ms sleeps and sub-ms launches are shorter than the sampling interval and sysfs/driver polling can lag. NVIDIA clocks/power are NVML, AMD sysfs; telemetry and event timestamps are in `out/handoff-m0034/`.
- Highest sampled R9700 hotspots: 103 °C and 107 °C; NVIDIA reported GPU temperature max 72 °C (not a hotspot reading). All R9700 memory temperatures stayed below their reported 108 °C critical limits. No 112 °C hotspot condition occurred.
- Both new Release builds report `0.1.99-03f21e6cd39f`, protocol 12, HIP gfx1201 and CUDA sm_89. `check_off_is_upstream.py` passed; `python3 -m pytest mixed_split/tests/test_ncx_tools.py -q`: 15 passed. No engine changes; no other builds modified.
- ROCm 10.1.0; HIP 7.16.26385; AMD clang 24.0.0git, LLVM commit `d6f6cb691863e9258034ab48c1dfce21689d5606`. Linux kernel `7.0.0-44-generic`; in-tree amdgpu reports no module version, `srcversion` `33F1433450E7B3F0972D7EC`. NVIDIA driver 580.196.07.
- HIP command below is the complete CMake compile command, with the checkout path replaced by `$PWD` for portability. It specifies `-O3` twice, no `-mcumode`, no explicit wave-size switch, and **no `-mllvm` options**. This command alone does not establish the compiler's implicit wave-size or execution mode.

```sh
/opt/rocm/core-10.1/lib/llvm/bin/clang++  -DNCX_VERSION=\"0.1.99\" -DNOMINMAX -DSTRATA_MIXED_SPLIT=1 -DSTRATA_USE_HIP=1 -DSTRATA_WMMA_GFX11=1 -DUSE_PROF_API=1 -DWIN32_LEAN_AND_MEAN -D_CRT_SECURE_NO_WARNINGS -D__HIP_PLATFORM_AMD__=1 -D__HIP_ROCclr__=1 -I$PWD/engine/third_party/stb -I$PWD/engine/src/nemochonk/ncx -I$PWD/build-ncx-hip-keys2/mixed_split_generated -I$PWD/engine/include/strata/hip_compat -I$PWD/engine/src/nemochonk -I$PWD/engine/include -I$PWD/engine -I$PWD/engine/third_party/zstd-dec -I$PWD/engine/third_party/zstd-dec/common -I$PWD/engine/third_party/zstd-dec/decompress -I$PWD/mixed_split/include -O3 -DNDEBUG -std=gnu++20 --offload-arch=gfx1201 -include $PWD/engine/include/strata/hip_compat/cuda_runtime.h -w -O3 -freciprocal-math -ffp-contract=fast -fno-math-errno -fgpu-flush-denormals-to-zero -o CMakeFiles/ncx.dir$PWD/engine/src/nemochonk/ncx/ncx_kernels.cu.o -x hip -c $PWD/engine/src/nemochonk/ncx/ncx_kernels.cu
```

## Runs and safety

All 24 requested base runs (two per card and key count) and two variable runs completed, sequentially, with `HSA_ENABLE_SDMA=0`. Full numeric output is committed in `.ai/runs/m0034/`; telemetry, per-run kernel logs and build logs are local in `out/handoff-m0034/`. Runtime was about 25 minutes, below the 30-minute hardware budget. No model or replay was run. No SIGKILL, sudo, power/clock/ECC/profile changes, or new worktree.

After each run the journal was checked from its pre-run cursor for amdgpu/NVRM and PCIe/storage error indications; none occurred. Both AMD sysfs devices and NVIDIA NVML responded after each run; the started job had exited. The final process check found no benchmark process. `dmesg` was inaccessible without privileges, so kernel logs were read with `journalctl -k`. Before the monitored runs, two mistakenly invoked `mixed-info` commands returned `open : cannot open`; both used `HSA_ENABLE_SDMA=0`, exited, and produced no diagnostic measurements. The kernel journal had no new driver messages; the correct `split-info` commands then confirmed the builds.
