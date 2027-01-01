# Report m0038

**Yes:** UD-Q4_K_XL ran over all three cards; in the 40-request agent replay, quiet achieved **86.07–86.44 thinking / 141.23–146.09 tool-call tok/s**, and `--fast` achieved **89.43–91.21 / 148.75–160.38 tok/s**, respectively.

## Comparison

The C++ replay starts at request 110, takes 40 requests, uses recorded sampling, as-live cache, and each run's own answers. Context is 262,144; DMTP5 is on; zero-skip and R4 experts are off. Both builds are `daily`. UD uses 9/18/13 layers in both modes; IQ3_XXS uses 14/14/12 quiet and 13/14/13 fast. Quiet puts the drafter on the last R9700; fast puts it on the 4070 and overlaps MTP. The six starts are in the requested order. All 40 recorded prompt counts differed from each replay's own counts. Different answers and only one IQ run per mode limit comparisons; no speed gain is established by these descriptive results.

Think/tool columns are respectively thinking and tool-call phases. Windows are from the timeline, and accepted drafts are the replay's overall acceptance percentage, not accepted tokens per window. GPU J/tok integrates all three cards over the replay, excluding untimed cache preparation. Power and fans are replay-interval averages including incremental prefill and gaps, ordered 4070 / R9700-1 / R9700-2. Temperatures are whole-job peaks, AMD hotspots and NVIDIA core. Sound is median dB(A) at the meter during response decode, not isolated from background; it is not a controlled noise comparison. Prefill columns are single independent, uncached one-token-output requests in quiet mode, in tok/s, at **64,666 / 129,168 / 193,857 / 254,348 actual prompt tokens** respectively. They are repeated in the matching quiet rows, not extra measurements.

| Run | tok/s think / tool | tokens/window think / tool | ms/window think / tool | accepted drafts % | J/tok | W 4070 / AMD1 / AMD2 | peak °C AMD1 / AMD2 / NV core | fans RPM 4070 / AMD1 / AMD2 | sound dB(A) | prefill ~64K / ~128K / ~196K / near 256K |
|---|---:|---:|---:|---:|---:|---|---|---|---:|---|
| UD quiet 1 | 86.44 / 146.09 | 1.94 / 3.88 | 22.27 / 26.26 | 54.10 | 2.87 | 62.0 / 109.7 / 103.9 | 94 / 94 / 64 | 1002 / 1591 / 1232 | 37.4 | 6339.7 / 6204.2 / 5973.1 / 5809.5 |
| IQ quiet | 112.94 / 183.71 | 1.86 / 3.66 | 16.30 / 19.86 | 58.14 | 2.46 | 88.0 / 99.2 / 101.2 | 95 / 99 / 71 | 1021 / 1406 / 1267 | 38.3 | 9682.7 / 9454.1 / 9101.4 / 8635.5 |
| UD fast 1 | 91.21 / 148.75 | 1.54 / 2.34 | 16.85 / 15.11 | 65.57 | 3.60 | 81.0 / 159.8 / 105.6 | 96 / 91 / 67 | 1002 / 1943 / 1264 | 45.5 | — |
| IQ fast | 123.49 / 195.33 | 1.56 / 2.42 | 12.56 / 12.08 | 64.03 | 2.98 | 130.0 / 126.1 / 109.8 | 98 / 106 / 72 | 1065 / 1537 / 1345 | 42.8 | — |
| UD fast 2 | 89.43 / 160.38 | 1.53 / 2.60 | 16.95 / 15.60 | 66.27 | 3.46 | 82.2 / 162.1 / 107.7 | 97 / 96 / 67 | 1005 / 2002 / 1316 | 43.2 | — |
| UD quiet 2 | 86.07 / 141.23 | 1.94 / 3.63 | 22.38 / 25.39 | 55.14 | 2.91 | 61.2 / 108.1 / 104.8 | 98 / 94 / 67 | 1003 / 1539 / 1229 | 44.7 | 6339.7 / 6204.2 / 5973.1 / 5809.5 |

