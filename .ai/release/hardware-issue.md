# The pinned issue "Hardware compatibility"

To be opened by the Human User on GitHub and pinned, now that `main` has `mixed_info.py --hardware` (since 2026-12-30). The README's hardware table links to the list of issues, where a pinned issue is at the top.

**Title:** Hardware compatibility

**Text:**

---

Strata-CrossBackendSplit runs one AI model on NVIDIA and AMD cards at the same time. It is developed on a single workstation, so reports from other systems help us learn which combinations of cards and models work. Confirmed reports are added to the [hardware table in the README](https://github.com/civcode/Strata-CrossBackendSplit#hardware-compatibility). Thank you for contributing.

## This issue is for reporting hardware compatibility

Please create a separate issue for everything else. If something did not work, the [Mixed split report](https://github.com/civcode/Strata-CrossBackendSplit/issues/new?template=mixed_split_report.yml) form asks for the logs; you can link that issue in your comment here.

## How to share your results

1. In the `Strata-CrossBackendSplit` folder, run:

   ```sh
   python3 mixed_split/tools/mixed_info.py --hardware
   ```

2. Post the output as a comment and complete the three lines at the end:
   - **Status:** works, works with issues, does not work, or not tried yet
   - **What I tested:** the model, and for example "chat", "a coding agent for an hour" or `./bench.sh`
   - **Notes:** anything that may help others with the same cards

The first comment shows an example.

The script reads system information, such as your model, cards, driver versions, CUDA, ROCm, operating system, processor and memory. The output contains no serial numbers. User names, computer names and home folders are replaced. Everything stays on your device. Please review the output before posting it here.

**Not installed yet?** Your report is still useful, because it shows which combinations people are interested in. The script also works before installation.

---

**First comment:** the output of the command on the developer's workstation, with Status, What I tested and Notes filled in, as the example.

**After it is opened:** pin it ("Pin issue" in the right-hand column of the issue page).

**The statuses in the README's table:** Developer verified; Community verified (a report that it works); Known issues (a report that it works with issues or does not work); Wanted. Each status is an image in `docs/media/`, for example `<img src="docs/media/status-community-verified.svg" alt="Community verified">` (also `status-developer-verified`, `status-known-issues`, `status-wanted`).
