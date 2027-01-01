# Renamed settings (2027-01-01)

The environment variables this fork adds were renamed on the Human User's word, because several old names were abbreviations or said something else than the code does.
**The engine knows only the new names** and warns about any other `STRATA_MIXED_` variable at the start. Engines built before the rename (everything in `out/` up to
handoff 0197) know only the old ones, and so do the configurations beside them. Reports, older handoffs and run scripts keep the names they were run with.

| Old | New |
|---|---|
| `STRATA_MIXED_C3` | `STRATA_MIXED_FRONT_OWN_STAGE` |
| `STRATA_MIXED_CHAIN_GATE` | `STRATA_MIXED_DRAFT_GATE` |
| `STRATA_MIXED_FRONT_PRIO` | `STRATA_MIXED_FRONT_WINDOW_PRIORITY` |
| `STRATA_MIXED_KEEP_AWAKE_MS` | `STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS` |
| `STRATA_MIXED_RES_PATCH` | `STRATA_MIXED_RESIDENCY_PATCH` |
| `STRATA_MIXED_PF_PLAN` | `STRATA_MIXED_PREFILL_CHUNK_COST` |
| `STRATA_MIXED_PF_AHEAD` | `STRATA_MIXED_PREFILL_AHEAD` |
| `STRATA_MIXED_CKPT_AHEAD` | `STRATA_MIXED_PREFILL_AHEAD_PAST_CHECKPOINT` |
| `STRATA_MIXED_SHARED_PREFILL` | `STRATA_MIXED_SHARED_PREFILL_MEMORY` |
| `STRATA_WINDOW_WAIT_MS` | `STRATA_MIXED_WINDOW_TIMEOUT_MS` |
| `STRATA_MIXED_NF_CHECK` | `STRATA_MIXED_FINITE_CHECK_AFTER_PROMPT` |
| `STRATA_MIXED_ROWS_CHECK` | `STRATA_MIXED_LOG_CHECKSUMS` |
| `STRATA_MIXED_PIN_HOST_SLOTS` | `STRATA_MIXED_LIMIT_HOST_SLOTS` |

`STRATA_MIXED_FRONT_DRAFTER` is unchanged. An old configuration on a new engine needs the new names: run setup again, or replace them by hand.
`STRATA_WINDOW_WAIT_MS` has no `STRATA_MIXED_` prefix, so the engine does not warn about it.
