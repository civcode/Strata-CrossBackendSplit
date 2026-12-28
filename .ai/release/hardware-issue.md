# The pinned issue "Which hardware do you run?"

To be opened by the Human User on GitHub and pinned, once `main` has `mixed_info.py --hardware` (with preview 2). The README's hardware table links to the list of issues, where a pinned issue is at the top.

**Title:** Which hardware do you run? (NVIDIA + AMD in one PC)

**Text:**

---

Strata-MixedGPU runs one AI model on NVIDIA and AMD cards at the same time. So far it has been tested on one PC only. **Please post your cards here, whether it works or not.** Confirmed reports go into the [hardware table in the README](https://github.com/civcode/Strata-MixedGPU#tested-hardware).

**How to post**

1. In the `Strata-MixedGPU` folder, run:

   ```sh
   python3 mixed_split/tools/mixed_info.py --hardware
   ```

2. Paste the output as a comment here.
3. Fill in the three lines at the end:
   - **STATUS:** works, works with problems, or does not work
   - **What I tested:** for example "chat", "a coding agent for an hour" or `./bench.sh`
   - **Notes:** anything others with the same cards should know

The script only reads. It prints your cards, driver versions, ROCm, CUDA, system and processor. It prints no serial numbers and replaces home folders, user and computer names. Please read the output once before you post it.

**Not installed yet?** You can post anyway. The script also works before setup, and it helps to know which cards people want to use. Write "not tried yet" as the status.

**Did something crash or not start?** A short comment here is fine. If you want it to be looked into, please open a separate issue with the **Mixed split report** form, because it asks for the logs.

Speed results are welcome too: attach the report that `./bench.sh` writes to `bench/results/`.

---

**After it is opened:** pin it ("Pin issue" in the right-hand column of the issue page).
