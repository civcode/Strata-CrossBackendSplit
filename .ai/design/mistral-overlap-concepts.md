# Keeping three cards busy: MTP windows and prompt chunks

30 December 2026, Claude Opus 5.6 (Chat AI), on the Human User's word. What the Qwen split does, what the Mistral split has, and what is open. The whole plan is in [`mistral-optimization.md`](mistral-optimization.md).

## In short

**Both concepts cut the work into shorter pieces, so that the next card can start while the previous piece is still under way.** Without that, the RTX 4070 Ti SUPER and the two R9700s take turns, and each card waits most of the time.

```
taking turns (2 pieces done)             overlapping (4 pieces in the same time)
4070          1        2                 4070          1  2  3  4
first R9700      1        2              first R9700      1  2  3  4
second R9700        1        2           second R9700        1  2  3  4
```

This is the ideal case. For windows, at most two are under way at once, and the second one is a guess that can be wrong.

| | Writing (MTP windows) | Reading (prompt chunks) |
| --- | --- | --- |
| Piece that gets shorter | Drafts per window | Tokens per chunk |
| Qwen setting | `--mtp-max-t 2`: one draft per window | `STRATA_MIXED_PF_PLAN=700` |
| Effect on Qwen | Thinking about 10% faster than with three drafts | 2,000 to 8,000 new tokens read 23 to 41% faster |
| State in Mistral | **Missing:** overlapped windows carry up to three drafts and more | Mostly there: chunks are about 2,000 tokens; shorter prompts still go card by card |
| Can answers change? | No, every draft is checked | Slightly, because other chunk sizes round differently |

The short windows come first. Writing takes over 80% of the time in the C++ session, reading about 10% (report m0024).

## Writing: MTP windows

A window holds one known token plus the drafter's guesses. All cards check it, and only the last card can say how many guesses were right.

With overlap, the first card starts the next window before that answer is there. **The head start counts only if every draft in the current window was right, and the token after them too.** Otherwise the early window is thrown away. That is why the length matters: one right draft is far more likely than three in a row.

### What Qwen showed

`--mtp-max-t` counts the window's tokens, so 2 means one draft and 4 means three. Report 0163 replayed one C++ session with overlap on three cards:

| Tokens per MTP window, at most | Thinking, tok/s | Tool calls, tok/s | Drafts accepted |
| --- | --- | --- | --- |
| **2 (the default)** | **114.4** | 158.8 | 82% |
| 3 | 109.8 | 160.9 | 77% |
| 4 | 103.0 | 163.7 | 71% |
| 5 | 101.1 | 151.9 | 68% |
| 6 | 95.9 | 142.9 | 64% |

- **Wrong early windows:** 68 to 73% with up to 4 tokens, 39 to 50% with up to 2 (one NVIDIA and one AMD card, report 0140).
- **Overlap as a whole:** 113 to 138 tok/s, with power up from 288 to 425 W (report 0170). Without overlap Qwen used three drafts, because then a longer window pays.
- **Copied text may stay long.** Only the drafter's own guesses are kept short. Text copied from the conversation still runs to 5 tokens.
- **No drafting on a weak guess:** the drafter works on the next window only when it has a real chance of being used (`STRATA_MIXED_CHAIN_GATE`).
- **Windows before drafts:** on the 4070, a window's work goes ahead of the drafter's (`STRATA_MIXED_FRONT_PRIO`).

### State in Mistral

| Concept | State |
| --- | --- |
| Two windows under way | Done: `--overlap-mtp on` (M7) |
| Drafter on the 4070 | Done: `--drafter 4070` (M8) |
| **Short windows with overlap** | **Missing.** `NCX_MTP_DEPTH` limits the current window to three drafts, but not the early one (`ncx_pipe.inc`). Other depths were tested only without overlap (report m0019) |
| No early start on a weak guess | Done, `NCX_OVERLAP_MTP_MIN_CHANCE`, 0.3 at first, 0.15 since report m0032. Lower and higher values were tested on two short requests only (report m0018) |
| Windows before drafts on the 4070 | Done in another way: a draft step waits until the card has finished its part |
| Long copied windows | Up to 32 tokens with Strata 0.2.47, but only without overlap (`kPipeRows` is 8) |

