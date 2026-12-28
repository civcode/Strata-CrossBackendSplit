# How the Mistral branches differ from upstream

Reference: upstream Strata 0.2.44 (`464a7bde8`). Kept current by Chat AI.

## Carried fix (always on)

| File | What it changes | Why |
| --- | --- | --- |
| `engine/src/nemochonk/ncx/ncx_state_copy.hpp` (new), used in `ncx_serve.inc` and `ncx_main.cu` | On AMD, saved conversation state goes between card and RAM through a pinned 4 MiB buffer, and each piece is waited for. On NVIDIA the call is upstream's own. | ROCm otherwise pins ordinary RAM on the fly, the path suspected in the host crash of 19 November. The Qwen branch has the same fix (`conversation_readback.hpp`). |

It covers the 30 copies of checkpoints, parked conversations and the drafter's state. The copies that read answers and
logits are upstream's.

## The mixed split (`STRATA_MIXED_SPLIT`)

Not on this branch.
