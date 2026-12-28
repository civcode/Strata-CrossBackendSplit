# The pinned issue "Which hardware do you run?"

To be opened by the Human User on GitHub and pinned, once `main` has `mixed_info.py --hardware` (with preview 2). The README's hardware table links to the list of issues, where a pinned issue is at the top.

**Title:** Which hardware do you run? (NVIDIA + AMD in one PC)

**Text:**

---

Strata-MixedGPU runs one AI model on NVIDIA and AMD cards at the same time. It is developed on a single workstation, so reports from other systems help us learn which combinations of cards work. Confirmed reports are added to the [hardware table in the README](https://github.com/civcode/Strata-MixedGPU#hardware-compatibility). Thank you for contributing.

**How to share your results**

1. In the `Strata-MixedGPU` folder, run:

   ```sh
   python3 mixed_split/tools/mixed_info.py --hardware
   ```

2. Post the output as a comment and complete the three lines at the end:
   - **Status:** works, works with issues, does not work, or not tried yet
   - **What I tested:** for example "chat", "a coding agent for an hour" or `./bench.sh`
   - **Notes:** anything that may help others with the same cards

The script only reads information. It prints your cards, driver versions, CUDA, ROCm, operating system, processor and memory. The output contains no serial numbers, and user names, computer names and home folders are replaced. Please review it before posting.

**Not installed yet?** Your report is still useful, because it shows which combinations people are interested in. The script also works before installation.

**Something did not work?** A short comment here is welcome. For a problem that you would like to have investigated, please open an issue with the **Mixed split report** form, which asks for the logs.

**Speed results** are welcome as well: attach the report that `./bench.sh` saves in `bench/results/`.

---

**After it is opened:** pin it ("Pin issue" in the right-hand column of the issue page).

**The statuses in the README's table:** Developer verified; Community verified (a report that it works); Known issues (a report that it works with issues or does not work); Wanted. Each status is an image in `docs/media/`, for example `<img src="docs/media/status-community-verified.svg" alt="Community verified">` (also `status-developer-verified`, `status-known-issues`, `status-wanted`).