**What this may explain:** overlap brought Mistral 6 to 8%, against 22% on Qwen. Thinking gained only 3% from `--fast`, tool calls 12% (report m0024). A bit more than half of the early windows were right for code (report m0018).

## Reading: prompt chunks

A prompt is known in advance, so nothing has to be guessed. While one card reads chunk 1, the card before it can already read chunk 2. **This works only if the prompt is cut into at least two chunks.**

### What Qwen showed

- **Reading ahead** (`STRATA_MIXED_PF_AHEAD`): the 4070 starts the next chunk while the R9700s still work on the current one. The first version made 16K and 32K prompts 13 and 16% faster (report 0078).
- **Not stopping at checkpoints** (`STRATA_MIXED_CKPT_AHEAD`): prompts of 32K, 64K and 128K are read 16, 28 and 37% faster (report 0173).
- **Chunk size:** 8K was best on three cards. A prompt read as one large chunk leaves one side waiting (report 0103).
- **Smaller chunks for medium prompts** (`STRATA_MIXED_PF_PLAN=700`): a prompt that fits in one chunk is cut into pieces of about 768 to 2,048 tokens. Seconds until it was read, behind 50,000 cached tokens (report 0190):

| New tokens | One chunk | Cut into pieces | Change |
| --- | --- | --- | --- |
| 1,079 | 0.57 s | 0.56 s | none |
| 2,160 | 0.92 s | 0.71 s | -23% |
| 4,364 | 1.64 s | 1.07 s | -35% |
| 8,169 | 2.79 s | 1.64 s | -41% |

**Two limits:** with a 16 GB AMD card, smaller chunks made reading slower, because experts had to be loaded again for every chunk. That does not apply to Mistral on these cards, where all experts are in card memory. And one replay hit a rare fault (non-finite logits), which the engine caught. It did not come back in 800 further reads, and its cause is open (report 0191).

### State in Mistral

| Concept | State |
| --- | --- |
| Reading ahead on every card | Done (M5), on by default |
| Not stopping at checkpoints | Done: checkpoints are part of the plan |
| Chunk size | About 2,000 tokens, so overlap starts much earlier than on Qwen |
| **Prompts below about 2,000 new tokens** | **Open:** one chunk, card after card |

Measured on three cards (report m0012):

| Prompt tokens | Card after card | Overlapping | Gain |
| --- | --- | --- | --- |
| 1,784 | 0.71 s | 0.71 s | none, one chunk |
| 4,533 | 1.78 s | 1.13 s | 1.6 times |
| 21,249 | 7.36 s | 3.43 s | 2.2 times |
| 102,850 | 35.80 s | 15.81 s | 2.3 times |

The remaining gain is small. Reading took 42 of about 444 seconds in the C++ session, and only part of that is prompts of 1,000 to 2,000 tokens.

## Next steps for Mistral

1. **Short windows with overlap.** A setting limits the drafter's guesses per window to 1, 2 or 3, for the current and the early window. Copied text keeps its own limit.
   - Test: the same C++ replay with 1, 2 and 3 drafts, plus the present setting first and last.
   - Keep it if thinking gets faster and J/tok does not rise. Answers must stay identical.
2. **The threshold for an early start,** tested again with short windows, separately for thinking and tool calls.
3. **Long copied windows together with overlap.**
4. **Smaller chunks for prompts of 1,000 to 2,000 new tokens,** only if the profile shows that reading them costs real time. This needs its own check of the answers.

Every test reports thinking and tool calls apart, in tok/s, with tokens and milliseconds per window, J/tok, and fan and hotspot per card.

## Sources

- Qwen project, reports 0078, 0103, 0140, 0163, 0170, 0173, 0190 and 0191: `git show origin/release/mixed-split-preview:.ai/reports/report-NNNN.md`
- Mistral project, reports m0012, m0018, m0019 and m0024 in `.ai/reports/`
