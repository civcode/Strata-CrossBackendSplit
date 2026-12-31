# Report 0196

**Status: Blocked.** No GPU runs were started; the `ab-12` verdict and all measurements are unavailable. The fixed series, config generation and tables were not run.

CPU checks: the existing 0191 HIP build's seam-library ctest passed 2/2; this tests the previously built binaries, not a new build. `check_off_is_vanilla.py` passed 13/13. The requested system-Python pytest run had 179 passes and 2 failures because the `regex` module was unavailable; the checkout's virtual environment did not have pytest installed.

The new HIP build stopped at CMake configuration: `find_package(hip)` could not find `hipConfig.cmake` or `hip-config.cmake`. No engine was built. In accordance with the handoff's instruction to stop on build problems other than a compile error in the new lines, no further build attempt was made.
