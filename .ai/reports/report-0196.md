# Report 0196

**Status: Blocked.** The `ab-12` verdict and table are unavailable: no GPU runs were started, and the planned series and tables were not run.

The first attempt stopped because CMake could not find ROCm. On continuation, the corrected build command stopped at configuration because `out/handoff-0196/hip` already uses the Unix Makefiles generator, while the command specifies Ninja. CMake requested removing its cache and files or choosing another build directory; neither was done, because the handoff says nothing in `out/` is deleted and to stop on other build errors. No engine was built and no build-option comparison was possible.

CPU checks on continuation: newly built seam ctest 2/2; system-Python pytest 179 passed, 2 skipped (missing `regex`); virtual-environment server-stop tests 4/4; off-is-vanilla 13/13.