## Start, memory and correctness

The Q4 files match [Unsloth's Hugging Face file listing](https://huggingface.co/api/models/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/tree/main/UD-Q4_K_XL?expand=true): sizes 49,524,185,280 and 3,858,659,584 bytes, SHA-256 `acaa1922b5c5ec587179a7781ae1d144a985b7929406e9a21c4d59dc0a594c8d` and `c874ab8b2eac25887ac94889ef1bf966f91945e35f107f020d1f1b84b94ff5c4`. No download was started. `test_nano.py` and `test_ncx_tools.py` passed (37 tests); the stand-in `exact` group passed with `TOY=ud-q4`, and its two toy GGUF files were deleted. The stand-in is not a GPU arithmetic test.

Both modes planned and used **9/18/13** layers, 4070 / R9700-1 / R9700-2. Planner-reported spare after reservations was **3.7 / 4.8 / 10.9 GiB** quiet and **3.7 / 4.8 / 12.3 GiB** fast. Engine layer-stage plans were **11.51 / 26.64 / 20.21 GiB** quiet and **11.51 / 26.64 / 19.14 GiB** fast; the fast drafter is an additional process on the 4070. Layer stages reported ready in 12.3 / 20.5 / 16.8 s quiet and 13.0 / 21.3 / 19.0 s fast; server readiness after its launch was 23.3 / 26.0 s. The startup logs show DMTP5 loaded and the CPU picture module; the short text and picture requests both returned sensible answers in both modes.

At layer-stage readiness, engine-reported used/free was **11.04/4.53, 25.95/5.91, 18.40/13.46 GiB** in quiet, before the host drafter's allocation. With the drafter loaded, sampled totals after the short request were **11.07/4.50, 26.25/5.61, 19.77/12.09 GiB** quiet and **13.34/2.23, 26.27/5.59, 18.70/13.16 GiB** fast. Free is the engine-reported card budget minus sampled used, and is approximate; it includes desktop use. After the longest quiet request, sampled totals were **11.06/4.51, 26.25/5.61, 19.78/12.08 GiB**. Lowest sampled available system RAM over all jobs was **42.5 GiB**. After fast's longest request, at 199,936 tokens, sampled totals were **13.36/2.21, 26.28/5.58, 18.71/13.15 GiB**; a fast 256K request was not run.

| Temperature-zero check | Coding request | 199,936-token prompt, 800 generated tokens |
|---|---|---|
| Quiet, drafting on vs off | Identical | Identical |
| Fast vs quiet, 9/18/13 and 4070 drafter in both | Identical | Identical |

The 20 long-context facts were **20/20** in quiet. The comparisons include answer, reasoning, tool-call and finish fields; no first differing token was found. UD-Q8_K_XL was not present, so task 7 was not run.

## Safety and evidence

The user instructed: “The hardware budget of this handoff is 75 minutes on the cards; it replaces the 30 minutes of the project file.” The increased hardware exposure was the risk; approximately **40.2 GPU-job minutes**, including setup and shutdown, were used. No deliberate cooling breaks were taken; polling the detached jobs did leave some unintended idle gaps before subsequent starts. All GPU jobs used `HSA_ENABLE_SDMA=0`; no GPU process was SIGKILLed, and no card or driver settings were changed. The detached supervisor monitored temperature and the kernel log and performed after-run checks. All 15 GPU jobs ended, devices remained present, and the final device/process check was normal. No disallowed new amdgpu or NVRM message was observed. One permitted workqueue CPU-hog message appeared at **18:27:50**, reporting **259 times**; it was not treated as a stop. Highest sampled R9700 hotspots were **99 / 106 °C**, NVIDIA core **73 °C**. No OOM occurred.

Raw logs, checks, timeline traces, system-probe samples, sound recording and private workload results are in `out/handoff-m0038/`. The standing settings and `nano` defaults were not changed.
